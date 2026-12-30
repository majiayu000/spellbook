"""Read synthetic trigger events without launching a model or subprocess."""

import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def load_evaluator():
    root = Path(__file__).resolve().parents[1] / "skills" / "skill-creator" / "scripts"
    package = types.ModuleType("scripts")
    package.__path__ = [str(root)]
    with patch.dict(sys.modules, {"scripts": package}):
        sys.modules.pop("scripts.utils", None)
        spec = importlib.util.spec_from_file_location("eval_final_events", root / "run_eval.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


class EvalFinalEventTests(unittest.TestCase):
    def evaluate(self, chunks, *, exited):
        evaluator = load_evaluator()
        with (
            TemporaryDirectory() as directory,
            patch.object(evaluator, "subprocess") as subprocess,
            patch.object(evaluator, "select") as select,
            patch.object(evaluator, "os") as os,
            patch.object(evaluator, "uuid") as uuid,
        ):
            uuid.uuid4.return_value.hex = "12345678"
            process = subprocess.Popen.return_value
            process.poll.return_value = 0 if exited else None
            process.stdout.read.return_value = b"".join(chunks)
            select.select.return_value = ([process.stdout], [], [])
            os.environ = {}
            os.read.side_effect = [*chunks, b""]
            result = evaluator.run_single_query("example", "sample", "description", 5, directory)
            self.assertEqual(list((Path(directory) / ".claude" / "commands").iterdir()), [])
            if exited:
                process.kill.assert_not_called()
            else:
                process.kill.assert_called_once_with()
                process.wait.assert_called_once_with()
            return result

    def test_completed_process_still_has_unread_events(self):
        event = {
            "type": "assistant",
            "message": {"content": [
                {"type": "tool_use", "name": "Skill", "input": {"skill": "sample-skill-12345678"}}
            ]},
        }
        line = json.dumps(event).encode() + b'\n{"type":"result"}\n'
        self.assertTrue(self.evaluate([line], exited=True))
        self.assertTrue(self.evaluate([line], exited=False))

    def test_split_read_event_without_trailing_newline(self):
        start = (
            b'{"type":"stream_event","event":{"type":"content_block_start",'
            b'"content_block":{"type":"tool_use","name":"Read"}}}\n'
        )
        delta = json.dumps({
            "type": "stream_event",
            "event": {
                "type": "content_block_delta",
                "delta": {
                    "type": "input_json_delta",
                    "partial_json": json.dumps({"file_path": "sample-skill-12345678.md"}),
                },
            },
        }).encode()
        self.assertTrue(self.evaluate([start + delta[:9], delta[9:]], exited=False))

    def test_eof_does_not_invent_a_trigger(self):
        self.assertFalse(self.evaluate([], exited=True))
        self.assertFalse(self.evaluate([b'{"type":"assistant","message":'], exited=True))
        self.assertFalse(self.evaluate([b'{"type":"result"}'], exited=False))

    def test_explicit_result_error_is_not_a_non_trigger(self):
        error = b'{"type":"result","subtype":"error_during_execution","is_error":true}'
        stop = b'{"type":"stream_event","event":{"type":"message_stop"}}\n'
        for prefix in (b"", stop):
            for exited in (False, True):
                with self.subTest(prefix=prefix, exited=exited):
                    with self.assertRaisesRegex(RuntimeError, "evaluation CLI returned an error result"):
                        self.evaluate([prefix + error], exited=exited)

    def test_text_only_message_with_successful_result_is_a_non_trigger(self):
        events = (b'{"type":"stream_event","event":{"type":"message_stop"}}\n'
                  b'{"type":"result","subtype":"success","is_error":false}\n')
        self.assertFalse(self.evaluate([events], exited=True))

    def test_later_tool_cannot_change_a_text_only_first_decision(self):
        events = (b'{"type":"stream_event","event":{"type":"message_stop"}}\n'
                  b'{"type":"assistant","message":{"content":[{"type":"tool_use",'
                  b'"name":"Skill","input":{"skill":"sample-skill-12345678"}}]}}\n'
                  b'{"type":"result","subtype":"success","is_error":false}\n')
        self.assertFalse(self.evaluate([events], exited=True))
