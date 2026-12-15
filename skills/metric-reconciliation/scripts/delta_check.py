#!/usr/bin/env python3
"""Check that a reconciliation's rows explain the measured gap.

Usage:
    python3 scripts/delta_check.py reconciliation.json [--tolerance 0.01]

Exit codes:
    0  rows sum to the gap within tolerance
    1  unexplained gap remains (row list does not balance)
    2  input is missing or malformed
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit(f"input not found: {path}")
    except json.JSONDecodeError as exc:
        raise SystemExit(f"invalid JSON in {path}: {exc}")


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: delta_check.py reconciliation.json [--tolerance 0.01]", file=sys.stderr)
        return 2

    tolerance = 0.01
    if "--tolerance" in argv:
        i = argv.index("--tolerance")
        try:
            tolerance = float(argv[i + 1])
        except (IndexError, ValueError):
            print("--tolerance needs a number", file=sys.stderr)
            return 2
        del argv[i:i + 2]

    data = load(Path(argv[0]))
    try:
        canonical = float(data["canonical"]["value"])
        alternate = float(data["alternate"]["value"])
    except (KeyError, TypeError, ValueError) as exc:
        print(f"missing canonical/alternate value: {exc}", file=sys.stderr)
        return 2

    tolerance = float(data.get("tolerance", tolerance))
    gap = alternate - canonical
    explained = 0.0
    open_rows = []
    for idx, row in enumerate(data.get("rows", [])):
        amount = float(row.get("amount", 0.0))
        if row.get("open"):
            open_rows.append((idx, row.get("cause", "?"), amount))
            continue
        if not row.get("evidence"):
            print(f"row {idx} ({row.get('cause', '?')}) has no evidence", file=sys.stderr)
            return 2
        explained += amount

    residual = gap - explained
    print(f"gap        = {gap:.2f}")
    print(f"explained  = {explained:.2f}")
    print(f"residual   = {residual:.2f} (tolerance {tolerance})")
    for idx, cause, amount in open_rows:
        print(f"OPEN row {idx}: {cause} {amount:.2f} (excluded from sum)")

    if abs(residual) <= tolerance:
        print("BALANCED")
        return 0
    print("UNBALANCED: report the residual as an open item")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
