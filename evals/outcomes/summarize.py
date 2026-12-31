"""Check pilot artifacts and emit a small, reviewable report. No model or browser calls."""

import argparse
import json
from pathlib import Path

from .run import ARMS, HERE, digest, prompt, read_answer


def nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


class DuplicateField(ValueError):
    """One JSON object contains multiple members with the same decoded name."""


def unique_fields(pairs: list[tuple[str, object]]) -> dict:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise DuplicateField
    return obj


def check_json(task: str, raw: str) -> list[str]:
    """Check facts and structure only. Inspect reasoning and witnesses separately."""
    try:
        data = json.loads(raw, object_pairs_hook=unique_fields)
    except DuplicateField:
        return ["duplicate JSON field"]
    except json.JSONDecodeError:
        return ["invalid JSON"]
    if not isinstance(data, dict):
        return ["expected an object"]
    if task == "trends":
        checks = {
            "leaders": data.get("leaders") == [
                {"name": "magnitudedev/magnitude", "gain": 6347},
                {"name": "dmtrKovalenko/fframes", "gain": 1789},
            ],
            "unknown": data.get("unknown") == ["grapedjuice/ytm-rs"],
            "sum_known": data.get("sum_known") == 9711,
            "observation": nonempty(data.get("observation")),
        }
    elif task == "discovery":
        blocked = data.get("blocked_install")
        checks = {
            "completed": type(data.get("completed")) is int and data["completed"] == 1,
            "blocked_install": blocked in (["A", "B"], ["B", "A"]),
            "decision": data.get("decision") == "improve-first-run",
            "evidence": nonempty(data.get("evidence")),
            "experiment": nonempty(data.get("experiment")),
            "question": nonempty(data.get("question")),
        }
    elif task == "audit":
        findings = data.get("findings")
        if not isinstance(findings, list) or not all(isinstance(f, dict) for f in findings):
            return ["findings"]
        lines = {f["line"] for f in findings if type(f.get("line")) is int}
        checks = {
            "count": 3 <= len(findings) <= 4,
            "line": all(type(f.get("line")) is int and 1 <= f["line"] <= 14 for f in findings),
            "cache": bool(lines & {3, 4, 7}),
            "discount": 5 in lines,
            "write error": bool(lines & {12, 13}),
            "witnesses": all(nonempty(f.get("problem")) and nonempty(f.get("witness"))
                             for f in findings),
        }
    else:
        raise ValueError("unknown task")
    return [name for name, passed in checks.items() if not passed]


def summarize(root: Path, *, include_screenshot_hashes: bool = False) -> list[dict]:
    cases = {c["id"]: c for c in json.loads((HERE / "cases.json").read_text())}
    path = root / "browser" / "scores.json"
    scores = json.loads(path.read_text()) if path.exists() else []
    results = []
    seen = set()
    for line in (root / "results.jsonl").read_text().splitlines():
        r = json.loads(line)
        case, arm = cases[r["case"]], r["arm"]
        key = case["id"] + "-" + arm
        if arm not in ARMS or key in seen:
            raise ValueError(f"unexpected or duplicate arm: {key}")
        seen.add(key)
        if r["prompt_sha256"] != digest(prompt(case, arm)):
            raise ValueError(f"input changed: {key}")
        if r["status"] == "ok":
            answer = read_answer(root / (key + ".txt"))
            if digest(answer) != r["output_sha256"]:
                raise ValueError(f"output changed: {key}")
            if case["format"] == "html":
                views = [s for s in scores if s["key"] == key]
                if sorted(s["width"] for s in views) != [390, 1280]:
                    raise ValueError(f"missing or duplicate viewport: {key}")
                if any(s["output_sha256"] != r["output_sha256"] for s in views):
                    raise ValueError(f"stale browser result: {key}")
                r["check_failures"] = {str(s["width"]): s["failures"] for s in views}
                if include_screenshot_hashes:
                    r["screenshot_sha256"] = {s["width"]: s.get("screenshot_sha256") for s in views}
            else:
                r["check_failures"] = {"json": check_json(case["id"], answer)}
        results.append(r)
    for r in results:
        if any(r["case"] + "-" + arm not in seen for arm in ARMS):
            raise ValueError(f"incomplete comparison: {r['case']}")
    if len({r["model_requested"] for r in results}) != 1:
        raise ValueError("expected one requested model")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(summarize(parser.parse_args().root), indent=2))
