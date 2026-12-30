"""The artifact initializer must exclusively claim the project root."""

import json
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/web-artifacts-builder/scripts/init-artifact.sh"
SENTINEL = '{"name":"other-initializer"}\n'


@unittest.skipUnless(shutil.which("bash") and shutil.which("mkdir"), "requires Bash and mkdir")
class TestArtifactInitialization(unittest.TestCase):
    def run_init(self, root, name, *, concurrent=False):
        env = {"PATH": os.environ["PATH"], "HOME": str(root), "LC_ALL": "C"}
        if concurrent:
            # Deterministically create the other initializer's target after the
            # script's initial existence check and before its first mkdir.
            shim_dir = root / "bin"
            shim_dir.mkdir()
            shim = shim_dir / "mkdir"
            shim.write_text(
                """#!/bin/sh
set -eu
if [ ! -e "$HOME/other-created" ]; then
    "$REAL_MKDIR" -p "$RACE_TARGET"
    printf '%s\\n' '{"name":"other-initializer"}' > "$RACE_TARGET/package.json"
    : > "$HOME/other-created"
fi
exec "$REAL_MKDIR" "$@"
""", encoding="utf-8")
            shim.chmod(0o755)
            env.update(PATH=str(shim_dir) + os.pathsep + env["PATH"],
                       REAL_MKDIR=shutil.which("mkdir"),
                       RACE_TARGET=str(root / name))
        return subprocess.run(["bash", str(SCRIPT), name], cwd=root,
                              env=env, capture_output=True, text=True)

    def test_concurrent_target_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = self.run_init(root, "demo", concurrent=True)
            self.assertTrue((root / "other-created").is_file())
            self.assertEqual((root / "demo/package.json").read_text(encoding="utf-8"), SENTINEL)
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertFalse((root / "demo/src").exists())

    def test_existing_target_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "demo"
            target.mkdir()
            (target / "package.json").write_text(SENTINEL, encoding="utf-8")
            result = self.run_init(root, "demo")
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((target / "package.json").read_text(encoding="utf-8"), SENTINEL)

    def test_fresh_nested_and_dash_prefixed_targets(self):
        for name in ("nested/demo", "-demo", "nested/my demo"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                result = self.run_init(root, name)
                self.assertEqual(result.returncode, 0, result.stderr)
                target = root / name
                package = json.loads((target / "package.json").read_text(encoding="utf-8"))
                self.assertEqual(package["type"], "module")
                self.assertTrue((target / "src/App.tsx").is_file())
                self.assertTrue((target / "scripts/bundle-artifact.sh").is_file())
                next_step = next(line.removeprefix("Next: ") for line in result.stdout.splitlines()
                                 if line.startswith("Next: "))
                words = shlex.split(next_step)
                self.assertEqual(words[0], "cd")
                self.assertFalse(words[1].startswith("-"))
                self.assertEqual((root / words[1]).resolve(), target.resolve())
                self.assertEqual(words[2:], ["&&", "npm", "install", "&&", "npm", "run", "dev"])


if __name__ == "__main__":
    unittest.main()
