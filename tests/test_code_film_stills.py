"""Exercise the stills CLI in a shared output directory without browser dependencies."""

import io
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/code-film/scripts/stills.py"


class StillsOutputTests(unittest.TestCase):
    def invoke(self, out, fail=None):
        api = MagicMock()
        launch = api.sync_playwright.return_value.__enter__.return_value.chromium.launch
        if fail == "browser":
            launch.side_effect = RuntimeError("browser unavailable")
        launch.return_value.new_page.return_value.evaluate.return_value = "data:image/jpeg;base64,ZnJhbWU="
        used = []

        def encode(args, *, check):
            if fail == "ffmpeg":
                raise RuntimeError("encoder failed")
            used.extend(Path(args[i + 1]).name for i, arg in enumerate(args) if arg == "-i")
            Path(args[-1]).write_bytes(b"sheet")

        stdout = io.StringIO()
        with patch.dict(sys.modules, {"playwright": MagicMock(), "playwright.sync_api": api}), \
             patch.object(sys, "argv", [str(SCRIPT), "fixture.html", str(out), "1,2"]), \
             patch("subprocess.run", side_effect=encode), redirect_stdout(stdout):
            runpy.run_path(str(SCRIPT), run_name="__main__")
        return used, stdout.getvalue()

    def test_unrelated_jpegs_survive_and_only_current_frames_go_into_sheet(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            for name in ("artwork.jpg", "texture.jpg", "sheet4.jpg"):
                (out / name).write_bytes(b"original")
            used, report = self.invoke(out)
            self.assertEqual(used, ["t001.00.jpg", "t002.00.jpg"])
            self.assertEqual(report.strip(), f"sheets: {out / 'sheet0.jpg'}")
            for name in ("artwork.jpg", "texture.jpg", "sheet4.jpg"):
                self.assertEqual((out / name).read_bytes(), b"original")
            self.assertEqual((out / "t001.00.jpg").read_bytes(), b"frame")
            self.assertEqual((out / "sheet0.jpg").read_bytes(), b"sheet")

    def test_failed_render_preserves_source_and_previous_outputs(self):
        for failure in ("browser", "ffmpeg"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                before = {"artwork.jpg": b"source", "t001.00.jpg": b"old frame", "sheet0.jpg": b"old sheet"}
                for name, data in before.items():
                    (out / name).write_bytes(data)
                with self.assertRaises(RuntimeError):
                    self.invoke(out, failure)
                self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()}, before)
