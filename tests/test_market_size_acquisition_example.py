"""Keep the illustrative SOM acquisition example on an annual revenue basis."""

from decimal import Decimal
from pathlib import Path
import re
import unittest


REFERENCE = (Path(__file__).resolve().parents[1]
             / "skills/product-discovery/reference/market-research.md")


def acquisition_example():
    text = REFERENCE.read_text(encoding="utf-8")
    return text.split("## Method 3: Customer Acquisition\n", 1)[1].split("### Best Practices", 1)[0]


def integer(text):
    return int(text.replace(",", ""))


class MarketSizeAcquisitionTests(unittest.TestCase):
    def test_formula_uses_annual_revenue_not_lifetime_value(self):
        block = acquisition_example()
        formula = re.search(r"^(?:Annualized )?SOM = (.+)$", block, re.MULTILINE)
        self.assertIsNotNone(formula)
        self.assertEqual(formula.group(1),
                         "Annual acquisition spend / CAC × Annual revenue per customer")

    def test_example_arithmetic_and_units(self):
        block = acquisition_example()
        budget = integer(re.search(r"^- Annual (?:marketing|acquisition) budget: \$([\d,]+)",
                                   block, re.MULTILINE).group(1))
        cac = integer(re.search(r"^- CAC: \$([\d,]+)", block, re.MULTILINE).group(1))
        customers = integer(re.search(r"^- Customers acquired: ([\d,]+)",
                                      block, re.MULTILINE).group(1))
        annual = integer(re.search(r"^- (?:ARPU|Annual revenue per customer): \$([\d,]+)",
                                   block, re.MULTILINE).group(1))
        example = re.search(
            r"^- (?:Annualized )?SOM = ([\d,]+) × \$([\d,]+)(/year)? = \$([\d.]+) million(/year)?$",
            block, re.MULTILINE)
        self.assertIsNotNone(example)
        self.assertEqual(Decimal(budget) / cac, customers)
        self.assertEqual(integer(example.group(1)), customers)
        self.assertEqual(integer(example.group(2)), annual)
        self.assertEqual(Decimal(example.group(4)) * 1_000_000, customers * annual)
        self.assertEqual((example.group(3), example.group(5)), ("/year", "/year"))

    def test_run_rate_is_not_recognized_revenue_or_lifetime_value(self):
        block = acquisition_example()
        self.assertIn("annualized revenue run rate", block)
        self.assertIn("not revenue recognized during the acquisition year", block)
        self.assertIn("LTV spans the customer lifetime", block)


if __name__ == "__main__":
    unittest.main()
