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

    def test_scaffold_source_sample_prunes_ignored_subtrees(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packages = root / "packages"
            for ignored in ("node_modules", "dist"):
                nested = packages / ignored / "example"
                nested.mkdir(parents=True)
                (nested / "ignored.js").write_text("// fixture\n", encoding="utf-8")

            for count in (0, 1, 7):
                for index in range(count):
                    (packages / f"source{index}.js").touch()
                with self.subTest(count=count):
                    result = scan("agentsmd-scaffold", ("--json",), root)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    candidates = json.loads(result.stdout)["scoped_agent_candidates"]
                    if count == 0:
                        self.assertEqual(candidates, [])
                    else:
                        self.assertEqual([c["path"] for c in candidates], ["packages/AGENTS.md"])
                        self.assertEqual(candidates[0]["signals"], {
                            "children": count, "source_files_sampled": min(count, 5),
                        })

    def create_symlink(self, path, target, *, directory=False):
        try:
            path.symlink_to(target, target_is_directory=directory)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlinks unavailable: {exc}")

    def test_context_links_stay_within_requested_repo(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "repo"
            root.mkdir()
            outside = base / "neighbor"
            outside.mkdir()
            (outside / "outside.md").write_text("# Outside fixture\nnever count me\n", encoding="utf-8")
            (root / "AGENTS.md").write_text("# Repo fixture\n", encoding="utf-8")
            self.create_symlink(root / "README.md", outside / "outside.md")
            self.create_symlink(root / "CLAUDE.md", root / "AGENTS.md")
            ignored = root / "node_modules"
            ignored.mkdir()
            (ignored / "rules.md").write_text("# Ignored fixture\n", encoding="utf-8")
            self.create_symlink(root / "RULES.md", ignored / "rules.md")

            for skill, flags in MODES:
                with self.subTest(skill=skill, flags=flags):
                    result = scan(skill, flags, root)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    if flags:
                        paths = [item["path"] for item in json.loads(result.stdout)["high_context_files"]]
                        self.assertEqual(paths, ["AGENTS.md", "CLAUDE.md"])
                    else:
                        self.assertIn("- `AGENTS.md`: 1 lines", result.stdout)
                        self.assertIn("- `CLAUDE.md`: 1 lines", result.stdout)
                        self.assertNotIn("- `README.md`:", result.stdout)
                        self.assertNotIn("- `RULES.md`:", result.stdout)

    def test_dangling_context_link_is_not_a_read_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "AGENTS.md").write_text("# Repo fixture\n", encoding="utf-8")
            self.create_symlink(root / "CLAUDE.md", root / "missing.md")

            for skill, flags in MODES:
                with self.subTest(skill=skill, flags=flags):
                    result = scan(skill, flags, root)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    if flags:
                        paths = [item["path"] for item in json.loads(result.stdout)["high_context_files"]]
                        self.assertEqual(paths, ["AGENTS.md"])
                    else:
                        self.assertIn("- `AGENTS.md`: 1 lines", result.stdout)
                        self.assertNotIn("- `CLAUDE.md`:", result.stdout)

    def test_scaffold_does_not_infer_scopes_from_external_linked_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "repo"
            root.mkdir()
            outside = base / "neighbor"
            outside.mkdir()
            (outside / "outside.js").write_text("// neighbor fixture\n", encoding="utf-8")
            self.create_symlink(root / "packages", outside, directory=True)
            src = root / "src"
            src.mkdir()
            self.create_symlink(src / "linked.js", outside / "outside.js")

            result = scan("agentsmd-scaffold", ("--json",), root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["scoped_agent_candidates"], [])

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
