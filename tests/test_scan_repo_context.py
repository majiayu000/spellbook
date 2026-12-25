"""CLI contract for both repo-context scanners shipped as standalone skills."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODES = (
    ("agentsmd-scaffold", ()),
    ("agentsmd-scaffold", ("--json",)),
    ("repo-agent-context-audit", ()),
)


def scan(skill, flags, target):
    script = ROOT / "skills" / skill / "scripts" / "scan_repo_context.py"
    return subprocess.run(
        [sys.executable, str(script), str(target), *flags],
        capture_output=True, text=True, encoding="utf-8", timeout=10,
    )


class TestScanRepoContext(unittest.TestCase):
    def test_invalid_root_is_not_an_empty_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            regular_file = root / "not-a-directory.txt"
            regular_file.write_text("ordinary file", encoding="utf-8")
            for skill, flags in MODES:
                for target in (root / "missing", regular_file):
                    with self.subTest(skill=skill, flags=flags, target=target.name):
                        result = scan(skill, flags, target)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertEqual(result.stdout, "")
                        self.assertIn("repository root must be a directory", result.stderr)
                        self.assertIn(str(target), result.stderr)

    def test_empty_and_populated_directories_still_scan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for populated in (False, True):
                if populated:
                    (root / "AGENTS.md").write_text("# Instructions\n", encoding="utf-8")
                for skill, flags in MODES:
                    with self.subTest(skill=skill, flags=flags, populated=populated):
                        result = scan(skill, flags, root)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        if flags:
                            paths = [item["path"] for item in json.loads(result.stdout)["high_context_files"]]
                            self.assertEqual(paths, ["AGENTS.md"] if populated else [])
                        else:
                            expected = "- `AGENTS.md`:" if populated else "## High-Context Files\n- none found"
                            self.assertIn(expected, result.stdout)


if __name__ == "__main__":
    unittest.main()
