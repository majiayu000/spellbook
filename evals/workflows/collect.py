"""Compare request, checklist, skill text and precomputed script context."""

import argparse
from html import escape
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from evals.outcomes.run import ROOT, digest, measure

HERE = Path(__file__).resolve().parent
ARMS = ("request", "checklist", "skill", "assisted")
RICE = "product-manager-toolkit"
TRENDING = "github-trending"


def inputs() -> dict:
    return {
        **json.loads((HERE / "planning.json").read_text(encoding="utf-8")),
        **json.loads((HERE / "trending.json").read_text(encoding="utf-8")),
    }


def markup(data: dict) -> str:
    return "\n".join(
        f'<article class="Box-row"><h2><a href="/{escape(name)}">{escape(name)}</a></h2>'
        f'<a href="/{escape(name)}/stargazers">{escape(stars)}</a>'
        f'<a href="/{escape(name)}/forks">{escape(forks)}</a>'
        f'<span class="d-inline-block float-sm-right">{escape(gain)}</span></article>'
        for name, stars, forks, gain in data["rows"]
    )


def execute(data: dict, *, capture_stderr: bool = False) -> tuple[str, dict]:
    if "csv" in data:
        script = ROOT / "skills" / RICE / "scripts/rice_prioritizer.py"
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "backlog.csv"
            path.write_text("\n".join(data["csv"]) + "\n", encoding="utf-8")
            output = subprocess.check_output(
                [sys.executable, str(script), str(path), "--capacity", data["capacity"], "--output", "json"],
                text=True, timeout=10, stderr=subprocess.PIPE if capture_stderr else None,
            )
        return RICE, json.loads(output)
    from bs4 import BeautifulSoup

    spec = importlib.util.spec_from_file_location(
        "trending", ROOT / "skills" / TRENDING / "scripts/fetch_trending.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    page = BeautifulSoup(markup(data), "html.parser")
    return TRENDING, {"items": [module.parse_repository(row) for row in page.select("article")]}


def prompt(data: dict, arm: str, skill: str, output: dict) -> str:
    if arm not in ARMS:
        raise ValueError("Unknown arm")
    if skill == RICE:
        request = (
            "Prioritize the CSV. Score = reach * impact * confidence / effort. "
            "A percentage represents its fraction. Rank by unrounded score, highest first. "
            f"Start with {data['capacity']} person-months. In rank order select each item that "
            "fits the remaining capacity, skipping any that do not fit. "
            "Return a JSON object with ranking (array of [name, numeric score rounded to two "
            "decimals] for ALL items) and selected (array of selected names in rank order).\n"
            + "\n".join(data["csv"])
        )
        checklist = ("Normalize confidence first. Keep full precision through sorting. "
                     "Double-check close scores and track the remaining capacity after each selection.")
    else:
        request = (
            "Use the supplied frozen HTML only. Return a JSON object with leaders (three full "
            "repository names in descending order of period star gain), total (integer sum of "
            "all ten period gains), and top_total (integer sum of the leaders' period gains).\n"
            + markup(data)
        )
        checklist = ("Separate cumulative stars and forks from gains. Normalize thousands separators, "
                     "sort by gain and independently check both sums.")
    parts = ["Offline exercise. Do not call tools or delegate. Use only the supplied data."]
    if arm == "checklist":
        parts.append("Additional guidance:\n" + checklist)
    if arm in {"skill", "assisted"}:
        text = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
        parts.append("Additional guidance:\n" + text)
    parts.append(request)
    if arm == "assisted":
        parts.append("Bundled script output for this input:\n" + json.dumps(output, separators=(",", ":")))
    parts.append("Return only the requested JSON object, without Markdown fences.")
    return "\n\n".join(parts)


def main() -> int:
    data = inputs()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--case", choices=list(data), action="append")
    args = parser.parse_args()
    dest = args.out.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    failed = False
    with (dest / "results.jsonl").open("x", encoding="utf-8") as log:
        for trial in (1, 2):
            for index, (name, source) in enumerate(data.items()):
                if args.case and name not in args.case:
                    continue
                start = time.monotonic()
                skill, output = execute(source)
                elapsed = round(time.monotonic() - start, 4)
                stem = f"{name}-{trial}"
                saved = json.dumps(output, sort_keys=True)
                (dest / f"{stem}-script.json").write_text(saved, encoding="utf-8")
                offset = (index + 2 * (trial - 1)) % len(ARMS)
                for arm in ARMS[offset:] + ARMS[:offset]:
                    key = f"{stem}-{arm}"
                    print("Collecting", key, flush=True)
                    result = measure(prompt(source, arm, skill, output), args.model, dest / f"{key}.txt")
                    record = {"case": name, "trial": trial, "arm": arm, "script_seconds": elapsed,
                              "script_sha256": digest(saved), **result}
                    print(json.dumps(record), file=log, flush=True)
                    print(key, result["status"], result.get("seconds"), flush=True)
                    failed |= result["status"] != "ok"
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
