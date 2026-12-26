"""CLI regression tests for comparisons of different benchmark task mixes."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


SCRIPT = (Path(__file__).resolve().parents[1]
          / "skills/skill-creator/scripts/aggregate_benchmark.py")


class BenchmarkEvalMixTests(unittest.TestCase):
    def report(self, primary, baseline):
        # Both configurations perform identically on a given eval. They differ
        # only in the number of runs of the easy and hard tasks.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for config, counts in (("with_skill", primary), ("without_skill", baseline)):
                for case, count in enumerate(counts, 1):
                    for i in range(count):
                        run = root / f"eval-{case}" / config / f"run-{i + 1}"
                        run.mkdir(parents=True)
                        grading = {
                            "summary": {"pass_rate": int(case == 1)},
                            "timing": {"total_tokens": 100 * case,
                                       "total_duration_seconds": 10 * case},
                        }
                        (run / "grading.json").write_text(json.dumps(grading), encoding="utf-8")
            proc = subprocess.run([sys.executable, str(SCRIPT), str(root)], check=True,
                                  capture_output=True, text=True)
            summary = json.loads((root / "benchmark.json").read_text(encoding="utf-8"))["run_summary"]
            markdown = (root / "benchmark.md").read_text(encoding="utf-8")
            return summary, markdown, proc.stdout

    def test_unequal_task_weights_do_not_fabricate_a_gain(self):
        summary, markdown, stdout = self.report([3, 1], [1, 3])
        self.assertEqual(summary["with_skill"]["pass_rate"]["mean"], 0.75)
        self.assertEqual(summary["without_skill"]["pass_rate"]["mean"], 0.25)
        self.assertEqual(summary["delta"], dict.fromkeys(("pass_rate", "time_seconds", "tokens")))
        self.assertIn("| Pass Rate | 75% ± 50% | 25% ± 50% | N/A |", markdown)
        self.assertIn("Delta:         N/A", stdout)

    def test_disjoint_tasks_are_not_comparable(self):
        summary, _, _ = self.report([1, 0], [0, 1])
        self.assertEqual(summary["delta"], dict.fromkeys(("pass_rate", "time_seconds", "tokens")))

    def test_proportional_repeats_remain_comparable(self):
        summary, _, _ = self.report([2, 4], [1, 2])
        self.assertEqual(summary["delta"],
                         {"pass_rate": "+0.00", "time_seconds": "+0.0", "tokens": "+0"})


if __name__ == "__main__":
    unittest.main()
