#!/usr/bin/env python3
"""
Aggregate individual run results into benchmark summary statistics.

Reads grading.json files from run directories and produces:
- run_summary with mean, stddev, min, max for each metric
- delta between with_skill and without_skill configurations

Usage:
    python aggregate_benchmark.py <benchmark_dir>

Example:
    python aggregate_benchmark.py benchmarks/2026-01-15T10-30-00/

The script supports single runs and repeated runs in both layouts:

    Workspace layout (from skill-creator iterations):
    <benchmark_dir>/
    └── eval-N/  (or a named case containing eval_metadata.json)
        ├── with_skill/
        │   ├── outputs/
        │   └── grading.json
        └── without_skill/
            ├── outputs/
            └── grading.json

    Legacy layout (with runs/ subdirectory):
    <benchmark_dir>/
    └── runs/
        └── eval-N/
            ├── with_skill/
            │   └── run-1/grading.json
            └── without_skill/
                └── run-1/grading.json
"""

import argparse
import json
import math
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


def calculate_stats(values: list[float]) -> dict:
    """Calculate mean, stddev, min, max for a list of values."""
    if not values:
        return {"mean": 0.0, "stddev": 0.0, "min": 0.0, "max": 0.0}

    n = len(values)
    mean = sum(values) / n

    if n > 1:
        variance = sum((x - mean) ** 2 for x in values) / (n - 1)
        stddev = math.sqrt(variance)
    else:
        stddev = 0.0

    return {
        "mean": round(mean, 4),
        "stddev": round(stddev, 4),
        "min": round(min(values), 4),
        "max": round(max(values), 4)
    }


def _pass_rate(value):
    """Preserve reported zeroes but never count missing or invalid fractions."""
    return value if type(value) in (int, float) and 0 <= value <= 1 else None


def _count(value):
    """A count must be a non-negative whole number representable by the JSON viewer."""
    if type(value) in (int, float) and 0 <= value < 2**53 and value == int(value):
        return int(value)
    return None


def _duration(value):
    """Elapsed seconds may be zero; missing, negative and non-finite values are not times."""
    return value if type(value) in (int, float) and 0 <= value <= sys.float_info.max else None


def _execution_counts(run_dir: Path, grading_metrics) -> dict:
    """Prefer measured grading counts; fill each gap from the executor's metrics."""
    fields = {"tool_calls": "total_tool_calls", "errors": "errors_encountered"}
    if not isinstance(grading_metrics, dict):
        grading_metrics = {}
    counts = {key: _count(grading_metrics.get(field)) for key, field in fields.items()}
    if all(value is not None for value in counts.values()):
        return counts

    path = run_dir / "outputs" / "metrics.json"
    try:
        with path.open(encoding="utf-8") as f:
            metrics = json.load(f)
    except FileNotFoundError:
        return counts
    except (OSError, ValueError) as exc:
        print(f"Warning: cannot read executor metrics from {path}: {exc}")
        return counts
    if isinstance(metrics, dict):
        for key, field in fields.items():
            if counts[key] is None:
                counts[key] = _count(metrics.get(field))
    return counts


