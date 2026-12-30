"""The Rust web-service check target must verify formatting without editing."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


MAKEFILE = Path(__file__).resolve().parents[1] / "skills/rust-project/templates/web-service/Makefile"
UNFORMATTED = "fn main(){ }\n"
FORMATTED = "fn main() {}\n"


@unittest.skipUnless(shutil.which("make"), "requires make")
class TestRustWebChecks(unittest.TestCase):
    def run_target(self, target, *, formatted=False, collision=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "main.rs"
            source.write_text(FORMATTED if formatted else UNFORMATTED, encoding="utf-8")
            if collision:
                (root / "fmt-check").touch()
            # Model cargo fmt's editing and checking modes without running a compiler.
            cargo = root / "cargo"
            cargo.write_text(
                """#!/bin/sh
set -eu
echo "$*" >> cargo.calls
case "$*" in
  "fmt") printf 'fn main() {}\\n' > main.rs ;;
  "fmt --check") [ "$(cat main.rs)" = 'fn main() {}' ] ;;
  "clippy -- -D warnings"|"test") ;;
  *) exit 99 ;;
esac
""", encoding="utf-8")
            cargo.chmod(0o755)
            completed = subprocess.run(
                [shutil.which("make"), "-f", str(MAKEFILE), target],
                cwd=root, text=True, capture_output=True,
                env={"PATH": str(root) + os.pathsep + os.environ["PATH"],
                     "HOME": str(root), "LC_ALL": "C"},
            )
            calls = root / "cargo.calls"
            return completed, source.read_text(encoding="utf-8"), (
                calls.read_text(encoding="utf-8").splitlines() if calls.exists() else [])

    def test_unformatted_check_fails_without_editing(self):
        result, text, calls = self.run_target("check")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(text, UNFORMATTED)
        self.assertEqual(calls, ["fmt --check"])
        self.assertNotIn("All checks passed!", result.stdout)

    def test_named_file_does_not_skip_format_check(self):
        result, text, calls = self.run_target("fmt-check", collision=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(text, UNFORMATTED)
        self.assertEqual(calls, ["fmt --check"])

    def test_formatted_check_runs_all_validations(self):
        result, text, calls = self.run_target("check", formatted=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(text, FORMATTED)
        self.assertEqual(calls, ["fmt --check", "clippy -- -D warnings", "test"])
        self.assertIn("All checks passed!", result.stdout)

    def test_explicit_formatter_remains_available(self):
        result, text, calls = self.run_target("fmt")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(text, FORMATTED)
        self.assertEqual(calls, ["fmt"])


if __name__ == "__main__":
    unittest.main()
