"""CLI regressions for the single-run workspace documented by skill-creator."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


SCRIPT = (Path(__file__).resolve().parents[1]
          / "skills/skill-creator/scripts/aggregate_benchmark.py")


class BenchmarkWorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def grade(self, run, passed, tokens):
        (run / "outputs").mkdir(parents=True)
        (run / "grading.json").write_text(json.dumps({
            "summary": {"pass_rate": passed, "passed": passed, "total": 1},
            "expectations": [{"text": "Format", "passed": bool(passed), "evidence": "fixture"}],
        }), encoding="utf-8")
        (run / "timing.json").write_text(json.dumps({"total_tokens": tokens}), encoding="utf-8")

    def report(self):
        subprocess.run([sys.executable, str(SCRIPT), str(self.root)], check=True,
                       capture_output=True, text=True)
        return json.loads((self.root / "benchmark.json").read_text(encoding="utf-8"))

    def test_documented_single_runs_keep_grades_and_timing(self):
        case = self.root / "eval-0"
        self.grade(case / "with_skill", 1, 12)
        self.grade(case / "without_skill", 0, 20)
        # Shared inputs and outputs are never configurations.
        self.grade(case / "inputs", 1, 1000)
        self.grade(case / "outputs", 1, 1000)
        (case / "scratch" / "outputs").mkdir(parents=True)

        report = self.report()
        runs = report["runs"]
        self.assertEqual([(r["eval_id"], r["configuration"], r["run_number"],
                           r["result"]["tokens"], r["expectations"][0]["passed"]) for r in runs],
                         [(0, "with_skill", 1, 12, True), (0, "without_skill", 1, 20, False)])
        self.assertEqual(set(report["run_summary"]), {"with_skill", "without_skill", "delta"})
        self.assertEqual(report["metadata"]["runs_per_configuration"], 1)
        self.assertEqual(report["run_summary"]["delta"]["pass_rate"], "+1.00")
        self.assertIn("| Tokens | 12 ± 0 | 20 ± 0 | -8 |",
                      (self.root / "benchmark.md").read_text(encoding="utf-8"))

    def test_numbered_runs_in_shared_directories_are_not_benchmark_arms(self):
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                case = (self.root / "runs" if legacy else self.root) / "eval-4"
                for config, passed, tokens in (("with_skill", 1, 12), ("without_skill", 0, 20),
                                               ("inputs", 0, 1000), ("outputs", 0, 1000)):
                    self.grade(case / config / "run-1", passed, tokens)

                report = self.report()
                self.assertEqual([r["configuration"] for r in report["runs"]],
                                 ["with_skill", "without_skill"])
                self.assertEqual(report["run_summary"]["delta"]["pass_rate"], "+1.00")
                self.assertIn("| Tokens | 12 ± 0 | 20 ± 0 | -8 |",
                              (self.root / "benchmark.md").read_text(encoding="utf-8"))

    def test_descriptive_case_uses_its_metadata_in_the_legacy_root(self):
        case = self.root / "runs" / "format-table"
        self.grade(case / "old_skill", 0, 4)
        (case / "eval_metadata.json").write_text('{"eval_id": 7}', encoding="utf-8")
        # A similarly shaped auxiliary directory lacks the case metadata.
        self.grade(case.parent / "scratch" / "old_skill", 1, 300)
        (case.parent / "eval-notes.json").write_text("{}", encoding="utf-8")

        report = self.report()
        self.assertEqual(report["metadata"]["evals_run"], [7])
        self.assertEqual([(r["configuration"], r["result"]["tokens"]) for r in report["runs"]],
                         [("old_skill", 4)])

    def assert_disjoint(self, report, count=2):
        self.assertEqual(len(report["metadata"]["evals_run"]), count)
        self.assertIsNone(report["metadata"]["runs_per_configuration"])
        self.assertEqual(report["run_summary"]["delta"],
                         dict.fromkeys(("pass_rate", "time_seconds", "tokens")))

    def test_incomplete_metadata_keeps_numbered_eval_ids(self):
        self.grade(self.root / "eval-1" / "with_skill", 1, 12)
        case = self.root / "eval-9"
        self.grade(case / "without_skill", 0, 20)
        for metadata in ('{"eval_name":"format"}', '{', 'null', '{"eval_id":null}'):
            with self.subTest(metadata=metadata):
                (case / "eval_metadata.json").write_text(metadata, encoding="utf-8")
                report = self.report()
                self.assertEqual(report["metadata"]["evals_run"], [1, 9])
                self.assert_disjoint(report)

    def test_valid_numeric_metadata_still_overrides_directory_id(self):
        case = self.root / "eval-9"
        self.grade(case / "with_skill", 1, 12)
        (case / "eval_metadata.json").write_text('{"eval_id":17.0}', encoding="utf-8")
        self.assertEqual(self.report()["metadata"]["evals_run"], [17])

    def test_named_fallback_cannot_claim_later_explicit_or_directory_id(self):
        # The named case sorts first. IDs 0 and 1 are already claimed by
        # later cases, and their grades are not baselines for this one.
        named = self.root / "anonymous"
        self.grade(named / "with_skill", 1, 12)
        (named / "eval_metadata.json").write_text("{}", encoding="utf-8")
        self.grade(self.root / "eval-0" / "without_skill", 0, 20)
        later = self.root / "review"
        self.grade(later / "without_skill", 0, 20)
        (later / "eval_metadata.json").write_text('{"eval_id":1}', encoding="utf-8")
        report = self.report()
        self.assert_disjoint(report, 3)
        self.assertEqual(report["metadata"]["evals_run"], [0, 1, 2])
        self.assertEqual([(r["eval_id"], r["configuration"]) for r in report["runs"]],
                         [(2, "with_skill"), (0, "without_skill"), (1, "without_skill")])

    def test_unmarked_eval_backup_cannot_inflate_report(self):
        self.grade(self.root / "eval-12" / "with_skill", 0, 10)
        self.grade(self.root / "eval-12" / "without_skill", 0, 10)
        self.grade(self.root / "eval-12-copy" / "with_skill", 1, 500)

        report = self.report()
        self.assertEqual(len(report["runs"]), 2)
        self.assertEqual(report["metadata"]["evals_run"], [12])
        self.assertEqual(report["metadata"]["runs_per_configuration"], 1)
        self.assertEqual(report["run_summary"]["delta"]["pass_rate"], "+0.00")
        self.assertEqual(report["run_summary"]["with_skill"]["tokens"]["mean"], 10)

    def test_numbered_runs_never_borrow_or_double_count_shared_grades(self):
        config = self.root / "eval-1" / "with_skill"
        self.grade(config, 1, 1000)
        self.grade(config / "run-3", 0, 5)
        (config / "run-2" / "outputs").mkdir(parents=True)
        self.grade(config.parent / "without_skill", 1, 8)

        report = self.report()
        self.assertEqual([(r["configuration"], r["run_number"], r["result"]["tokens"])
                          for r in report["runs"]], [("with_skill", 3, 5), ("without_skill", 1, 8)])
        self.assertEqual(report["run_summary"]["delta"]["pass_rate"], "-1.00")


if __name__ == "__main__":
    unittest.main()