def load_run_results(benchmark_dir: Path) -> dict:
    """
    Load all run results from a benchmark directory.

    Returns dict keyed by config name (e.g. "with_skill"/"without_skill",
    or "new_skill"/"old_skill"), each containing a list of run results.
    """
    # Support both layouts: eval dirs directly under benchmark_dir, or under runs/
    runs_dir = benchmark_dir / "runs"
    search_dir = runs_dir if runs_dir.is_dir() else benchmark_dir
    eval_dirs = sorted(path for path in search_dir.glob("*") if path.is_dir()
                       and (re.fullmatch(r"eval-[0-9]+", path.name) or (path / "eval_metadata.json").is_file()))
    if not eval_dirs:
        print(f"No eval directories found in {benchmark_dir} or {benchmark_dir / 'runs'}")
        return {}

    results: dict[str, list] = {}

    # Reserve declared and directory IDs first. A fallback based on discovery
    # order must never turn distinct cases into a matched comparison.
    case_ids = {}
    for eval_dir in eval_dirs:
        numeric = re.fullmatch(r"eval-([0-9]+)", eval_dir.name)
        case_id = int(numeric[1]) if numeric else None
        metadata_path = eval_dir / "eval_metadata.json"
        if metadata_path.exists():
            try:
                with open(metadata_path) as mf:
                    metadata = json.load(mf)
                declared = metadata.get("eval_id") if isinstance(metadata, dict) else None
                if type(declared) is int or (type(declared) is float and math.isfinite(declared)):
                    case_id = declared
            except (ValueError, OSError):
                pass
        case_ids[eval_dir] = case_id

    reserved = set(case_ids.values())
    for eval_idx, eval_dir in enumerate(eval_dirs):
        eval_id = case_ids[eval_dir]
        if eval_id is None:
            eval_id = eval_idx
            while eval_id in reserved:
                eval_id += 1
            reserved.add(eval_id)

        # Discover config directories dynamically rather than hardcoding names
        for config_dir in sorted(eval_dir.iterdir()):
            # Shared fixtures and artifacts are not configurations, even when
            # they happen to contain numbered, graded run directories.
            if config_dir.name in {"inputs", "outputs"} or not config_dir.is_dir():
                continue
            run_dirs = sorted(path for path in config_dir.glob("run-*")
                              if path.is_dir() and re.fullmatch(r"run-\d+", path.name))
            # The documented one-run workflow writes outputs and grading directly
            # in the configuration. Numbered repeats own their grades and take
            # precedence over any stale configuration-level evidence.
            if (not run_dirs and (config_dir / "outputs").is_dir()
                    and (config_dir / "grading.json").is_file()):
                run_dirs = [config_dir]
            if not run_dirs:
                continue
            config = config_dir.name
            if config not in results:
                results[config] = []

            for run_dir in run_dirs:
                run_number = 1 if run_dir == config_dir else int(run_dir.name.removeprefix("run-"))
                grading_file = run_dir / "grading.json"

                if not grading_file.exists():
                    print(f"Warning: grading.json not found in {run_dir}")
                    continue

                try:
                    with open(grading_file) as f:
                        grading = json.load(f)
                except json.JSONDecodeError as e:
                    print(f"Warning: Invalid JSON in {grading_file}: {e}")
                    continue

                # A loaded grading file need not contain a measured pass rate.
                summary = grading.get("summary")
                if not isinstance(summary, dict):
                    summary = {}
                result = {
                    "eval_id": eval_id,
                    "run_number": run_number,
                    "pass_rate": _pass_rate(summary.get("pass_rate")),
                }
                for field in ("passed", "failed", "total"):
                    result[field] = _count(summary.get(field))

                # Resolve tokens independently of duration. None means unmeasured;
                # zero is a measurement and must not trigger a fallback.
                timing = grading.get("timing")
                if not isinstance(timing, dict):
                    timing = {}
                result["time_seconds"] = _duration(timing.get("total_duration_seconds"))
                result["tokens"] = _count(timing.get("total_tokens"))
                timing_file = run_dir / "timing.json"
                if timing_file.exists() and (result["time_seconds"] is None or result["tokens"] is None):
                    try:
                        with open(timing_file) as tf:
                            timing_data = json.load(tf)
                        if not isinstance(timing_data, dict):
                            timing_data = {}
                        if result["time_seconds"] is None:
                            result["time_seconds"] = _duration(timing_data.get("total_duration_seconds"))
                        if result["tokens"] is None:
                            result["tokens"] = _count(timing_data.get("total_tokens"))
                    except json.JSONDecodeError as e:
                        print(f"Warning: Invalid JSON in {timing_file}: {e}")

                result.update(_execution_counts(run_dir, grading.get("execution_metrics")))

                # Extract expectations — viewer requires fields: text, passed, evidence
                raw_expectations = grading.get("expectations", [])
                for exp in raw_expectations:
                    if "text" not in exp or "passed" not in exp:
                        print(f"Warning: expectation in {grading_file} missing required fields (text, passed, evidence): {exp}")
                result["expectations"] = raw_expectations

                # Extract notes from user_notes_summary
                notes_summary = grading.get("user_notes_summary", {})
                notes = []
                notes.extend(notes_summary.get("uncertainties", []))
                notes.extend(notes_summary.get("needs_review", []))
                notes.extend(notes_summary.get("workarounds", []))
                result["notes"] = notes

                results[config].append(result)

    return results


def _configuration_order(results: dict) -> list[str]:
    """Keep a known primary before its baseline, regardless of discovery order."""
    names = list(results)
    # An old_skill folder sorts before with_skill. A baseline-only first eval
    # can also put without_skill first. Preserve custom and multi-way orders.
    if (len(names) == 2
            and names[0] in ("old_skill", "without_skill")
            and names[1] in ("with_skill", "new_skill")):
        names.reverse()
    return names


