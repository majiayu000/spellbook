"""Directory symlink identities must participate in Skill digests without traversal."""

import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "skills/skill-ecosystem-doctor/scripts"
sys.path.insert(0, str(SCRIPT_DIR))
try:
    import ecosystem_model
finally:
    sys.path.remove(str(SCRIPT_DIR))


class EcosystemDirectoryLinkTests(unittest.TestCase):
    def make_tree(self, root):
        base = root / "skill"
        first = root / "first-target"
        second = root / "second-target"
        for directory in (base, first, second):
            directory.mkdir()
        (base / "SKILL.md").write_text("synthetic skill", encoding="utf-8")
        (first / "inside.txt").write_text("first", encoding="utf-8")
        (second / "inside.txt").write_text("second", encoding="utf-8")
        return base, first, second

    def link(self, path, target):
        try:
            path.symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlinks are not available: {exc}")

    def test_directory_symlink_is_yielded_but_not_traversed(self):
        with tempfile.TemporaryDirectory() as directory:
            base, first, _ = self.make_tree(Path(directory))
            link = base / "linked-directory"
            self.link(link, first)

            self.assertCountEqual(
                [path.relative_to(base).as_posix() for path in ecosystem_model.iter_skill_files(base)],
                ["SKILL.md", "linked-directory"],
            )
            self.assertFalse(ecosystem_model.is_regular_content_file(link))

    def test_both_digests_track_directory_link_identity_not_target_contents(self):
        for name, digest in (
            ("directory", ecosystem_model.directory_digest),
            ("materialization", lambda base: ecosystem_model.materialization_digest(base, [])),
        ):
            with self.subTest(digest=name), tempfile.TemporaryDirectory() as directory:
                base, first, second = self.make_tree(Path(directory))
                link = base / "linked-directory"
                bare = digest(base)
                self.link(link, first)
                linked = digest(base)
                self.assertNotEqual(linked, bare)
                (first / "inside.txt").write_text("changed target bytes", encoding="utf-8")
                self.assertEqual(digest(base), linked, "hash the link, not the target contents")
                link.unlink()
                self.link(link, second)
                self.assertNotEqual(digest(base), linked, "retargeting changes link identity")
