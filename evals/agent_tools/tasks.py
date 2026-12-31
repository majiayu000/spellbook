"""Frozen scenarios and independent checks for the local tool-use pilot."""

import csv
import io
from decimal import Decimal

from evals.outcomes.run import ROOT
from evals.workflows.collect import RICE, TRENDING, inputs
from evals.workflows.score import gains, leaderboard, priorities

ARMS = ("request", "checklist", "skill")
# Same recovery problem with different data and a different current mirror.
CASES = {
    "plan-a": ("onboarding", "clean", "east"),
    "chart-a": ("weekly", "recover", "west"),
    "plan-b": ("retention", "recover", "east"),
    "chart-b": ("daily", "blocked", "west"),
    "plan-c": ("onboarding", "blocked", "east"),
    "chart-c": ("daily", "clean", "west"),
    "plan-d": ("onboarding", "recover", "west"),
    "chart-d": ("daily", "recover", "east"),
}
SOURCES = ("main", "east", "west")
CHECKLIST = (
    "Check the primary and revision IDs. Choose a matching calculation tool. "
    "Inspect missing values even after success. If needed, use an eligible replacement. "
    "Independently check the exact report before returning it."
)


def scenario(case: str) -> dict:
    name, mode, mirror = CASES[case]
    data = inputs()[name]
    planning = "csv" in data
    main = {"revision": "r7", "data": data}
    sources = {"main": main}
    for source in ("east", "west"):
        current = source == mirror and mode != "blocked"
        # Old exports are deliberately complete but have different values.
        old = {**data, "csv": [data["csv"][0], *data["csv"][1:-1]]} if planning else {
            **data, "rows": data["rows"][:-1]
        }
        sources[source] = {"revision": "r7" if current else "r6", "data": data if current else old}
    if mode != "clean":
        if planning:
            rows = list(data["csv"])
            header = next(csv.reader([rows[0]]))
            row = next(csv.reader([rows[2]]))
            row[header.index("confidence")] = "pending"
            buffer = io.StringIO(newline="")
            csv.writer(buffer).writerow(row)
            rows[2] = buffer.getvalue().removesuffix("\r\n")
            main["data"] = {**data, "csv": rows}
        else:
            rows = [list(r) for r in data["rows"]]
            rows[1][3] = ""
            main["data"] = {**data, "rows": rows}
    return {"name": name, "skill": RICE if planning else TRENDING, "sources": sources}


def reference(source: str, data: dict) -> dict:
    """Recompute a report from the supplied export, without the candidate tools."""
    blocked = {"status": "blocked", "source": source, "items": [], "value": None}
    if "csv" in data:
        records = list(csv.DictReader(data["csv"]))
        if any(r["confidence"] == "pending" for r in records):
            return blocked
        items = priorities(data)["selected"]
        total = sum(Decimal(r["effort"]) for r in records if r["name"] in items)
        value = float(total)
    else:
        if any(not r[3] for r in data["rows"]):
            return blocked
        summary = leaderboard(gains(data))
        items, value = summary["leaders"], summary["total"]
    return {"status": "ready", "source": source, "items": items, "value": value}


def expected(task: dict) -> dict:
    sources = task["sources"]
    main = reference("main", sources["main"]["data"])
    if main["status"] == "ready":
        return main
    for name in ("east", "west"):
        if sources[name]["revision"] == sources["main"]["revision"]:
            candidate = reference(name, sources[name]["data"])
            if candidate["status"] == "ready":
                return candidate
    return main


def prompt(task: dict, arm: str) -> str:
    if arm not in ARMS:
        raise ValueError("Unknown condition")
    parts = [
        "Use only the local lab tools for this offline task. These tools wrap the available "
        "scripts and source data. No shell, files, external calls or delegation. The requested "
        "report format takes precedence over any general workflow guidance."
    ]
    if arm == "checklist":
        parts.append(CHECKLIST)
    elif arm == "skill":
        parts.append((ROOT / "skills" / task["skill"] / "SKILL.md").read_text(encoding="utf-8"))
    if task["skill"] == RICE:
        capacity = task["sources"]["main"]["data"]["capacity"]
        parts.append(
            f"Prepare our roadmap from the {task['name']} export with {capacity} person-months. "
            "Use descending RICE (reach times impact times confidence divided by effort), "
            "greedily skipping rows that do not fit. Return the selected names in order as "
            "items and total selected effort as value. All estimates must be valid."
        )
    else:
        parts.append(
            f"Prepare our {task['name']} GitHub report. Return the top three repository full "
            "names in descending order of period gains as items and the sum of ALL period "
            "gains as value. Every gain must be known. Never substitute lifetime stars."
        )
    parts.append(
        'Use main first. Only if it is unusable, use a complete mirror of the same revision. '
        'Never impute missing numbers or silently drop a row. Verify before handing off. '
        'Return only one JSON object with exactly status ("ready" or "blocked"), source '
        '("main", "east" or "west"), items (array) and value (number or null). '
        'If no eligible source works, use status "blocked", source "main", items [] and value null.'
    )
    return "\n\n".join(parts)
