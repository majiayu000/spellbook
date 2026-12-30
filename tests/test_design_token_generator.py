"""Exercise both distributed design-token CLIs with synthetic brand colors."""

import colorsys
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path("skills/ui-design-system/scripts/design_token_generator.py")
PACKAGED = Path("plugins/spellbook-ui") / SCRIPT


def generate(script: Path, brand: str, style: str, output: str) -> str:
    return subprocess.check_output(
        [sys.executable, str(ROOT / script), brand, style, output], text=True
    )


def luminance(rgb: bytes) -> float:
    normalized = [channel / 255 for channel in rgb]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in normalized]
    return sum(value * weight for value, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


class DesignTokenTests(unittest.TestCase):
    def test_palette_lightens_and_darkens_around_exact_brand(self):
        for brand in (
            "#0F172A", "#fff4bc", "#00ff00", "#0000e0", "#292a29", "#000000", "#ffffff",
            "#2828b9", "#a3a3a3", "#fffffe", "#fefefe", "#000001", "#010101",
        ):
            with self.subTest(brand=brand):
                scale = json.loads(generate(SCRIPT, brand, "modern", "json"))["color"]["brand"]
                self.assertEqual(scale["500"], brand.lower())
                colors = [bytes.fromhex(scale[key][1:]) for key in sorted(scale, key=int)]
                for lighter, darker in zip(colors, colors[1:]):
                    # Black, white and rounded 8-bit channels can legitimately tie.
                    self.assertGreaterEqual(luminance(lighter), luminance(darker), scale)
                    self.assertGreaterEqual(
                        colorsys.rgb_to_hls(*(c / 255 for c in lighter))[1],
                        colorsys.rgb_to_hls(*(c / 255 for c in darker))[1],
                        scale,
                    )
                if brand != "#ffffff":
                    self.assertNotEqual(scale["400"], scale["500"])
                if brand != "#000000":
                    self.assertNotEqual(scale["600"], scale["500"])

    def test_packaged_and_standalone_exports_agree(self):
        for brand in ("#0f172a", "#fff4bc", "#2828b9", "#a3a3a3", "#fffffe", "#000001"):
            expected = json.loads(generate(SCRIPT, brand, "modern", "json"))["color"]["brand"]
            for script in (SCRIPT, PACKAGED):
                for style, output, prefix in (("classic", "css", "--"), ("playful", "scss", "$")):
                    with self.subTest(brand=brand, script=script, output=output):
                        css = generate(script, brand, style, output)
                        pattern = re.escape(prefix) + r"color-brand-(\d+): (#[0-9a-f]{6});"
                        self.assertEqual(dict(re.findall(pattern, css)), expected)
