"""The trigger evaluator must see the same YAML text as the skill runtime."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch


UTILS = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/utils.py"
spec = importlib.util.spec_from_file_location("skill_creator_utils", UTILS)
utils = importlib.util.module_from_spec(spec)
spec.loader.exec_module(utils)


class SkillDescriptionYamlTests(unittest.TestCase):
    def parse(self, document):
        with patch.object(Path, "read_text", return_value=document):
            return utils.parse_skill_md(Path("fixture"))

    def test_runtime_scalars(self):
        fixtures = (
            ("description: >-\n  Prepare a release.\n\n  Skip draft tags.", "Prepare a release.\nSkip draft tags."),
            ("description: |-\n  Prepare notes.\n  Preserve indentation.", "Prepare notes.\nPreserve indentation."),
            ("description: |-\n  First line\n  ---\n  Last line", "First line\n---\nLast line"),
            ("description: Prepare notes\n  for release candidates.", "Prepare notes for release candidates."),
            ("description: 'Edit the team''s notes'", "Edit the team's notes"),
            ("description: \"Use \\\"release\\\" when asked\"", "Use \"release\" when asked"),
            ("description: Prepare a release. # not part of the runtime prompt", "Prepare a release."),
            ("description: >- # folded trigger\n  Build release notes", "Build release notes"),
            ("description: |+\n  Build notes.\n", "Build notes.\n\n"),
            ("description: Plan the release.", "Plan the release."),
            ("description: Include #release notes", "Include"),
            ("description: 生成中文摘要", "生成中文摘要"),
        )
        for field, expected in fixtures:
            with self.subTest(field=field):
                document = "---\nname: release-notes\n" + field + "\n---\n# Body\n"
                self.assertEqual(self.parse(document), ("release-notes", expected, document))

    def test_invalid_frontmatter_is_not_a_trigger(self):
        for body in ("[one, two]", "name: sample\ndescription: [one, two]",
                     "name: sample\ndescription: '   '", "name: sample\ndescription: ["):
            with self.subTest(body=body), self.assertRaises(ValueError):
                self.parse("---\n" + body + "\n---\n# Still Markdown\n")

    def test_opening_fence_must_match_registry_parser(self):
        for suffix in (" ", "\t", "\u00a0", "\v", "\f"):
            with self.subTest(suffix=suffix), self.assertRaisesRegex(ValueError, "no opening"):
                self.parse("---" + suffix + "\nname: sample\ndescription: example\n---\nbody")

    def test_only_horizontal_whitespace_can_follow_closing_fence(self):
        for suffix in ("\u00a0", "\v", "\f", "\u2028", "\u2029"):
            with self.subTest(suffix=suffix), self.assertRaisesRegex(ValueError, "no closing"):
                self.parse("---\nname: sample\ndescription: example\n---" + suffix + "\nbody")

    def test_horizontal_closing_whitespace_and_eof_remain_valid(self):
        for suffix in ("", " \t"):
            for body in ("", "\nbody"):
                with self.subTest(suffix=suffix, body=body):
                    document = "---\nname: sample\ndescription: example\n---" + suffix + body
                    self.assertEqual(self.parse(document), ("sample", "example", document))
