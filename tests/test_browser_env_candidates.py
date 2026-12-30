"""Exercise the mirrored Chromium path finders without starting a browser."""

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
ENV_FILES = (
    ROOT / "skills/code-built-3d/scripts/lib/env.mjs",
    ROOT / "skills/form-motion/scripts/lib/env.mjs",
    ROOT / "skills/hud-interface/scripts/lib/env.mjs",
    ROOT / "skills/motion-stack/kit/env.mjs",
)
EXE = Path("chrome-headless-shell-linux64/chrome-headless-shell")
PROBE = """
const { findChromium } = await import(process.argv[1]);
console.log(JSON.stringify(findChromium()));
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class BrowserPathTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.cache = self.root / "cache"
        self.cache.mkdir()

    def fake_executable(self, root, version, *, mode=0o755, directory=False):
        file = root / f"chromium_headless_shell-{version}" / EXE
        file.parent.mkdir(parents=True)
        if directory:
            file.mkdir()
        else:
            file.write_text("synthetic browser path; never execute", encoding="utf-8")
            file.chmod(mode)
        return file

    def assert_finds(self, expected, *, override=None, cache=None):
        env = {
            "HOME": str(self.home),
            "USERPROFILE": str(self.home),
            "PLAYWRIGHT_BROWSERS_PATH": str(cache if cache is not None else self.cache),
        }
        if override is not None:
            env["CHROMIUM_PATH"] = str(override)
        if "SystemRoot" in os.environ:
            env["SystemRoot"] = os.environ["SystemRoot"]
        for env_file in ENV_FILES:
            with self.subTest(mirror=env_file.relative_to(ROOT)):
                result = subprocess.run(
                    [shutil.which("node"), "--input-type=module", "-e", PROBE, env_file.as_uri()],
                    env=env, capture_output=True, text=True, timeout=15,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)["path"], str(expected))

    def test_directory_override_cannot_hide_usable_cached_browser(self):
        override = self.root / "not-a-browser"
        override.mkdir()
        valid = self.fake_executable(self.cache, 999998)
        self.assert_finds(valid, override=override)

    def test_newer_cached_directory_cannot_hide_usable_browser(self):
        self.fake_executable(self.cache, 999999, directory=True)
        valid = self.fake_executable(self.cache, 999998)
        self.assert_finds(valid)

    @unittest.skipIf(os.name == "nt", "Windows does not use Unix execute bits")
    def test_non_executable_candidate_cannot_hide_usable_browser(self):
        invalid = self.fake_executable(self.cache, 999999, mode=0o644)
        valid = self.fake_executable(self.cache, 999998)
        self.assert_finds(valid, override=invalid)

    def test_cache_path_that_is_a_file_does_not_abort_discovery(self):
        broken = self.root / "not-a-directory"
        broken.write_text("synthetic non-directory cache", encoding="utf-8")
        if sys.platform == "darwin":
            fallback = self.home / "Library/Caches/ms-playwright"
        elif sys.platform.startswith("linux"):
            fallback = self.home / ".cache/ms-playwright"
        elif sys.platform == "win32":
            fallback = self.home / "AppData/Local/ms-playwright"
        else:
            self.skipTest("no platform-specific fallback cache")
        valid = self.fake_executable(fallback, 999998)
        self.assert_finds(valid, cache=broken)

    def test_usable_explicit_override_still_wins(self):
        self.fake_executable(self.cache, 999999)
        valid = self.fake_executable(self.root, 999998)
        self.assert_finds(valid, override=valid)


if __name__ == "__main__":
    unittest.main()
