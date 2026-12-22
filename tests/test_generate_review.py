"""Exercise the static review CLI with synthetic files, without a server or browser."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/eval-viewer/generate_review.py"


class StaticReviewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name) / "iteration-1"

    def add_run(self, relative):
        run = self.workspace / relative
        (run / "outputs").mkdir(parents=True)
        (run / "outputs/result.txt").write_text(relative, encoding="utf-8")
        return run

    def metadata(self, folder, **fields):
        (folder / "eval_metadata.json").write_text(json.dumps(fields), encoding="utf-8")

    def review_runs(self):
        output = self.workspace / "review.html"
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.workspace), "--static", str(output)],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = output.read_text(encoding="utf-8").split("const EMBEDDED_DATA = ", 1)[1]
        data, _ = json.JSONDecoder().raw_decode(payload)
        return data["runs"]

    def test_repeated_runs_inherit_case_metadata_in_both_layouts(self):
        for prefix in ("", "runs/"):
            run = self.add_run(f"{prefix}eval-summary/with_skill/run-1")
            self.metadata(run.parent.parent, eval_id=0, prompt="Summarize")
        runs = self.review_runs()
        self.assertEqual([(r["eval_id"], r["prompt"]) for r in runs], [(0, "Summarize")] * 2)
        self.assertEqual([r["id"] for r in runs],
                         ["eval-summary-with_skill-run-1", "runs-eval-summary-with_skill-run-1"])

    def test_badge_configuration_comes_from_the_directory_not_the_case_name(self):
        cases = {
            "eval-with_skill/without_skill": "without_skill",
            "runs/eval-old_skill/new_skill/run-10": "new_skill",
            "eval-without_skill/with_skill/run-1": "with_skill",
            "eval-new_skill/old_skill": "old_skill",
            "eval-with_skill/control-with_skill/run-2": None,
            "run-3": None,
        }
        for path in cases:
            self.add_run(path)
        runs = self.review_runs()
        self.assertEqual({r["id"]: r["configuration"] for r in runs},
                         {path.replace("/", "-"): config for path, config in cases.items()})

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_badge_does_not_invert_baseline_or_label_a_custom_config(self):
        self.add_run("eval-with_skill/without_skill")
        self.add_run("eval-old_skill/new_skill/run-10")
        self.add_run("eval-with_skill/control-with_skill/run-2")
        runs = self.review_runs()
        source = SCRIPT.with_name("viewer.html").read_text(encoding="utf-8")
        badge = source.split("      // Config badge", 1)[1].split("      // Outputs", 1)[0]
        program = (
            "const element = {style: {}};\n"
            "const document = {getElementById: () => element};\n"
            f"const runs = {json.dumps(runs)};\n"
            "const result = {};\nfor (const run of runs) {\n"
            + badge +
            "result[run.id] = badge.style.display === 'none' ? null : [badge.textContent, badge.className];\n"
            "}\nconsole.log(JSON.stringify(result));\n"
        )
        output = subprocess.run(["node", "-e", program], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(output.stdout), {
            "eval-with_skill-without_skill": ["without skill", "config-badge config-baseline"],
            "eval-old_skill-new_skill-run-10": ["new skill", "config-badge config-primary"],
            "eval-with_skill-control-with_skill-run-2": None,
        })

    def test_numbered_outputs_never_borrow_the_configuration_grade(self):
        for prefix in ("", "runs/"):
            rel = f"{prefix}eval-summary/with_skill"
            graded = self.add_run(f"{rel}/run-1")
            self.metadata(graded.parent.parent, eval_id=0, prompt="Summarize")
            (graded.parent / "grading.json").write_text(
                '{"summary":{"pass_rate":1}}', encoding="utf-8"
            )
            (graded / "grading.json").write_text(
                '{"summary":{"pass_rate":0}}', encoding="utf-8"
            )
            self.add_run(f"{rel}/run-2")
            broken = self.add_run(f"{rel}/run-10")
            (broken / "grading.json").write_text("{", encoding="utf-8")
        records = self.review_runs()
        self.assertEqual(len(records), 6)
        for record in records:
            with self.subTest(run=record["id"]):
                self.assertEqual((record["eval_id"], record["prompt"]), (0, "Summarize"))
                self.assertTrue(record["outputs"])
                if record["id"].endswith("-run-1"):
                    self.assertEqual(record["grading"], {"summary": {"pass_rate": 0}})
                else:
                    self.assertIsNone(record["grading"])

    def test_unnumbered_legacy_output_can_still_use_parent_grade(self):
        run = self.add_run("eval-summary/with_skill")
        (run.parent / "grading.json").write_text(
            '{"summary":{"pass_rate":1}}', encoding="utf-8"
        )
        [record] = self.review_runs()
        self.assertEqual(record["grading"], {"summary": {"pass_rate": 1}})

    def test_nearest_metadata_wins_per_field(self):
        run = self.add_run("eval-3/with_skill/run-1")
        self.metadata(run.parent.parent, eval_id=3, prompt="Shared")
        self.metadata(run.parent, eval_id=0, prompt="Config")
        self.metadata(run, prompt="Local")
        [record] = self.review_runs()
        self.assertEqual((record["eval_id"], record["prompt"]), (0, "Local"))

    def test_unidentified_runs_sort_last_without_losing_outputs_or_transcripts(self):
        unknown = self.add_run("a/without_skill")
        (unknown / "transcript.md").write_text("## Eval Prompt\n\nFallback\n", encoding="utf-8")
        self.add_run("b/without_skill")
        for name, number in (("c", 10), ("d", 2), ("e", 0)):
            run = self.add_run(f"{name}/with_skill")
            self.metadata(run.parent, eval_id=number, prompt=name)
        runs = self.review_runs()
        self.assertEqual([r["eval_id"] for r in runs], [0, 2, 10, None, None])
        self.assertEqual([r["prompt"] for r in runs[-2:]], ["Fallback", "(No prompt found)"])
        self.assertEqual(runs[-2]["outputs"][0]["content"], "a/without_skill")

    def test_static_review_rejects_flattened_id_collisions_before_writing(self):
        self.add_run("eval/monthly-summary/with_skill")
        self.add_run("eval-monthly/summary/with_skill")
        output = self.workspace / "review.html"
        feedback = self.workspace / "feedback.json"
        output.write_text("last good review", encoding="utf-8")
        feedback.write_text('{"reviews":[]}', encoding="utf-8")

        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.workspace), "--static", str(output)],
            capture_output=True, text=True, timeout=15,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn("eval-monthly-summary-with_skill", result.stderr)
        self.assertIn("eval/monthly-summary/with_skill", result.stderr)
        self.assertIn("eval-monthly/summary/with_skill", result.stderr)
        self.assertEqual(output.read_text(encoding="utf-8"), "last good review")
        self.assertEqual(feedback.read_text(encoding="utf-8"), '{"reviews":[]}')

    def test_previous_workspace_cannot_attach_ambiguous_outputs(self):
        self.add_run("eval-a/with_skill")
        previous = self.workspace.parent / "iteration-0"
        for path in ("eval-a/with_skill", "eval/a-with_skill"):
            (previous / path / "outputs").mkdir(parents=True)
        output = self.workspace / "review.html"
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.workspace),
             "--previous-workspace", str(previous), "--static", str(output)],
            capture_output=True, text=True, timeout=15,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn("Previous workspace", result.stderr)
        self.assertIn("eval-a-with_skill", result.stderr)
        self.assertFalse(output.exists())

    def test_refresh_reports_new_collisions_instead_of_serving_mixed_feedback(self):
        from runpy import run_path
        from types import SimpleNamespace
        from unittest.mock import Mock

        self.add_run("eval-a/with_skill")
        [run] = self.review_runs()
        self.assertEqual(run["id"], "eval-a-with_skill")
        self.add_run("eval/a-with_skill")
        handler = SimpleNamespace(path="/", workspace=self.workspace,
                                  benchmark_path=None, skill_name="test", previous={},
                                  send_error=Mock(), send_response=Mock())
        run_path(str(SCRIPT))["ReviewHandler"].do_GET(handler)
        handler.send_error.assert_called_once()
        self.assertEqual(handler.send_error.call_args.args[0], 409)
        self.assertIn("eval-a-with_skill", handler.send_error.call_args.kwargs["explain"])
        handler.send_response.assert_not_called()

    def test_repeated_run_does_not_inherit_metadata_above_workspace(self):
        self.add_run("run-2")
        self.metadata(self.workspace.parent, eval_id=9, prompt="Other iteration")
        [record] = self.review_runs()
        self.assertIsNone(record["eval_id"])
        self.assertEqual(record["prompt"], "(No prompt found)")


if __name__ == "__main__":
    unittest.main()
