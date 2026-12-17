"""Exercise the static review CLI with synthetic files, without a server or browser."""

import json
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

    def test_repeated_run_does_not_inherit_metadata_above_workspace(self):
        self.add_run("run-2")
        self.metadata(self.workspace.parent, eval_id=9, prompt="Other iteration")
        [record] = self.review_runs()
        self.assertIsNone(record["eval_id"])
        self.assertEqual(record["prompt"], "(No prompt found)")


if __name__ == "__main__":
    unittest.main()
