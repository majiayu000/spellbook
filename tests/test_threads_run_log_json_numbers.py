"""Validate-only must never approve nonstandard JSONL numbers."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills/threads/scripts/append_run_log.py"
sys.path.insert(0, str(SCRIPT.parent))
try:
    from run_log_schema import normalize_record
finally:
    sys.path.remove(str(SCRIPT.parent))


class RunLogJsonNumbersTests(unittest.TestCase):
    def test_reject_nonfinite_numbers_in_redacted_durable_record(self):
        for value in (float("nan"), float("inf"), -float("inf")):
            for field in ("ci_wait", "notes", "diagnostics"):
                if field == "ci_wait":
                    record = {field: {"duration_seconds": value}}
                    # Negative infinity is already rejected as a negative duration.
                    if value < 0:
                        continue
                else:
                    record = {field: {"nested": [1, value]}}
                with self.subTest(field=field, value=value):
                    with self.assertRaisesRegex(ValueError, "invalid JSON numbers"):
                        normalize_record(record, allow_extra=True)

    def test_validate_only_rejects_nonstandard_literals_and_overflowing_exponent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.jsonl"
            for representation in ("NaN", "Infinity", "-Infinity", "1e400", "-1e400"):
                raw = '{"notes":{"metrics":[' + representation + ']}}'
                with self.subTest(representation=representation):
                    result = subprocess.run(
                        [sys.executable, str(SCRIPT), "--path", str(path), "--validate-only"],
                        input=raw, text=True, capture_output=True, check=False,
                    )
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn("invalid JSON numbers", result.stderr)
                    self.assertFalse(path.exists())

    def test_finite_values_and_already_redacted_fields_remain_valid(self):
        record = normalize_record({
            "ci_wait": {"duration_seconds": 0.25},
            "notes": {"values": [0, -2.5, 1e308], "secret": float("nan")},
        })
        self.assertEqual(record["ci_wait"]["duration_seconds"], 0.25)
        self.assertEqual(record["notes"]["values"], [0, -2.5, 1e308])
        self.assertEqual(record["notes"]["secret"], "[REDACTED]")
        json.dumps(record, allow_nan=False)
