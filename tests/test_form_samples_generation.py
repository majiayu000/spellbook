"""The localized FORM sample guide regenerates independently of the host locale."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SKILL = Path(__file__).resolve().parents[1] / "skills" / "form-motion"


class FormSamplesGenerationTests(unittest.TestCase):
    def test_rebuild_matches_checked_in_guide_under_utf8_and_legacy_locales(self):
        expected = (SKILL / "references/samples.md").read_bytes().replace(b"\r\n", b"\n")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "references").mkdir()
            script = root / "scripts/build_samples_md.py"
            shutil.copyfile(SKILL / "scripts/build_samples_md.py", script)
            shutil.copyfile(SKILL / "references/catalog.json", root / "references/catalog.json")
            output = root / "references/samples.md"

            for utf8_mode in ("1", "0"):
                with self.subTest(utf8_mode=utf8_mode):
                    output.write_bytes(b"previous generated guide")
                    env = dict(os.environ, LC_ALL="C", LANG="C", PYTHONCOERCECLOCALE="0",
                               PYTHONUTF8=utf8_mode, PYTHONIOENCODING="utf-8")
                    result = subprocess.run(
                        [sys.executable, str(script)], env=env,
                        capture_output=True, check=False, timeout=10,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(output.read_bytes(), expected)


if __name__ == "__main__":
    unittest.main()
