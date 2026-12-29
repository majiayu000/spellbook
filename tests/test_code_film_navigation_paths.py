"""The Chrome navigation URL must preserve the user's actual project path."""
from contextlib import ExitStack
from pathlib import Path
import sys
import types
import unittest
from unittest import mock
from urllib.parse import urlsplit

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "code-film" / "scripts"


class ReachedNavigation(Exception):
    pass


class FilmFileUrlTests(unittest.TestCase):
    def check_url(self, name, directory, filename):
        script = SCRIPTS / name
        source = script.read_text(encoding="utf-8")
        folder = (Path.cwd() / directory).resolve()
        html = folder / (filename if name == "render.py" else "sheet.html")
        args = ([str(html), str(folder / "clip.mp4")] if name == "render.py"
                else [str(folder / "actor.js"), str(folder), "--no-walk"])
        api = types.ModuleType("playwright.sync_api")
        api.sync_playwright = mock.MagicMock()
        page = api.sync_playwright.return_value.__enter__.return_value.chromium.launch.return_value.new_page.return_value
        page.goto.side_effect = ReachedNavigation
        with ExitStack() as stack:
            stack.enter_context(mock.patch.dict(sys.modules, {"playwright": types.ModuleType("playwright"),
                                                              "playwright.sync_api": api}))
            stack.enter_context(mock.patch.object(sys, "argv", [str(script), *args]))
            for action in ("mkdir", "read_text", "write_text"):
                stack.enter_context(mock.patch.object(Path, action, return_value=""))
            stack.enter_context(mock.patch("tempfile.NamedTemporaryFile"))
            stack.enter_context(mock.patch("subprocess.Popen"))
            with self.assertRaises(ReachedNavigation):
                exec(compile(source, str(script), "exec"), {"__name__": "__main__", "__file__": str(script)})
        page.goto.assert_called_once()
        uri = urlsplit(page.goto.call_args.args[0])
        self.assertEqual((uri.query, uri.fragment), ("render=1", ""))
        self.assertEqual(uri._replace(query="").geturl(), html.as_uri())

    def test_render_ordinary_name(self):
        self.check_url("render.py", "film", "scene.html")

    def test_render_fragment_in_filename(self):
        self.check_url("render.py", "film", "scene#2.html")

    def test_render_encoded_space_literal(self):
        self.check_url("render.py", "film", "scene%20two.html")

    def test_character_sheet_ordinary_name(self):
        self.check_url("character_sheet.py", "actors", "")

    def test_character_sheet_fragment_in_directory(self):
        self.check_url("character_sheet.py", "actors#2", "")

    def test_character_sheet_encoded_space_literal(self):
        self.check_url("character_sheet.py", "actors%20two", "")
