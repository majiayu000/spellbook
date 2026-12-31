"""Offline journal replay must distinguish booleans from numeric lookalikes."""

import copy
import json
import unittest
from unittest.mock import patch

from evals.agent_tools import score
from evals.agent_tools.server import invoke
from evals.agent_tools.tasks import expected, prompt, scenario
from evals.outcomes.run import digest


def raw_review_trace():
    task = scenario("plan-a")
    answer = expected(task)
    calls = []
    events = []
    # These tools operate on frozen input; neither starts a subprocess or service.
    for tool, args in (("read_export", {"source": "main"}), ("cross_check", answer)):
        calls.append({"tool": tool, "args": args, "result": invoke(task, tool, args)})
        events.append({"server": "lab", "tool": tool, "status": "completed"})
    serialized = json.dumps(answer)
    return {
        "case": "plan-a",
        "arm": "request",
        "status": "ok",
        "answer": serialized,
        "answer_sha256": digest(serialized),
        "prompt_sha256": digest(prompt(task, "request")),
        "calls": calls,
        "events": events,
    }


class TraceBooleanIdentityTests(unittest.TestCase):
    def test_numeric_cross_check_cannot_certify_verified_delivery(self):
        baseline = raw_review_trace()
        self.assertTrue(score.grade(baseline)["verified_delivery"])
        for numeric in (1, 1.0):
            with self.subTest(numeric=numeric):
                trace = copy.deepcopy(baseline)
                trace["calls"][-1]["result"]["matches_source"] = numeric
                with self.assertRaisesRegex(ValueError, "Cannot reproduce cross_check result"):
                    score.grade(trace)

    def test_nested_script_flags_must_be_booleans(self):
        result = {"rows": [{"selected": True, "score": 2.0}, {"selected": False, "score": 0.0}]}
        trace = {
            "calls": [{"tool": "prioritize", "args": {}, "result": copy.deepcopy(result)}],
            "events": [{"server": "lab", "tool": "prioritize", "status": "completed"}],
        }
        with patch.object(score, "invoke", return_value=result):
            score.verify_trace({}, trace)
            for index, numeric in ((0, 1), (0, 1.0), (1, 0), (1, 0.0)):
                with self.subTest(index=index, numeric=numeric):
                    changed = copy.deepcopy(trace)
                    changed["calls"][0]["result"]["rows"][index]["selected"] = numeric
                    with self.assertRaisesRegex(ValueError, "Cannot reproduce prioritize result"):
                        score.verify_trace({}, changed)

    def test_object_order_and_equivalent_json_numbers_are_not_changes(self):
        result = {"row": {"selected": True, "score": 2.0}}
        trace = {
            "calls": [{"args": {}, "result": {"row": {"score": 2, "selected": True}}, "tool": "prioritize"}],
            "events": [{"server": "lab", "tool": "prioritize", "status": "completed"}],
        }
        with patch.object(score, "invoke", return_value=result):
            score.verify_trace({}, trace)

    def test_boolean_cannot_replace_expected_numeric_result(self):
        result = {"rows": [{"score": 1}, {"score": 0}]}
        trace = {
            "calls": [{"tool": "prioritize", "args": {}, "result": {"rows": [{"score": True}, {"score": False}]}}],
            "events": [{"server": "lab", "tool": "prioritize", "status": "completed"}],
        }
        with patch.object(score, "invoke", return_value=result):
            with self.assertRaisesRegex(ValueError, "Cannot reproduce prioritize result"):
                score.verify_trace({}, trace)