def aggregate_results(results: dict) -> dict:
    """
    Aggregate run results into summary statistics.

    Returns run_summary with stats for each configuration and delta.
    """
    run_summary = {}
    configs = _configuration_order(results)

    for config in configs:
        runs = results.get(config, [])

        if not runs:
            run_summary[config] = {
                metric: dict.fromkeys(("mean", "stddev", "min", "max"))
                for metric in ("pass_rate", "time_seconds", "tokens")
            }
            continue

        pass_rates = [_pass_rate(r.get("pass_rate")) for r in runs]
        times = [_duration(r.get("time_seconds")) for r in runs]
        tokens = [_count(r.get("tokens")) for r in runs]

        run_summary[config] = {
            "pass_rate": calculate_stats(pass_rates) if all(rate is not None for rate in pass_rates)
            else dict.fromkeys(("mean", "stddev", "min", "max")),
            "time_seconds": calculate_stats(times) if all(t is not None for t in times)
            else dict.fromkeys(("mean", "stddev", "min", "max")),
            # Do not present a partial sample as the whole configuration.
            "tokens": calculate_stats(tokens) if all(t is not None for t in tokens)
            else dict.fromkeys(("mean", "stddev", "min", "max"))
        }

    # These are pooled run means. Comparing them across different eval weights
    # can report a skill effect even when both arms match on every single eval.
    def eval_counts(runs):
        return Counter(run.get("eval_id") for run in runs)

    comparable = False
    if len(configs) >= 2:
        primary_runs, baseline_runs = (results[name] for name in configs[:2])
        primary, baseline = eval_counts(primary_runs), eval_counts(baseline_runs)
        # Equal proportions suffice; repeats need not have matching run numbers.
        comparable = bool(primary and baseline) and primary.keys() == baseline.keys() and all(
            primary[case] * len(baseline_runs) == baseline[case] * len(primary_runs)
            for case in primary
        )

    # A missing or empty side is not a measured zero.
    def difference(metric: str, digits: int):
        if not comparable:
            return None
        primary, baseline = (run_summary[name][metric]["mean"] for name in configs[:2])
        if primary is None or baseline is None:
            return None
        return f"{primary - baseline:+.{digits}f}"

    run_summary["delta"] = {
        "pass_rate": difference("pass_rate", 2),
        "time_seconds": difference("time_seconds", 1),
        "tokens": difference("tokens", 0),
    }

    return run_summary


def generate_benchmark(benchmark_dir: Path, skill_name: str = "", skill_path: str = "") -> dict:
    """
    Generate complete benchmark.json from run results.
    """
    results = load_run_results(benchmark_dir)
    run_summary = aggregate_results(results)

    # Build runs array for benchmark.json
    runs = []
    for config in _configuration_order(results):
        for result in results[config]:
            runs.append({
                "eval_id": result["eval_id"],
                "configuration": config,
                "run_number": result["run_number"],
                "result": {
                    "pass_rate": result["pass_rate"],
                    "passed": result["passed"],
                    "failed": result["failed"],
                    "total": result["total"],
                    "time_seconds": result["time_seconds"],
                    "tokens": result.get("tokens"),
                    "tool_calls": result["tool_calls"],
                    "errors": result["errors"]
                },
                "expectations": result["expectations"],
                "notes": result["notes"]
            })

    # Determine eval IDs from results
    eval_ids = sorted(set(
        r["eval_id"]
        for config in results.values()
        for r in config
    ))

    # Only report a common count if every eval/configuration pair is present.
    # Equal configuration totals alone can hide missing or uneven evals.
    run_counts = Counter((r["eval_id"], r["configuration"]) for r in runs)
    counts = set(run_counts.values())
    runs_per_configuration = None
    if len(run_counts) == len(eval_ids) * len(results) and len(counts) == 1:
        runs_per_configuration = counts.pop()

    benchmark = {
        "metadata": {
            "skill_name": skill_name or "<skill-name>",
            "skill_path": skill_path or "<path/to/skill>",
            "executor_model": "<model-name>",
            "analyzer_model": "<model-name>",
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "evals_run": eval_ids,
            "runs_per_configuration": runs_per_configuration
        },
        "runs": runs,
        "run_summary": run_summary,
        "notes": []  # To be filled by analyzer
    }

    return benchmark


