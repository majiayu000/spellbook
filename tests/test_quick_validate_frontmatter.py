"""The distributable skill validator must recognize real YAML fences."""

import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/quick_validate.py"
spec = importlib.util.spec_from_file_location("quick_validate_frontmatter", SCRIPT)
quick_validate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quick_validate)


class QuickValidateFrontmatterTests(unittest.TestCase):
    header = "---\nname: fixture\ndescription: Example.\n"

    def validate(self, document):
        with patch.object(Path, "exists", return_value=True), patch.object(
            Path, "read_text", return_value=document
        ):
            return quick_validate.validate_skill(Path("fixture"))

    def test_prefix_is_not_a_closing_fence(self):
        for fence in ("----", "---suffix", "--- note", "---#comment"):
            with self.subTest(fence=fence):
                valid, message = self.validate(self.header + fence + "\nbody")
                self.assertFalse(valid)
                self.assertIn("frontmatter", message.lower())

    def test_prefixed_yaml_key_before_real_fence_cannot_hide_metadata(self):
        valid, message = self.validate(self.header + "---note: unknown key\n---\nbody")
        self.assertFalse(valid)
        self.assertIn("---note", message)
        self.assertIn("Unexpected key", message)

    def test_valid_closing_fences(self):
        for fence, body in (("---", ""), ("---", "\nbody"), ("--- \t", "\nbody")):
            with self.subTest(fence=fence, body=body):
                self.assertEqual(self.validate(self.header + fence + body), (True, "Skill is valid!"))

    def test_indented_delimiter_is_part_of_yaml_scalar(self):
        document = "---\nname: fixture\ndescription: |-\n  First line\n  ---\n  Last line\n---\nbody"
        self.assertEqual(self.validate(document), (True, "Skill is valid!"))
