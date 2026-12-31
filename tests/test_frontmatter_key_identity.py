"""Canonical registry parsing rejects ambiguous YAML without breaking aliases."""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    import skill_frontmatter
    import validate_skills
finally:
    sys.path.remove(str(ROOT / "scripts"))


class FrontmatterKeyTests(unittest.TestCase):
    header = "---\nname: fixture\ndescription: Example.\n"

    def parse(self, fields):
        path = skill_frontmatter.ROOT / "skills" / "fixture" / "SKILL.md"
        return skill_frontmatter.parse_frontmatter(path, text=self.header + fields + "---\n")

    def test_duplicate_explicit_keys_are_rejected_at_every_depth(self):
        cases = (
            ("name: fixture\n", "name"),
            ('"description": Replacement.\n', "description"),
            ("compatibility: first\ncompatibility: second\n", "compatibility"),
            ("metadata: {x: first, x: second}\n", "x"),
            ("metadata:\n  spellbook-runtimes: codex\n  spellbook-runtimes: portable\n", "spellbook-runtimes"),
            ("compatibility: {runtimes: [codex], runtimes: [portable]}\n", "runtimes"),
            ("metadata: &defaults {runtime: first, runtime: second}\n", "runtime"),
            ("metadata: {<<: {x: first}, <<: {y: second}}\n", "<<"),
        )
        for fields, key in cases:
            with self.subTest(fields=fields):
                parsed, errors = self.parse(fields)
                self.assertEqual(parsed, {})
                self.assertTrue(any(f"duplicate key {key!r}" in error for error in errors), errors)

    def test_aliases_and_legitimate_merge_overrides_are_preserved(self):
        parsed, errors = self.parse(
            "metadata:\n"
            "  defaults: &defaults {x: first, y: retained}\n"
            "  merged: &merged {<<: *defaults, x: second}\n"
            "  reused: {<<: *merged, x: third}\n"
            "  another: {x: independent}\n"
            "  alias: *defaults\n"
        )
        self.assertEqual(errors, [])
        self.assertEqual(parsed["metadata"], {
            "defaults": {"x": "first", "y": "retained"},
            "merged": {"x": "second", "y": "retained"},
            "reused": {"x": "third", "y": "retained"},
            "another": {"x": "independent"},
            "alias": {"x": "first", "y": "retained"},
        })

    def test_invalid_unhashable_keys_remain_validation_errors(self):
        parsed, errors = self.parse("metadata: {? [x, y]: z}\n")
        self.assertEqual(parsed, {})
        self.assertTrue(any("unhashable key" in error for error in errors), errors)

    def test_registry_cannot_accept_the_last_of_conflicting_runtime_fields(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "skills" / "fixture" / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text(
                self.header + "metadata:\n"
                "  spellbook-runtimes: codex\n"
                "  spellbook-runtimes: portable\n---\n",
                encoding="utf-8",
            )
            entry = validate_skills.SkillEntry("fixture", "skills/fixture/SKILL.md", "directory", {})
            with patch.object(validate_skills, "ROOT", root), patch.object(skill_frontmatter, "ROOT", root):
                errors = validate_skills.validate_entries([entry])
            self.assertTrue(any("duplicate key 'spellbook-runtimes'" in error for error in errors), errors)
