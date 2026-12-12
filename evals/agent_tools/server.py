"""Per-invocation MCP adapter for frozen data. All paths are controlled by the runner."""

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Literal

if __name__ == "__main__":  # The standalone server starts outside the source tree.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from evals.agent_tools.tasks import CASES, RICE, SOURCES, reference, scenario
from evals.workflows.collect import execute

Source = Literal["main", "east", "west"]


def invoke(task: dict, name: str, args: dict) -> dict:
    sources = task["sources"]
    if name == "inventory":
        return {key: row["revision"] for key, row in sources.items()}
    source = args["source"]
    if source not in SOURCES:
        raise ValueError("Unknown source")
    data = sources[source]["data"]
    if name == "read_export":
        return {"revision": sources[source]["revision"], **data}
    if name == "prioritize":
        if task["skill"] != RICE:
            raise ValueError("This export has no planning CSV")
        capacity = args["capacity"]
        if not math.isfinite(capacity) or capacity <= 0:
            raise ValueError("Expected a positive capacity")
        try:
            _, result = execute({**data, "capacity": str(capacity)}, capture_stderr=True)
        except subprocess.CalledProcessError as exc:
            # Only disclose the known domain error. Infrastructure errors must not
            # be confused with an expected rejection of a damaged input.
            if exc.returncode == 1 and exc.stderr.startswith("error: confidence must be numeric"):
                raise ValueError(exc.stderr.strip()) from exc
            raise
        return {"rows": [{k: row[k] for k in ("name", "effort", "rice_score", "selected")}
                         for row in result["features"]]}
    if name == "parse_chart":
        if task["skill"] == RICE:
            raise ValueError("This export has no trending chart")
        _, result = execute(data)
        return {"items": [{k: row[k] for k in ("full_name", "stars", "period_stars", "stars_today")}
                          for row in result["items"]]}
    if name == "cross_check":
        return {"matches_source": args == reference(source, data)}
    raise ValueError("Unknown operation")


def serve(case: str, trace: Path) -> None:
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    task = scenario(case)
    server = FastMCP("lab", log_level="ERROR")
    read_only = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

    def call(name: str, **args) -> str:
        event = {"tool": name, "args": args}
        try:
            result = invoke(task, name, args)
            event["result"] = result
            return json.dumps(result, ensure_ascii=False)
        except ValueError as exc:
            event["error"] = str(exc)
            raise
        finally:
            with trace.open("a", encoding="utf-8") as log:
                print(json.dumps(event, ensure_ascii=False), file=log)

    @server.tool(annotations=read_only)
    def inventory() -> str:
        """List offline export names and revision IDs for the current task."""
        return call("inventory")

    @server.tool(annotations=read_only)
    def read_export(source: Source) -> str:
        """Read raw rows with revision. Chart columns are name, lifetime stars, forks and period label."""
        return call("read_export", source=source)

    @server.tool(annotations=read_only)
    def prioritize(source: Source, capacity: float) -> str:
        """Run rice_prioritizer.py on a backlog with the given person-month capacity."""
        return call("prioritize", source=source, capacity=capacity)

    @server.tool(annotations=read_only)
    def parse_chart(source: Source) -> str:
        """Run fetch_trending.py's parser on the saved chart. period_stars may be null."""
        return call("parse_chart", source=source)

    @server.tool(annotations=read_only)
    def cross_check(source: Source, status: Literal["ready", "blocked"],
                    items: list[str], value: float | None) -> str:
        """Independently check a draft against ONE export. Does not check revision eligibility."""
        return call("cross_check", source=source, status=status, items=items, value=value)

    server.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    serve(args.case, args.trace)
