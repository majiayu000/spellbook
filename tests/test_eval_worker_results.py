"""Exercise the evaluator's result reducer without starting any real workers."""

import importlib.util
import sys
import types
import unittest
from concurrent.futures import Future
from pathlib import Path
from unittest.mock import patch


def load_evaluator():
    root = Path(__file__).resolve().parents[1] / "skills" / "skill-creator" / "scripts"
    package = types.ModuleType("scripts")
    package.__path__ = [str(root)]
    with patch.dict(sys.modules, {"scripts": package}):
        sys.modules.pop("scripts.utils", None)
        spec = importlib.util.spec_from_file_location("eval_worker_results", root / "run_eval.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


class EvalWorkerResultTests(unittest.TestCase):
    def evaluate(self, expected, outcomes):
        evaluator = load_evaluator()
        futures = []
        for outcome in outcomes:
            future = Future()
            if isinstance(outcome, Exception):
                future.set_exception(outcome)
            else:
                future.set_result(outcome)
            futures.append(future)
        with patch.object(evaluator, "ProcessPoolExecutor") as pool:
            executor = pool.return_value.__enter__.return_value
            executor.submit.side_effect = futures
            self.executor = executor
            return evaluator.run_eval(
                [{"query": "example", "should_trigger": expected}],
                "sample", "test", 1, 1, Path("."), runs_per_query=len(outcomes),
            )

    def test_worker_exception_does_not_count_as_a_non_trigger(self):
        for expected in (True, False):
            for outcomes in ([OSError("offline")], [False, OSError("offline"), True]):
                with self.subTest(expected=expected, runs=len(outcomes)):
                    with self.assertRaisesRegex(OSError, "offline"):
                        self.evaluate(expected, outcomes)
                    # Queued queries would still call the model for no result.
                    self.executor.shutdown.assert_called_once_with(wait=True, cancel_futures=True)

    def test_real_negative_results_still_count(self):
        for expected in (True, False):
            result = self.evaluate(expected, [False, False, True])
            self.assertEqual(result["results"][0]["runs"], 3)
            self.assertEqual(result["results"][0]["triggers"], 1)
            self.assertEqual(result["results"][0]["pass"], not expected)
            self.assertEqual(result["summary"]["passed"], int(not expected))
