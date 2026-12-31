"""Check the HUD verifier's input URL without starting a browser."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


CHECKER = (
    Path(__file__).resolve().parents[1] / "skills/hud-interface/scripts/check.mjs"
)

FAKE_ENV = '''
import { fileURLToPath } from 'node:url';

export async function launch() {
  return {
    async newPage() {
      return {
        on() {},
        async goto(value) {
          const url = new URL(value);
          let decoded = null;
          try { decoded = fileURLToPath(url); } catch {}
          const report = JSON.stringify({ decoded, query: url.search, fragment: url.hash });
          // Stop at the first navigation attempt, before any rendering or screenshots.
          await new Promise(resolve => process.stdout.write(report, resolve));
          process.exit(73);
        },
      };
    },
  };
}
'''


@unittest.skipUnless(shutil.which("node"), "Node is required for the checker")
class HudCheckerFileUrlTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        shutil.copyfile(CHECKER, self.directory / "check.mjs")
        library = self.directory / "lib"
        library.mkdir()
        (library / "env.mjs").write_text(FAKE_ENV, encoding="utf-8")

    def test_legal_file_names_remain_literal_path_components(self):
        for name in (
            "normal.html", "scene with spaces.html", "scene#draft.html",
            "scene?draft.html", "scene%20literal.html", "scene%literal.html",
            "模型 #1.html",
        ):
            with self.subTest(name=name):
                page = self.directory / name
                page.write_text("<html></html>", encoding="utf-8")
                run = subprocess.run(
                    [shutil.which("node"), str(self.directory / "check.mjs"),
                     name, "--out", "fake-output"],
                    cwd=self.directory,
                    env={},
                    text=True,
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(run.returncode, 73, run.stderr)
                self.assertEqual(json.loads(run.stdout), {
                    "decoded": str(page.resolve()), "query": "", "fragment": "",
                })
                self.assertEqual(list((self.directory / "fake-output").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
