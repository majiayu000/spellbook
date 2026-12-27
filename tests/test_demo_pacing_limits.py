"""Numeric options must not silently disable a demo pacing check."""

import contextlib
import io
from pathlib import Path
import runpy
import sys
import unittest
from unittest import mock


SCRIPT = (Path(__file__).resolve().parents[1] / "skills" / "build-product-demo"
          / "scripts" / "analyze_demo_pacing.py")
OPTIONS = (
    "--silence-min-duration", "--freeze-min-duration",
    "--max-silence-ratio", "--max-silence-segment",
    "--max-low-motion-ratio", "--max-low-motion-segment",
)


class PacingLimitsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parse_args = staticmethod(runpy.run_path(str(SCRIPT))["parse_args"])

    def test_nonfinite_options_fail_before_media_analysis(self):
        for option in OPTIONS:
            for value in ("NaN", "inf", "-inf", "1e999"):
                with self.subTest(option=option, value=value):
                    stderr = io.StringIO()
                    with mock.patch.object(sys, "argv", ["pacing", "demo.mp4", f"{option}={value}"]):
                        with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as exc:
                            self.parse_args()
                    self.assertEqual(exc.exception.code, 2)
                    self.assertIn(option + ": expected a finite number", stderr.getvalue())

    def test_finite_options_keep_their_values(self):
        for option in OPTIONS:
            for text, expected in (("0", 0.0), ("1.25e-2", 0.0125)):
                with self.subTest(option=option, text=text):
                    with mock.patch.object(sys, "argv", ["pacing", "demo.mp4", option, text]):
                        args = self.parse_args()
                    self.assertEqual(getattr(args, option[2:].replace("-", "_")), expected)


if __name__ == "__main__":
    unittest.main()
