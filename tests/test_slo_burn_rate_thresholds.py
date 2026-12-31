"""Verify the SLO template's example burn-rate calculations offline."""

from decimal import Decimal
from pathlib import Path
import re
import unittest

import yaml


TEMPLATE = (
    Path(__file__).resolve().parents[1]
    / "skills/observability-sre/templates/slo-template.md"
)
BURN_RATES = {
    "SLOBurnRateCritical": Decimal("14.4"),
    "SLOBurnRateHigh": Decimal("6"),
    "SLOBurnRateModerate": Decimal("3"),
}


class SloBurnRateThresholdTests(unittest.TestCase):
    def setUp(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        target = re.search(r"\| \*\*Availability\*\* \| ([0-9.]+)%", text)
        self.assertIsNotNone(target, "production availability SLO is missing")
        self.error_budget = 1 - Decimal(target.group(1)) / 100
        block = re.search(r"### Burn Rate Alerts\s+\x60\x60\x60yaml\n(.*?)\n\x60\x60\x60", text, re.DOTALL)
        self.assertIsNotNone(block, "burn rate YAML example is missing")
        self.block = block.group(1)
        self.alerts = yaml.safe_load(self.block)
        self.assertEqual({alert["alert"] for alert in self.alerts}, set(BURN_RATES))

    def thresholds(self, alert):
        comparisons = re.findall(
            r"^\s*(slo:service_availability:ratio(?:_\w+)?)\s*<\s*([0-9.]+)",
            alert["expr"],
            re.MULTILINE,
        )
        self.assertEqual(len(comparisons), 2, alert["alert"])
        self.assertNotEqual(comparisons[0][0], comparisons[1][0])
        return [(metric, Decimal(value)) for metric, value in comparisons]

    def test_each_window_uses_the_advertised_error_budget_multiple(self):
        for alert in self.alerts:
            name = alert["alert"]
            burn = BURN_RATES[name]
            self.assertIn(f"# Burning {burn}x", self.block)
            if "annotations" in alert:
                self.assertIn(f"{burn}x rate", alert["annotations"]["summary"])
            for metric, threshold in self.thresholds(alert):
                with self.subTest(alert=name, metric=metric):
                    self.assertEqual((1 - threshold) / self.error_budget, burn)

    def test_synthetic_availability_crosses_the_intended_threshold(self):
        for alert in self.alerts:
            name = alert["alert"]
            burn = BURN_RATES[name]
            for difference, expected in ((Decimal("-0.01"), False), (Decimal("0.01"), True)):
                with self.subTest(alert=name, difference=difference):
                    availability = 1 - (burn + difference) * self.error_budget
                    fired = all(availability < threshold for _, threshold in self.thresholds(alert))
                    self.assertEqual(fired, expected)


if __name__ == "__main__":
    unittest.main()
