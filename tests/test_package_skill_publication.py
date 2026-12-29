"""Failed archive writes must not publish or replace a distributable package."""

import importlib.util
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts/package_skill.py"
SPEC = importlib.util.spec_from_file_location("packager_publication", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class PackagePublicationTests(TestCase):
    def test_keeps_previous_archive_after_member_vanishes(self):
        self.check_failed_build(existing=True)

    def test_leaves_no_archive_after_member_vanishes(self):
        self.check_failed_build(existing=False)

    def check_failed_build(self, *, existing):
        with TemporaryDirectory() as temp:
            tmp_path = Path(temp)
            skill = tmp_path / "sample"
            skill.mkdir()
            (skill / "SKILL.md").write_text("---\nname: sample\ndescription: Sample.\n---\n")
            asset = skill / "example.txt"
            asset.write_bytes(b"version one")
            output = tmp_path / "dist"
            destination = output / "sample.skill"
            if existing:
                self.assertEqual(module.package_skill(skill, output), destination)
                previous = destination.read_bytes()

            asset.write_bytes(b"version two")
            write = zipfile.ZipFile.write

            def lose_member(archive, filename, *args, **kwargs):
                if filename == asset:
                    asset.unlink()  # source removed after enumeration
                return write(archive, filename, *args, **kwargs)

            with patch.object(zipfile.ZipFile, "write", lose_member):
                self.assertIsNone(module.package_skill(skill, output))

            if existing:
                self.assertEqual(destination.read_bytes(), previous)
                with zipfile.ZipFile(destination) as archive:
                    self.assertEqual(archive.read("sample/example.txt"), b"version one")
            else:
                self.assertFalse(destination.exists())
            self.assertEqual(set(output.iterdir()), {destination} if existing else set())
