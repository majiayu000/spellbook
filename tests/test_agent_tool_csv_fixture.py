"""Damage only the confidence field of a synthetic planning export."""

import copy
import csv
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evals.agent_tools import tasks


class PlanningFixtureTests(unittest.TestCase):
    def scenario(self, header, first, second):
        data = {"capacity": "3", "csv": [header, first, second]}
        original = copy.deepcopy(data)
        with patch.object(tasks, "inputs", return_value={"retention": data}):
            task = tasks.scenario("plan-b")
        self.assertEqual(data, original)
        self.assertEqual(task["sources"]["east"]["data"], original)
        return task

    def assert_only_confidence_changed(self, header, first, second):
        task = self.scenario(header, first, second)
        main = task["sources"]["main"]["data"]["csv"]
        original = list(csv.DictReader([header, first, second]))
        self.assertEqual(list(csv.DictReader(main)), [
            original[0], {**original[1], "confidence": "pending"}])
        self.assertEqual(tasks.reference("main", task["sources"]["main"]["data"]), {
            "status": "blocked", "source": "main", "items": [], "value": None})
        self.assertEqual(tasks.expected(task), {
            "status": "ready", "source": "east",
            "items": [original[1]["name"], original[0]["name"]], "value": 3.0})

    def test_quoted_feature_names(self):
        for name in ('"Search, mobile"', '"Read ""Help"", mobile"',
                     '"Line 1\nLine 2"', '"Line 1\rLine 2"'):
            with self.subTest(name=name):
                self.assert_only_confidence_changed(
                    "name,reach,impact,confidence,effort", "First,100,1,80%,1",
                    name + ",200,2,95%,2")

    def test_column_order_does_not_decide_which_field_to_damage(self):
        self.assert_only_confidence_changed(
            "name,effort,confidence,reach,impact", "First,1,80%,100,1",
            "Second,2,95%,200,2")

    def test_simple_fixture_preserves_wire_record(self):
        task = self.scenario("name,reach,impact,confidence,effort",
                             "First,100,1,80%,1", "Second,200,2,95%,2")
        self.assertEqual(task["sources"]["main"]["data"]["csv"], [
            "name,reach,impact,confidence,effort",
            "First,100,1,80%,1", "Second,200,2,pending,2"])


if __name__ == "__main__":
    unittest.main()
