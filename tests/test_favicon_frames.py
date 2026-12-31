"""Check the favicon ICO uses the same size-specific artwork as the PNGs."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


SCRIPT = Path(__file__).resolve().parents[1] / "skills/web-asset-generator/scripts/generate_favicons.py"


class FaviconFramesTest(unittest.TestCase):
    def test_wide_initials_fit_every_icon(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            subprocess.run(
                [sys.executable, str(SCRIPT), "--text", "WWWW", "--text-bg", "transparent",
                 str(output), "all", "--validate"],
                check=True, capture_output=True, text=True,
            )
            pngs = sorted(output.glob("*.png"))
            self.assertEqual(len(pngs), 6)
            for path in pngs:
                with self.subTest(path=path.name), Image.open(path) as image:
                    bounds = image.getchannel("A").getbbox()
                    self.assertIsNotNone(bounds)
                    left, top, right, bottom = bounds
                    self.assertGreater(min(left, top, image.width - right, image.height - bottom), 0)

    def test_source_cannot_be_replaced_by_any_selected_output(self):
        cases = (
            ("favicon", "favicon-16x16.png", "direct"),
            ("all", "android-chrome-512x512.png", "direct"),
            ("favicon", "favicon.ico", "hardlink"),
            ("app", "site.webmanifest", "hardlink"),
            ("all", "html-tags.txt", "symlink"),
        )
        for icon_type, name, kind in cases:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                output = root / "icons"
                output.mkdir()
                target = output / name
                source = target if kind == "direct" else root / "source.png"
                Image.new("RGB", (83, 37), "blue").save(source, format="PNG")
                if kind == "hardlink":
                    target.hardlink_to(source)
                elif kind == "symlink":
                    try:
                        target.symlink_to(source)
                    except (OSError, NotImplementedError) as exc:
                        self.skipTest(f"symlink unavailable: {exc}")
                original = source.read_bytes()
                result = subprocess.run(
                    [sys.executable, str(SCRIPT), str(source), str(output), icon_type, "--validate"],
                    capture_output=True, text=True,
                )
                self.assertEqual(source.read_bytes(), original)
                self.assertEqual({p.name for p in output.iterdir()}, {name})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("would overwrite input", result.stderr)

    def test_unselected_icon_name_can_still_be_the_input(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            source = output / "favicon-16x16.png"
            Image.new("RGB", (83, 37), "blue").save(source)
            original = source.read_bytes()
            subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(output), "app", "--validate"],
                check=True, capture_output=True, text=True,
            )
            self.assertEqual(source.read_bytes(), original)
            self.assertTrue((output / "site.webmanifest").is_file())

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