def generate_markdown(benchmark: dict) -> str:
    """Generate human-readable benchmark.md from benchmark data."""
    metadata = benchmark["metadata"]
    run_summary = benchmark["run_summary"]

    # Determine config names (excluding "delta")
    configs = [k for k in run_summary if k != "delta"]
    config_a = configs[0] if len(configs) >= 1 else "config_a"
    config_b = configs[1] if len(configs) >= 2 else "config_b"
    label_a = config_a.replace("_", " ").title()
    label_b = config_b.replace("_", " ").title()

    count = metadata["runs_per_configuration"]
    if count is not None:
        unit = "run" if count == 1 else "runs"
        sample_size = f"{count} {unit} each per configuration"
    elif benchmark["runs"]:
        sample_size = f"run counts vary; {len(benchmark['runs'])} loaded in total"
    else:
        sample_size = "no loaded runs"

    lines = [
        f"# Skill Benchmark: {metadata['skill_name']}",
        "",
        f"**Model**: {metadata['executor_model']}",
        f"**Date**: {metadata['timestamp']}",
        f"**Evals**: {', '.join(map(str, metadata['evals_run'])) or '—'} ({sample_size})",
        "",
        "## Summary",
        "",
        f"| Metric | {label_a} | {label_b} | Delta |",
        "|--------|------------|---------------|-------|",
    ]

    a_summary = run_summary.get(config_a, {})
    b_summary = run_summary.get(config_b, {})
    delta = run_summary.get("delta", {})

    def format_rate(summary: dict) -> str:
        stats = summary.get("pass_rate", {})
        if stats.get("mean") is None:
            return "N/A"
        return f"{stats['mean'] * 100:.0f}% ± {stats['stddev'] * 100:.0f}%"

    def format_time(summary: dict) -> str:
        stats = summary.get("time_seconds", {})
        if stats.get("mean") is None:
            return "N/A"
        return f"{stats['mean']:.1f}s ± {stats['stddev']:.1f}s"

    rate_delta = delta.get("pass_rate")
    time_delta = delta.get("time_seconds")
    lines.append(f"| Pass Rate | {format_rate(a_summary)} | {format_rate(b_summary)} | {rate_delta if rate_delta is not None else 'N/A'} |")
    time_label = f"{time_delta}s" if time_delta is not None else "N/A"
    lines.append(f"| Time | {format_time(a_summary)} | {format_time(b_summary)} | {time_label} |")

    # Format tokens
    def format_tokens(summary: dict) -> str:
        tokens = summary.get("tokens", {})
        if tokens.get("mean") is None:
            return "N/A"
        return f"{tokens['mean']:.0f} ± {tokens['stddev']:.0f}"

    token_delta = delta.get("tokens")
    lines.append(f"| Tokens | {format_tokens(a_summary)} | {format_tokens(b_summary)} | {token_delta if token_delta is not None else 'N/A'} |")
    if token_delta is None:
        lines.extend([
            "",
            "Token statistics are N/A when a configuration has no loaded runs or at least one loaded run lacks a token measurement. The token delta requires both configuration means."
        ])

    if len(configs) >= 2:
        lines.extend([
            "",
            "Deltas compare pooled means only when each eval has the same share "
            "of loaded runs in both configurations. Otherwise the individual "
            "configuration statistics remain visible without a delta."
        ])

    # Notes section
    if benchmark.get("notes"):
        lines.extend([
            "",
            "## Notes",
            ""
        ])
        for note in benchmark["notes"]:
            lines.append(f"- {note}")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Aggregate benchmark run results into summary statistics"
    )
    parser.add_argument(
        "benchmark_dir",
        type=Path,
        help="Path to the benchmark directory"
    )
    parser.add_argument(
        "--skill-name",
        default="",
        help="Name of the skill being benchmarked"
    )
    parser.add_argument(
        "--skill-path",
        default="",
        help="Path to the skill being benchmarked"
    )
    parser.add_argument(
        "--output", "-o",
        type=Path,
        help="Output path for benchmark.json (default: <benchmark_dir>/benchmark.json)"
    )

    args = parser.parse_args()

    if not args.benchmark_dir.exists():
        print(f"Directory not found: {args.benchmark_dir}")
        sys.exit(1)

    # Generate benchmark
    benchmark = generate_benchmark(args.benchmark_dir, args.skill_name, args.skill_path)

    # Determine output paths
    output_json = args.output or (args.benchmark_dir / "benchmark.json")
    output_md = output_json.with_suffix(".md")

    # Write benchmark.json
    with open(output_json, "w") as f:
        json.dump(benchmark, f, indent=2)
    print(f"Generated: {output_json}")

    # Write benchmark.md
    markdown = generate_markdown(benchmark)
    with open(output_md, "w") as f:
        f.write(markdown)
    print(f"Generated: {output_md}")

    # Print summary
    run_summary = benchmark["run_summary"]
    configs = [k for k in run_summary if k != "delta"]
    delta = run_summary.get("delta", {})

    print(f"\nSummary:")
    for config in configs:
        pr = run_summary[config]["pass_rate"]["mean"]
        label = config.replace("_", " ").title()
        rate = f"{pr*100:.1f}%" if pr is not None else "N/A"
        print(f"  {label}: {rate} pass rate")
    print(f"  Delta:         {delta.get('pass_rate') or 'N/A'}")


if __name__ == "__main__":
    main()
