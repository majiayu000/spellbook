"""Check EXIF-tagged inputs through the two web-asset generator CLIs."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/web-asset-generator/scripts"


class SourceOrientationTests(unittest.TestCase):
    def test_exports_match_visually_upright_pixels(self):
        cases = (
            ("generate_favicons.py", 6, Image.Transpose.ROTATE_270, ("SOURCE", "OUT", "all")),
            ("generate_og_images.py", 6, Image.Transpose.ROTATE_270, ("OUT", "--image", "SOURCE")),
            ("generate_og_images.py", 2, Image.Transpose.FLIP_LEFT_RIGHT,
             ("OUT", "--text", "Demo", "--logo", "SOURCE")),
        )
        for script, orientation, transform, args in cases:
            with self.subTest(script=script, args=args), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                tagged = root / "camera.jpg"
                upright = root / "upright.png"
                # The two ends must differ so both mirroring and rotation are visible.
                source = Image.new("RGB", (96, 48), "red")
                source.paste("blue", (48, 0, 96, 48))
                exif = Image.Exif()
                exif[274] = orientation
                source.save(tagged, exif=exif)
                with Image.open(tagged) as jpeg:
                    reference = jpeg.transpose(transform)
                    reference.info.clear()  # upright pixels carry no orientation tag
                    reference.save(upright)

                for path in (tagged, upright):
                    values = {"SOURCE": str(path), "OUT": str(root / path.stem)}
                    subprocess.run(
                        [sys.executable, str(SCRIPTS / script),
                         *(values.get(arg, arg) for arg in args), "--validate"],
                        check=True, capture_output=True, timeout=30,
                    )
                reference_files = sorted((root / upright.stem).glob("*.png"))
                self.assertTrue(reference_files)
                for path in reference_files:
                    with Image.open(path) as expected, Image.open(root / tagged.stem / path.name) as actual:
                        self.assertTrue(actual.tobytes() == expected.tobytes(), path.name)


if __name__ == "__main__":
    unittest.main()
