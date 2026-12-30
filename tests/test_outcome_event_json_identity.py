"""Mocked outcome collector events must be unambiguous standard JSON."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evals.outcomes import run


class OutcomeEventJsonIdentityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name) / "answer.txt"
        self.output.write_text("synthetic answer", encoding="utf-8")

    def measure(self, events):
        # The collector's launch seam is fully replaced. No Codex or tools run.
        response = subprocess.CompletedProcess(["mock"], 0, events, "")
        with patch.object(run.subprocess, "run", return_value=response) as launch:
            result = run.measure("synthetic prompt", "mock model", self.output)
        launch.assert_called_once()
        return result

    def assert_invalid(self, events):
        result = self.measure(events)
        self.assertEqual(result["status"], "invalid_event")
        self.assertNotIn("usage", result)
        self.assertNotIn("output_sha256", result)
        self.assertIsNone(result["cost"])

    def test_duplicate_event_keys_are_not_evidence(self):
        for events in (
            '{"type":"turn.completed","type":"turn.completed"}',
            '{"type":"turn.failed","type":"turn.completed"}',
            '{"type":"turn.completed","usage":{"output_tokens":1,"output_tokens":2}}',
            '{"type":"item.completed","item":{"type":"command_execution","type":"reasoning"}}\n'
            '{"type":"turn.completed"}',
            '{"type":"item.completed","item":{"type":"reasoning","detail":{"x":null,"x":null}}}\n'
            '{"type":"turn.completed"}',
        ):
            with self.subTest(events=events):
                self.assert_invalid(events)

    def test_nonfinite_numbers_are_not_evidence(self):
        for number in ("NaN", "Infinity", "-Infinity", "1e309", "-1e309"):
            with self.subTest(number=number):
                self.assert_invalid('{"type":"turn.completed","usage":{"seconds":' + number + '}}')
        self.assert_invalid('{"type":"item.completed","item":{"type":"reasoning","value":[NaN]}}\n'
                            '{"type":"turn.completed"}')

    def test_valid_events_retain_usage_and_answer_digest(self):
        result = self.measure(
            '{"type":"item.completed","item":{"type":"reasoning","value":0.25}}\n'
            '{"type":"turn.completed","usage":{"input_tokens":100,"output_tokens":2,"seconds":0.5}}\n'
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["usage"], {"input_tokens": 100, "output_tokens": 2, "seconds": 0.5})
        self.assertEqual(result["output_sha256"], run.digest("synthetic answer"))
        self.assertIsNone(result["cost"])
        self.assertEqual(self.measure('{"type":"turn.completed"}')["status"], "ok")


if __name__ == "__main__":
    unittest.main()
