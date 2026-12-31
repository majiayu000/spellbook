"""Validate the registry's string-key/string-value metadata contract."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    from runtime_compatibility import validate_compatibility
finally:
    sys.path.pop(0)


def errors(frontmatter):
    return validate_compatibility(frontmatter, "fixture/SKILL.md", lambda message: message)


class MetadataTypeTests(unittest.TestCase):
    def test_non_string_custom_metadata_values_are_rejected(self):
        for value in (1, True, 1.5, None, [], {}):
            with self.subTest(value=value):
                self.assertEqual(
                    errors({"metadata": {"author": value}}),
                    ["fixture/SKILL.md metadata keys and values must be strings"],
                )

    def test_non_string_custom_metadata_keys_are_rejected(self):
        for key in (1, False, None):
            with self.subTest(key=key):
                self.assertEqual(
                    errors({"metadata": {key: "fixture"}}),
                    ["fixture/SKILL.md metadata keys and values must be strings"],
                )

    def test_legacy_runtime_mapping_does_not_bypass_metadata_value_validation(self):
        self.assertEqual(
            errors({"compatibility": {"runtimes": ["codex"]}, "metadata": {"version": 1}}),
            ["fixture/SKILL.md metadata keys and values must be strings"],
        )

    def test_standard_metadata_and_legacy_runtime_metadata_remain_valid(self):
        for frontmatter in (
            {},
            {"metadata": {}},
            {"metadata": {"author": "Fixture", "version": "1", "optional": ""}},
            {"metadata": {"spellbook-runtimes": "codex portable", "version": "1"}},
            {"compatibility": {"runtimes": ["codex"]}, "metadata": {"version": "1"}},
        ):
            with self.subTest(frontmatter=frontmatter):
                self.assertEqual(errors(frontmatter), [])

    def test_specific_runtime_value_diagnostic_is_preserved(self):
        self.assertEqual(
            errors({"metadata": {"spellbook-runtimes": ["codex"]}}),
            ["fixture/SKILL.md metadata.spellbook-runtimes must be a non-empty string"],
        )


if __name__ == "__main__":
    unittest.main()
