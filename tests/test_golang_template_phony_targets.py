"""Ensure command-only Go template targets cannot be shadowed by files."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MAKEFILE = ROOT / "skills/golang-web/templates/project/Makefile"


@unittest.skipUnless(shutil.which("make"), "needs make for dry-run regression")
class GolangMakePhonyTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        (self.root / "Makefile").write_bytes(MAKEFILE.read_bytes())

    def dry_run(self, target):
        # GNU make only prints the recipes; no Go tooling or other commands run.
        env = {"HOME": str(self.root), "LC_ALL": "C"}
        if "SystemRoot" in os.environ:
            env["SystemRoot"] = os.environ["SystemRoot"]
        result = subprocess.run(
            [shutil.which("make"), "-n", target],
            cwd=self.root, env=env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_check_cannot_skip_formatting_or_vetting_due_to_name_collisions(self):
        (self.root / "fmt").mkdir()
        (self.root / "vet").touch()
        output = self.dry_run("check")
        for command in ("go fmt ./...", "go vet ./...", "golangci-lint run", "go test -v -race ./..."):
            with self.subTest(command=command):
                self.assertIn(command, output)
        self.assertIn("All checks passed!", output)

    def test_other_command_only_targets_are_not_shadowed(self):
        for target, command in (
            ("test-coverage", "go test -v -race -coverprofile=coverage.out ./..."),
            ("download", "go mod download"),
            ("mock", "mockery --all"),
        ):
            with self.subTest(target=target):
                (self.root / target).touch()
                self.assertIn(command, self.dry_run(target))

    def test_existing_phony_target_stays_callable(self):
        (self.root / "test").touch()
        self.assertIn("go test -v -race ./...", self.dry_run("test"))


if __name__ == "__main__":
    unittest.main()
