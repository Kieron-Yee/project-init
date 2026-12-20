#!/usr/bin/env python3
"""Validate a repository initialized by the project-init skill.

Checks required routing files, template placeholders, relative Markdown links,
size warnings and the optional tests/test-map.json schema. It does NOT run tests
or prove that documentation is factually correct. Python 3.9+, stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote

REQUIRED_FILES = [
    "AGENTS.md",
    "README.md",
    "docs/index.md",
    "docs/requirements/INDEX.md",
    "docs/architecture/INDEX.md",
    "docs/testing/INDEX.md",
    "docs/testing/strategy.md",
    "docs/adr/INDEX.md",
]

LINK_CHECK_FILES = [
    "AGENTS.md",
    "README.md",
    "docs/index.md",
    "docs/requirements/INDEX.md",
    "docs/architecture/INDEX.md",
    "docs/testing/INDEX.md",
    "docs/testing/strategy.md",
    "docs/adr/INDEX.md",
    ".github/PULL_REQUEST_TEMPLATE.md",
]

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\n]+)\)")
FENCE_RE = re.compile(r"^(```|~~~).*?^\1\s*$", re.MULTILINE | re.DOTALL)
INLINE_CODE_RE = re.compile(r"`+[^`\n]*`+")


def is_template_path(path: Path, root: Path) -> bool:
    try:
        rel = path.relative_to(root).as_posix()
    except ValueError:
        return True
    parts = Path(rel).parts
    name = path.name.lower()
    return (
        "templates" in parts
        or name.endswith(".tmpl")
        or name.endswith("-template.md")
        or name == "_template.md"
        or name == "template.md"
    )


def strip_code(text: str) -> str:
    text = FENCE_RE.sub("", text)
    text = INLINE_CODE_RE.sub("", text)
    return text


def relative_links(text: str) -> list:
    stripped = strip_code(text)
    links = []
    for raw in LINK_RE.findall(stripped):
        target = raw.strip()
        if target.startswith("<") and ">" in target:
            target = target[1 : target.index(">")]
        else:
            # A title can follow a space, e.g. [x](file.md "Title").
            target = target.split()[0] if target.split() else target
        target = target.strip()
        if not target or target.startswith("#"):
            continue
        lower = target.lower()
        if lower.startswith(("http://", "https://", "mailto:", "tel:", "data:")):
            continue
        if target.startswith("//"):
            continue
        links.append(target)
    return links


def check_links(root: Path, rel: str, errors: list, warnings: list) -> None:
    path = root / rel
    if not path.is_file():
        return
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        errors.append(f"{rel}: cannot read file: {exc}")
        return
    for target in relative_links(text):
        if "{{" in target or "}}" in target:
            continue
        clean = target.split("#", 1)[0].split("?", 1)[0]
        if not clean:
            continue
        clean = unquote(clean)
        resolved = (path.parent / clean).resolve()
        try:
            resolved.relative_to(root.resolve())
        except ValueError:
            warnings.append(f"{rel}: link leaves the repository: {target}")
            continue
        if not resolved.exists():
            errors.append(f"{rel}: broken relative link: {target}")


def check_placeholders(root: Path, errors: list) -> None:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {".git", "node_modules", ".venv", "venv", "dist", "build"}]
        for name in filenames:
            path = Path(dirpath) / name
            if is_template_path(path, root):
                continue
            if path.suffix.lower() not in {".md", ".json"}:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if "{{" in text or "}}" in text:
                rel = path.relative_to(root).as_posix()
                errors.append(f"{rel}: unresolved template placeholder '{{{{...}}}}'")


def validate_test_map(root: Path, errors: list, warnings: list) -> None:
    path = root / "tests" / "test-map.json"
    if not path.exists():
        warnings.append("tests/test-map.json not found (optional if a native affected-test tool is wired up)")
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        errors.append(f"tests/test-map.json: invalid JSON: {exc}")
        return
    if not isinstance(data, dict):
        errors.append("tests/test-map.json: top-level value must be an object")
        return
    if data.get("version") != 1:
        errors.append("tests/test-map.json: version must be 1")
    full_command = data.get("full_command")
    if not isinstance(full_command, list) or not full_command or not all(isinstance(x, str) and x for x in full_command):
        errors.append("tests/test-map.json: full_command must be a non-empty array of strings")

    for key in ("ignore", "always_full_on"):
        value = data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(x, str) and x for x in value):
            errors.append(f"tests/test-map.json: {key} must be an array of strings")

    areas = data.get("areas")
    if not isinstance(areas, list) or not areas:
        errors.append("tests/test-map.json: areas must be a non-empty array")
        return
    ids = set()
    for index, area in enumerate(areas):
        prefix = f"tests/test-map.json: areas[{index}]"
        if not isinstance(area, dict):
            errors.append(f"{prefix}: must be an object")
            continue
        area_id = area.get("id")
        if not isinstance(area_id, str) or not area_id.strip():
            errors.append(f"{prefix}: id must be a non-empty string")
        elif area_id in ids:
            errors.append(f"{prefix}: duplicate id {area_id!r}")
        else:
            ids.add(area_id)
        for key in ("sources", "tests"):
            value = area.get(key)
            if not isinstance(value, list) or not value or not all(isinstance(x, str) and x for x in value):
                errors.append(f"{prefix}: {key} must be a non-empty array of strings")
        commands = area.get("commands")
        if not isinstance(commands, list) or not commands:
            errors.append(f"{prefix}: commands must be a non-empty array")
        else:
            for j, command in enumerate(commands):
                if not isinstance(command, list) or not command or not all(isinstance(x, str) and x for x in command):
                    errors.append(f"{prefix}: commands[{j}] must be a non-empty array of strings")


def verify(root_arg: str) -> tuple:
    root = Path(root_arg).expanduser().resolve()
    errors = []
    warnings = []

    if not root.is_dir():
        return ["root is not a directory"], []

    for rel in REQUIRED_FILES:
        if not (root / rel).is_file():
            errors.append(f"missing required file: {rel}")

    agents = root / "AGENTS.md"
    if agents.is_file():
        try:
            count = sum(1 for _ in agents.open("r", encoding="utf-8", errors="replace"))
            if count > 140:
                warnings.append(f"AGENTS.md is {count} lines; target about 100-120. Move detail behind links.")
        except OSError:
            pass

    root_router = root / "docs" / "index.md"
    if root_router.is_file():
        try:
            count = sum(1 for _ in root_router.open("r", encoding="utf-8", errors="replace"))
            if count > 120:
                warnings.append(f"docs/index.md is {count} lines; keep the root router to one screen.")
        except OSError:
            pass

    check_placeholders(root, errors)
    for rel in LINK_CHECK_FILES:
        check_links(root, rel, errors, warnings)
    validate_test_map(root, errors, warnings)

    if not (root / ".github" / "PULL_REQUEST_TEMPLATE.md").exists():
        warnings.append("missing optional .github/PULL_REQUEST_TEMPLATE.md")

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a project-init repository scaffold.")
    parser.add_argument("--root", default=".", help="repository root (default: .)")
    args = parser.parse_args()
    errors, warnings = verify(args.root)

    for item in warnings:
        print(f"WARN  {item}")
    for item in errors:
        print(f"ERROR {item}")
    print(f"\nSummary: {len(errors)} error(s), {len(warnings)} warning(s)")
    if not errors:
        print("PASS required structure and routing-file checks (test execution is separate).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
