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

    def benchmark(self):
        return aggregate.generate_benchmark(self.root, "synthetic-fixture")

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
            "const escapeHtml = value => String(value);\n"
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
    def test_viewer_renders_unknown_and_measured_zero_tokens(self):
        self.write_run()
        self.write_run(config="without_skill", timing={"total_tokens": 0})
        benchmark = self.benchmark()
        html = self.render_viewer(benchmark)
        self.assertIn("<strong>Tokens</strong></td><td>—</td><td>0.0 ± 0.0</td>", html)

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
