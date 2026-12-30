"""Exercise the optimization report CLI without running an evaluation model."""

import json
import subprocess
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/generate_report.py"


class OptimizationReportTests(unittest.TestCase):
    def render(self, row, **metadata):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "-"],
            input=json.dumps({"history": [{"iteration": 1, **row}], **metadata}),
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_named_input_survives_aliased_output(self):
        from tempfile import TemporaryDirectory

        raw = json.dumps({"history": [{"iteration": 1}]}).encode("utf-8")
        with TemporaryDirectory() as root:
            source = Path(root) / "loop.json"
            source.write_bytes(raw)
            alias = source.with_name("alias.json")
            targets = [str(source), f"{source.parent}/./{source.name}"]
            try:
                alias.hardlink_to(source)
            except OSError:
                pass  # Some filesystems do not support hard links.
            else:
                targets.append(str(alias))

            for target in targets:
                with self.subTest(target=target):
                    source.write_bytes(raw)
                    result = subprocess.run(
                        [sys.executable, str(SCRIPT), str(source), "-o", target],
                        capture_output=True, text=True, timeout=15,
                    )
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn("must not overwrite input JSON", result.stderr)
                    self.assertEqual(source.read_bytes(), raw)

            output = source.with_suffix(".html")
            source.write_bytes(raw)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), "-o", str(output)],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output.read_bytes().startswith(b"<!DOCTYPE html>"))
            self.assertEqual(source.read_bytes(), raw)

    def test_live_summary_tracks_the_highlighted_attempt(self):
        from runpy import run_path

        render = run_path(str(SCRIPT))["generate_html"]
        for holdout, scores, winner, expected in (
            (True, (1, 0), 1, "1/1 (test)"),
            (True, (0, 0), 1, "0/1 (test)"),
            (True, (0, 1, 0), 2, "1/1 (test)"),
            (False, (1, 0), 1, "1/2 (train)"),
            (False, (0, 1), 2, "1/2 (train)"),
        ):
            with self.subTest(holdout=holdout, scores=scores):
                rows = []
                for index, score in enumerate(scores):
                    train = index if holdout else score
                    rows.append({
                        "iteration": index + 1,
                        "description": f"try {index + 1} & more",
                        "train_passed": train, "train_total": 2,
                        "train_results": [
                            {"query": f"train {i}", "runs": 1, "triggers": int(i < train),
                             "pass": i < train} for i in range(2)
                        ],
                        "test_passed": score if holdout else None,
                        "test_total": 1 if holdout else None,
                        "test_results": [{"query": "held", "pass": bool(score),
                                          "triggers": score, "runs": 1}] if holdout else None,
                    })
                data = {"history": rows, "best_description": rows[-1]["description"],
                        "best_score": "in progress"}
                report = render(data, auto_refresh=True)
                self.assertIn(f"<strong>Best:</strong> try {winner} &amp; more</p>", report)
                self.assertIn(f"<strong>Best Score:</strong> in progress: {expected}</p>", report)
                self.assertRegex(report, rf'<tr class="best-row">\s*<td>{winner}</td>')
                self.assertEqual(report.count('<tr class="best-row">'), 1)
                self.assertIn(f'<td class="description">try {len(rows)} &amp; more</td>', report)
                self.assertIn('http-equiv="refresh"', report)

    def test_preserve_supplied_summary_outside_live_progress(self):
        from runpy import run_path

        render = run_path(str(SCRIPT))["generate_html"]
        row = {"iteration": 1, "description": "candidate", "train_passed": 1,
               "train_total": 1, "train_results": [{"query": "q", "runs": 1, "triggers": 1}]}
        for refresh, score in ((False, "in progress"), (False, "1/1"), (True, "1/1")):
            with self.subTest(refresh=refresh, score=score):
                report = render({"history": [row], "best_description": "supplied",
                                 "best_score": score}, auto_refresh=refresh)
                self.assertIn("<strong>Best:</strong> supplied</p>", report)
                self.assertIn(f"<strong>Best Score:</strong> {score} (train)</p>", report)

    def test_disabled_holdout_keeps_training_score(self):
        row = {
            "train_passed": 1,
            "train_results": [
                {"query": "skip", "should_trigger": False, "pass": True, "triggers": 0, "runs": 3},
            ],
            "test_passed": None,
            "test_results": None,
        }
        report = self.render(row, holdout=0, test_size=0, best_score="1/1", best_test_score=None)
        self.assertIn("1/1 (train)", report)
        self.assertIn('class="score score-good">3/3</span>', report)
        self.assertIn("<td>N/A</td>", report)
        self.assertNotIn("0/0", report)

    def test_legacy_and_empty_test_lists_have_no_test_score(self):
        for fields in ({}, {"test_results": []}):
            with self.subTest(fields=fields):
                report = self.render({"results": [{"query": "train", "runs": 1, "triggers": 1}], **fields})
                self.assertIn("<td>N/A</td>", report)
                self.assertNotIn("0/0", report)

    def test_real_zero_on_held_out_queries_is_still_a_failure(self):
        row = {
            "train_results": [{"query": "train", "pass": True, "triggers": 3, "runs": 3}],
            "test_passed": 0,
            "test_results": [{"query": "held out", "pass": False, "triggers": 0, "runs": 3}],
        }
        report = self.render(row, best_score="0/1", best_test_score="0/1")
        self.assertIn("0/1 (test)", report)
        self.assertIn('class="score score-bad">0/3</span>', report)
        self.assertNotIn("<td>N/A</td>", report)

    def test_untrusted_summary_and_iteration_are_literal_html_text(self):
        from html import escape
        from html.parser import HTMLParser

        class MarkerParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.markers = []

            def handle_starttag(self, tag, attrs):
                if ("data-fixture", "report-value") in attrs:
                    self.markers.append(tag)

        marker = '<em data-fixture="report-value">A & B</em>'
        for field in ("best_score", "iterations_run", "train_size", "test_size", "iteration"):
            with self.subTest(field=field):
                row = {field: marker} if field == "iteration" else {}
                metadata = {} if row else {field: marker}
                report = self.render(row, **metadata)
                parser = MarkerParser()
                parser.feed(report)
                self.assertEqual(parser.markers, [])
                self.assertIn(escape(marker), report)
                self.assertNotIn(marker, report)
