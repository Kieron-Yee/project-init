#!/usr/bin/env python3
"""Tests for project-init's helper scripts and Skill metadata."""

from __future__ import annotations

import json
import importlib.util
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
INSPECT = ROOT / "scripts" / "inspect_repo.py"
VERIFY = ROOT / "scripts" / "verify_init.py"
AFFECTED = ROOT / "assets" / "scripts" / "test_affected.py"
PY = sys.executable


def run_script(script: Path, *args: str, cwd: Optional[Path] = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [PY, str(script), *args],
        cwd=str(cwd or ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def make_valid_scaffold(root: Path) -> None:
    (root / "docs" / "requirements").mkdir(parents=True)
    (root / "docs" / "architecture").mkdir(parents=True)
    (root / "docs" / "testing").mkdir(parents=True)
    (root / "docs" / "adr").mkdir(parents=True)
    (root / "docs" / "templates").mkdir(parents=True)
    (root / ".github").mkdir(parents=True)

    files = {
        "AGENTS.md": "# AGENTS.md\n\nRead docs/index.md before editing.\n",
        "README.md": "# Demo\n\nHuman-facing readme.\n",
        "docs/index.md": (
            "# Docs index\n\n"
            "- [Requirements](requirements/INDEX.md)\n"
            "- [Architecture](architecture/INDEX.md)\n"
            "- [Testing](testing/INDEX.md)\n"
            "- [Decisions](adr/INDEX.md)\n"
        ),
        "docs/requirements/INDEX.md": "# Requirements index\n\nNo requirements yet.\n",
        "docs/architecture/INDEX.md": "# Architecture index\n\nNo modules yet.\n",
        "docs/testing/INDEX.md": "# Testing index\n\nSee [strategy](strategy.md).\n",
        "docs/testing/strategy.md": "# Testing strategy\n\nRun affected tests, fallback to full.\n",
        "docs/adr/INDEX.md": "# ADR index\n\nNo decisions yet.\n",
        "docs/templates/adr.md": "# ADR {{NUMBER}}\n\nPlaceholder {{TITLE}} belongs in a template.\n",
        "docs/templates/requirement.md": "# REQ-{{ID}}\n",
        ".github/PULL_REQUEST_TEMPLATE.md": "## Docs impact\n\n- [ ] updated\n",
        "tests/test-map.json": json.dumps(
            {
                "version": 1,
                "full_command": [PY, "-c", "print('FULL')"],
                "ignore": ["docs/**"],
                "always_full_on": ["tests/conftest.py"],
                "areas": [
                    {
                        "id": "demo",
                        "sources": ["src/demo/**"],
                        "tests": ["tests/demo/**"],
                        "commands": [[PY, "-c", "print('DEMO')"]],
                    }
                ],
            }
        ),
    }
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    (root / "tests" / "demo").mkdir(parents=True, exist_ok=True)
    (root / "tests" / "demo" / "test_demo.py").write_text("def test_demo():\n    assert True\n", encoding="utf-8")


class VerifyInitTests(unittest.TestCase):
    def test_valid_scaffold_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_valid_scaffold(root)
            result = run_script(VERIFY, "--root", str(root))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("0 error(s)", result.stdout)

    def test_broken_relative_link_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_valid_scaffold(root)
            with (root / "docs/index.md").open("a", encoding="utf-8") as handle:
                handle.write("\n[missing](nope.md)\n")
            result = run_script(VERIFY, "--root", str(root))
            self.assertEqual(result.returncode, 1)
            self.assertIn("broken relative link", result.stdout)

    def test_placeholder_in_generated_file_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_valid_scaffold(root)
            with (root / "docs/testing/INDEX.md").open("a", encoding="utf-8") as handle:
                handle.write("\n{{UNFILLED}}\n")
            result = run_script(VERIFY, "--root", str(root))
            self.assertEqual(result.returncode, 1)
            self.assertIn("unresolved template placeholder", result.stdout)

    def test_invalid_test_map_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_valid_scaffold(root)
            (root / "tests/test-map.json").write_text("{not json", encoding="utf-8")
            result = run_script(VERIFY, "--root", str(root))
            self.assertEqual(result.returncode, 1)
            self.assertIn("invalid JSON", result.stdout)

    def test_placeholder_in_unmanaged_existing_doc_is_not_blocking(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_valid_scaffold(root)
            (root / "docs/legacy.md").write_text("Example template syntax: {{ old_var }}\n", encoding="utf-8")
            result = run_script(VERIFY, "--root", str(root))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class InspectRepoTests(unittest.TestCase):
    def test_inventory_reports_stack_and_gaps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(
                json.dumps({"scripts": {"test": "vitest run", "lint": "eslint ."}}), encoding="utf-8"
            )
            (root / "docs").mkdir()
            (root / "docs/index.md").write_text("# router\n", encoding="utf-8")
            result = run_script(INSPECT, "--root", str(root), "--json")
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertIn("package.json", data["manifests"])
            self.assertEqual(data["package_scripts"], ["lint", "test"])
            self.assertTrue(data["git"]["is_repo"] is False)
            self.assertTrue(any("AGENTS.md" in gap for gap in data["likely_gaps"]))

    def test_inventory_detects_dirty_git_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            git(root, "init", "-b", "main")
            git(root, "config", "user.name", "Test")
            git(root, "config", "user.email", "test@example.com")
            (root / "a.txt").write_text("one\n", encoding="utf-8")
            git(root, "add", "a.txt")
            git(root, "commit", "-m", "init")
            (root / "a.txt").write_text("two\n", encoding="utf-8")
            result = run_script(INSPECT, "--root", str(root), "--json")
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertTrue(data["git"]["is_repo"])
            self.assertTrue(data["git"]["dirty"])
            self.assertEqual(data["git"]["branch"], "main")


class TestAffectedTests(unittest.TestCase):
    def make_repo(self, root: Path) -> None:
        git(root, "init", "-b", "main")
        git(root, "config", "user.name", "Test")
        git(root, "config", "user.email", "test@example.com")
        (root / "src" / "billing").mkdir(parents=True)
        (root / "src" / "other").mkdir(parents=True)
        (root / "tests" / "billing").mkdir(parents=True)
        (root / "tests" / "other").mkdir(parents=True)
        (root / "docs").mkdir()
        (root / "src" / "billing" / "calc.py").write_text("VALUE = 1\n", encoding="utf-8")
        (root / "src" / "other" / "mod.py").write_text("VALUE = 1\n", encoding="utf-8")
        (root / "tests" / "billing" / "test_calc.py").write_text("def test_x(): pass\n", encoding="utf-8")
        (root / "tests" / "other" / "test_mod.py").write_text("def test_x(): pass\n", encoding="utf-8")
        (root / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
        (root / "tests" / "conftest.py").write_text("# fixtures\n", encoding="utf-8")
        config = {
            "version": 1,
            "full_command": [PY, "-c", "print('FULL-OK')"],
            "ignore": ["docs/**"],
            "always_full_on": ["tests/conftest.py"],
            "areas": [
                {
                    "id": "billing",
                    "sources": ["src/billing/**"],
                    "tests": ["tests/billing/**"],
                    "commands": [[PY, "-c", "print('BILLING-OK')"]],
                },
                {
                    "id": "other",
                    "sources": ["src/other/**"],
                    "tests": ["tests/other/**"],
                    "commands": [[PY, "-c", "print('OTHER-OK')"]],
                },
            ],
        }
        (root / "tests" / "test-map.json").write_text(json.dumps(config), encoding="utf-8")
        git(root, "add", ".")
        git(root, "commit", "-m", "initial")

    def branch_and_change(self, root: Path, branch: str, rel: str, content: str) -> None:
        git(root, "checkout", "main")
        git(root, "checkout", "-b", branch)
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        git(root, "add", rel)
        git(root, "commit", "-m", f"change {rel}")

    def test_source_change_selects_only_that_area(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_repo(root)
            self.branch_and_change(root, "feature-billing", "src/billing/calc.py", "VALUE = 2\n")
            dry = run_script(AFFECTED, "--root", str(root), "--base", "main", "--dry-run")
            self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
            self.assertIn("Selection: matched test areas", dry.stdout)
            self.assertIn("billing:", dry.stdout)
            self.assertIn("PLAN", dry.stdout)
            self.assertNotIn("other:", dry.stdout)
            run = run_script(AFFECTED, "--root", str(root), "--base", "main")
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("BILLING-OK", run.stdout)
            self.assertNotIn("OTHER-OK", run.stdout)

    def test_unknown_path_falls_back_to_full(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_repo(root)
            self.branch_and_change(root, "feature-unmapped", "src/unmapped/new.py", "VALUE = 1\n")
            result = run_script(AFFECTED, "--root", str(root), "--base", "main", "--dry-run")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Selection: FULL", result.stdout)
            self.assertIn("unmapped", result.stdout)

    def test_always_full_path_falls_back(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_repo(root)
            self.branch_and_change(root, "feature-conftest", "tests/conftest.py", "# changed\n")
            result = run_script(AFFECTED, "--root", str(root), "--base", "main", "--dry-run")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Selection: FULL", result.stdout)
            self.assertIn("always_full_on", result.stdout)

    def test_docs_only_change_runs_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_repo(root)
            self.branch_and_change(root, "feature-docs", "docs/guide.md", "# Guide updated\n")
            result = run_script(AFFECTED, "--root", str(root), "--base", "main", "--dry-run")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Selection: NONE", result.stdout)

    def test_changed_test_file_selects_its_area(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_repo(root)
            self.branch_and_change(root, "feature-test", "tests/billing/test_calc.py", "def test_y(): pass\n")
            result = run_script(AFFECTED, "--root", str(root), "--base", "main", "--dry-run")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Selection: matched test areas", result.stdout)
            self.assertIn("billing:", result.stdout)

    def test_run_full_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_repo(root)
            result = run_script(AFFECTED, "--root", str(root), "--run-full")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("FULL-OK", result.stdout)


class SkillMetadataTests(unittest.TestCase):
    def test_frontmatter_contract(self) -> None:
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        frontmatter = text.split("---", 2)[1]
        self.assertIn("name: project-init", frontmatter)
        match = re.search(r"description: >-\n((?:  .*\n)+)", text)
        self.assertIsNotNone(match)
        description = " ".join(line.strip() for line in match.group(1).splitlines())
        self.assertLessEqual(len(description), 500)
        self.assertIn("Use when", description)
        self.assertIn("Not for", description)

    def test_required_files_exist(self) -> None:
        for rel in [
            "SKILL.md",
            "README.md",
            "LICENSE",
            "references/doc-routing.md",
            "references/test-routing.md",
            "references/stack-adapters.md",
            "references/verification.md",
            "assets/AGENTS.md.tmpl",
            "assets/docs-index.md.tmpl",
            "assets/requirements-index.md.tmpl",
            "assets/architecture-index.md.tmpl",
            "assets/testing-index.md.tmpl",
            "assets/testing-strategy.md.tmpl",
            "assets/adr-index.md.tmpl",
            "assets/adr-template.md",
            "assets/requirement-template.md",
            "assets/pull-request-template.md",
            "assets/test-map.json.tmpl",
            "assets/scripts/test_affected.py",
            "scripts/inspect_repo.py",
            "scripts/verify_init.py",
        ]:
            self.assertTrue((ROOT / rel).is_file(), rel)

    def test_repository_markdown_links_resolve(self) -> None:
        spec = importlib.util.spec_from_file_location("verify_init", VERIFY)
        self.assertIsNotNone(spec)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        for rel in ["SKILL.md", "README.md", *sorted(str(p.relative_to(ROOT)) for p in (ROOT / "references").glob("*.md"))]:
            path = ROOT / rel
            for target in module.relative_links(path.read_text(encoding="utf-8")):
                clean = target.split("#", 1)[0].split("?", 1)[0]
                if not clean:
                    continue
                resolved = (path.parent / clean).resolve()
                self.assertTrue(resolved.exists(), f"{rel}: broken link {target}")


if __name__ == "__main__":
    unittest.main()
