"""Validate API template package discovery without installing or building anything."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "skills/python-project/templates/api/pyproject.toml"


class PythonApiPackagingTests(unittest.TestCase):
    def test_src_layout_declares_build_backend(self):
        manifest = tomllib.loads(TEMPLATE.read_text(encoding="utf-8"))
        self.assertIn("build-system", manifest)
        self.assertEqual(manifest["build-system"]["build-backend"], "setuptools.build_meta")
        self.assertTrue(manifest["build-system"]["requires"])
        self.assertEqual(manifest["tool"]["setuptools"]["packages"]["find"]["where"], ["src"])
        self.assertEqual(manifest["project"]["scripts"]["myapp"], "myapp.__main__:main")

    @unittest.skipUnless(shutil.which("uv"), "needs uv for offline lock regression")
    def test_uv_locks_template_as_editable_package_without_installing(self):
        # Keep the template's packaging declarations intact; remove only the
        # external runtime/dev dependencies from this isolated fixture.
        source = TEMPLATE.read_text(encoding="utf-8")
        for field in ("dependencies", "dev-dependencies"):
            source, count = re.subn(
                rf"(?ms)^{field} = \[\n.*?^\]", f"{field} = []", source
            )
            self.assertEqual(count, 1, f"fixture expects one {field} array")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pyproject.toml").write_text(source, encoding="utf-8")
            package = root / "src/myapp"
            package.mkdir(parents=True)
            (package / "__init__.py").write_text("", encoding="utf-8")
            (package / "__main__.py").write_text("def main(): pass\n", encoding="utf-8")
            home = root / "home"
            home.mkdir()
            env = {"HOME": str(home), "USERPROFILE": str(home)}
            if "SystemRoot" in os.environ:
                env["SystemRoot"] = os.environ["SystemRoot"]
            completed = subprocess.run(
                [shutil.which("uv"), "lock", "--offline", "--no-index", "--no-build",
                 "--no-python-downloads", "--no-config", "--python", sys.executable,
                 "--cache-dir", str(root / "cache")],
                cwd=root, env=env, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
            package_entry = next(pkg for pkg in lock["package"] if pkg["name"] == "myapp")
            self.assertEqual(package_entry["source"], {"editable": "."})
            self.assertFalse((root / ".venv").exists())


if __name__ == "__main__":
    unittest.main()
