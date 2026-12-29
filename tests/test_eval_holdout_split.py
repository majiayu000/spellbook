"""Small holdout sets must not turn zero training observations into a pass."""

import ast
import random
import time
import unittest
from pathlib import Path
from unittest.mock import Mock


SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/run_loop.py"


def load_loop():
    # Run the production split and optimization loop, without SDK or model calls.
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)
             and n.name in {"split_eval_set", "run_loop"}]
    sdk = Mock()
    ns = {"random": random, "time": time, "Path": Path, "anthropic": sdk,
          "parse_skill_md": lambda _: ("skill", "description", ""),
          "find_project_root": lambda: Path(".")}

    def failed_observations(**args):
        return {"results": [dict(row, **{"pass": False}) for row in args["eval_set"]]}

    ns["run_eval"] = Mock(side_effect=failed_observations)
    exec(compile(ast.Module(body=funcs, type_ignores=[]), str(SCRIPT), "exec"), ns)
    return ns


class HoldoutSplitTests(unittest.TestCase):
    def run_rows(self, ns, rows, holdout=0.4):
        return ns["run_loop"](rows, Path("."), None, 1, 1, 1, 1, 0.5, holdout, "unused", False)

    def test_two_singleton_labels_keep_both_splits_measured(self):
        rows = [{"query": "positive", "should_trigger": True},
                {"query": "negative", "should_trigger": False}]
        data = self.run_rows(load_loop(), rows)
        self.assertEqual((data["train_size"], data["test_size"]), (1, 1))
        self.assertEqual((data["best_train_score"], data["best_test_score"]), ("0/1", "0/1"))
        self.assertEqual(data["exit_reason"], "max_iterations (1)")
        history = data["history"][0]
        self.assertEqual({r["query"] for r in history["train_results"] + history["test_results"]},
                         {"positive", "negative"})

    def test_one_query_needs_holdout_disabled_before_starting_evaluation(self):
        ns = load_loop()
        rows = [{"query": "one", "should_trigger": True}]
        with self.assertRaisesRegex(ValueError, "--holdout 0"):
            self.run_rows(ns, rows)
        ns["anthropic"].Anthropic.assert_not_called()
        ns["run_eval"].assert_not_called()
        data = self.run_rows(ns, rows, holdout=0)
        self.assertEqual((data["best_train_score"], data["best_test_score"]), ("0/1", None))

    def test_existing_stratified_split_is_preserved(self):
        rows = [{"query": str(i), "should_trigger": i < 3} for i in range(6)]
        ns = load_loop()
        train, test = ns["split_eval_set"](rows, 0.4)
        self.assertEqual((len(train), len(test)), (4, 2))
        self.assertEqual([r["should_trigger"] for r in test], [True, False])
        self.assertEqual((train, test), ns["split_eval_set"](rows, 0.4))

    def test_repeat_queries_receive_one_split_and_keep_every_observation(self):
        ns = load_loop()
        rows = [{"query": q, "should_trigger": q != "negative", "row": i}
                for i, q in enumerate(("alpha", "alpha", "beta", "negative", "negative"))]
        for seed in range(12):
            with self.subTest(seed=seed):
                train, test = ns["split_eval_set"](rows, 0.4, seed)
                self.assertTrue(train and test)
                self.assertTrue({r["query"] for r in train}.isdisjoint(r["query"] for r in test))
                self.assertCountEqual([r["row"] for r in train + test], range(len(rows)))

    def test_pooled_results_still_have_a_measured_holdout(self):
        ns = load_loop()
        rows = [{"query": q, "should_trigger": True} for q in ("alpha", "alpha", "beta")]
        # Production run_eval returns a single pooled result per exact text.
        def pool(**args):
            queries = dict.fromkeys(r["query"] for r in args["eval_set"])
            return {"results": [{"query": q, "pass": False} for q in queries]}
        ns["run_eval"].side_effect = pool
        data = self.run_rows(ns, rows)
        self.assertEqual(data["best_train_score"], "0/1")
        self.assertEqual(data["best_test_score"], "0/1")
        self.assertEqual(len(ns["run_eval"].call_args.kwargs["eval_set"]), 3)

    def test_repeats_of_one_query_do_not_make_a_holdout(self):
        ns = load_loop()
        row = {"query": "alpha", "should_trigger": True}
        with self.assertRaisesRegex(ValueError, "--holdout 0"):
            self.run_rows(ns, [row, dict(row)])
        ns["anthropic"].Anthropic.assert_not_called()
        ns["run_eval"].assert_not_called()

    def test_conflicting_duplicate_labels_are_rejected_before_evaluation(self):
        ns = load_loop()
        rows = [{"query": "alpha", "should_trigger": value} for value in (True, False)]
        with self.assertRaisesRegex(ValueError, "conflicting should_trigger"):
            self.run_rows(ns, rows)
        ns["anthropic"].Anthropic.assert_not_called()
        ns["run_eval"].assert_not_called()
