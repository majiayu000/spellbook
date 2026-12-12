"""Reproduce the script-only RICE checks without model access."""

import json
import random
import statistics
import time

from .collect import execute, inputs
from .score import script_errors


def synthetic_backlog() -> dict:
    rng = random.Random(242)
    rows = ["name,reach,impact,confidence,effort"]
    for index in range(1000):
        reach = rng.randint(51, 9900)
        impact = rng.choice([0.5, 1, 2, 3])
        confidence = rng.randint(51, 99)
        effort = rng.randint(20, 300)
        rows.append(f"Task{index:04d},{reach},{impact},{confidence}%,{effort/100:.2f}")
    return {"capacity": "250", "csv": rows}


def measure_cli(data: dict) -> dict:
    times = []
    for _ in range(7):
        start = time.perf_counter()
        _, result = execute(data)
        times.append(round((time.perf_counter() - start) * 1000, 3))
        failures = script_errors(data, result)
        if failures:
            raise ValueError(f"RICE CLI disagrees with reference: {failures}")
    return {
        "rows": len(data["csv"]) - 1,
        "capacity": data["capacity"],
        "selected": len(result["roadmap"]),
        "milliseconds": times,
        "median_ms": statistics.median(times),
    }


if __name__ == "__main__":
    cases = {name: data for name, data in inputs().items() if "csv" in data}
    cases["scale"] = synthetic_backlog()
    print(json.dumps({name: measure_cli(source) for name, source in cases.items()}, indent=2))
