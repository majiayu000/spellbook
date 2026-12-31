"""Exercise the code-film checker with synthetic, in-memory stereo WAVs."""
import contextlib
import io
from pathlib import Path
import runpy
import struct
import subprocess
import unittest
from unittest.mock import MagicMock, patch
import wave


CHECK = Path(__file__).resolve().parents[1] / "skills/code-film/scripts/check.py"


def check_audio(frames, *flags, run=None):
    audio = io.BytesIO()
    with wave.open(audio, "wb") as writer:
        writer.setparams((2, 2, 4, 0, "NONE", "not compressed"))
        writer.writeframes(b"".join(struct.pack("<hh", *pair) for pair in frames))
    audio.seek(0)
    reader = wave.open(audio, "rb")
    result = io.StringIO()
    fake_tools = subprocess.CompletedProcess([], 0, stdout="", stderr="")
    with contextlib.ExitStack() as stack:
        stack.enter_context(patch.dict("sys.modules", {"playwright.sync_api": MagicMock()}))
        stack.enter_context(patch("subprocess.run", return_value=fake_tools, side_effect=run))
        stack.enter_context(patch("wave.open", return_value=reader))
        stack.enter_context(patch("sys.argv", ["check.py", "film.html", "film.mp4", *flags]))
        stack.enter_context(contextlib.redirect_stdout(result))
        runpy.run_path(str(CHECK), run_name="__main__")
    return result.getvalue().splitlines()


class FilmAudioChecks(unittest.TestCase):
    def test_failed_media_tools_reject_even_a_valid_wav_sidecar(self):
        for failed, expected in (("ffprobe", ["ffprobe"]), ("ffmpeg", ["ffprobe", "ffmpeg"])):
            with self.subTest(failed=failed):
                calls = []

                def measure(args, **kwargs):
                    calls.append(args[0])
                    if args[0] == failed:
                        return subprocess.CompletedProcess(args, 7, "", "invalid media")
                    return subprocess.CompletedProcess(args, 0, "video", "")

                with self.assertRaisesRegex(SystemExit, rf"{failed} failed \(exit 7\): invalid media"):
                    check_audio([(0, 0)] * 4, "--level", "opening:0-1", run=measure)
                self.assertEqual(calls, expected)

    def test_section_rms_uses_both_channels_and_frame_bounds(self):
        flags = ("--level", "silent:0-1", "--level", "signal:1-2")
        for signal, expected in [((0, 16384), "-9.0"), ((16384, 0), "-9.0"),
                                 ((16384, -16384), "-6.0")]:
            with self.subTest(signal=signal):
                lines = check_audio([(0, 0)] * 4 + [signal] * 4, *flags)
                self.assertIn("silent: -inf", lines)
                self.assertIn(f"signal: {expected} dBFS", lines)

    def test_right_only_seam(self):
        frames = [(0, 0)] * 11000 + [(0, 16384)]
        self.assertIn("audio seam step 0.50000, typical 0.00000", check_audio(frames, "--loop"))

    def test_seed_window_fits_short_wav(self):
        lines = check_audio([(0, 0), (0, 16384), (0, 0)], "--loop")
        self.assertIn("audio seam step 0.00000, typical 0.50000", lines)


if __name__ == "__main__":
    unittest.main()
