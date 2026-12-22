"""Empty evaluation batches must not silently return a passing 0/0."""

import ast
import unittest
from concurrent.futures import Future, as_completed
from pathlib import Path
from unittest.mock import MagicMock


SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/run_eval.py"


def load_run_eval(pool):
    # Compile only the function under test, without any real workers or SDK.
    source = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    fn = next(node for node in source.body if isinstance(node, ast.FunctionDef) and node.name == "run_eval")
    namespace = {
        "Path": Path,
        "ProcessPoolExecutor": pool,
        "run_single_query": object(),
        "as_completed": as_completed,
    }
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(SCRIPT), "exec"), namespace)
    return namespace["run_eval"]


class EvalBatchTests(unittest.TestCase):
    def test_empty_work_is_rejected_before_the_pool_starts(self):
        pool = MagicMock()
        evaluate = load_run_eval(pool)
        row = {"query": "example", "should_trigger": True}
        for rows, runs, message in (([], 1, "evaluation query"), ([row], 0, "runs-per-query"), ([row], -1, "runs-per-query")):
            with self.subTest(runs=runs), self.assertRaisesRegex(ValueError, message):
                evaluate(rows, "sample", "test", 1, 1, Path("."), runs_per_query=runs)
        pool.assert_not_called()

    def test_one_observation_is_enough(self):
        pool = MagicMock()
        result = Future()
        result.set_result(True)
        pool.return_value.__enter__.return_value.submit.return_value = result
        evaluate = load_run_eval(pool)
        row = {"query": "example", "should_trigger": True}
        self.assertEqual(
            evaluate([row], "sample", "test", 1, 1, Path("."))["summary"],
            {"passed": 1, "failed": 0, "total": 1},
        )
