"""Check the documented sample-size example's arithmetic offline."""

from decimal import Decimal, ROUND_CEILING
from pathlib import Path
import re
import unittest


REFERENCE = (
    Path(__file__).resolve().parents[1]
    / "skills/product-analytics/reference/experimentation.md"
)


class ExperimentSampleSizeExampleTests(unittest.TestCase):
    def test_sample_size_example_matches_its_stated_formula(self):
        text = REFERENCE.read_text(encoding="utf-8")
        block = re.search(
            r"### Sample Size Calculation\s+\x60\x60\x60\n(.*?)\n\x60\x60\x60",
            text,
            re.DOTALL,
        )
        self.assertIsNotNone(block)
        example = block.group(1)

        def match(pattern):
            found = re.search(pattern, example)
            self.assertIsNotNone(found, pattern)
            return found

        coefficient = Decimal(match(r"n = (\d+) × σ² / \(MDE²\)").group(1))
        baseline = Decimal(match(r"Baseline: ([\d.]+)% conversion").group(1)) / 100
        mde = match(r"MDE: ([\d.]+)% \(absolute\), ([\d.]+)% \(relative\)")
        absolute = Decimal(mde.group(1)) / 100
        relative = Decimal(mde.group(2)) / 100
        self.assertEqual(baseline * relative, absolute)
        self.assertIn("α = 0.05, Power = 0.80", example)
        self.assertEqual(coefficient, Decimal(16))

        variance = baseline * (1 - baseline)
        required = (coefficient * variance / absolute ** 2).to_integral_value(
            rounding=ROUND_CEILING
        )
        reported = Decimal(
            match(r"Required: ~([\d,]+) users per variant").group(1).replace(",", "")
        )
        self.assertEqual(reported, required)


if __name__ == "__main__":
    unittest.main()
