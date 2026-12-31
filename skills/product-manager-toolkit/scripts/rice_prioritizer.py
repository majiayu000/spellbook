#!/usr/bin/env python3
"""Prioritize feature ideas with the RICE framework."""

from __future__ import annotations

import argparse
import csv
import json
import math
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
import sys


IMPACT = {
    "massive": 3.0,
    "high": 2.0,
    "medium": 1.0,
    "low": 0.5,
    "minimal": 0.25,
}

CONFIDENCE = {
    "high": 1.0,
    "medium": 0.8,
    "low": 0.5,
}

EFFORT = {
    "xs": 0.25,
    "s": 0.5,
    "m": 1.0,
    "l": 2.0,
    "xl": 4.0,
}

SAMPLE_ROWS = [
    {
        "name": "Self-serve onboarding checklist",
        "reach": "2400",
        "impact": "high",
        "confidence": "high",
        "effort": "m",
    },
    {
        "name": "Advanced admin analytics",
        "reach": "600",
        "impact": "massive",
        "confidence": "medium",
        "effort": "xl",
    },
    {
        "name": "CSV import error preview",
        "reach": "950",
        "impact": "medium",
        "confidence": "high",
        "effort": "s",
    },
]


def percentage(number: float) -> float:
    # Divide the normalized decimal, so 66.6% and 0.666 rank identically.
    # Leave non-finite inputs to the field-specific validation below.
    if not math.isfinite(number):
        return number
    return float(Fraction(str(number)) / 100)


def parse_number(value: str, mapping: dict[str, float], field: str) -> float:
    normalized = str(value).strip().lower()
    if normalized in mapping:
        return mapping[normalized]
    try:
        number = percentage(float(normalized[:-1])) if normalized.endswith("%") else float(normalized)
    except ValueError as exc:
        allowed = ", ".join(sorted(mapping)) or "number"
        raise ValueError(f"{field} must be numeric or one of: {allowed}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} must be finite")
    return number


def parse_confidence(value: str) -> float:
    normalized = str(value).strip().lower()
    if normalized in CONFIDENCE:
        return CONFIDENCE[normalized]
    try:
        if normalized.endswith("%"):
            confidence = percentage(float(normalized[:-1]))
        else:
            confidence = float(normalized)
            if confidence > 1:
                confidence = percentage(confidence)
    except ValueError as exc:
        raise ValueError("confidence must be numeric, a percentage, or one of: high, medium, low") from exc
    if not 0 <= confidence <= 1:
        raise ValueError("confidence must be between 0 and 1, or between 0% and 100%")
    return confidence


def read_features(path: Path) -> list[dict[str, object]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, strict=True)
        try:
            columns = reader.fieldnames or []
            rows = list(reader)
        except csv.Error as exc:
            raise ValueError(f"invalid input CSV: {exc}") from exc
    required = {"name", "reach", "impact", "confidence", "effort"}
    if not rows:
        raise ValueError("input CSV has no feature rows")
    missing = required - set(columns)
    if missing:
        raise ValueError(f"input CSV missing columns: {', '.join(sorted(missing))}")

    # DictReader silently keeps the last value for a repeated header and
    # stores surplus fields under None, potentially shifting every score input.
    duplicates = sorted(field for field in required if columns.count(field) > 1)
    if duplicates:
        raise ValueError(f"input CSV has duplicate columns: {', '.join(duplicates)}")

    features = []
    for record, row in enumerate(rows, 2):
        if None in row:
            raise ValueError(f"input CSV record {record} has more fields than columns")
        name = (row["name"] or "").strip()
        if not name:
            raise ValueError(f"input CSV record {record} must have a feature name")
        reach = parse_number(row["reach"], {}, "reach")
        if reach < 0:
            raise ValueError(f"reach must be non-negative for {name}")
        impact = parse_number(row["impact"], IMPACT, "impact")
        confidence = parse_confidence(row["confidence"])
        effort = parse_number(row["effort"], EFFORT, "effort")
        if effort <= 0:
            raise ValueError(f"effort must be positive for {row['name']}")
        # Retain the existing rejection of non-finite float calculations.
        if not math.isfinite((reach * impact * confidence) / effort):
            raise ValueError(f"RICE score must be finite for {row['name']}")
        # Sort and classify before rounding. Decimal ties must stay in CSV order.
        score = (Fraction(str(reach)) * Fraction(str(impact))
                 * Fraction(str(confidence)) / Fraction(str(effort)))
        features.append(
            {
                "name": name,
                "reach": reach,
                "impact": impact,
                "confidence": confidence,
                "effort": effort,
                "rice_score": float(round(score, 2)),
                "_rice_score_sort": score,
                "bucket": classify(score, effort),
            }
        )
    ranked = sorted(features, key=lambda item: item["_rice_score_sort"], reverse=True)
    for feature in ranked:
        del feature["_rice_score_sort"]
    return ranked


