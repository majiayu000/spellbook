"""Preserve reconciliation results and diagnostics on legacy output streams."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/metric-reconciliation/scripts/delta_check.py"


class DeltaOutputEncodingTests(unittest.TestCase):
    def run_cli(self, rows, encoding, errors="strict"):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "reconciliation.json"
            report.write_text(json.dumps({
                "canonical": {"value": 100},
                "alternate": {"value": 200},
                "rows": rows,
            }, ensure_ascii=False), encoding="utf-8")
            env = {
                "HOME": str(root), "USERPROFILE": str(root), "LC_ALL": "C",
                "PYTHONIOENCODING": f"{encoding}:{errors}",
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            if "SystemRoot" in os.environ:
                env["SystemRoot"] = os.environ["SystemRoot"]
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(report)],
                env=env, capture_output=True, timeout=10,
            )
            return result.returncode, result.stdout.decode(encoding), result.stderr.decode(encoding)

    def reconciled_rows(self, cause):
        return [
            {"cause": "synthetic closed row", "amount": 100, "evidence": "synthetic proof"},
            {"cause": cause, "amount": 5, "open": True},
        ]

    def test_nonlossless_stdout_does_not_hide_open_rows_or_balance(self):
        for encoding, policy, cause in (
            ("ascii", "strict", "延期费用"),
            ("ascii", "replace", "延期费用"),
            ("shift_jis", "strict", "¥100"),
        ):
            with self.subTest(encoding=encoding, policy=policy):
                expected = cause.encode("ascii", "backslashreplace").decode("ascii")
                code, stdout, stderr = self.run_cli(self.reconciled_rows(cause), encoding, policy)
                self.assertEqual(code, 0, stderr)
                self.assertIn(f"OPEN row 1: {expected} 5.00 (excluded from sum)", stdout)
                self.assertTrue(stdout.endswith("BALANCED\n"), stdout)
                self.assertEqual(stderr, "")

    def test_utf8_still_displays_original_text(self):
        cause = "延期费用 ¥100"
        code, stdout, stderr = self.run_cli(self.reconciled_rows(cause), "utf-8")
        self.assertEqual(code, 0, stderr)
        self.assertIn(f"OPEN row 1: {cause} 5.00 (excluded from sum)", stdout)
        self.assertTrue(stdout.endswith("BALANCED\n"))
        self.assertEqual(stderr, "")

    def test_invalid_input_keeps_exit_code_and_diagnostic_on_legacy_stream(self):
        for encoding, cause in (("ascii", "延期费用"), ("shift_jis", "¥100")):
            with self.subTest(encoding=encoding):
                expected = cause.encode("ascii", "backslashreplace").decode("ascii")
                code, stdout, stderr = self.run_cli(
                    [{"cause": cause, "amount": 100}], encoding,
                )
                self.assertEqual(code, 2, stderr)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr.strip(), f"row 0 ({expected}) has no evidence text")


if __name__ == "__main__":
    unittest.main()
