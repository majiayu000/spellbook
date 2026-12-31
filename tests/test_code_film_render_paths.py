"""Reject unsafe render destination aliases before any media work."""

import contextlib
import io
from pathlib import Path
import runpy
import tempfile
import types
import unittest
from unittest import mock


RENDER = Path(__file__).resolve().parents[1] / "skills/code-film/scripts/render.py"


class ReachedTemporaryFile(Exception):
    """Stop at the first media setup step; no encoder or browser is started."""


class FilmRenderPathTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def invoke(self, source, output):
        stderr = io.StringIO()
        api = types.ModuleType("playwright.sync_api")
        api.sync_playwright = mock.Mock(side_effect=AssertionError("no browser"))
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict("sys.modules", {
                "playwright": types.ModuleType("playwright"), "playwright.sync_api": api,
            }))
            stack.enter_context(mock.patch("sys.argv", [
                str(RENDER), str(source), str(output),
            ]))
            temporary = stack.enter_context(mock.patch(
                "tempfile.NamedTemporaryFile", side_effect=ReachedTemporaryFile,
            ))
            encoder = stack.enter_context(mock.patch(
                "subprocess.Popen", side_effect=AssertionError("no encoding"),
            ))
            stack.enter_context(contextlib.redirect_stderr(stderr))
            with self.assertRaises((SystemExit, ReachedTemporaryFile)) as caught:
                runpy.run_path(str(RENDER), run_name="__main__")
        encoder.assert_not_called()
        api.sync_playwright.assert_not_called()
        return caught.exception, temporary.called, stderr.getvalue()

    def assert_rejected(self, source, output, message):
        error, temporary, stderr = self.invoke(source, output)
        self.assertIsInstance(error, SystemExit)
        self.assertEqual(error.code, 2)
        self.assertFalse(temporary)
        self.assertIn(message, stderr)

    def test_non_mp4_destinations_rejected_before_media_setup(self):
        source = self.directory / "film.html"
        for name in ("clip.wav", "clip.webm", "clip", "clip.html"):
            with self.subTest(name=name):
                self.assert_rejected(
                    source, self.directory / name, "output must have an .mp4 extension",
                )

    def test_input_and_sidecar_aliases_rejected(self):
        output = self.directory / "clip.mp4"
        for source in (output, output.with_suffix(".wav")):
            with self.subTest(source=source.name):
                self.assert_rejected(source, output, "must be distinct files")

    def test_existing_symlink_and_hardlink_aliases_rejected(self):
        source = self.directory / "film.html"
        source.write_text("synthetic input", encoding="utf-8")
        output = self.directory / "clip.mp4"
        sidecar = self.directory / "clip.wav"
        with self.subTest(alias="sidecar symlink to input"):
            sidecar.symlink_to(source)
            self.assert_rejected(source, output, "must be distinct files")
        sidecar.unlink()
        with self.subTest(alias="output hardlink to input"):
            output.hardlink_to(source)
            self.assert_rejected(source, output, "must be distinct files")
        output.unlink()
        output.write_bytes(b"synthetic output")
        with self.subTest(alias="sidecar hardlink to output"):
            sidecar.hardlink_to(output)
            self.assert_rejected(source, output, "must be distinct files")
        self.assertEqual(source.read_text(encoding="utf-8"), "synthetic input")
        self.assertEqual(output.read_bytes(), b"synthetic output")

    def test_distinct_mp4_destinations_pass_preflight(self):
        source = self.directory / "film.html"
        for name in ("clip.mp4", "clip.MP4"):
            with self.subTest(name=name):
                error, temporary, stderr = self.invoke(source, self.directory / name)
                self.assertIsInstance(error, ReachedTemporaryFile)
                self.assertTrue(temporary)
                self.assertEqual(stderr, "")


if __name__ == "__main__":
    unittest.main()