def classify(score: float | Fraction, effort: float) -> str:
    if score >= 1000 and effort <= 1:
        return "quick win"
    if score >= 1000:
        return "big bet"
    if effort <= 1:
        return "fill-in"
    return "time sink"


def parse_capacity(value: str) -> Fraction:
    """Preserve the original decimal budget instead of rounding it through float."""
    try:
        decimal = Decimal(value)
        number = float(decimal)
    except (InvalidOperation, ValueError, OverflowError) as exc:
        raise ValueError("capacity must be numeric") from exc
    if not decimal.is_finite() or not math.isfinite(number):
        raise ValueError("capacity must be finite")
    if decimal < 0:
        raise ValueError("capacity must be non-negative")
    if decimal.is_zero():
        return Fraction(0)
    # Avoid constructing an unbounded integer denominator for extreme exponents.
    _, digits, exponent = decimal.as_tuple()
    if len(digits) > 4096 or abs(exponent) > 4096:
        raise ValueError("capacity exceeds the supported exact decimal range")
    return Fraction(decimal)


def roadmap(features: list[dict[str, object]], capacity: float | Fraction) -> list[dict[str, object]]:
    selected = []
    # Compare normalized decimal efforts exactly, without a tolerance that
    # might admit a genuinely over-budget row.
    limit = capacity if isinstance(capacity, Fraction) else Fraction(str(capacity))
    used = Fraction(0)
    for feature in features:
        effort = Fraction(str(feature["effort"]))
        if used + effort <= limit:
            selected.append(feature)
            used += effort
    return selected


def features_with_selection(features: list[dict[str, object]], capacity: float | Fraction) -> list[dict[str, object]]:
    selected_ids = {id(feature) for feature in roadmap(features, capacity)}
    rows = []
    for feature in features:
        row = dict(feature)
        row["selected"] = id(feature) in selected_ids
        rows.append(row)
    return rows


def write_sample(path: Path) -> None:
    with path.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["name", "reach", "impact", "confidence", "effort"])
        writer.writeheader()
        writer.writerows(SAMPLE_ROWS)
    print(f"Wrote sample feature CSV: {path}")


def render_text(features: list[dict[str, object]], capacity: float | Fraction) -> str:
    ranked = features_with_selection(features, capacity)
    lines = [
        "Feature Prioritization",
        "",
        "| Rank | Feature | RICE | Bucket | Effort | Selected |",
        "|---:|---|---:|---|---:|---|",
    ]
    for index, feature in enumerate(ranked, 1):
        selected = "yes" if feature["selected"] else "no"
        # Quoted CSV names can contain both line breaks and table separators.
        name = " ".join(str(feature["name"]).splitlines())
        if "|" in name:
            # Escape backslashes first so a literal backslash before a pipe survives.
            name = name.replace("\\", "\\\\").replace("|", r"\|")
        lines.append(
            f"| {index} | {name} | {feature['rice_score']} | "
            f"{feature['bucket']} | {feature['effort']} | {selected} |"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Feature CSV path, or 'sample' to create sample_features.csv")
    parser.add_argument("--capacity", default="15.0", help="Non-negative team capacity in person-months")
    parser.add_argument("--output", choices=["text", "json", "csv"], default="text")
    parser.add_argument("--sample-output", default="sample_features.csv")
    args = parser.parse_args()

    try:
        if args.input == "sample":
            write_sample(Path(args.sample_output))
            return 0

        capacity = parse_capacity(args.capacity)
        features = read_features(Path(args.input))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.output == "json":
        print(json.dumps({"features": features_with_selection(features, capacity), "roadmap": roadmap(features, capacity)}, indent=2, allow_nan=False))
    elif args.output == "csv":
        ranked = features_with_selection(features, capacity)
        # The CSV writer emits its own line endings, including inside quoted names.
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(newline="")
        writer = csv.DictWriter(sys.stdout, fieldnames=list(ranked[0]))
        writer.writeheader()
        writer.writerows(ranked)
    else:
        print(render_text(features, capacity))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
