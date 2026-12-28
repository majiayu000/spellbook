"""Release note extraction need not hold lines from unrelated sections."""
import importlib.util
import tracemalloc
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("release_notes_storage", Path(__file__).resolve().parents[1] / "scripts/release_notes.py")
notes = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(notes)


class ReleaseNotesStorageTests(unittest.TestCase):
    def test_long_unrelated_sections(self):
        text = "## [0.2.0] - 2026-12-07\nShort release.\n## [0.1.0] - 2026-09-27\n" + ("ordinary historical note " * 5 + "\n") * 32000
        tracemalloc.start()
        try:
            actual = notes.changelog_section(text, "0.2.0")
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertEqual(actual, "Short release.\n")
        print(f"release note extraction peak={peak}")
        self.assertLess(peak, 1_000_000)

    def test_all_python_line_boundaries_and_fenced_headings(self):
        for sep in ("\n", "\r\n", "\r", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"):
            text = sep.join(["## [0.2.0] - 2026-12-07", "alpha", "```", "## [0.1.0] - 2026-01-01", "```", "omega", "## [0.1.0] - 2026-01-01", "old", ""])
            self.assertEqual(notes.changelog_section(text, "0.2.0"), "alpha\n```\n## [0.1.0] - 2026-01-01\n```\nomega\n")
