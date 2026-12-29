import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    from skill_artifact_checks import skill_markdown_body
    import skill_frontmatter
finally:
    sys.path.remove(str(ROOT / "scripts"))


class SkillFrontmatterFenceTests(unittest.TestCase):
    @property
    def path(self):
        return skill_frontmatter.ROOT / "skills" / "fixture" / "SKILL.md"
    header = "---\nname: fixture\ndescription: Example.\n"

    def test_prefix_is_not_a_closing_fence(self):
        for fence in ("----", "---suffix", "--- note"):
            with self.subTest(fence=fence):
                text = self.header + fence + "\nbody"
                metadata, errors = skill_frontmatter.parse_frontmatter(self.path, text=text)
                self.assertEqual(metadata, {})
                self.assertTrue(any("unterminated" in error for error in errors))
                self.assertEqual(skill_markdown_body(self.path, text=text), text)

    def test_prefixed_yaml_key_before_real_fence_is_preserved(self):
        text = self.header + "---note: ordinary YAML key\n---\nbody"
        metadata, errors = skill_frontmatter.parse_frontmatter(self.path, text=text)
        self.assertEqual(errors, [])
        self.assertEqual(metadata["---note"], "ordinary YAML key")
        self.assertEqual(skill_markdown_body(self.path, text=text), "\nbody")

    def test_valid_fence_with_newline_horizontal_space_or_eof(self):
        for fence, body in (("---", ""), ("---", "\nbody"), ("--- \t", "\nbody")):
            with self.subTest(fence=fence, body=body):
                text = self.header + fence + body
                metadata, errors = skill_frontmatter.parse_frontmatter(self.path, text=text)
                self.assertEqual(errors, [])
                self.assertEqual(metadata["name"], "fixture")
                self.assertEqual(skill_markdown_body(self.path, text=text), body)
