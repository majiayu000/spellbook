import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills"
                      / "skill-ecosystem-doctor" / "scripts"))
import ecosystem_split as split


class SplitCommentTests(unittest.TestCase):
    def plan(self, text):
        with TemporaryDirectory() as directory:
            registry = Path(directory)
            source = registry / "skills" / "sample" / "SKILL.md"
            source.parent.mkdir(parents=True)
            source.write_text(text, encoding="utf-8")
            move = {
                "start": "## Details", "end": "## Verify",
                "reference": "references/details.md",
                "title": "Details", "intro": "Read on demand.",
                "replacement": "See references/details.md",
            }
            _, updates = split.build_split_plan(
                registry, {"splits": {"sample": [move]}}
            )
            self.assertEqual(source.read_text(encoding="utf-8"), text)
            self.assertFalse((source.parent / move["reference"]).exists())
            return updates[source], updates[source.parent / move["reference"]]

    def test_comment_heading_examples_do_not_select_boundaries(self):
        for indent in ("", "   "):
            with self.subTest(indent=indent):
                comment = (
                    indent + "<!-- archived headings\n"
                    "## Details\n"
                    "## Verify\n"
                    "-->\n"
                )
                before = "# Sample\n\n" + comment + "\n"
                section = "## Details\nreal detail\n" + comment + "more detail\n"
                after = "## Verify\nreal check\n"
                source, reference = self.plan(before + section + after)
                self.assertEqual(
                    source, before + "See references/details.md\n" + after
                )
                self.assertEqual(
                    reference, "# Details\n\nRead on demand.\n\n" + section
                )

    def test_fences_and_comments_do_not_change_each_others_state(self):
        before = (
            "# Sample\n\n"
            "<!-- archived code fence\n"
            "```markdown\n"
            "-->\n"
            "<!-- one-line note -->\n"
            "~~~markdown\n"
            "<!-- literal comment opener\n"
            "## Details\n"
            "~~~\n\n"
        )
        section = (
            "## Details\nreal detail\n"
            "<!-- archived fence\n"
            "~~~\n"
            "## Verify\n"
            "-->\n"
            "more detail\n"
        )
        after = "## Verify\nreal check\n"
        source, reference = self.plan(before + section + after)
        self.assertEqual(source, before + "See references/details.md\n" + after)
        self.assertEqual(
            reference, "# Details\n\nRead on demand.\n\n" + section
        )

    def test_heading_only_inside_comment_is_missing(self):
        with self.assertRaisesRegex(split.SplitError, "start heading not found"):
            self.plan("# Sample\n\n<!--\n## Details\n-->\n## Verify\n")

    def test_end_only_inside_comment_is_missing(self):
        with self.assertRaisesRegex(split.SplitError, "end heading not found"):
            self.plan("# Sample\n## Details\n<!--\n## Verify\n-->\n")


if __name__ == "__main__":
    unittest.main()
