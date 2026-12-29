"""Reconciliation must harden only the description, regardless of YAML key spelling."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/skill-ecosystem-doctor/scripts"
sys.path.insert(0, str(SCRIPTS))
from ecosystem_reconcile import _hardened_text

CLAUSE = " Use only for inventory."


class DescriptionBoundaryTests(unittest.TestCase):
    def check_rewrite(self, description, siblings):
        path = Path("inventory-card/SKILL.md")
        before = f"---\nname: inventory-card\ndescription: {description}\n{siblings}---\n# Stock card\n"
        def header(text):
            return yaml.safe_load(text.split("---\n", 2)[1])

        expected = header(before)
        expected["description"] = expected["description"].strip() + CLAUSE
        with patch.object(Path, "read_text", return_value=before):
            after, changed = _hardened_text(path, CLAUSE, 240)
        self.assertTrue(changed)
        self.assertEqual(header(after), expected)
        self.assertTrue(after.endswith(siblings + "---\n# Stock card\n"))
        with patch.object(Path, "read_text", return_value=after):
            self.assertEqual(_hardened_text(path, CLAUSE, 240), (after, False))

    def test_quoted_license_and_metadata_survive(self):
        self.check_rewrite("Generate a stock card.",
                           "'license': Apache-2.0\n\"metadata\":\n  owner: inventory\nallowed-tools: Read\n")

    def test_explicit_sibling_after_multiline_description(self):
        self.check_rewrite("|-\n  Describe inventory.\n  key: still description",
                           "? license\n: MIT\n")

    def test_unquoted_sibling_and_last_field(self):
        for siblings in ("license: MIT\n", ""):
            with self.subTest(siblings=siblings):
                self.check_rewrite("Generate a stock card.", siblings)
