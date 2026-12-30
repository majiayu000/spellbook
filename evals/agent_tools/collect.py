"""Opt-in Codex CLI experiment with an isolated local MCP service per invocation."""

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from evals.outcomes.run import digest
from .tasks import ARMS, CASES, prompt, scenario

SERVER = Path(__file__).resolve().with_name("server.py")


def collect(case: str, arm: str, model: str) -> dict:
    text = prompt(scenario(case), arm)
    record = {"case": case, "arm": arm, "model_requested": model, "prompt_sha256": digest(text)}
    with tempfile.TemporaryDirectory() as folder:
        trace = Path(folder) / "calls.jsonl"
        command = [
            "codex", "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
            "--sandbox", "read-only", "--disable", "multi_agent", "--disable", "shell_tool",
            "--disable", "memories", "--disable", "plugins", "--disable", "hooks",
            "--enable", "skip_host_skill_discovery", "-c", "project_doc_max_bytes=0",
            "-c", "suppress_unstable_features_warning=true", "-c", 'model_reasoning_effort="low"',
            "-c", "mcp_servers.lab.command=" + json.dumps(sys.executable),
            "-c", "mcp_servers.lab.args=" + json.dumps([str(SERVER), case, str(trace)]),
            "-c", "mcp_servers.lab.required=true", "--model", model, "--json", "-",
        ]
        start = time.monotonic()
        try:
            run = subprocess.run(command, cwd=folder, input=text, text=True,
                                 capture_output=True, timeout=180)
        except subprocess.TimeoutExpired:
            record["status"] = "timeout"
            return record
        except OSError:
            record["status"] = "launch_error"
            return record
        except UnicodeDecodeError:
            record["status"] = "invalid_event"
            return record
        finally:
            record["seconds"] = round(time.monotonic() - start, 2)
        if run.returncode:
            return {**record, "status": "cli_error", "exit_code": run.returncode}
        try:
            events = [json.loads(line) for line in run.stdout.split("\n") if line.strip()]
        except (ValueError, RecursionError):
            return {**record, "status": "invalid_event"}
        items = []
        for event in events:
            if not isinstance(event, dict) or not isinstance(event.get("type"), str):
                return {**record, "status": "invalid_event"}
            # A started or updated unexpected item also contaminates the
            # experiment, even if it never produces a completed item.
            if "item" not in event and not event["type"].startswith("item."):
                continue
            item = event.get("item")
            if not isinstance(item, dict) or not isinstance(item.get("type"), str):
                return {**record, "status": "invalid_event"}
            if item["type"] not in {"agent_message", "reasoning", "mcp_tool_call"}:
                return {**record, "status": "unexpected_item"}
            if event["type"] != "item.completed":
                continue
            if item["type"] == "agent_message" and not isinstance(item.get("text"), str):
                return {**record, "status": "invalid_event"}
            if item["type"] == "mcp_tool_call" and not all(
                isinstance(item.get(key), str) for key in ("server", "tool", "status")
            ):
                return {**record, "status": "invalid_event"}
            items.append(item)
        record["events"] = [
            {"tool": item["tool"], "status": item.get("status"), "server": item.get("server")}
            for item in items if item["type"] == "mcp_tool_call"
        ]
        try:
            lines = trace.read_text(encoding="utf-8").split("\n") if trace.exists() else []
            calls = [json.loads(line) for line in lines if line.strip()]
        except (OSError, ValueError, RecursionError):
            return {**record, "status": "invalid_trace"}
        if any(not isinstance(call, dict) or not isinstance(call.get("tool"), str)
               or not isinstance(call.get("args"), dict) or ("result" in call) == ("error" in call)
               for call in calls):
            return {**record, "status": "invalid_trace"}
        record["calls"] = calls
        messages = [i["text"] for i in items if i["type"] == "agent_message"]
        turns = [e for e in events if e.get("type") == "turn.completed"]
        if not messages or len(turns) != 1:
            return {**record, "status": "incomplete"}
        if not messages[-1].strip():
            return {**record, "status": "empty"}
        return {**record, "status": "ok", "answer": messages[-1],
                "answer_sha256": digest(messages[-1]), "usage": turns[0].get("usage")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--case", choices=CASES, action="append")
    args = parser.parse_args()
    failed = False
    with args.out.open("x", encoding="utf-8") as log:
        for i, name in enumerate(CASES):
            if args.case and name not in args.case:
                continue
            offset = i % len(ARMS)
            for arm in ARMS[offset:] + ARMS[:offset]:
                print("Collecting", name, arm, flush=True)
                r = collect(name, arm, args.model)
                print(json.dumps(r, ensure_ascii=False), file=log, flush=True)
                print(name, arm, r["status"], len(r.get("calls", [])), r.get("seconds"), flush=True)
                failed |= r["status"] != "ok"
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
