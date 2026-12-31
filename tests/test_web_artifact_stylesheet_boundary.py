"""Keep inlined stylesheet text inside its HTML raw-text element."""

from html.parser import HTMLParser
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


BUNDLE = Path(__file__).resolve().parents[1] / "skills/web-artifacts-builder/scripts/bundle-artifact.sh"


class StyleParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.styles = []
        self.inside_style = False
        self.outside_text = []

    def handle_starttag(self, tag, attrs):
        if tag == "style":
            self.styles.append("")
            self.inside_style = True

    def handle_endtag(self, tag):
        if tag == "style":
            self.inside_style = False

    def handle_data(self, data):
        if self.inside_style:
            self.styles[-1] += data
        else:
            self.outside_text.append(data)


@unittest.skipUnless(shutil.which("node") and shutil.which("bash"), "requires Node and Bash")
class TestStylesheetBoundary(unittest.TestCase):
    def assert_inlined(self, css, expected):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "node_modules").mkdir()
            (root / "index.html").write_text("<html></html>", encoding="utf-8")
            fixture = root / "built"
            fixture.mkdir()
            (fixture / "app.css").write_text(css, encoding="utf-8")
            (fixture / "index.html").write_text(
                '<link rel="stylesheet" href="app.css"><p>after</p>', encoding="utf-8")
            # Frozen Parcel output; never invoke the package manager or fetch packages.
            shim = root / "npx"
            shim.write_text("#!/bin/sh\nset -eu\nmkdir dist-artifact\ncp built/* dist-artifact/\n",
                            encoding="utf-8")
            shim.chmod(0o755)
            subprocess.run(["bash", str(BUNDLE)], cwd=root, check=True,
                           capture_output=True, text=True,
                           env={"PATH": str(root) + os.pathsep + os.environ["PATH"],
                                "HOME": str(root), "NODE_OPTIONS": "--input-type=module"})
            parser = StyleParser()
            parser.feed((root / "bundle.html").read_text(encoding="utf-8"))
            parser.close()
            self.assertEqual(parser.styles, [expected])
            self.assertEqual(parser.outside_text, ["after"])

    def test_literal_end_tag(self):
        css = '.first::before {content: "</style>";} .tail {color: red;}'
        self.assert_inlined(css, css.replace("</style>", r"<\/style>"))

    def test_mixed_case_and_comment(self):
        css = '/* </STYLE> */ .first::before {content: "</sTyLe >";} .tail {color: blue;}'
        self.assert_inlined(css, css.replace("</STYLE>", r"<\/STYLE>").replace(
            "</sTyLe >", r"<\/sTyLe >"))

    def test_unchanged_ordinary_stylesheet(self):
        css = '.first::before {content: "<sample>";} .tail {color: green;}'
        self.assert_inlined(css, css)


if __name__ == "__main__":
    unittest.main()
