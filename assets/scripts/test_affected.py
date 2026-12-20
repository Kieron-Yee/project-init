#!/usr/bin/env python3
"""Run a conservative affected-test set from tests/test-map.json.

This is a fallback for projects without a native affected-test graph. It maps
changed paths to declared source/test globs and falls back to the full command
whenever a change is unmapped or matches an always-full pattern.

Example:
    python3 scripts/test_affected.py --base origin/main --dry-run
    python3 scripts/test_affected.py --base origin/main
    python3 scripts/test_affected.py --run-full

Standard library only; Python 3.9+.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Optional


class SelectionError(Exception):
    pass


def run_git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def git_root(path: Path) -> Path:
    proc = run_git(path, "rev-parse", "--show-toplevel")
    if proc.returncode != 0:
        raise SelectionError(f"not inside a Git repository: {path}")
    return Path(proc.stdout.strip())


def git_changed_files(root: Path, base: Optional[str]) -> tuple:
    """Return (changed paths, description of the comparison)."""
    if base:
        merge = run_git(root, "merge-base", "HEAD", base)
        if merge.returncode != 0:
            raise SelectionError(
                f"cannot find a merge base between HEAD and {base!r}: "
                f"{merge.stderr.strip() or 'unknown git error'}"
            )
        rev = merge.stdout.strip()
        proc = run_git(root, "diff", "--name-only", "-z", rev, "--")
        description = f"merge-base(HEAD, {base}) = {rev[:12]} → working tree"
    else:
        proc = run_git(root, "diff", "--name-only", "-z", "HEAD", "--")
        description = "working tree vs HEAD (no --base; branch commits are NOT included)"
    if proc.returncode != 0:
        raise SelectionError(proc.stderr.strip() or "git diff failed")

    changed = [p for p in proc.stdout.split("\0") if p]
    untracked = run_git(root, "ls-files", "--others", "--exclude-standard", "-z")
    if untracked.returncode == 0:
        changed.extend(p for p in untracked.stdout.split("\0") if p)
    changed = sorted({p.replace("\\", "/") for p in changed})
    return changed, description


def glob_to_regex(pattern: str) -> re.Pattern:
    """Path glob: * does not cross '/', ** crosses directories, **/ may be empty."""
    pat = pattern.replace("\\", "/").strip("/")
    parts = []
    i = 0
    while i < len(pat):
        char = pat[i]
        if char == "*":
            if i + 1 < len(pat) and pat[i + 1] == "*":
                if i + 2 < len(pat) and pat[i + 2] == "/":
                    parts.append("(?:.*/)?")
                    i += 3
                else:
                    parts.append(".*")
                    i += 2
            else:
                parts.append("[^/]*")
                i += 1
        elif char == "?":
            parts.append("[^/]")
            i += 1
        elif char == "[":
            end = i + 1
            if end < len(pat) and pat[end] in "!^":
                end += 1
            if end < len(pat) and pat[end] == "]":
                end += 1
            while end < len(pat) and pat[end] != "]":
                end += 1
            if end >= len(pat):
                parts.append(r"\[")
                i += 1
            else:
                content = pat[i + 1 : end]
                if content.startswith("!"):
                    content = "^" + content[1:]
                parts.append("[" + content + "]")
                i = end + 1
        else:
            parts.append(re.escape(char))
            i += 1
    return re.compile("^" + "".join(parts) + "$")


def matches(path: str, patterns: list) -> bool:
    path = path.replace("\\", "/")
    return any(glob_to_regex(pattern).match(path) for pattern in patterns)


def as_string_list(value, field: str) -> list:
    if not isinstance(value, list) or not all(isinstance(x, str) and x for x in value):
        raise SelectionError(f"{field} must be an array of non-empty strings")
    return value


def as_command(value, field: str) -> list:
    if not isinstance(value, list) or not value or not all(isinstance(x, str) and x for x in value):
        raise SelectionError(f"{field} must be a non-empty argv array of strings")
    return value


def load_config(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SelectionError(f"test map not found: {path}")
    except (OSError, ValueError) as exc:
        raise SelectionError(f"cannot read test map {path}: {exc}")
    if not isinstance(data, dict):
        raise SelectionError("test-map.json: top-level value must be an object")
    if data.get("version") != 1:
        raise SelectionError("test-map.json: version must be 1")
    data["full_command"] = as_command(data.get("full_command"), "full_command")
    data["ignore"] = as_string_list(data.get("ignore", []), "ignore")
    data["always_full_on"] = as_string_list(data.get("always_full_on", []), "always_full_on")
    areas = data.get("areas")
    if not isinstance(areas, list) or not areas:
        raise SelectionError("areas must be a non-empty array")
    ids = set()
    normalized = []
    for index, area in enumerate(areas):
        if not isinstance(area, dict):
            raise SelectionError(f"areas[{index}] must be an object")
        area_id = area.get("id")
        if not isinstance(area_id, str) or not area_id.strip():
            raise SelectionError(f"areas[{index}].id must be a non-empty string")
        if area_id in ids:
            raise SelectionError(f"duplicate area id: {area_id}")
        ids.add(area_id)
        normalized.append(
            {
                "id": area_id,
                "sources": as_string_list(area.get("sources"), f"areas[{index}].sources"),
                "tests": as_string_list(area.get("tests"), f"areas[{index}].tests"),
                "commands": [
                    as_command(command, f"areas[{index}].commands[{j}]")
                    for j, command in enumerate(area.get("commands", []))
                ],
            }
        )
        if not normalized[-1]["commands"]:
            raise SelectionError(f"areas[{index}].commands must not be empty")
    data["areas"] = normalized
    return data


def select(changes: list, config: dict) -> dict:
    full_reasons = []
    ignored = []
    selected = {}
    for changed in changes:
        if matches(changed, config["always_full_on"]):
            full_reasons.append(f"{changed} (always_full_on)")
            continue
        if matches(changed, config["ignore"]):
            ignored.append(changed)
            continue
        hit = [
            area["id"]
            for area in config["areas"]
            if matches(changed, area["sources"]) or matches(changed, area["tests"])
        ]
        if not hit:
            full_reasons.append(f"{changed} (unmapped)")
            continue
        for area_id in hit:
            selected.setdefault(area_id, []).append(changed)

    if full_reasons:
        return {
            "mode": "full",
            "selected": [],
            "ignored": ignored,
            "reasons": full_reasons,
            "commands": [config["full_command"]],
        }
    if not selected:
        return {"mode": "none", "selected": [], "ignored": ignored, "reasons": [], "commands": []}

    area_by_id = {area["id"]: area for area in config["areas"]}
    commands = []
    seen = set()
    for area_id in sorted(selected):
        for command in area_by_id[area_id]["commands"]:
            key = tuple(command)
            if key not in seen:
                seen.add(key)
                commands.append(command)
    return {
        "mode": "areas",
        "selected": sorted(selected),
        "ignored": ignored,
        "reasons": [f"{area_id}: {', '.join(sorted(files))}" for area_id, files in sorted(selected.items())],
        "commands": commands,
        "files_by_area": {k: sorted(v) for k, v in sorted(selected.items())},
    }


def execute(commands: list, root: Path) -> int:
    for command in commands:
        print(f"RUN  {shlex.join(command)}")
        try:
            proc = subprocess.run(command, cwd=root)
        except FileNotFoundError:
            print(f"ERROR command not found: {command[0]}", file=sys.stderr)
            return 127
        except OSError as exc:
            print(f"ERROR could not run command: {exc}", file=sys.stderr)
            return 126
        if proc.returncode != 0:
            print(f"FAIL exit code {proc.returncode}: {shlex.join(command)}", file=sys.stderr)
            return proc.returncode
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Conservative affected-test runner backed by tests/test-map.json.",
    )
    parser.add_argument("--root", default=".", help="repository directory (default: .)")
    parser.add_argument("--base", default=None, help="base ref for merge-base diff, e.g. origin/main")
    parser.add_argument("--map", dest="map_path", default=None, help="path to test-map.json")
    parser.add_argument("--dry-run", action="store_true", help="print selection and commands without running")
    parser.add_argument("--run-full", action="store_true", help="ignore the diff and run full_command")
    args = parser.parse_args()

    try:
        root = git_root(Path(args.root).expanduser().resolve())
        map_path = Path(args.map_path).expanduser() if args.map_path else root / "tests" / "test-map.json"
        config = load_config(map_path)

        if args.run_full:
            print("Selection: FULL (--run-full)")
            commands = [config["full_command"]]
            result = 0
        else:
            changed, description = git_changed_files(root, args.base)
            print(f"Diff: {description}")
            print(f"Changed files ({len(changed)}):")
            for path in changed[:80]:
                print(f"  {path}")
            if len(changed) > 80:
                print(f"  ... and {len(changed) - 80} more")

            decision = select(changed, config)
            mode = decision["mode"]
            if mode == "full":
                print("\nSelection: FULL (conservative fallback)")
                for reason in decision["reasons"][:80]:
                    print(f"  {reason}")
                if len(decision["reasons"]) > 80:
                    print(f"  ... and {len(decision['reasons']) - 80} more")
            elif mode == "none":
                print("\nSelection: NONE (only ignored paths changed)")
                print("No code tests selected. Run docs/other checks separately if needed.")
            else:
                print("\nSelection: matched test areas")
                for reason in decision["reasons"]:
                    print(f"  {reason}")
                if decision["ignored"]:
                    print("Ignored: " + ", ".join(decision["ignored"][:20]))
            commands = decision["commands"]
            result = 0

        if args.dry_run:
            if commands:
                for command in commands:
                    print(f"PLAN {shlex.join(command)}")
            else:
                print("PLAN (no test command; nothing selected)")
            print("Dry run only; nothing executed.")
            return 0

        if not commands:
            return 0
        return execute(commands, root)
    except SelectionError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        print("Fail closed: check tests/test-map.json or run the project's full test command manually.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
