"""Flowguard must distinguish a clean snapshot from failed Git evidence."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills/flowguard/scripts/workflow_state_snapshot.sh"
FAKE_GIT = """#!/usr/bin/env bash
if [[ "$1" == "-C" ]]; then shift 2; fi
case "$*" in
  "rev-parse --is-inside-work-tree") echo true; exit 0 ;;
  "rev-parse --show-toplevel") echo "$FAKE_REPO"; exit 0 ;;
  "branch --show-current") echo fixture; exit 0 ;;
  "rev-parse --short HEAD") echo 1234567; exit 0 ;;
  "rev-parse --abbrev-ref --symbolic-full-name @{u}") exit 1 ;;
  "status --short") operation=status; evidence=" M tracked.txt" ;;
  "diff --name-only") operation=unstaged; evidence=tracked.txt ;;
  "diff --cached --name-only") operation=staged; evidence=staged.txt ;;
  "ls-files --others --exclude-standard") operation=untracked; evidence=untracked.txt ;;
  "diff --stat") operation=stat; evidence="tracked.txt | 1 +" ;;
  *) echo "unexpected fixture command" >&2; exit 99 ;;
esac
case ",$FAIL_STEPS," in
  *",$operation,"*) echo partial-output; echo "fixture failure" >&2; exit 42 ;;
esac
if [[ "$HAS_CHANGES" == "1" ]]; then printf '%s\\n' "$evidence"; fi
exit 0
"""


@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "requires Bash")
class FlowguardSnapshotTests(unittest.TestCase):
    def snapshot(self, *, failures="", changes=False):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            target = base / "repo"
            bin_dir = base / "bin"
            target.mkdir()
            bin_dir.mkdir()
            git = bin_dir / "git"
            git.write_text(FAKE_GIT, encoding="utf-8")
            git.chmod(0o755)
            return subprocess.run(
                ["bash", str(SCRIPT), str(target)],
                cwd=target,
                env={
                    "HOME": str(base),
                    "PATH": f"{bin_dir}:/usr/bin:/bin",
                    "FAKE_REPO": str(target),
                    "FAIL_STEPS": failures,
                    "HAS_CHANGES": "1" if changes else "0",
                },
                capture_output=True, text=True, timeout=10,
            )

    @staticmethod
    def changed_files(output):
        return output.split("### Changed Files\n", 1)[1].split("\n### Diff Stat", 1)[0].splitlines()

    def test_successful_clean_and_dirty_snapshots(self):
        for changes, expected in (
            (False, ["none"]),
            (True, ["staged.txt", "tracked.txt", "untracked.txt"]),
        ):
            with self.subTest(changes=changes):
                result = self.snapshot(changes=changes)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, "")
                self.assertEqual(self.changed_files(result.stdout), expected)

    def test_failed_file_lists_never_claim_a_clean_snapshot(self):
        result = self.snapshot(failures="unstaged,staged,untracked")
        self.assertEqual(result.returncode, 2)
        self.assertIn("incomplete", result.stdout)
        self.assertNotIn("none", self.changed_files(result.stdout))
        self.assertNotIn("partial-output", self.changed_files(result.stdout))
        self.assertIn("git", result.stderr)

    def test_partial_listing_keeps_observed_filenames_but_marks_gap(self):
        result = self.snapshot(failures="unstaged", changes=True)
        self.assertEqual(result.returncode, 2)
        lines = self.changed_files(result.stdout)
        self.assertTrue(any("incomplete" in line for line in lines))
        self.assertIn("staged.txt", lines)
        self.assertIn("untracked.txt", lines)
        self.assertNotIn("tracked.txt", lines)
        self.assertNotIn("partial-output", lines)

    def test_status_or_stat_failure_is_not_successful_evidence(self):
        for operation, heading in (("status", "### Status Short"), ("stat", "### Diff Stat")):
            with self.subTest(operation=operation):
                result = self.snapshot(failures=operation)
                self.assertEqual(result.returncode, 2)
                self.assertIn(heading, result.stdout)
                self.assertIn("unavailable", result.stdout)
                self.assertIn("git", result.stderr)
