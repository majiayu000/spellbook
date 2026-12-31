"""Verify that the documented user churn formulas measure the starting cohort."""

from decimal import Decimal
from pathlib import Path
import re
import unittest


REFERENCE = Path(__file__).resolve().parents[1] / "skills/product-analytics/reference"
DOCUMENTS = ("extended.md", "metrics-framework.md")


class AnalyticsChurnFormulaTests(unittest.TestCase):
    def formula(self, text):
        match = re.search(r"^Churn Rate\n= (.+)$", text, re.MULTILINE)
        self.assertIsNotNone(match, "user churn formula is missing")
        return match.group(1)

    def evaluate_ratio(self, formula, starting, ending):
        # Normalize percentage display to a ratio. Accept only the documented
        # arithmetic terms and optional subtraction, never arbitrary code.
        numerator, denominator = formula.removesuffix(" × 100%").split(" / ")
        terms = {
            "Users at start": Decimal(len(starting)),
            "Users at end": Decimal(len(ending)),
            "Users lost from the starting cohort": Decimal(len(starting - ending)),
        }
        values = [terms[part.strip("()")] for part in numerator.split(" - ")]
        self.assertIn(len(values), (1, 2))
        loss = values[0] if len(values) == 1 else values[0] - values[1]
        return loss / terms[denominator.strip("()")]

    def test_new_users_do_not_hide_churn_in_the_starting_cohort(self):
        starting = set(range(100))
        for filename in DOCUMENTS:
            expression = self.formula((REFERENCE / filename).read_text(encoding="utf-8"))
            for churned, joined in ((10, 0), (10, 30), (10, 10), (0, 30),
                                    (100, 100), (0, 0)):
                with self.subTest(document=filename, churned=churned, joined=joined):
                    ending = set(range(100 - churned)) | set(range(100, 100 + joined))
                    self.assertEqual(
                        self.evaluate_ratio(expression, starting, ending),
                        Decimal(churned) / 100,
                    )

    def test_zero_starting_users_is_not_reported_as_zero_churn(self):
        for filename in DOCUMENTS:
            with self.subTest(document=filename):
                text = (REFERENCE / filename).read_text(encoding="utf-8")
                self.assertIn("if no users at start, report N/A.", text)


if __name__ == "__main__":
    unittest.main()
