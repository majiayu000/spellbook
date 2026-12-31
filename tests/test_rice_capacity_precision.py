"""Do not round a stated team capacity up to a larger roadmap budget."""

import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills/product-manager-toolkit/scripts/rice_prioritizer.py"
CSV = "name,reach,impact,confidence,effort\nA,100,1,1,0.1\nB,90,1,1,0.2\nC,1,1,1,0.01\n"


class RiceCapacityPrecisionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.input = Path(directory.name) / "synthetic.csv"
        self.input.write_text(CSV, encoding="utf-8")

    def invoke(self, capacity, output="json"):
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), str(self.input), f"--capacity={capacity}",
             "--output", output],
            text=True, capture_output=True, timeout=10,
        )

    def selected(self, result, output):
        self.assertEqual(result.returncode, 0, result.stderr)
        if output == "json":
            return [item["name"] for item in json.loads(result.stdout)["roadmap"]]
        if output == "csv":
            return [item["name"] for item in csv.DictReader(io.StringIO(result.stdout))
                    if item["selected"] == "True"]
        return [line.split("|")[2].strip() for line in result.stdout.splitlines()
                if line.endswith("| yes |")]

    def test_capacity_boundary_preserves_sub_float_decimal_difference(self):
        for output in ("json", "csv", "text"):
            for caption, capacity, expected in (
                ("below", "0.2999999999999999999999999999", ["A", "C"]),
                ("exact", "0.3", ["A", "B"]),
                ("above", "0.3000000000000000000000000001", ["A", "B"]),
                ("below one effort", "0.09999999999999999999999999", ["C"]),
            ):
                with self.subTest(output=output, caption=caption):
                    self.assertEqual(self.selected(self.invoke(capacity, output), output), expected)

    def test_invalid_extreme_budgets_do_not_publish_roadmap(self):
        for capacity, message in (
            ("-1e-400", "capacity must be non-negative"),
            ("1e-1000000", "capacity exceeds the supported exact decimal range"),
            ("NaN", "capacity must be finite"),
            ("1e309", "capacity must be finite"),
        ):
            with self.subTest(capacity=capacity):
                result = self.invoke(capacity)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_zero_budgets_and_normal_scientific_notation(self):
        self.assertEqual(self.selected(self.invoke("0e-1000000"), "json"), [])
        self.assertEqual(self.selected(self.invoke("3e-1"), "json"), ["A", "B"])


if __name__ == "__main__":
    unittest.main()
