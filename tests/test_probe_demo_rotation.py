"""Check the delivery probe's display dimensions without requiring ffmpeg."""

import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/build-product-demo/scripts/probe_demo_media.py"
SPEC = importlib.util.spec_from_file_location("probe_demo_media_rotation", SCRIPT)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


class ProbeRotationTests(unittest.TestCase):
    def check_size(self, metadata, expected, reported, *, valid):
        with tempfile.TemporaryDirectory() as folder:
            media = Path(folder) / "demo.mp4"
            media.touch()
            stream = {"codec_type": "video", "width": 160, "height": 96, **metadata}
            payload = {"format": {"duration": "1"}, "streams": [stream]}
            argv = [str(SCRIPT), str(media), "--expect-width", str(expected[0]),
                    "--expect-height", str(expected[1])]
            stdout = io.StringIO()
            with (
                patch.object(probe.sys, "argv", argv),
                patch.object(probe.shutil, "which", return_value="ffprobe"),
                patch.object(probe.subprocess, "run") as ffprobe,
                redirect_stdout(stdout),
            ):
                ffprobe.return_value.stdout = json.dumps(payload)
                status = probe.main()
            command = ffprobe.call_args.args[0]
            entries = command[command.index("-show_entries") + 1]
            self.assertIn("stream_side_data=side_data_type,rotation", entries)
            self.assertIn("stream_tags=rotate", entries)
            report = json.loads(stdout.getvalue())
            self.assertEqual(status, 0 if valid else 1)
            self.assertEqual(report["valid"], valid)
            video = report["video"]
            self.assertEqual((video["width"], video["height"]), (160, 96))
            self.assertEqual((video["display_width"], video["display_height"]), reported)

    def test_quarter_turn_uses_portrait_delivery_size(self):
        for angle in (90, -90, 270):
            with self.subTest(angle=angle):
                meta = {"side_data_list": [{"side_data_type": "Display Matrix", "rotation": angle}],
                        "tags": {"rotate": "0"}}
                self.check_size(meta, (96, 160), (96, 160), valid=True)
                self.check_size(meta, (160, 96), (96, 160), valid=False)

    def test_absent_half_turn_and_legacy_tag(self):
        self.check_size({}, (160, 96), (160, 96), valid=True)
        self.check_size({"side_data_list": [{"side_data_type": "Display Matrix", "rotation": 180}]},
                        (160, 96), (160, 96), valid=True)
        self.check_size({"tags": {"rotate": "-90"}}, (96, 160), (96, 160), valid=True)

    def test_unresolved_matrix_cannot_certify_the_encoded_size(self):
        for matrix in ({"rotation": 45}, {}):
            with self.subTest(matrix=matrix):
                self.check_size({"side_data_list": [{"side_data_type": "Display Matrix", **matrix}]},
                                (160, 96), (None, None), valid=False)


if __name__ == "__main__":
    unittest.main()
