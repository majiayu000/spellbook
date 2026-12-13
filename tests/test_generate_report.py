"""Exercise the optimization report CLI without running an evaluation model."""

import json
import subprocess
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/generate_report.py"


class OptimizationReportTests(unittest.TestCase):
    def render(self, row, **metadata):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "-"],
            input=json.dumps({"history": [{"iteration": 1, **row}], **metadata}),
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_disabled_holdout_keeps_training_score(self):
        row = {
            "train_passed": 1,
            "train_results": [
                {"query": "skip", "should_trigger": False, "pass": True, "triggers": 0, "runs": 3},
            ],
            "test_passed": None,
            "test_results": None,
        }
        report = self.render(row, holdout=0, test_size=0, best_score="1/1", best_test_score=None)
        self.assertIn("1/1 (train)", report)
        self.assertIn('class="score score-good">3/3</span>', report)
        self.assertIn("<td>N/A</td>", report)
        self.assertNotIn("0/0", report)

    def test_legacy_and_empty_test_lists_have_no_test_score(self):
        for fields in ({}, {"test_results": []}):
            with self.subTest(fields=fields):
                report = self.render({"results": [{"query": "train", "runs": 1, "triggers": 1}], **fields})
                self.assertIn("<td>N/A</td>", report)
                self.assertNotIn("0/0", report)

    def test_real_zero_on_held_out_queries_is_still_a_failure(self):
        row = {
            "train_results": [{"query": "train", "pass": True, "triggers": 3, "runs": 3}],
            "test_passed": 0,
            "test_results": [{"query": "held out", "pass": False, "triggers": 0, "runs": 3}],
        }
        report = self.render(row, best_score="0/1", best_test_score="0/1")
        self.assertIn("0/1 (test)", report)
        self.assertIn('class="score score-bad">0/3</span>', report)
        self.assertNotIn("<td>N/A</td>", report)
