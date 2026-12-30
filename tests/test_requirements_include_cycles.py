"""Recursive requirements includes are invalid even when packages are declared."""

import posixpath
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import skill_dependency_checks as checks


class RequirementsIncludeCycleTests(unittest.TestCase):
    def validate(self, requirements):
        root = Path("/synthetic")
        skill = root / "skills" / "demo"
        files = {skill / name: text for name, text in requirements.items()}
        files[skill / "scripts/tool.py"] = "import requests\n"

        def normal(path):
            return Path(posixpath.normpath(path.as_posix()))

        def exists(path):
            path = normal(path)
            return path in files or any(path in f.parents for f in files)

        with (
            patch.object(Path, "resolve", lambda path: normal(path)),
            patch.object(Path, "exists", exists),
            patch.object(Path, "is_file", lambda path: normal(path) in files),
            patch.object(Path, "read_text", lambda path, **kwargs: files[normal(path)]),
            patch.object(Path, "rglob", lambda path, pattern: [
                f for f in files if path in f.parents and f.match(pattern)
            ]),
        ):
            return checks.validate_script_dependencies(
                root=root,
                entry_path="skills/demo/SKILL.md",
                entry_format="directory",
                error=lambda message: "ERROR: " + message,
            )

    def test_self_include_cannot_satisfy_dependency_validation(self):
        messages = self.validate({"requirements.txt": "requests\n-r requirements.txt\n"})
        self.assertEqual(len(messages), 1)
        self.assertIn("recursive requirements include: requirements.txt", messages[0])

    def test_indirect_cycle_detected_through_normalized_paths(self):
        messages = self.validate({
            "requirements.txt": "-r base.txt\n",
            "base.txt": "requests\n-r nested/child.txt\n",
            "nested/child.txt": "-r ../base.txt\n",
        })
        self.assertEqual(len(messages), 1)
        self.assertIn("recursive requirements include: base.txt", messages[0])

    def test_shared_include_is_not_a_cycle(self):
        self.assertEqual(self.validate({
            "requirements.txt": "-r first.txt\n-r second.txt\n",
            "first.txt": "-r common.txt\n",
            "second.txt": "-r common.txt\n",
            "common.txt": "requests\n",
        }), [])

    def test_nonrecursive_nested_include_still_works(self):
        self.assertEqual(self.validate({
            "requirements.txt": "-r nested/child.txt\n",
            "nested/child.txt": "-r ../base.txt\n",
            "base.txt": "requests\n",
        }), [])


if __name__ == "__main__":
    unittest.main()
