"""Check the favicon ICO uses the same size-specific artwork as the PNGs."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


SCRIPT = Path(__file__).resolve().parents[1] / "skills/web-asset-generator/scripts/generate_favicons.py"


class FaviconFramesTest(unittest.TestCase):
    def test_ico_embeds_each_rendered_png(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            # The small logo should keep its detail on each independently sized canvas.
            logo = root / "logo.png"
            Image.new("RGBA", (10, 10), (13, 58, 144, 255)).save(logo)
            for icon_type in ("favicon", "all"):
                with self.subTest(icon_type=icon_type):
                    output = root / icon_type
                    subprocess.run(
                        [sys.executable, str(SCRIPT), str(logo), str(output), icon_type, "--validate"],
                        check=True, capture_output=True, text=True,
                    )
                    with Image.open(output / "favicon.ico") as ico:
                        self.assertEqual(ico.ico.sizes(), {(16, 16), (32, 32), (96, 96)})
                        for size in (16, 32, 96):
                            with self.subTest(size=size), Image.open(output / f"favicon-{size}x{size}.png") as png:
                                frame = ico.ico.getimage((size, size)).convert("RGBA")
                                self.assertTrue(frame.tobytes() == png.convert("RGBA").tobytes(),
                                                f"{size}px ICO artwork differs from its PNG")


if __name__ == "__main__":
    unittest.main()
