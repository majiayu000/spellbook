"""Collect matched, tool-free Codex responses in a new local directory."""

import argparse
import hashlib
import json
import math
import subprocess
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARMS = ("request", "checklist", "skill")


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def read_answer(path: Path) -> str:
    # Match browser.cjs: hash the original UTF-8 text without normalizing newlines.
    return path.read_bytes().decode("utf-8")


def prompt(case: dict, arm: str) -> str:
    contract = {
        "html": "Return only one complete HTML document with inline CSS and JS. No external resources.",
        "json": "Return only the requested JSON object, without Markdown fences.",
    }[case["format"]]
    parts = ["Offline exercise. Use only the supplied text. Do not call tools or delegate."]
    if arm == "skill":
        source = ROOT / "skills" / case["skill"] / "SKILL.md"
        parts.append("Additional guidance for this task:\n" + source.read_text(encoding="utf-8"))
    elif arm == "checklist":
        parts.append("Additional guidance for this task:\n" + case["checklist"])
    elif arm != "request":
        raise ValueError("unknown arm")
    parts.extend([case["prompt"], contract])
    return "\n\n".join(parts)


def unique_event_fields(pairs: list[tuple[str, object]]) -> dict:
    """Reject ambiguous JSON members instead of keeping their last value."""
    event = {}
    for key, value in pairs:
        if key in event:
            raise ValueError("duplicate JSON event field")
        event[key] = value
    return event


def finite_event_number(raw: str) -> float:
    number = float(raw)
    if not math.isfinite(number):
        raise ValueError("non-finite JSON event number")
    return number


def measure(text: str, model: str, output: Path) -> dict:
    command = [
        "codex", "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
        "--sandbox", "read-only", "--disable", "multi_agent", "--disable", "shell_tool",
        "--disable", "memories", "--disable", "plugins", "--disable", "hooks",
        "--enable", "skip_host_skill_discovery", "-c", "project_doc_max_bytes=0",
        "-c", "suppress_unstable_features_warning=true", "-c", 'model_reasoning_effort="low"',
        "--model", model, "--json", "--output-last-message", str(output), "-",
    ]
    result = {"prompt_sha256": digest(text), "model_requested": model, "cost": None}
    with tempfile.TemporaryDirectory() as cwd:
        start = time.monotonic()
        try:
            run = subprocess.run(command, cwd=cwd, input=text, text=True, capture_output=True, timeout=180)
        except subprocess.TimeoutExpired:
            result["status"] = "timeout"
            return result
        except OSError:
            result["status"] = "launch_error"
            return result
        except UnicodeDecodeError:
            result["status"] = "invalid_event"
            return result
        finally:
            result["seconds"] = round(time.monotonic() - start, 2)
    if run.returncode:
        return {**result, "status": "cli_error", "exit_code": run.returncode}
    completed = []
    for line in run.stdout.split("\n"):
        if not line.strip():
            continue
        try:
            event = json.loads(
                line, object_pairs_hook=unique_event_fields,
                parse_float=finite_event_number, parse_constant=finite_event_number,
            )
        except (ValueError, RecursionError):
            return {**result, "status": "invalid_event"}
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            return {**result, "status": "invalid_event"}
        if "item" in event or event["type"].startswith("item."):
            item = event.get("item")
            if not isinstance(item, dict) or not isinstance(item.get("type"), str):
                return {**result, "status": "invalid_event"}
            if item["type"] not in {"agent_message", "reasoning"}:
                return {**result, "status": "unexpected_item", "kind": item["type"]}
        if event["type"] == "turn.completed":
            completed.append(event)
    if len(completed) != 1 or not output.is_file():
        return {**result, "status": "incomplete"}
    try:
        answer = read_answer(output)
    except (OSError, UnicodeDecodeError):
        return {**result, "status": "unreadable_output"}
    if not answer.strip():
        return {**result, "status": "empty"}
    return {**result, "status": "ok", "usage": completed[0].get("usage"),
            "output_sha256": digest(answer)}


def main() -> int:
    cases = json.loads((HERE / "cases.json").read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--case", choices=[c["id"] for c in cases], action="append")
    args = parser.parse_args()
    dest = args.out.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    failed = False
    with (dest / "results.jsonl").open("x", encoding="utf-8") as log:
        for index, case in enumerate(cases):
            if args.case and case["id"] not in args.case:
                continue
            offset = index % len(ARMS)
            for arm in ARMS[offset:] + ARMS[:offset]:
                key = case["id"] + "-" + arm
                print("Collecting", key, flush=True)
                result = measure(prompt(case, arm), args.model, dest / (key + ".txt"))
                record = {"case": case["id"], "arm": arm, **result}
                print(json.dumps(record), file=log, flush=True)
                print(key, result["status"], result.get("seconds"), flush=True)
                failed |= result["status"] != "ok"
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
