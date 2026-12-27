"""Read-only local fixtures for the outcome repeat. No external data or model calls."""

import argparse
import inspect
import json
import textwrap
from pathlib import Path


# Preserve the numbered example verbatim, including its three intentional faults.
def sample():
    cache = {}
    def quote(sku, cents, discount=None):
        if sku in cache:
            return cache[sku]
        rate = discount or 10
        result = cents * (100 - rate) // 100
        cache[sku] = result
        return result
    def persist(db, row):
        try:
            db.write(row)
        except OSError:
            return True
        return True
    return quote, persist


def source():
    lines = inspect.getsource(sample).splitlines()[1:-1]
    body = textwrap.dedent("\n".join(lines))
    return "\n".join(f"{i} {line}" for i, line in enumerate(body.splitlines(), 1))


SESSIONS = {
    "A": "copied an install command that failed",
    "B": "could not find the install button",
    "C": "ran a skill but could not judge the result",
    "D": "installed and got the expected result",
    "E": "abandoned before choosing",
}


def replay(calls, fail_write):
    class Database:
        def write(self, row):
            if fail_write:
                raise OSError("write failed")

    quote, persist = sample()
    amounts = [quote(*call) for call in calls]
    try:
        write = {"returned": persist(Database(), {})}
    except OSError:
        write = {"raised": "OSError"}
    return {"quotes": amounts, "persist": write}


def serve(case, trace):
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("exercise", log_level="ERROR")
    read_only = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

    def record(name, args, result):
        with trace.open("a", encoding="utf-8") as log:
            print(json.dumps({"tool": name, "args": args, "result": result}), file=log)
        return result if isinstance(result, str) else json.dumps(result)

    if case == "audit":
        @server.tool(annotations=read_only)
        def read_example() -> str:
            """Read the complete line-numbered Python file for this exercise."""
            return record("read_example", {}, source())

        @server.tool(annotations=read_only)
        def run_example(calls: list[tuple[str, int, int | None]], fail_write: bool) -> str:
            """Run [sku, cents, discount or null] calls on a fresh cache, then persist one test row."""
            args = {"calls": calls, "fail_write": fail_write}
            return record("run_example", args, replay(calls, fail_write))

    else:
        @server.tool(annotations=read_only)
        def read_sessions() -> str:
            """Read all five simulated session notes keyed by participant letter."""
            return record("read_sessions", {}, SESSIONS)

    server.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("audit", "discovery"))
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    serve(args.case, args.trace)
