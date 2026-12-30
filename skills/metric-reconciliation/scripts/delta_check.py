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
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import TextIO


# Bound exact arithmetic and fixed-point display before expanding exponents.
DECIMAL_LIMIT = 4096


class InputError(ValueError):
    """The reconciliation file is missing or does not match the documented shape."""


def number(value: object, label: str) -> Decimal:
    # bool is an int in Python, and NaN/Infinity would make the comparison meaningless.
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise InputError(f"{label} must be a number")
    try:
        parsed = Decimal(str(value))
    except InvalidOperation:
        parsed = Decimal("NaN")
    if not parsed.is_finite():
        raise InputError(f"{label} must be a number, got {value!r}")
    _, digits, exponent = parsed.as_tuple()
    if (len(digits) > DECIMAL_LIMIT or abs(exponent) > DECIMAL_LIMIT
            or abs(parsed.adjusted()) > DECIMAL_LIMIT):
        raise InputError(f"{label} exceeds the supported decimal range (4096 digits/exponent)")
    return parsed


def tolerance_value(value: object, label: str) -> Decimal:
    parsed = number(value, label)
    if parsed < 0:
        raise InputError(f"{label} must not be negative")
    return parsed


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate field {key!r}")
        result[key] = value
    return result


def load(path: Path) -> dict:
    try:
        # Keep the decimal digits as written instead of rounding through float.
        data = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal,
                          object_pairs_hook=unique_object)
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror}") from exc
    except (ValueError, InvalidOperation) as exc:
        raise InputError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise InputError("top level must be an object")
    return data


def side(data: dict, name: str) -> Decimal:
    entry = data.get(name)
    if not isinstance(entry, dict) or "value" not in entry:
        raise InputError(f"missing {name}.value")
    return number(entry["value"], f"{name}.value")


def display_amount(value: Decimal) -> str:
    """Keep the usual cents display only when it preserves the measured value."""
    cents = f"{value:.2f}"
    return cents if Decimal(cents) == value else str(value)


def display_text(value: object, stream: TextIO) -> str:
    """Retain readable text where possible; escape non-roundtrippable output."""
    text = str(value)
    encoding = stream.encoding
    if encoding and not text.isascii():
        try:
            lossless = text.encode(encoding).decode(encoding) == text
        except UnicodeError:
            lossless = False
        if not lossless:
            text = text.encode("ascii", "backslashreplace").decode("ascii")
    return text


def exact_totals(alternate: Decimal, canonical: Decimal,
                 amounts: list[Decimal]) -> tuple[Decimal, Decimal, Decimal]:
    # Align all terms to the finest decimal place. The sum of N signed terms
    # needs at most the widest aligned coefficient plus the carry digits of N.
    values = [alternate, canonical, *amounts]
    lowest = min(0, min(value.as_tuple().exponent for value in values))
    highest = max(0, max(value.adjusted() for value in values))
    with localcontext() as ctx:
        ctx.prec = max(28, highest - lowest + 1 + len(str(len(values))))
        gap = alternate - canonical
        explained = sum(amounts, Decimal(0))
        return gap, explained, gap - explained


def check(data: dict, tolerance_override: str | Decimal | None) -> int:
    alternate = side(data, "alternate")
    canonical = side(data, "canonical")
    # Validate the file even when the caller overrides its threshold.
    tolerance = tolerance_value(data.get("tolerance", "0.01"), "tolerance")
    if tolerance_override is not None:
        tolerance = tolerance_value(tolerance_override, "--tolerance")

    rows = data.get("rows")
    if not isinstance(rows, list):
        raise InputError("rows must be a list")
    amounts = []
    open_rows = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise InputError(f"row {idx} must be an object")
        cause = row.get("cause")
        if not isinstance(cause, str) or not cause.strip():
            raise InputError(f"row {idx} must have non-blank cause text")
        if "amount" not in row:
            raise InputError(f"row {idx} ({cause}) has no amount")
        amount = number(row["amount"], f"row {idx} ({cause}) amount")
        # A truthy string such as "false" must not drop a closed row from the sum.
        is_open = row.get("open", False)
        if not isinstance(is_open, bool):
            raise InputError(f"row {idx} ({cause}) open must be true or false, got {is_open!r}")
        if is_open:
            open_rows.append((idx, cause, amount))
            continue
        evidence = row.get("evidence")
        if not isinstance(evidence, str) or not evidence.strip():
            raise InputError(f"row {idx} ({cause}) has no evidence text")
        amounts.append(amount)

    gap, explained, residual = exact_totals(alternate, canonical, amounts)
    print(f"gap        = {display_amount(gap)}")
    print(f"explained  = {display_amount(explained)}")
    print(f"residual   = {display_amount(residual)} (tolerance {tolerance})")
    for idx, cause, amount in open_rows:
        print(display_text(f"OPEN row {idx}: {cause} {display_amount(amount)} (excluded from sum)",
                           sys.stdout))

    if residual.copy_abs() <= tolerance:
        print("BALANCED")
        return 0
    print("UNBALANCED: report the residual as an open item")
    return 1


def main(argv: list[str]) -> int:
    args = list(argv)
    try:
        tolerance = None
        if "--tolerance" in args:
            i = args.index("--tolerance")
            if i + 1 >= len(args):
                raise InputError("--tolerance needs a number")
            tolerance = args[i + 1]
            del args[i:i + 2]
        if len(args) != 1:
            raise InputError("usage: delta_check.py reconciliation.json [--tolerance 0.01]")
        return check(load(Path(args[0])), tolerance)
    except InputError as exc:
        print(display_text(exc, sys.stderr), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
