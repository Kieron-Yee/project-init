#!/usr/bin/env python3
"""Instantiate the shipped templates into a temp repo and validate the result."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERIFY = ROOT / "scripts" / "verify_init.py"
ASSETS = ROOT / "assets"

REPLACEMENTS = {
    "{{PROJECT_NAME}}": "Demo",
    "{{PROJECT_PURPOSE}}": "Exercise the project-init templates",
    "{{STACK}}": "Python 3",
    "{{MAIN_CODE_PATHS}}": "`src/`",
    "{{SETUP_COMMAND}}": "`python3 --version`",
    "{{FOCUSED_TEST_COMMAND}}": "`python3 -m unittest discover -s tests`",
    "{{AFFECTED_TEST_COMMAND}}": "`python3 scripts/test_affected.py --base origin/main`",
    "{{FULL_TEST_COMMAND}}": "`python3 -m unittest discover -s tests`",
    "{{LINT_TYPECHECK_COMMAND}}": "TODO: configure lint/typecheck",
    "{{ADDITIONAL_INVARIANTS_OR_SECURITY_RULES}}": "Do not commit secrets.",
    "{{REQ_DOMAIN}}": "demo",
    "{{REQ_SPEC_NAME}}": "demo",
    "{{REQ_SPEC_FILE}}": "demo.md",
    "{{REQ_CODE_SCOPE}}": "src/demo/**",
    "{{REQ_TEST_PATH}}": "tests/demo/**",
    "{{REQ_ADR_IDS}}": "0001",
    "{{MODULE_NAME}}": "demo",
    "{{MODULE_PATH_GLOB}}": "src/demo/**",
    "{{ARCH_DOC_NAME}}": "demo",
    "{{ARCH_DOC_PATH}}": "demo.md",
    "{{ADR_PATHS}}": "0001-example.md",
    "{{TEST_DISCOVERY_COMMAND}}": "`python3 -m pytest --collect-only`",
    "{{TEST_DOMAIN}}": "demo",
    "{{COVERS}}": "src/demo/**",
    "{{TEST_PATH}}": "tests/demo/**",
    "{{TRIGGER}}": "src/demo/** or tests/demo/**",
    "{{DOMAIN_COMMAND}}": "`python3 -m unittest discover -s tests/demo`",
    "{{NATIVE_AFFECTED_TOOL_OR_TEST_MAP}}": "`tests/test-map.json`",
    "{{TEST_FRAMEWORK}}": "unittest",
    "{{TEST_ENVIRONMENT}}": "Python 3.9+",
    "{{AFFECTED_SELECTION_BACKEND}}": "tests/test-map.json",
    "{{FLAKY_POLICY_OR_TODO}}": "TODO: define policy",
    "{{ADR_NUMBER}}": "0001",
    "{{ADR_FILE}}": "0001-example.md",
    "{{PROPOSED_ACCEPTED_SUPERSEDED}}": "accepted",
    "{{ADR_TOPIC}}": "Example",
    "{{YYYY-MM-DD}}": "2026-12-20",
    "{{FULL_TEST_COMMAND_ARGV}}": "python3",
    "{{LOCKFILE_OR_TEST_CONFIG_GLOB}}": "pyproject.toml",
    "{{AREA_ID}}": "demo",
    "{{SOURCE_GLOB}}": "src/demo/**",
    "{{TEST_GLOB}}": "tests/demo/**",
    "{{TEST_RUNNER_ARGV}}": "python3",
    "{{TEST_PATH_ARG}}": "tests/demo",
}


def render(name: str) -> str:
    text = (ASSETS / name).read_text(encoding="utf-8")
    for old, new in REPLACEMENTS.items():
        text = text.replace(old, new)
    if "{{" in text or "}}" in text:
        raise AssertionError(f"unreplaced placeholder in {name}")
    return text


class TemplateSmokeTests(unittest.TestCase):
    def test_shipped_templates_render_a_valid_scaffold(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in [
                "docs/requirements",
                "docs/architecture",
                "docs/testing",
                "docs/adr",
                "docs/templates",
                "tests/demo",
                ".github",
            ]:
                (root / rel).mkdir(parents=True, exist_ok=True)

            rendered_outputs = {
                "AGENTS.md": "AGENTS.md.tmpl",
                "docs/index.md": "docs-index.md.tmpl",
                "docs/requirements/INDEX.md": "requirements-index.md.tmpl",
                "docs/architecture/INDEX.md": "architecture-index.md.tmpl",
                "docs/testing/INDEX.md": "testing-index.md.tmpl",
                "docs/testing/strategy.md": "testing-strategy.md.tmpl",
                "docs/adr/INDEX.md": "adr-index.md.tmpl",
                "tests/test-map.json": "test-map.json.tmpl",
            }
            for rel, template in rendered_outputs.items():
                (root / rel).write_text(render(template), encoding="utf-8")

            # These are reusable templates, so their example placeholders stay intact.
            for rel, template in {
                "docs/templates/adr.md": "adr-template.md",
                "docs/templates/requirement.md": "requirement-template.md",
            }.items():
                (root / rel).write_text((ASSETS / template).read_text(encoding="utf-8"), encoding="utf-8")

            # Files referenced by the routers but not full copies of templates.
            (root / "README.md").write_text("# Demo\n", encoding="utf-8")
            (root / "docs/requirements/demo.md").write_text("# REQ-DEMO-01\n", encoding="utf-8")
            (root / "docs/architecture/demo.md").write_text("# Demo module\n", encoding="utf-8")
            (root / "docs/adr/0001-example.md").write_text("# ADR 0001\n", encoding="utf-8")
            (root / ".github/PULL_REQUEST_TEMPLATE.md").write_text(
                render("pull-request-template.md"), encoding="utf-8"
            )

            # The test map generated from the .tmpl should still be valid JSON.
            json.loads((root / "tests/test-map.json").read_text(encoding="utf-8"))

            result = subprocess.run(
                [sys.executable, str(VERIFY), "--root", str(root)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("0 error(s)", result.stdout)


if __name__ == "__main__":
    unittest.main()
