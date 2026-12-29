"""Reject ambiguous JSON plans before evaluating their semantic contract."""
import contextlib
import io
from pathlib import Path
import runpy
import sys
import unittest
from unittest import mock


SCRIPT = (Path(__file__).resolve().parents[1] / "skills" / "build-product-demo"
          / "scripts" / "validate_demo_plan.py")


class DuplicatePlanFieldsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_cli = staticmethod(runpy.run_path(str(SCRIPT))["main"])

    def check_cli(self, raw):
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["validate_demo_plan", "plan.json"]), \
             mock.patch.object(Path, "read_text", return_value=raw), \
             contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = self.run_cli()
        return code, stdout.getvalue(), stderr.getvalue()

    def test_duplicate_fields_fail_as_input_errors(self):
        for raw, key in (
            ('{"beats": [], "beats": []}', "beats"),
            ('{"delivery": {"width": 720, "width": 1440}}', "width"),
            (r'{"beats": [{"id":"before", "\u0069d":"after"}]}', "id"),
        ):
            with self.subTest(key=key):
                code, stdout, stderr = self.check_cli(raw)
                self.assertEqual(code, 2)
                self.assertEqual(stdout, "")
                self.assertIn(f"duplicate plan field {key!r}", stderr)

    def test_same_key_in_separate_objects_still_reaches_schema_validation(self):
        code, stdout, stderr = self.check_cli('{"beats": [{"id":"one"},{"id":"two"}]}')
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("invalid demo plan", stderr)
        self.assertNotIn("duplicate plan field", stderr)
