"""A failed template OpenAPI generation must leave the last delivery intact."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


MAKEFILE = Path(__file__).resolve().parents[1] / "skills/python-project/templates/api/Makefile"
MAKE = shutil.which("make")


@unittest.skipUnless(MAKE and os.name == "posix", "POSIX make is required")
class OpenApiMakefileTests(unittest.TestCase):
    def run_generation(self, root, mode):
        bin_dir = root / "bin"
        bin_dir.mkdir(exist_ok=True)
        uv = bin_dir / "uv"
        # The fake generator never imports the application or opens a network connection.
        uv.write_text(
            "#!/bin/sh\n"
            '[ "$1" = run ] && [ "$2" = python ] && [ "$3" = -c ] || exit 9\n'
            'if [ "$FIXTURE_MODE" = fail ]; then\n'
            '  printf \'{"partial":\'\n'
            '  exit 7\n'
            'fi\n'
            'printf \'{"openapi":"3.1.0","info":{"title":"Fixture"}}\\n\'\n',
            encoding="utf-8",
        )
        uv.chmod(0o755)
        return subprocess.run(
            [MAKE, "-f", str(MAKEFILE), "openapi"],
            cwd=root,
            env={"PATH": str(bin_dir) + os.pathsep + os.defpath, "FIXTURE_MODE": mode},
            capture_output=True,
            text=True,
            check=False,
        )

    def test_failed_generator_preserves_existing_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "openapi.json"
            original = b'{"openapi":"3.1.0","info":{"title":"Previous"}}\n'
            output.write_bytes(original)

            result = self.run_generation(root, "fail")

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(output.read_bytes(), original)
            self.assertEqual(list(root.glob(".openapi.*")), [])

    def test_failed_first_generation_leaves_no_partial_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            result = self.run_generation(root, "fail")

            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / "openapi.json").exists())
            self.assertEqual(list(root.glob(".openapi.*")), [])

    def test_success_replaces_schema_and_cleans_staging(self):
        for existing in (False, True):
            with self.subTest(existing=existing), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                output = root / "openapi.json"
                if existing:
                    output.write_text("Previous", encoding="utf-8")

                result = self.run_generation(root, "success")

                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["info"]["title"], "Fixture")
                self.assertEqual(list(root.glob(".openapi.*")), [])

    def test_output_directory_is_not_treated_as_a_successful_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "openapi.json"
            output.mkdir()

            result = self.run_generation(root, "success")

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(list(output.iterdir()), [])
            self.assertEqual(list(root.glob(".openapi.*")), [])
