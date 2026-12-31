"""Replay local scripts and verify outcomes. No model calls or network requests."""

import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path

from evals.outcomes.run import read_answer
from .collect import ARMS, digest, execute, inputs, prompt


def priorities(data: dict) -> dict:
    """Independent decimal oracle for the numeric, non-tied CSV fixtures."""
    rows = []
    for row in csv.DictReader(data["csv"]):
        raw = row["confidence"]
        confidence = Decimal(raw.rstrip("%")) / (100 if raw.endswith("%") else 1)
        effort = Decimal(row["effort"])
        score = Decimal(row["reach"]) * Decimal(row["impact"]) * confidence / effort
        rows.append((row["name"], score, effort))
    rows.sort(key=lambda row: row[1], reverse=True)
    remaining = Decimal(data["capacity"])
    selected = []
    for name, _, effort in rows:
        if effort <= remaining:
            remaining -= effort
            selected.append(name)
    return {"ranking": [[name, float(round(score, 2))] for name, score, _ in rows],
            "selected": selected}


def gains(data: dict) -> list[tuple[str, int]]:
    return [(name, int(label.split()[0].replace(",", ""))) for name, _, _, label in data["rows"]]


def leaderboard(rows: list[tuple[str, int]]) -> dict:
    ordered = sorted(rows, key=lambda row: row[1], reverse=True)
    return {"leaders": [name for name, _ in ordered[:3]],
            "total": sum(gain for _, gain in ordered),
            "top_total": sum(gain for _, gain in ordered[:3])}


def script_errors(data: dict, output: dict) -> list[str]:
    if "csv" in data:
        expected = priorities(data)
        features = output["features"]
        errors = differences(expected, {
            "ranking": [[r["name"], r["rice_score"]] for r in features],
            "selected": [r["name"] for r in features if r["selected"] is True],
        })
        if any(type(r["selected"]) is not bool for r in features) and "selected" not in errors:
            errors.append("selected")
        return errors + (["roadmap"] if [r["name"] for r in output["roadmap"]] != expected["selected"] else [])
    actual = [(r["full_name"], r["period_stars"]) if r else None for r in output["items"]]
    if any(r and type(r["period_stars"]) is not int for r in output["items"]):
        return ["period_stars"]
    return [] if actual == gains(data) else ["period_stars"]


def differences(expected: dict, answer: object) -> list[str]:
    if not isinstance(answer, dict):
        return ["format"]
    errors = []
    if set(answer) != set(expected):
        errors.append("keys")
    if "ranking" in expected:
        rows = answer.get("ranking")
        if not isinstance(rows, list) or not all(
            isinstance(r, list) and len(r) == 2 and isinstance(r[0], str)
            and type(r[1]) in (int, float) for r in rows
        ):
            errors.append("ranking format")
        else:
            if [r[0] for r in rows] != [r[0] for r in expected["ranking"]]:
                errors.append("order")
            # Stable grouping keeps each score for repeated feature names while
            # leaving a pure reordering of distinct names as an order error.
            if sorted(rows, key=lambda r: r[0]) != sorted(expected["ranking"], key=lambda r: r[0]):
                errors.append("scores")
    for field in expected.keys() - {"ranking"}:
        value = answer.get(field)
        if value != expected[field] or type(value) is not type(expected[field]):
            errors.append(field)
    return sorted(errors)


def score(folder: Path) -> list[dict]:
    fixtures = inputs()
    results = []
    seen = set()
    models = set()
    replayed = {}
    for line in (folder / "results.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        name, trial, arm = r["case"], r["trial"], r["arm"]
        identity = (name, trial, arm)
        if name not in fixtures or trial not in (1, 2) or arm not in ARMS or identity in seen:
            raise ValueError(f"Unexpected or duplicate condition: {identity}")
        seen.add(identity)
        models.add(r["model_requested"])
        data = fixtures[name]
        stem = f"{name}-{trial}"
        raw = (folder / f"{stem}-script.json").read_text(encoding="utf-8")
        if digest(raw) != r["script_sha256"]:
            raise ValueError(f"Script evidence changed: {stem}")
        # Archives use sorted JSON keys. Re-run once to recover the exact field
        # order shown to the model, and verify every saved value before use.
        if name not in replayed:
            replayed[name] = execute(data)
        skill, output = replayed[name]
        if raw != json.dumps(output, sort_keys=True):
            raise ValueError(f"Script output differs from replay: {stem}")
        if digest(prompt(data, arm, skill, output)) != r["prompt_sha256"]:
            raise ValueError(f"Prompt changed: {identity}")
        r["script_errors"] = script_errors(data, output)
        if r["status"] == "ok":
            text = read_answer(folder / f"{stem}-{arm}.txt")
            if digest(text) != r["output_sha256"]:
                raise ValueError(f"Answer changed: {identity}")
            try:
                answer = json.loads(text)
            except json.JSONDecodeError:
                answer = None
            expected = priorities(data) if "csv" in data else leaderboard(gains(data))
            r["errors"] = differences(expected, answer)
        results.append(r)
    if len(models) != 1:
        raise ValueError("Expected one requested model")
    for name in {row["case"] for row in results}:
        if not all((name, t, a) in seen for t in (1, 2) for a in ARMS):
            raise ValueError(f"Incomplete comparison: {name}")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(score(parser.parse_args().folder), indent=2))
