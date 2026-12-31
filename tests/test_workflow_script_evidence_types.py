"""The script outcome oracle must check evidence types, not just truthiness."""
import copy
import unittest

from evals.workflows import score


PLANNING = {
    "capacity": "1",
    "csv": [
        "name,reach,impact,confidence,effort",
        "Alpha,9,1,100%,1",
        "Beta,3,1,100%,1",
    ],
}
PLANNING_OUTPUT = {
    "features": [
        {"name": "Alpha", "rice_score": 9.0, "selected": True},
        {"name": "Beta", "rice_score": 3.0, "selected": False},
    ],
    "roadmap": [{"name": "Alpha"}],
}
TRENDING = {
    "rows": [
        ["fixture/alpha", "100", "1", "1 star"],
        ["fixture/beta", "100", "1", "3 stars"],
    ],
}
TRENDING_OUTPUT = {
    "items": [
        {"full_name": "fixture/alpha", "period_stars": 1},
        {"full_name": "fixture/beta", "period_stars": 3},
    ],
}


class WorkflowEvidenceTypeTests(unittest.TestCase):
    def test_truthy_non_boolean_selection_is_not_valid_evidence(self):
        for value in (1, "false", "true", ["fixture"]):
            with self.subTest(value=value):
                output = copy.deepcopy(PLANNING_OUTPUT)
                output["features"][0]["selected"] = value
                self.assertEqual(score.script_errors(PLANNING, output), ["selected"])

    def test_falsey_non_boolean_selection_is_not_valid_evidence(self):
        for value in (0, 0.0, None, "", []):
            with self.subTest(value=value):
                output = copy.deepcopy(PLANNING_OUTPUT)
                output["features"][1]["selected"] = value
                self.assertEqual(score.script_errors(PLANNING, output), ["selected"])

    def test_numerically_equal_noninteger_star_counts_are_not_valid_evidence(self):
        for row, value in ((0, True), (0, 1.0), (1, 3.0)):
            with self.subTest(row=row, value=value):
                output = copy.deepcopy(TRENDING_OUTPUT)
                output["items"][row]["period_stars"] = value
                self.assertEqual(score.script_errors(TRENDING, output), ["period_stars"])

    def test_valid_types_preserve_existing_scores(self):
        self.assertEqual(score.script_errors(PLANNING, PLANNING_OUTPUT), [])
        self.assertEqual(score.script_errors(TRENDING, TRENDING_OUTPUT), [])
        output = copy.deepcopy(PLANNING_OUTPUT)
        output["features"][0]["selected"] = False
        self.assertEqual(score.script_errors(PLANNING, output), ["selected"])
        output = copy.deepcopy(TRENDING_OUTPUT)
        output["items"][1]["period_stars"] = 2
        self.assertEqual(score.script_errors(TRENDING, output), ["period_stars"])


if __name__ == "__main__":
    unittest.main()
