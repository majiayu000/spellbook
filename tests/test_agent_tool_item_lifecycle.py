"""Unexpected item lifecycle events cannot be scored as a valid experiment."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evals.agent_tools import collect


COMPLETED = [
    {"type": "item.completed", "item": {"type": "agent_message", "text": "synthetic final"}},
    {"type": "turn.completed", "usage": {"input_tokens": 100}},
]


class AgentToolItemLifecycleTests(unittest.TestCase):
    def collect(self, events):
        # Do not read the real scenario fixtures or launch the actual command.
        response = subprocess.CompletedProcess(
            ["mock"], 0, "\n".join(json.dumps(event) for event in events), ""
        )
        with (
            patch.object(collect, "scenario", return_value={}),
            patch.object(collect, "prompt", return_value="synthetic prompt"),
            patch.object(collect.subprocess, "run", return_value=response) as launch,
        ):
            result = collect.collect("synthetic case", "request", "mock model")
        launch.assert_called_once()
        return result

    def test_unexpected_nonterminal_items_invalidate_control(self):
        for event_type in ("item.started", "item.updated", "item.completed"):
            for kind in ("command_execution", "file_change"):
                with self.subTest(event_type=event_type, kind=kind):
                    result = self.collect([
                        {"type": event_type, "item": {"type": kind}}, *COMPLETED,
                    ])
                    self.assertEqual(result["status"], "unexpected_item")
                    self.assertNotIn("answer", result)
                    self.assertNotIn("usage", result)

    def test_nonterminal_item_shape_is_validated(self):
        for event in (
            {"type": "item.started"},
            {"type": "item.updated", "item": None},
            {"type": "item.started", "item": []},
            {"type": "item.updated", "item": {"type": []}},
            {"type": "item.updated", "item": {}},
        ):
            with self.subTest(event=event):
                result = self.collect([event, *COMPLETED])
                self.assertEqual(result["status"], "invalid_event")
                self.assertNotIn("answer", result)

    def test_allowed_nonterminal_items_do_not_replace_the_final_answer(self):
        result = self.collect([
            {"type": "thread.started"},
            {"type": "item.started", "item": {"type": "reasoning"}},
            {"type": "item.updated", "item": {"type": "agent_message", "text": "draft"}},
            *COMPLETED,
        ])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["answer"], "synthetic final")
        self.assertEqual(result["usage"], {"input_tokens": 100})
        self.assertEqual(result["events"], [])
        self.assertEqual(result["calls"], [])


if __name__ == "__main__":
    unittest.main()
