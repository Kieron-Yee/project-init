#!/usr/bin/env python3
"""Read-only inventory for the project-init skill.

This script never writes to the inspected repository. It prints a compact report so
the agent can choose what to create or merge. Python 3.9+, standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "target",
    "vendor",
    "coverage",
    ".next",
    ".turbo",
    ".cache",
    "__pycache__",
}

MANIFEST_NAMES = [
    "package.json",
    "pnpm-workspace.yaml",
    "pnpm-lock.yaml",
    "package-lock.json",
    "yarn.lock",
    "bun.lockb",
    "bun.lock",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "uv.lock",
    "poetry.lock",
    "Pipfile",
    "go.mod",
    "Cargo.toml",
    "Cargo.lock",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "settings.gradle",
    "settings.gradle.kts",
    "gradlew",
    "mvnw",
    "Makefile",
    "justfile",
    "Taskfile.yml",
    "nx.json",
    "turbo.json",
    "bazelisk",
    "WORKSPACE",
    "MODULE.bazel",
    "BUILD.bazel",
    "pants.toml",
    "tox.ini",
    "noxfile.py",
]

GOVERNANCE_FILES = [
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    "README.md",
    ".github/copilot-instructions.md",
    ".claude/CLAUDE.md",
    "docs/index.md",
    "docs/requirements/INDEX.md",
    "docs/architecture/INDEX.md",
    "docs/testing/INDEX.md",
    "docs/testing/strategy.md",
    "docs/adr/INDEX.md",
    "tests/test-map.json",
    ".github/PULL_REQUEST_TEMPLATE.md",
]


def git(root: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "git command failed")
    return proc


def git_info(root: Path) -> dict:
    proc = git(root, "rev-parse", "--show-toplevel")
    if proc.returncode != 0:
        return {
            "is_repo": False,
            "root": None,
            "branch": None,
            "dirty": None,
            "status": [],
        }
    top = Path(proc.stdout.strip())
    branch_proc = git(root, "branch", "--show-current")
    branch = branch_proc.stdout.strip() or None
    status_proc = git(root, "status", "--porcelain")
    status = [line for line in status_proc.stdout.splitlines() if line.strip()]
    return {
        "is_repo": True,
        "root": str(top),
        "branch": branch,
        "dirty": bool(status),
        "status": status[:30],
        "status_total": len(status),
    }


def find_existing(root: Path, relative_paths: list) -> list:
    return [rel for rel in relative_paths if (root / rel).exists()]


def find_manifests(root: Path) -> list:
    return find_existing(root, MANIFEST_NAMES)


def find_instruction_files(root: Path) -> list:
    found = find_existing(
        root,
        ["AGENTS.md", "CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md", ".claude/CLAUDE.md"],
    )
    for pattern in (".cursor/rules/*.mdc", ".claude/rules/*.md", ".github/instructions/*.instructions.md"):
        try:
            for path in sorted(root.glob(pattern)):
                if path.is_file():
                    found.append(path.relative_to(root).as_posix())
        except OSError:
            pass
    return sorted(set(found))


def count_test_like_files(root: Path) -> list:
    names = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if re.search(
                r"(^test_.*\.py$|^tests?\.py$|_test\.(py|go|rs|rb)$|\.(test|spec)\.[cm]?[jt]sx?$)",
                name,
            ):
                try:
                    names.append(Path(dirpath, name).relative_to(root).as_posix())
                except ValueError:
                    pass
    return sorted(names)


def find_test_dirs(root: Path) -> list:
    dirs = []
    for dirpath, dirnames, _ in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and depth < 5]
        for name in dirnames:
            if name.lower() in {"tests", "test", "__tests__", "e2e", "spec", "specs", "integration", "smoke"}:
                try:
                    rel = (Path(dirpath) / name).relative_to(root).as_posix()
                    if rel not in dirs:
                        dirs.append(rel)
                except ValueError:
                    pass
    return sorted(dirs)[:80]


def top_level_state(root: Path, rel: str) -> dict:
    target = root / rel
    if not target.exists():
        return {"exists": False}
    info = {"exists": True}
    if target.is_file():
        try:
            info["lines"] = sum(1 for _ in target.open("r", encoding="utf-8", errors="replace"))
        except OSError:
            pass
    return info


def read_package_scripts(root: Path) -> list:
    package_json = root / "package.json"
    if not package_json.is_file():
        return []
    try:
        data = json.loads(package_json.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    scripts = data.get("scripts", {})
    if not isinstance(scripts, dict):
        return []
    return sorted(scripts.keys())


def inspect(root_arg: str) -> dict:
    root = Path(root_arg).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"Not a directory: {root}")

    git_data = git_info(root)
    effective_root = Path(git_data["root"]).resolve() if git_data["is_repo"] else root

    governance = {rel: top_level_state(effective_root, rel) for rel in GOVERNANCE_FILES}
    instruction_files = find_instruction_files(effective_root)
    manifests = find_manifests(effective_root)
    test_like = count_test_like_files(effective_root)
    test_dirs = find_test_dirs(effective_root)

    docs_dir = effective_root / "docs"
    docs_top_level = []
    if docs_dir.is_dir():
        try:
            docs_top_level = sorted(p.name + ("/" if p.is_dir() else "") for p in docs_dir.iterdir())[:50]
        except OSError:
            pass

    workflows = []
    workflow_dir = effective_root / ".github" / "workflows"
    if workflow_dir.is_dir():
        workflows = sorted(p.name for p in workflow_dir.iterdir() if p.is_file())[:50]

    gaps = []
    expected = {
        "AGENTS.md": "always-loaded agent entry",
        "README.md": "human entry / quick start",
        "docs/index.md": "root docs router",
        "docs/requirements/INDEX.md": "requirements router",
        "docs/architecture/INDEX.md": "architecture router",
        "docs/testing/INDEX.md": "testing router",
        "docs/testing/strategy.md": "testing strategy",
        "docs/adr/INDEX.md": "ADR index",
    }
    for rel, label in expected.items():
        if not (effective_root / rel).exists():
            gaps.append(f"missing {label}: {rel}")
    if not test_like and not test_dirs:
        gaps.append("no test files or test directories detected")
    if not workflows:
        gaps.append("no GitHub Actions workflows detected (not always required)")
    if not (effective_root / ".github" / "PULL_REQUEST_TEMPLATE.md").exists():
        gaps.append("missing optional PR template: .github/PULL_REQUEST_TEMPLATE.md")

    return {
        "root": str(effective_root),
        "input_root": str(root),
        "git": git_data,
        "manifests": manifests,
        "instruction_files": instruction_files,
        "governance": governance,
        "docs_top_level": docs_top_level,
        "tests": {
            "test_like_file_count": len(test_like),
            "test_like_files_sample": test_like[:40],
            "test_dirs": test_dirs,
            "has_test_map": (effective_root / "tests" / "test-map.json").is_file(),
        },
        "ci_workflows": workflows,
        "package_scripts": read_package_scripts(effective_root),
        "likely_gaps": gaps,
    }


def render_human(data: dict) -> str:
    lines = [
        f"Repository: {data['root']}",
        "Git: "
        + (
            f"yes (branch={data['git']['branch'] or 'detached'}, dirty={data['git']['dirty']}, "
            f"changes={data['git'].get('status_total', 0)})"
            if data["git"]["is_repo"]
            else "no"
        ),
        "Manifests: " + (", ".join(data["manifests"]) if data["manifests"] else "(none found)"),
        "Instruction files: "
        + (", ".join(data["instruction_files"]) if data["instruction_files"] else "(none found)"),
        "Docs top level: " + (", ".join(data["docs_top_level"]) if data["docs_top_level"] else "(none)"),
        f"Tests: {data['tests']['test_like_file_count']} test-like files; dirs: "
        + (", ".join(data["tests"]["test_dirs"]) or "(none found)"),
        "Package scripts: " + (", ".join(data["package_scripts"]) if data["package_scripts"] else "(none)"),
        "CI workflows: " + (", ".join(data["ci_workflows"]) if data["ci_workflows"] else "(none)"),
        "Likely gaps:",
    ]
    lines.extend(f"  - {gap}" for gap in data["likely_gaps"])
    if data["git"]["is_repo"] and data["git"]["status_total"]:
        lines.append("Uncommitted changes (do not discard):")
        lines.extend(f"  {line}" for line in data["git"]["status"][:30])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only inventory for project-init.")
    parser.add_argument("--root", default=".", help="repository or project directory (default: .)")
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    args = parser.parse_args()

    data = inspect(args.root)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(render_human(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
