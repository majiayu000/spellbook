"""Keep literal report evidence intact in Markdown tables."""

import shutil
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/review-agent-harness/scripts"
sys.path.insert(0, str(SCRIPTS))

from render_report import _render_markdown

SUMMARY = "path\\|result\r\nsecond\rtail\nend"
MARKDOWN = r"path\\\|result second tail end"
PLAIN = r"path\|result second tail end"


def report():
    return _render_markdown({
        "scope": {},
        "dimensions": [{"id": "task-contract", "score": 0, "summary": SUMMARY}],
        "checks": [{"id": "goal-understanding", "summary": SUMMARY}],
        "verification_runs": [{"id": "check", "summary": SUMMARY}],
        "findings": [{
            "id": "fixture",
            "evidence_refs": [{"kind": "file", "locator": r"folder\artifact.txt"}],
        }],
        "priority_moves": [],
        "evidence_boundary": {},
    })


class ReviewReportCellTests(unittest.TestCase):
    def test_literal_backslash_and_every_line_ending_are_preserved_in_tables(self):
        markdown = report()
        self.assertEqual(markdown.count(MARKDOWN), 3)
        self.assertNotIn("\r", markdown)
        self.assertIn(r"`file:folder\artifact.txt`", markdown)

    @unittest.skipUnless(shutil.which("pandoc"), "optional GFM renderer unavailable")
    def test_gfm_rendered_table_preserves_evidence_text(self):
        result = subprocess.run(
            ["pandoc", "-f", "gfm", "-t", "plain", "--wrap=none"],
            input=report(), text=True, capture_output=True, check=True, timeout=10,
        )
        self.assertEqual(result.stdout.count(PLAIN), 3)
        self.assertIn(r"file:folder\artifact.txt", result.stdout)


if __name__ == "__main__":
    unittest.main()
