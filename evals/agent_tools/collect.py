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
            return {**record, "status": "timeout"}
        record["seconds"] = round(time.monotonic() - start, 2)
        if run.returncode:
            return {**record, "status": "cli_error", "exit_code": run.returncode}
        events = [json.loads(line) for line in run.stdout.splitlines() if line.strip()]
        items = [e["item"] for e in events if e.get("type") == "item.completed"]
        record["events"] = [
            {"tool": item["tool"], "status": item.get("status"), "server": item.get("server")}
            for item in items if item["type"] == "mcp_tool_call"
        ]
        record["calls"] = (
            [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
            if trace.exists() else []
        )
        messages = [i["text"] for i in items if i["type"] == "agent_message"]
        turns = [e for e in events if e.get("type") == "turn.completed"]
        if any(i["type"] not in {"agent_message", "reasoning", "mcp_tool_call"} for i in items):
            return {**record, "status": "unexpected_item"}
        if not messages or len(turns) != 1:
            return {**record, "status": "incomplete"}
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
