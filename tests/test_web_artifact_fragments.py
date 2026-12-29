"""The single-file bundler must keep fragment selection when embedding assets."""

import base64
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


BUNDLE = Path(__file__).resolve().parents[1] / "skills/web-artifacts-builder/scripts/bundle-artifact.sh"
SVG = '<svg xmlns="http://www.w3.org/2000/svg"><view id="left" viewBox="0 0 8 8"/><view id="right" viewBox="8 0 8 8"/></svg>'


@unittest.skipUnless(shutil.which("node") and shutil.which("bash"), "requires Node and Bash")
class TestLocalAssetFragments(unittest.TestCase):
    def check_bundle(self, kind, source, expected):
        with tempfile.TemporaryDirectory() as directory:
            self.verify_files(Path(directory), kind, source, expected)

    def test_html(self):
        self.check_bundle("html", '<img src="views.svg#left"><img src="views.svg#right">',
                          ["#left", "#right"])

    def test_css(self):
        self.check_bundle("css", '.a {background:url(views.svg?v=1#left)} .b {background:url("views.svg#right")}',
                          ["#left", "#right"])

    def test_javascript(self):
        self.check_bundle("js", 'const a = "views.svg?v=1#left", b = "views.svg#right";',
                          ["#left", "#right"])

    def test_no_fragment(self):
        self.check_bundle("html", '<img src="views.svg"><img src="views.svg?v=1">', ["", ""])

    def verify_files(self, tmp_path, kind, source, expected):
        # Supply a frozen Parcel output. Do not fetch packages or run a live build.
        (tmp_path / "node_modules").mkdir()
        (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")
        fixture = tmp_path / "built"
        fixture.mkdir()
        (fixture / "views.svg").write_text(SVG, encoding="utf-8")
        if kind == "html":
            html = source
        else:
            file = "app." + kind
            (fixture / file).write_text(source, encoding="utf-8")
            html = (f'<link rel="stylesheet" href="{file}">' if kind == "css"
                    else f'<script src="{file}"></script>')
        (fixture / "index.html").write_text(html, encoding="utf-8")
        shim = tmp_path / "npx"
        shim.write_text("#!/bin/sh\nset -eu\nmkdir dist-artifact\ncp built/* dist-artifact/\n", encoding="utf-8")
        shim.chmod(0o755)
        subprocess.run(["bash", str(BUNDLE)], cwd=tmp_path, check=True,
                       env={**os.environ, "NODE_OPTIONS": "--input-type=module", "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"]})
        out = (tmp_path / "bundle.html").read_text(encoding="utf-8")
        data = "data:image/svg+xml;base64," + base64.b64encode(SVG.encode()).decode()
        self.assertEqual(out.count(data), 2)
        self.assertEqual(re.findall(re.escape(data) + r"([^\s\"'<>),;]*)", out), expected)
        self.assertNotIn("views.svg", out)
        self.assertNotIn("?v=1", out)


if __name__ == "__main__":
    unittest.main()
