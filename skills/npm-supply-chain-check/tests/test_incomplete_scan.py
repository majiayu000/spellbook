"""Ensure incomplete local scans never produce an all-clear."""

import argparse
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import scan_npm_supply_chain as scanner


class IncompleteScanTests(unittest.TestCase):
    def scan(self, files=None, *, walk_denied=False):
        root = Path("/synthetic/project")
        baseline = Path("/synthetic/indicators.json")
        files = files or {}
        iocs = {
            "schema_version": 1,
            "incident": {"name": "synthetic fixture"},
            "affected_packages": [{"name": "example-dependency", "versions": ["1.2.3"]}],
            "files": [],
            "strings": [],
        }

        def walk(target, *, followlinks=False, onerror=None):
            self.assertEqual(target, root)
            self.assertFalse(followlinks)
            yield str(root), ["unreadable"] if walk_denied else [], sorted(files)
            if walk_denied and onerror is not None:
                onerror(PermissionError(13, "Permission denied", str(root / "unreadable")))

        def read_text(path, **kwargs):
            value = files[path.name]
            if isinstance(value, OSError):
                raise value
            return value

        output = io.StringIO()
        with (
            patch.object(scanner, "parse_args", return_value=argparse.Namespace(
                target=str(root), ioc_file=baseline, deep=False, format="json"
            )),
            patch.object(scanner, "load_iocs", return_value=iocs),
            patch.object(scanner.os, "walk", side_effect=walk),
            patch.object(Path, "resolve", lambda path: path),
            patch.object(Path, "is_dir", lambda path: path == root),
            patch.object(Path, "is_symlink", lambda path: False),
            patch.object(Path, "read_text", read_text),
            contextlib.redirect_stdout(output),
        ):
            code = scanner.main()
        return code, json.loads(output.getvalue())

    def test_warning_only_scans_are_incomplete(self):
        cases = [
            ({"package.json": "{"}, "could not parse package.json"),
            ({"package-lock.json": "{"}, "could not parse lockfile package-lock.json"),
            ({"pnpm-lock.yaml": PermissionError("blocked")}, "could not read lockfile pnpm-lock.yaml"),
            ({"bun.lockb": None}, "unsupported binary lockfile bun.lockb"),
        ]
        for files, warning in cases:
            with self.subTest(files=files):
                code, report = self.scan(files)
                self.assertEqual(code, 2)
                self.assertEqual(report["result"], "incomplete")
                self.assertEqual(report["findings"], [])
                self.assertTrue(any(warning in message for message in report["warnings"]))

    def test_unreadable_directory_is_not_silently_skipped(self):
        code, report = self.scan(walk_denied=True)
        self.assertEqual(code, 2)
        self.assertEqual(report["result"], "incomplete")
        self.assertTrue(any("could not walk unreadable" in message for message in report["warnings"]))

    def test_positive_findings_survive_incomplete_coverage(self):
        for package, expected in (
            ({"name": "example-dependency", "version": "1.2.3"}, "affected"),
            ({"name": "fixture", "dependencies": {"example-dependency": "1.2.3"}}, "suspicious"),
        ):
            with self.subTest(expected=expected):
                code, report = self.scan({"package.json": json.dumps(package)}, walk_denied=True)
                self.assertEqual(code, 1)
                self.assertEqual(report["result"], expected)
                self.assertTrue(report["findings"])
                self.assertTrue(report["warnings"])

    def test_complete_clean_scan_still_succeeds(self):
        code, report = self.scan({"package.json": '{"name": "fixture"}'})
        self.assertEqual(code, 0)
        self.assertEqual(report["result"], "clean")
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["warnings"], [])


if __name__ == "__main__":
    unittest.main()
