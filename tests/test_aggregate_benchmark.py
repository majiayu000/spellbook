"""Synthetic file fixtures only; these tests do not run any model or skill."""

import contextlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/skill-creator/scripts/aggregate_benchmark.py"
VIEWER = ROOT / "skills/skill-creator/eval-viewer/viewer.html"
spec = importlib.util.spec_from_file_location("aggregate_benchmark", SCRIPT)
aggregate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aggregate)


class BenchmarkTokenTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write_run(self, config="with_skill", number=1, timing=None,
                  grading_timing=None, legacy=False, eval_id=1):
        root = self.root / "runs" if legacy else self.root
        run = root / f"eval-{eval_id}" / config / f"run-{number}"
        run.mkdir(parents=True)
        grading = {
            "summary": {"passed": 1, "failed": 0, "total": 1, "pass_rate": 1.0},
            "timing": grading_timing if grading_timing is not None else {},
            "execution_metrics": {"output_chars": 9000, "total_tool_calls": 2},
            "expectations": [],
        }
        (run / "grading.json").write_text(json.dumps(grading), encoding="utf-8")
        if timing is not None:
            (run / "timing.json").write_text(json.dumps(timing), encoding="utf-8")
        return run

    def test_cli_recovers_execution_counts_independently_and_preserves_zero(self):
        # The executor's own artifact is authoritative only for missing counts.
        examples = [
            ({}, {"total_tool_calls": 18, "errors_encountered": 2}, (18, 2)),
            ({"total_tool_calls": 0}, {"total_tool_calls": 18, "errors_encountered": 2}, (0, 2)),
            ({"errors_encountered": 0}, {"total_tool_calls": 18, "errors_encountered": 2}, (18, 0)),
            (None, {"total_tool_calls": 0, "errors_encountered": 0}, (0, 0)),
            ({"total_tool_calls": 5, "errors_encountered": 1}, None, (5, 1)),
            ({"total_tool_calls": False, "errors_encountered": -1},
             {"total_tool_calls": 3, "errors_encountered": 1}, (3, 1)),
            ({}, {"total_tool_calls": 2**53, "errors_encountered": 0.5}, (None, None)),
            ({}, None, (None, None)),
            ({}, ["not a metrics object"], (None, None)),
        ]
        for index, (grading_metrics, executor, _) in enumerate(examples, 1):
            run = self.write_run(number=index)
            path = run / "grading.json"
            grading = json.loads(path.read_text(encoding="utf-8"))
            grading["execution_metrics"] = grading_metrics
            path.write_text(json.dumps(grading), encoding="utf-8")
            if executor is not None:
                (run / "outputs").mkdir()
                (run / "outputs" / "metrics.json").write_text(json.dumps(executor), encoding="utf-8")

        subprocess.run([sys.executable, str(SCRIPT), str(self.root)], check=True,
                       capture_output=True, text=True)
        report = json.loads((self.root / "benchmark.json").read_text(encoding="utf-8"))
        actual = [(r["result"]["tool_calls"], r["result"]["errors"]) for r in report["runs"]]
        self.assertEqual(actual, [expected for _, _, expected in examples])

    def test_unreadable_executor_json_keeps_known_count_and_grade(self):
        run = self.write_run()
        (run / "outputs").mkdir()
        (run / "outputs" / "metrics.json").write_bytes(b"invalid JSON")
        with contextlib.redirect_stdout(io.StringIO()) as output:
            result = self.benchmark()["runs"][0]["result"]
        self.assertIn("cannot read executor metrics", output.getvalue())
        self.assertEqual((result["tool_calls"], result["errors"], result["pass_rate"]), (2, None, 1))

    def test_cli_ignores_backup_run_directories(self):
        self.write_run(timing={"total_tokens": 10})
        self.write_run(number="1-copy", timing={"total_tokens": 500})
        self.write_run(number=10, timing={"total_tokens": 20})
        self.write_run(config="archive", number="7-old", timing={"total_tokens": 900})
        subprocess.run([sys.executable, str(SCRIPT), str(self.root)], check=True,
                       capture_output=True, text=True)
        report = json.loads((self.root / "benchmark.json").read_text(encoding="utf-8"))
        self.assertEqual([(r["configuration"], r["run_number"]) for r in report["runs"]],
                         [("with_skill", 1), ("with_skill", 10)])
        self.assertEqual(report["metadata"]["runs_per_configuration"], 2)
        self.assertEqual(report["run_summary"]["with_skill"]["tokens"]["mean"], 15)
        self.assertNotIn("archive", report["run_summary"])

    def test_cli_ignores_run_files_and_non_numeric_directories_in_legacy_layout(self):
        run = self.write_run(legacy=True)
        (run.parent / "run-notes.txt").write_text("fixture", encoding="utf-8")
        (run.parent / "run-2").write_text("not a directory", encoding="utf-8")
        (run.parent / "run-pending").mkdir()
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.root)], check=True,
                                capture_output=True, text=True)
        report = json.loads((self.root / "benchmark.json").read_text(encoding="utf-8"))
        self.assertEqual([r["run_number"] for r in report["runs"]], [1])
        self.assertNotIn("grading.json not found", result.stdout)

    def benchmark(self):
        return aggregate.generate_benchmark(self.root, "synthetic-fixture")

    def test_unmeasured_rates_are_not_valid_direct_comparisons(self):
        known = {"pass_rate": 1, "time_seconds": 5}
        for value in (None, False, True, "0", [], -1, 1.5):
            with self.subTest(value=value):
                bad = {"pass_rate": value, "time_seconds": 5}
                report = aggregate.aggregate_results({"a": [known, bad], "b": [known]})
                self.assertIsNone(report["a"]["pass_rate"]["mean"])
                self.assertIsNone(report["delta"]["pass_rate"])
                self.assertEqual(report["delta"]["time_seconds"], "+0.0")

    def test_unknown_pass_rate_does_not_lower_a_measured_mean(self):
        self.write_run()
        self.write_run(config="without_skill")
        partial = self.write_run(number=2, timing={"total_tokens": 7})
        path = partial / "grading.json"
        grading = json.loads(path.read_text(encoding="utf-8"))
        grading["expectations"] = [{"text": "Layout", "passed": True, "evidence": "retained"}]
        for summary in (None, {}, {"pass_rate": None}, {"pass_rate": False},
                        {"pass_rate": "1"}, {"pass_rate": 2}):
            with self.subTest(summary=summary):
                grading["summary"] = summary
                path.write_text(json.dumps(grading), encoding="utf-8")
                report = self.benchmark()
                run = next(r for r in report["runs"] if r["run_number"] == 2)
                self.assertIsNone(run["result"]["pass_rate"])
                self.assertIsNone(run["result"]["passed"])
                self.assertEqual(run["result"]["tokens"], 7)
                self.assertEqual(run["expectations"], grading["expectations"])
                stats = report["run_summary"]
                self.assertIsNone(stats["with_skill"]["pass_rate"]["mean"])
                self.assertIsNone(stats["delta"]["pass_rate"])
                self.assertIn("| Pass Rate | N/A |", aggregate.generate_markdown(report))

        grading["summary"] = {"pass_rate": 0, "passed": 0.0, "failed": False, "total": 1}
        path.write_text(json.dumps(grading), encoding="utf-8")
        result = next(r["result"] for r in self.benchmark()["runs"] if r["run_number"] == 2)
        self.assertEqual(result["passed"], 0)
        self.assertIsNone(result["failed"])

        grading["summary"] = {"pass_rate": 0, "passed": 0, "failed": 1, "total": 1}
        path.write_text(json.dumps(grading), encoding="utf-8")
        stats = self.benchmark()["run_summary"]
        self.assertEqual(stats["with_skill"]["pass_rate"]["mean"], 0.5)
        self.assertEqual(stats["delta"]["pass_rate"], "-0.50")

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_unknown_pass_rate_is_neutral_in_each_eval(self):
        def row(number, result):
            return {"eval_id": 1, "run_number": number,
                    "configuration": "with_skill", "result": result}

        known = row(1, {"pass_rate": 1, "passed": 1, "total": 1})
        unknown = self.render_viewer({"runs": [known, row(2, {"passed": 1})]})
        self.assertIn('class="">— (1/—)</td>', unknown)
        self.assertIn('<td>Avg</td><td class="">—</td>', unknown)
        zero = self.render_viewer({"runs": [known, row(2, {"pass_rate": 0, "passed": 0, "total": 1})]})
        self.assertIn('benchmark-delta-negative">0% (0/1)', zero)
        self.assertIn('<td>Avg</td><td class="">50%</td>', zero)

    def test_cli_requires_measured_durations_before_comparing_configurations(self):
        self.write_run(grading_timing={"total_duration_seconds": 8})
        self.write_run(number=2)
        self.write_run(config="without_skill", grading_timing={"total_duration_seconds": 6})
        subprocess.run([sys.executable, str(SCRIPT), str(self.root)], check=True,
                       capture_output=True, text=True)
        report = json.loads((self.root / "benchmark.json").read_text())
        times = [run["result"]["time_seconds"] for run in report["runs"]]
        self.assertEqual(times, [8, None, 6])
        summary = report["run_summary"]
        self.assertEqual(summary["with_skill"]["time_seconds"],
                         dict.fromkeys(("mean", "stddev", "min", "max")))
        self.assertIsNone(summary["delta"]["time_seconds"])
        self.assertIn("| Time | N/A | 6.0s ± 0.0s | N/A |", (self.root / "benchmark.md").read_text())

    def test_zero_duration_is_not_replaced_when_loading_sibling_tokens(self):
        self.write_run(legacy=True, grading_timing={"total_duration_seconds": 0},
                       timing={"total_duration_seconds": 99, "total_tokens": 8})
        result = self.benchmark()["runs"][0]["result"]
        self.assertEqual((result["time_seconds"], result["tokens"]), (0, 8))

    def test_unusable_durations_fall_back_independently(self):
        for number, bad in enumerate((False, -1, "2", float("nan"), None), 1):
            self.write_run(number=number, grading_timing={"total_duration_seconds": bad},
                           timing={"total_duration_seconds": 2.5})
        self.write_run(number=6, timing={"total_duration_seconds": "unavailable"})
        times = [run["result"]["time_seconds"] for run in self.benchmark()["runs"]]
        self.assertEqual(times, [2.5] * 5 + [None])

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_per_eval_duration_average_requires_every_run(self):
        runs = [{"eval_id": 1, "configuration": "with_skill", "run_number": i,
                 "result": {"time_seconds": value}} for i, value in enumerate((0, None), 1)]
        html = self.render_viewer({"runs": runs})
        self.assertIn("— (—/—)</td><td>0.0</td>", html)
        self.assertIn("— (—/—)</td><td>—</td>", html)
        self.assertIn('<td>Avg</td><td class="">—</td><td>—</td>', html)

    def test_sibling_tokens_are_read_with_nonzero_grading_duration(self):
        self.write_run(grading_timing={"total_duration_seconds": 12},
                       timing={"total_tokens": 123, "total_duration_seconds": 99})
        result = self.benchmark()["runs"][0]["result"]
        self.assertEqual(result["tokens"], 123)
        self.assertEqual(result["time_seconds"], 12)
        self.assertEqual(result["tool_calls"], 2)

    def test_grading_token_measurement_takes_precedence_including_zero(self):
        for tokens in (0, 17):
            with self.subTest(tokens=tokens):
                self.write_run(number=tokens + 1,
                               grading_timing={"total_tokens": tokens},
                               timing={"total_tokens": 123})
        values = [run["result"]["tokens"] for run in self.benchmark()["runs"]]
        self.assertEqual(values, [0, 17])

    def test_null_grading_tokens_fall_back_to_sibling_including_zero(self):
        self.write_run(grading_timing={"total_tokens": None},
                       timing={"total_tokens": 0})
        self.assertEqual(self.benchmark()["runs"][0]["result"]["tokens"], 0)

    def test_cli_validates_tokens_before_fallback_and_aggregation(self):
        self.write_run(grading_timing={"total_tokens": True},
                       timing={"total_tokens": 0, "total_duration_seconds": 2})
        self.write_run(number=2, grading_timing={"total_tokens": -1},
                       timing={"total_tokens": 12.0, "total_duration_seconds": 4})
        self.write_run(config="without_skill", grading_timing={"total_tokens": "pending"},
                       timing={"total_tokens": 2.5, "total_duration_seconds": 6})
        subprocess.run([sys.executable, str(SCRIPT), str(self.root)], check=True,
                       capture_output=True, text=True)
        report = json.loads((self.root / "benchmark.json").read_text(encoding="utf-8"))
        self.assertEqual([r["result"]["tokens"] for r in report["runs"]], [0, 12, None])
        stats = report["run_summary"]
        self.assertEqual(stats["with_skill"]["tokens"]["mean"], 6)
        self.assertIsNone(stats["without_skill"]["tokens"]["mean"])
        self.assertIsNone(stats["delta"]["tokens"])
        self.assertEqual(stats["delta"]["time_seconds"], "-3.0")
        self.assertIn("| Tokens | 6 ± 8 | N/A | N/A |",
                      (self.root / "benchmark.md").read_text(encoding="utf-8"))

    def test_direct_token_statistics_accept_only_viewer_safe_counts(self):
        for value in (False, True, -1, 1.5, "17", [], float("nan"), float("inf"), 2**53):
            with self.subTest(value=value):
                stats = aggregate.aggregate_results({"a": [{"tokens": value}],
                                                     "b": [{"tokens": 0}]})
                self.assertIsNone(stats["a"]["tokens"]["mean"])
                self.assertIsNone(stats["delta"]["tokens"])
        maximum = 2**53 - 1
        self.assertEqual(aggregate.aggregate_results({"a": [{"tokens": maximum}]})
                         ["a"]["tokens"]["max"], maximum)

    def test_output_characters_never_substitute_for_missing_tokens(self):
        self.write_run()
        self.write_run(number=2, timing={"total_tokens": None})
        self.write_run(number=3, timing={"total_duration_seconds": 4})
        self.assertEqual([run["result"]["tokens"] for run in self.benchmark()["runs"]],
                         [None, None, None])

    def test_malformed_timing_warns_and_leaves_tokens_unknown(self):
        run = self.write_run(grading_timing={"total_duration_seconds": 12})
        (run / "timing.json").write_text("{invalid", encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = self.benchmark()["runs"][0]["result"]
        self.assertIsNone(result["tokens"])
        self.assertEqual(result["time_seconds"], 12)
        self.assertIn("timing.json", output.getvalue())

    def test_legacy_layout_still_reads_tokens_and_duration(self):
        self.write_run(legacy=True, timing={"total_tokens": 23, "total_duration_seconds": 4})
        result = self.benchmark()["runs"][0]["result"]
        self.assertEqual(result["tokens"], 23)
        self.assertEqual(result["time_seconds"], 4)

    def test_cli_compares_current_skill_to_old_skill_even_when_old_sorts_first(self):
        self.write_run(grading_timing={"total_duration_seconds": 12, "total_tokens": 30})
        old = self.write_run(config="old_skill",
                             grading_timing={"total_duration_seconds": 9, "total_tokens": 50})
        grading = old / "grading.json"
        data = json.loads(grading.read_text(encoding="utf-8"))
        data["summary"].update(passed=0, failed=1, pass_rate=0.0)
        grading.write_text(json.dumps(data), encoding="utf-8")

        result = subprocess.run([sys.executable, str(SCRIPT), str(self.root)],
                                capture_output=True, text=True, check=True)
        report = json.loads((self.root / "benchmark.json").read_text(encoding="utf-8"))
        self.assertEqual([r["configuration"] for r in report["runs"]], ["with_skill", "old_skill"])
        self.assertEqual(list(report["run_summary"]), ["with_skill", "old_skill", "delta"])
        self.assertEqual(report["run_summary"]["delta"],
                         {"pass_rate": "+1.00", "time_seconds": "+3.0", "tokens": "-20"})
        self.assertIn("Delta:         +1.00", result.stdout)
        self.assertIn("| Metric | With Skill | Old Skill | Delta |",
                      (self.root / "benchmark.md").read_text(encoding="utf-8"))

    def test_first_eval_can_have_only_baseline_without_reversing_later_comparisons(self):
        self.write_run(config="without_skill", legacy=True, eval_id=1)
        self.write_run(config="with_skill", legacy=True, eval_id=2)
        self.write_run(config="without_skill", legacy=True, eval_id=2)
        report = self.benchmark()
        self.assertIsNone(report["metadata"]["runs_per_configuration"])
        self.assertEqual([(r["eval_id"], r["configuration"]) for r in report["runs"]],
                         [(2, "with_skill"), (1, "without_skill"), (2, "without_skill")])
        self.assertEqual(list(report["run_summary"]), ["with_skill", "without_skill", "delta"])

    def test_custom_and_multi_way_comparisons_keep_input_order(self):
        run = {"pass_rate": 1, "time_seconds": 0, "tokens": 2}
        for names in (("a", "with_skill"), ("old_skill", "control"),
                      ("old_skill", "with_skill", "other"), ("with_skill", "new_skill")):
            with self.subTest(names=names):
                results = {name: [run] for name in names}
                self.assertEqual(list(aggregate.aggregate_results(results)), [*names, "delta"])

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_generated_viewer_pairs_primary_rows_with_primary_summary(self):
        self.write_run(config="old_skill")
        self.write_run(config="with_skill")
        html = self.render_viewer(self.benchmark())
        self.assertIn("<th>Metric</th><th>With Skill</th><th>Old Skill</th><th>Delta</th>", html)
        self.assertIn('<tr class="benchmark-row-with"><td>With Skill</td>', html)
        self.assertIn('<tr class="benchmark-row-without"><td>Old Skill</td>', html)

    def test_complete_measurements_keep_stats_and_signed_string_delta(self):
        self.write_run(timing={"total_tokens": 0})
        self.write_run(number=2, timing={"total_tokens": 20})
        self.write_run(config="without_skill", timing={"total_tokens": 4})
        benchmark = self.benchmark()
        self.assertEqual(benchmark["run_summary"]["with_skill"]["tokens"],
                         {"mean": 10.0, "stddev": 14.1421, "min": 0, "max": 20})
        self.assertEqual(benchmark["run_summary"]["delta"]["tokens"], "+6")
        self.assertIn("| Tokens | 10 ± 14 | 4 ± 0 | +6 |",
                      aggregate.generate_markdown(benchmark))

    def test_incomplete_configuration_keeps_runs_but_has_unknown_token_stats(self):
        self.write_run(timing={"total_tokens": 20})
        self.write_run(number=2)
        self.write_run(config="without_skill", timing={"total_tokens": 0})
        benchmark = self.benchmark()
        self.assertEqual([run["result"]["tokens"] for run in benchmark["runs"]],
                         [20, None, 0])
        self.assertEqual(benchmark["run_summary"]["with_skill"]["tokens"],
                         dict.fromkeys(("mean", "stddev", "min", "max")))
        self.assertEqual(benchmark["run_summary"]["with_skill"]["pass_rate"]["mean"], 1)
        self.assertIsNone(benchmark["run_summary"]["delta"]["tokens"])
        markdown = aggregate.generate_markdown(benchmark)
        self.assertIn("| Tokens | N/A | 0 ± 0 | N/A |", markdown)
        self.assertIn("at least one loaded run", markdown)

    def test_empty_configuration_or_no_baseline_has_no_token_delta(self):
        (self.root / "eval-1/without_skill/run-1").mkdir(parents=True)
        self.write_run(timing={"total_tokens": 0})
        with contextlib.redirect_stdout(io.StringIO()):
            benchmark = self.benchmark()
        self.assertIsNone(benchmark["run_summary"]["without_skill"]["tokens"]["mean"])
        self.assertIsNone(benchmark["run_summary"]["delta"]["tokens"])
        for results in ({}, {"with_skill": [{"pass_rate": 1, "time_seconds": 1, "tokens": 0}]}):
            with self.subTest(results=results):
                self.assertIsNone(aggregate.aggregate_results(results)["delta"]["tokens"])

    def test_unpaired_pass_rate_and_time_have_no_delta(self):
        self.write_run(grading_timing={"total_duration_seconds": 12})
        for empty in (False, True):
            if empty:
                (self.root / "eval-1/without_skill/run-1").mkdir(parents=True)
            with self.subTest(empty=empty):
                result = subprocess.run([sys.executable, str(SCRIPT), str(self.root)],
                                        capture_output=True, text=True, check=True)
                report = json.loads((self.root / "benchmark.json").read_text(encoding="utf-8"))
                summary = report["run_summary"]
                self.assertEqual(summary["delta"], dict.fromkeys(("pass_rate", "time_seconds", "tokens")))
                if empty:
                    for stat in summary["without_skill"].values():
                        self.assertEqual(stat, dict.fromkeys(("mean", "stddev", "min", "max")))
                self.assertIn("Delta:         N/A", result.stdout)
                markdown = (self.root / "benchmark.md").read_text(encoding="utf-8")
                self.assertIn("| Pass Rate | 100% ± 0% | N/A | N/A |", markdown)
                self.assertIn("| Time | 12.0s ± 0.0s | N/A | N/A |", markdown)

    def test_zero_is_an_observed_baseline_and_real_deltas_keep_precision(self):
        primary = {"pass_rate": 1, "time_seconds": 12, "tokens": 0}
        zero = dict.fromkeys(primary, 0)
        self.assertEqual(aggregate.aggregate_results({"a": [primary], "b": [zero]})["delta"],
                         {"pass_rate": "+1.00", "time_seconds": "+12.0", "tokens": "+0"})
        for samples in ({}, {"a": [], "b": [primary]}, {"a": [primary], "b": [], "c": [zero]}):
            self.assertEqual(aggregate.aggregate_results(samples)["delta"],
                             dict.fromkeys(("pass_rate", "time_seconds", "tokens")))

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_viewer_omits_comparison_for_an_empty_baseline(self):
        self.write_run(grading_timing={"total_duration_seconds": 12})
        (self.root / "eval-1/without_skill/run-1").mkdir(parents=True)
        with contextlib.redirect_stdout(io.StringIO()):
            html = self.render_viewer(self.benchmark())
        self.assertIn('<strong>Pass Rate</strong></td><td>100% ± 0%</td><td>—</td><td class="">—</td>', html)
        self.assertIn('<strong>Time (s)</strong></td><td>12.0 ± 0.0</td><td>—</td><td class="">—</td>', html)

    def test_cli_emits_json_null_and_readable_markdown(self):
        self.write_run()
        completed = subprocess.run([sys.executable, str(SCRIPT), str(self.root)],
                                   capture_output=True, text=True, check=True)
        result = json.loads((self.root / "benchmark.json").read_text(encoding="utf-8"))
        self.assertIsNone(result["runs"][0]["result"]["tokens"])
        self.assertIn("| Tokens | N/A | N/A | N/A |",
                      (self.root / "benchmark.md").read_text(encoding="utf-8"))
        self.assertIn("Generated:", completed.stdout)

    def test_cli_reports_loaded_runs_per_eval_not_totals_or_run_numbers(self):
        for eval_id in (1, 2):
            for config in ("with_skill", "without_skill"):
                for number in (1, 4):
                    self.write_run(config=config, number=number, legacy=True, eval_id=eval_id)
        subprocess.run([sys.executable, str(SCRIPT), str(self.root)],
                       capture_output=True, text=True, check=True)
        report = json.loads((self.root / "benchmark.json").read_text(encoding="utf-8"))
        self.assertEqual(len(report["runs"]), 8)
        self.assertEqual(report["metadata"]["runs_per_configuration"], 2)
        self.assertIn("2 runs each per configuration",
                      (self.root / "benchmark.md").read_text(encoding="utf-8"))

    def test_count_ignores_skipped_grading_files(self):
        self.write_run()
        bad = self.write_run(number=2)
        (bad / "grading.json").write_text("{", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            report = self.benchmark()
        self.assertEqual(report["metadata"]["runs_per_configuration"], 1)
        self.assertIn("1 run each per configuration", aggregate.generate_markdown(report))

    def test_missing_eval_config_pair_is_not_a_uniform_sample(self):
        self.write_run()
        self.write_run(config="without_skill", eval_id=2)
        report = self.benchmark()
        self.assertIsNone(report["metadata"]["runs_per_configuration"])
        self.assertIn("run counts vary; 2 loaded in total", aggregate.generate_markdown(report))

    def test_uneven_and_empty_samples_have_no_common_count(self):
        with contextlib.redirect_stdout(io.StringIO()):
            empty = self.benchmark()
        self.assertIsNone(empty["metadata"]["runs_per_configuration"])
        self.assertIn("no loaded runs", aggregate.generate_markdown(empty))

        self.write_run()
        self.write_run(number=2)
        self.write_run(config="without_skill")
        report = self.benchmark()
        self.assertIsNone(report["metadata"]["runs_per_configuration"])
        self.assertIn("run counts vary; 3 loaded in total", aggregate.generate_markdown(report))

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_partial_grade_summary_preserves_measured_zeroes(self):
        source = VIEWER.read_text(encoding="utf-8")
        renderer = source.split("    // ---- Grades ----", 1)[1].split("    function toggleGrades", 1)[0]
        program = (
            "const els = {}; const document = {getElementById: id => els[id] ||= "
            "{style:{},classList:{remove(){}},setAttribute(){}}};\n"
            "const escapeHtml = String;\n" + renderer +
            "\nconst expectations = [{text: 'Count', passed: true, evidence: 'retained'}];\n"
            "for (const summary of [undefined, {passed: 0, failed: 1, total: 1, pass_rate: 0},"
            " {passed: 1, failed: null, pass_rate: 1}, {passed: -1, failed: true, total: 2.5, pass_rate: 2}]) {"
            "renderGrades({grading: {expectations, summary}});"
            "console.log(els['grades-content'].innerHTML);}"
        )
        output = subprocess.run(["node", "-e", program], capture_output=True, text=True, check=True).stdout
        missing, zero, partial, invalid = output.splitlines()
        for html in (missing, invalid):
            self.assertIn("— passed, — failed of —", html)
            self.assertNotIn("grade-fail", html)
            self.assertNotIn("grade-pass", html)
        self.assertIn('grade-fail">0%', zero)
        self.assertIn("0 passed, 1 failed of 1", zero)
        self.assertIn('grade-pass">100%', partial)
        self.assertIn("1 passed, — failed of —", partial)
        self.assertEqual(output.count("retained"), 4)

    def render_viewer(self, benchmark):
        # Run the actual renderer with a minimal DOM; no browser or network required.
        source = VIEWER.read_text(encoding="utf-8")
        renderer = source.split("    // ---- Benchmark rendering ----", 1)[1]
        renderer = renderer.split("    // ---- Start ----", 1)[0]
        program = (
            "const elements = {};\n"
            "const document = {getElementById: id => elements[id] ||= {style: {}}};\n"
            "const escapeHtml = value => String(value).replace(/&/g, '&amp;')"
            ".replace(/</g, '&lt;').replace(/>/g, '&gt;');\n"
            f"const EMBEDDED_DATA = {{benchmark: {json.dumps(benchmark)}}};\n"
            + renderer + "\nrenderBenchmark();\nconsole.log(elements['benchmark-content'].innerHTML);\n"
        )
        completed = subprocess.run(["node", "-e", program], capture_output=True,
                                   text=True, check=True)
        return completed.stdout

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_unknown_verdict_is_neutral_in_outputs_and_benchmark(self):
        expectations = [
            {"text": "Absent", "evidence": "pending"},
            {"text": "Unset", "passed": None},
            {"text": "String", "passed": "false"},
            {"text": "Number", "passed": 1},
            {"text": "Valid", "passed": True},
            {"text": "Failed", "passed": False},
        ]
        run = {"eval_id": 1, "configuration": "with_skill", "run_number": 4,
               "result": {}, "expectations": expectations}
        report = self.render_viewer({"runs": [run]})
        for name in ("Absent", "Unset", "String", "Number"):
            row = report.split("<td>" + name + "</td>", 1)[1].split("</tr>", 1)[0]
            self.assertIn("Run 4: Not graded", row)
            self.assertIn(">—</span>", row)
            self.assertNotIn("benchmark-delta-", row)
        self.assertIn("Not graded: pending", report)
        self.assertEqual(report.count(">✓</span>"), 1)
        self.assertEqual(report.count(">✗</span>"), 1)

        source = VIEWER.read_text(encoding="utf-8")
        renderer = source.split("    // ---- Grades ----", 1)[1].split("    function toggleGrades", 1)[0]
        program = (
            "const els = {}; const document = {getElementById: id => els[id] ||= "
            "{style:{},classList:{remove(){}},setAttribute(){}}};\n"
            "const escapeHtml = String;\n"
            + renderer + "\nrenderGrades(" + json.dumps({"grading": {"expectations": expectations}}) + ");\n"
            "console.log(els['grades-content'].innerHTML);"
        )
        output = subprocess.run(["node", "-e", program], capture_output=True,
                                text=True, check=True).stdout
        self.assertEqual(output.count('assertion-status unknown">—'), 4)
        self.assertIn("Not graded: Absent", output)
        self.assertIn("pending", output)
        self.assertIn('assertion-status pass">✓', output)
        self.assertIn('assertion-status fail">✗', output)

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_breakdown_escapes_custom_configuration_names(self):
        html = self.render_viewer({"runs": [
            {"eval_id": 1, "configuration": "a<b>&c", "run_number": 1, "result": {"pass_rate": 1}},
        ]})
        self.assertEqual(html.count("<td>A&lt;B&gt;&amp;C</td>"), 2)
        self.assertNotIn("<B>", html)

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_recovered_execution_errors_are_not_crashes(self):
        def run(number, **metrics):
            return {"eval_id": 1, "configuration": "with_skill", "run_number": number,
                    "result": {"pass_rate": 1, "passed": 1, "total": 1, **metrics}}

        runs = [run(1, errors=2), run(2, errors=0), run(3), run(4, errors=None)]
        html = self.render_viewer({"runs": runs})
        self.assertNotIn("Crashes During Execution", html)
        self.assertIn("<th>Execution Errors</th>", html)
        for number, expected in enumerate(("2", "0", "—", "—"), start=1):
            row = html.split(f"<td>With Skill</td><td>{number}</td>", 1)[1].split("</tr>", 1)[0]
            self.assertIn(f"100% (1/1)</td><td>{expected}</td>", row)
        self.assertNotIn("<th>Execution Errors</th>", self.render_viewer({"runs": runs[1:]}))

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_viewer_renders_unknown_and_measured_zero_tokens(self):
        self.write_run()
        self.write_run(config="without_skill", timing={"total_tokens": 0})
        benchmark = self.benchmark()
        html = self.render_viewer(benchmark)
        self.assertIn("<strong>Tokens</strong></td><td>—</td><td>0.0 ± 0.0</td>", html)

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_run_notes_keep_eval_config_and_run_separate_from_analysis(self):
        first = self.write_run(number=4)
        second = self.write_run(config="without_skill", number=4)
        self.write_run(eval_id=2)
        for run, notes in (
            (first, {"uncertainties": ["Dates may be stale"], "needs_review": ["Check totals"]}),
            (second, {"workarounds": ["Used plain text"], "needs_review": ["Check totals"]}),
        ):
            grading = run / "grading.json"
            data = json.loads(grading.read_text(encoding="utf-8"))
            data["user_notes_summary"] = notes
            grading.write_text(json.dumps(data), encoding="utf-8")

        report = self.benchmark()
        html = self.render_viewer(report)
        self.assertNotIn("Analysis Notes", html)
        self.assertEqual(html.count("<h5>Run Notes</h5>"), 1)
        first_eval, second_eval = html.split(">Eval 2</h4>", 1)
        self.assertNotIn("Run Notes", second_eval)
        self.assertIn("<strong>With Skill · Run 4:</strong> Dates may be stale", first_eval)
        self.assertIn("<strong>With Skill · Run 4:</strong> Check totals", first_eval)
        self.assertIn("<strong>Without Skill · Run 4:</strong> Check totals", first_eval)
        self.assertIn("<strong>Without Skill · Run 4:</strong> Used plain text", first_eval)
        self.assertEqual(first_eval.count("Check totals"), 2)

        report["notes"] = ["Analyst conclusion"]
        html = self.render_viewer(report)
        self.assertEqual(html.count("Check totals"), 2)
        self.assertIn("<h3>Analysis Notes</h3><ul><li>Analyst conclusion</li>", html)

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_missing_and_blank_run_notes_do_not_add_empty_sections(self):
        self.write_run()
        report = self.benchmark()
        run = report["runs"][0]
        run.pop("notes")
        original = self.render_viewer(report)
        self.assertNotIn("Run Notes", original)
        for notes in (None, [], ["", "   "], [None, 0], "not a list"):
            with self.subTest(notes=notes):
                run["notes"] = notes
                self.assertEqual(self.render_viewer(report), original)

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_repeated_assertions_preserve_each_grade_inside_its_run(self):
        def run(config, number, expectations):
            return {"eval_id": 1, "configuration": config, "run_number": number,
                    "result": {}, "expectations": expectations}

        valid = {"text": "Layout", "passed": True, "evidence": "left"}
        failed = {"text": "Layout", "passed": False, "evidence": 'right "margin"'}
        other = {"text": "Title", "passed": True, "evidence": "heading"}
        html = self.render_viewer({"runs": [
            run("with_skill", 1, [valid, other, failed]),
            run("with_skill", 3, [other]),
            run("without_skill", 2, [failed, valid]),
            run("without_skill", 4, [valid]),
        ]})
        self.assertEqual(html.count("<td>Layout</td>"), 1)
        row = html.split("<td>Layout</td>", 1)[1].split("</tr>", 1)[0]
        first, second = row.split("</td><td>")
        self.assertIn('Run 1 (1/2): left">✓', first)
        self.assertIn('Run 1 (2/2): right &quot;margin&quot;">✗', first)
        self.assertIn('Run 3: No result for this assertion">—', first)
        self.assertIn('Run 2 (1/2): right &quot;margin&quot;">✗', second)
        self.assertIn('Run 2 (2/2): left">✓', second)
        self.assertIn('Run 4: left">✓', second)
        self.assertNotIn("heading", row)
        self.assertEqual(row.count("]</span>"), 2)

        # A missing verdict is a real occurrence, not a failed or absent assertion.
        pending = {"text": "Layout", "evidence": 'waiting "review"'}
        mixed = self.render_viewer({"runs": [run("with_skill", 2, [valid, pending, failed])]})
        self.assertIn('Run 2 (1/3): left">✓', mixed)
        self.assertIn('Run 2 (2/3): Not graded: waiting &quot;review&quot;">—', mixed)
        self.assertIn('Run 2 (3/3): right &quot;margin&quot;">✗', mixed)

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_breakdown_preserves_token_measurements_without_partial_means(self):
        self.write_run(number=1, grading_timing={"total_tokens": 17, "total_duration_seconds": 2})
        self.write_run(number=3)
        self.write_run(config="without_skill", number=1, timing={"total_tokens": 0})
        self.write_run(config="without_skill", number=2, timing={"total_tokens": 9})
        self.write_run(eval_id=2)

        html = self.render_viewer(self.benchmark())
        summary, first, second = html.split("<h4 ")
        self.assertIn("<strong>Tokens</strong></td><td>—</td>", summary)
        self.assertIn("<th>Time (s)</th><th>Tokens</th>", first)
        self.assertIn("<td>With Skill</td><td>1</td>", first)

        def row(config, run):
            return first.split(f"<td>{config}</td><td>{run}</td>", 1)[1].split("</tr>", 1)[0]

        self.assertTrue(row("With Skill", 1).endswith("<td>17</td>"))
        self.assertTrue(row("With Skill", 3).endswith("<td>—</td>"))
        self.assertTrue(row("With Skill", "Avg").endswith("<td>—</td>"))
        self.assertTrue(row("Without Skill", 1).endswith("<td>0</td>"))
        self.assertTrue(row("Without Skill", "Avg").endswith("<td>4.5</td>"))
        self.assertNotIn("<th>Tokens</th>", second)

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_assertions_keep_slots_for_loaded_runs_without_results(self):
        def run(config, number, expectations):
            return {"eval_id": 1, "configuration": config, "run_number": number,
                    "result": {}, "expectations": expectations}

        runs = [
            run("with_skill", 1, [{"text": "Layout", "passed": True, "evidence": "ok"}]),
            run("with_skill", 2, []),
            run("with_skill", 4, [{"text": "Layout", "passed": False, "evidence": "bad"}]),
            run("without_skill", 1, []),
        ]
        html = self.render_viewer({"runs": runs})
        row = html.split("<td>Layout</td>", 1)[1].split("</tr>", 1)[0]
        first, second = row.split("</td><td>")
        self.assertRegex(first, r'Run 1: ok">✓.*Run 2: No result for this assertion">—.*Run 4: bad">✗')
        self.assertNotIn("Run 3:", first)
        self.assertIn('Run 1: No result for this assertion">—', second)
        self.assertNotIn("benchmark-delta-", second)

        # Do not invent an assertion table when no run supplies any assertions.
        self.assertNotIn("<th>Assertion</th>", self.render_viewer({"runs": [runs[1], runs[3]]}))


if __name__ == "__main__":
    unittest.main()
