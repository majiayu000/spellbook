#!/usr/bin/env python3
"""Print a release's CHANGELOG section and check the pinned install docs.

Usage:
    python3 scripts/release_notes.py v0.2.0               # print release notes
    python3 scripts/release_notes.py v0.2.0 --check-docs  # also check docs pin v0.2.0

The release workflow runs this on every pushed vX.Y.Z tag, so a tag whose
changelog section or pinned install commands are missing never becomes a
GitHub release.
"""

from __future__ import annotations

import argparse
from datetime import date as calendar_date
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TAG_PATTERN = re.compile(r"v(\d+\.\d+\.\d+)")
HEADING_PATTERN = re.compile(r"^## \[(?P<name>[^\]]+)\](?: - (?P<date>\S+))?\s*$")
COMMENT_START = re.compile(r"^ {0,3}<!--")
FENCE_PATTERN = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
# str.splitlines() boundaries, including Unicode separators and atomic CRLF.
LINE_PATTERN = re.compile(r"([^\r\n\v\f\x1c-\x1e\x85\u2028\u2029]*)(?:\r\n|[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]|\Z)")
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
PINNED_DOCS = ("README.md", "README_CN.md", "docs/installation.md")
# Keep prerelease/build suffixes for comparison instead of accepting a matching prefix.
PIN_CANDIDATE = r"(?P<pin>v\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.+-]+)?)"
PINNED_REF_PATTERNS = (
    re.compile(rf"spellbook/{PIN_CANDIDATE}/install\.sh"),
    # Quotes group shell arguments but do not change the ref passed to install.sh.
    re.compile(rf"""--version[ \t]+(?P<quote>['"]?){PIN_CANDIDATE}(?P=quote)"""),
)


class ReleaseError(Exception):
    pass


def version_from_tag(tag: str) -> str:
    match = TAG_PATTERN.fullmatch(tag)
    if match is None:
        raise ReleaseError(f"{tag!r} is not a release tag; expected vMAJOR.MINOR.PATCH")
    return match.group(1)


def changelog_section(changelog: str, version: str) -> str:
    # Scan all headings for duplicates, but only materialize the requested body.
    start = None
    end = None
    fence = None
    in_comment = False
    for record in LINE_PATTERN.finditer(changelog):
        if record.start() == len(changelog):
            break
        line = record.group(1)
        if fence is None and (in_comment or COMMENT_START.match(line)):
            # Commented templates are not release headings or fence delimiters.
            in_comment = "-->" not in line
            continue
        delimiter = FENCE_PATTERN.match(line)
        if delimiter:
            marker, rest = delimiter.groups()
            if fence is None:
                # Backtick fences cannot have backticks in their info string.
                if marker[0] == "~" or "`" not in rest:
                    fence = marker
            elif marker.startswith(fence) and not rest.strip(" \t"):
                fence = None
            continue
        if fence is not None:
            continue
        heading = HEADING_PATTERN.match(line)
        if heading is None:
            continue
        if start is not None and end is None:
            end = record.start()
        if heading.group("name") == version:
            if start is not None:
                raise ReleaseError(f"CHANGELOG.md has duplicate ## [{version}] sections")
            date = heading.group("date")
            if date is None or DATE_PATTERN.fullmatch(date) is None:
                raise ReleaseError(f"CHANGELOG heading for {version} needs a date: ## [{version}] - YYYY-MM-DD")
            try:
                calendar_date.fromisoformat(date)
            except ValueError as exc:
                raise ReleaseError(f"CHANGELOG heading for {version} has an invalid calendar date: {date}") from exc
            start = record.end()

    if start is None:
        raise ReleaseError(f"CHANGELOG.md has no ## [{version}] section")

    lines = changelog[start:end].splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        raise ReleaseError(f"CHANGELOG section for {version} is empty")
    first = next(i for i, line in enumerate(lines) if line.strip())
    return "\n".join(lines[first:]) + "\n"


def check_pinned_docs(root: Path, tag: str) -> list[str]:
    problems = []
    for relative in PINNED_DOCS:
        path = root / relative
        if not path.is_file():
            problems.append(f"{relative}: file not found")
            continue
        text = path.read_text(encoding="utf-8")
        found = [match["pin"] for pattern in PINNED_REF_PATTERNS for match in pattern.finditer(text)]
        if not found:
            problems.append(f"{relative}: no pinned install command for {tag}")
        stale = sorted(set(ref for ref in found if ref != tag))
        if stale:
            problems.append(f"{relative}: pins {', '.join(stale)} instead of {tag}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tag", help="release tag, for example v0.2.0")
    parser.add_argument(
        "--check-docs",
        action="store_true",
        help="fail unless README.md, README_CN.md and docs/installation.md pin this tag",
    )
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    try:
        version = version_from_tag(args.tag)
        notes = changelog_section((args.root / "CHANGELOG.md").read_text(encoding="utf-8"), version)
    except ReleaseError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.check_docs:
        problems = check_pinned_docs(args.root, args.tag)
        if problems:
            for problem in problems:
                print(f"ERROR: {problem}", file=sys.stderr)
            return 1

    sys.stdout.write(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
