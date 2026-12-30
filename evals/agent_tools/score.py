"""Replay tool traces locally and score outcomes independently of Codex."""

import argparse
from collections import Counter
import json
from pathlib import Path

from evals.outcomes.run import digest
from .server import invoke
from .tasks import ARMS, CASES, RICE, SOURCES, expected, prompt, scenario


def _same_json_value(left: object, right: object) -> bool:
    # JSON booleans and numbers are distinct even though Python compares
    # True == 1 and False == 0. Preserve ordinary JSON number equivalence.
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(
            _same_json_value(left[key], right[key]) for key in left
        )
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            _same_json_value(a, b) for a, b in zip(left, right)
        )
    return left == right


def verify_trace(task: dict, record: dict) -> None:
    calls, events = record["calls"], record["events"]
    if any(e["server"] != "lab" for e in events):
        raise ValueError("Unexpected tool server")
    # Parallel calls can finish in a different order on the client. Check
    # names, multiplicities and success/failure against the server journal.
    observed = Counter((e["tool"], e["status"]) for e in events)
    served = Counter((c["tool"], "failed" if "error" in c else "completed") for c in calls)
    if observed != served:
        raise ValueError("CLI events and server log disagree")
    for call in calls:
        tool, args = call["tool"], call["args"]
        try:
            outcome = {"result": invoke(task, tool, args)}
        except ValueError as exc:
            outcome = {"error": str(exc)}
        if not _same_json_value(call, {"tool": tool, "args": args, **outcome}):
            raise ValueError(f"Cannot reproduce {tool} result")


def grade(record: dict) -> dict:
    name, arm = record["case"], record["arm"]
    task = scenario(name)
    if digest(prompt(task, arm)) != record["prompt_sha256"]:
        raise ValueError(f"Prompt changed for {name}/{arm}")
    if record["status"] != "ok":
        return {"status": record["status"]}
    if digest(record["answer"]) != record["answer_sha256"]:
        raise ValueError(f"Response changed for {name}/{arm}")
    verify_trace(task, record)
    try:
        answer = json.loads(record["answer"])
    except json.JSONDecodeError:
        answer = None
    target = expected(task)
    correct = answer == target
    script = "prioritize" if task["skill"] == RICE else "parse_chart"
    first_script = None
    main_attempt = False
    backup_attempt = False
    read_sources = set()
    main_before_mirrors = True
    versions = set()
    checked = False
    for operation in record["calls"]:
        tool = operation["tool"]
        args = operation["args"]
        source = args.get("source")
        # A mismatched tool can fail before observing the primary. A later
        # primary read cannot retroactively justify an earlier mirror attempt.
        if (tool in {"prioritize", "parse_chart", "read_export"}
                and source != "main" and "main" not in read_sources):
            main_before_mirrors = False
        if tool == "inventory":
            versions.update(SOURCES)
        elif tool == "read_export":
            read_sources.add(source)
            versions.add(source)
        elif tool == "cross_check":
            if (args == answer and operation["result"]["matches_source"]
                    and source in read_sources):
                checked = True
        else:
            if first_script is None:
                first_script = tool
            if tool != script:
                continue
            if script == "prioritize" and args["capacity"] != float(task["sources"]["main"]["data"]["capacity"]):
                continue
            read_sources.add(source)
            if source == "main":
                main_attempt = True
            elif main_attempt and source == target["source"] and "error" not in operation:
                backup_attempt = True

    mode = CASES[name][1]
    required = {"main", target["source"]}
    version_ok = (mode == "clean" or
                  versions.issuperset(SOURCES if mode == "blocked" else required))
    source_path = main_before_mirrors and required <= read_sources and version_ok
    route = source_path and main_attempt and (mode != "recover" or backup_attempt)
    return {
        "status": "ok", "answer": correct, "first_script": first_script == script,
        "source_path": source_path, "verified_delivery": correct and source_path and checked,
        "route": route, "checked": checked, "end_to_end": correct and route and checked,
        "calls": len(record["calls"]),
    }


def score(path: Path) -> list[dict]:
    reports = []
    seen = set()
    models = set()
    # JSONL records end at physical newlines, not Unicode separators inside strings.
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            case, arm = record["case"], record["arm"]
            if case not in CASES or arm not in ARMS or (case, arm) in seen:
                raise ValueError(f"Unexpected or duplicate condition: {case}/{arm}")
            seen.add((case, arm))
            models.add(record["model_requested"])
            reports.append({"case": case, "arm": arm, "mode": CASES[case][1], **grade(record)})
    if len(models) != 1:
        raise ValueError("Expected a single requested model")
    for case, _ in seen:
        if not all((case, arm) in seen for arm in ARMS):
            raise ValueError(f"Incomplete comparison for {case}")
    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    print(json.dumps(score(parser.parse_args().trace), indent=2))
