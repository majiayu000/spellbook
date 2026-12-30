"""Exercise FORM verifier input selection without starting Chromium."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


VERIFY = Path(__file__).resolve().parents[1] / "skills/form-motion/scripts/verify.mjs"


@unittest.skipUnless(shutil.which("node"), "requires Node")
class VerifierInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        shutil.copyfile(VERIFY, self.root / "verify.mjs")
        (self.root / "lib").mkdir()
        (self.root / "lib/env.mjs").write_text(
            "export async function launch(){ console.log('browser requested');"
            "return {async close(){}, async newPage(){throw Error('valid sample reached')}}; }",
            encoding="utf-8",
        )
        (self.root / "samples").mkdir()

    def run_cli(self, *args):
        return subprocess.run(
            ["node", "verify.mjs", *args], cwd=self.root,
            capture_output=True, text=True, timeout=10,
        )

    def test_unsupported_file_does_not_replace_previous_report(self):
        (self.root / "11.html").write_text("<p>fixture</p>")
        report = self.root / "report.json"
        report.write_bytes(b"previous report")
        result = self.run_cli("11.html", "--json", "report.json")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("11.html", result.stderr)
        self.assertNotIn("browser requested", result.stdout)
        self.assertEqual(report.read_bytes(), b"previous report")

    def test_mixed_directory_is_rejected_before_any_sample_runs(self):
        for name in ("01.html", "99-typo.html", "README.md"):
            (self.root / "samples" / name).touch()
        result = self.run_cli("samples")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("99-typo.html", result.stderr)
        self.assertNotIn("browser requested", result.stdout)

    def test_explicit_invalid_filenames_are_not_silently_dropped(self):
        (self.root / "01.html").touch()
        report = self.root / "report.json"
        report.write_bytes(b"previous report")
        for invalid in ("1.html", "README.md", "02.htm"):
            (self.root / invalid).touch()
            for inputs in (("01.html", invalid), (invalid, "01.html")):
                with self.subTest(inputs=inputs):
                    result = self.run_cli(*inputs, "--json", "report.json")
                    self.assertNotIn("browser requested", result.stdout)
                    self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                    self.assertIn(invalid, result.stderr)
                    self.assertEqual(report.read_bytes(), b"previous report")

    def test_unrelated_files_do_not_block_a_valid_variant(self):
        for name in ("README.md", "10-chart.html"):
            (self.root / "samples" / name).touch()
        result = self.run_cli("samples")
        self.assertIn("browser requested", result.stdout)
        self.assertIn("valid sample reached", result.stderr)


if __name__ == "__main__":
    unittest.main()
