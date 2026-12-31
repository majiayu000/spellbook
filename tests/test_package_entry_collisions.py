"""Check collection-time archive identities without creating an archive."""

import os
import runpy
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/package_skill.py"


class PackageEntryCollisionTests(unittest.TestCase):
    def collect(self, *names):
        collect = runpy.run_path(str(SCRIPT))["collect_package_entries"]
        skill = Path("/synthetic/safe-skill")
        paths = [skill / name for name in names]
        with (
            patch.object(Path, "rglob", return_value=paths),
            patch.object(Path, "is_file", return_value=True),
            patch.object(Path, "is_symlink", return_value=False),
            patch.object(Path, "resolve", lambda path, **kwargs: path),
        ):
            return [(source, archive.as_posix()) for source, archive in collect(skill)]

    @unittest.skipUnless(os.name == "posix", "literal backslash is a POSIX filename")
    def test_distinct_files_cannot_collapse_to_one_member(self):
        for names in (
            ("SKILL.md", "references/guide.md", r"references\guide.md"),
            ("SKILL.md", r"references\guide.md", "references/guide.md"),
        ):
            with self.subTest(names=names):
                with self.assertRaisesRegex(ValueError, "same archive member: .*references/guide.md"):
                    self.collect(*names)

    def test_same_basename_in_different_directories_remains_distinct(self):
        entries = self.collect("SKILL.md", "references/guide.md", "assets/guide.md")
        self.assertEqual([name for _, name in entries], [
            "safe-skill/SKILL.md", "safe-skill/references/guide.md", "safe-skill/assets/guide.md",
        ])

    @unittest.skipUnless(os.name == "posix", "literal backslash is a POSIX filename")
    def test_excluded_entries_do_not_claim_archive_identity(self):
        entries = self.collect("SKILL.md", "evals/guide.md", r"evals\guide.md")
        self.assertEqual([name for _, name in entries], ["safe-skill/SKILL.md"])


if __name__ == "__main__":
    unittest.main()
