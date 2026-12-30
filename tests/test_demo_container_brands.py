"""Check MOV/MP4 delivery assertions despite ffprobe's shared demuxer name."""

import contextlib
import io
import json
import runpy
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/build-product-demo/scripts/probe_demo_media.py"
FAMILY = "mov,mp4,m4a,3gp,3g2,mj2"


class DemoContainerTests(unittest.TestCase):
    def test_container_assertions_use_brand_evidence(self):
        main = runpy.run_path(str(SCRIPT))["main"]
        for label, tags, expected, valid in (
            ("QuickTime as MP4", {"major_brand": "qt  ", "compatible_brands": "qt  "}, "mp4", False),
            ("QuickTime as MOV", {"major_brand": "qt  "}, "mov", True),
            ("MP4 as MOV", {"major_brand": "isom", "compatible_brands": "isomiso2mp41"}, "mov", False),
            ("MP4 as MP4", {"major_brand": "isom", "compatible_brands": "isomiso2mp41"}, "mp4", True),
            ("explicit MP4", {"major_brand": "mp42"}, "mov", False),
            ("3GP as 3GP", {"major_brand": "3gp4"}, "3gp", True),
            ("3GP as MP4", {"major_brand": "3gp4"}, "mp4", False),
            ("3GP as 3G2", {"major_brand": "3gp4"}, "3g2", False),
            ("3G2 as 3G2", {"major_brand": "3g2a"}, "3g2", True),
            ("3G2 as MOV", {"major_brand": "3g2a"}, "mov", False),
            ("3G2 as 3GP", {"major_brand": "3g2a"}, "3gp", False),
            ("unknown brand", {}, "mp4", True),
        ):
            with self.subTest(case=label):
                def ffprobe(argv, **kwargs):
                    fields = argv[argv.index("-show_entries") + 1].split(":")
                    selected = next((x.removeprefix("format_tags=").split(",") for x in fields
                                     if x.startswith("format_tags=")), [])
                    payload = {"format": {"duration": "1", "format_name": FAMILY,
                                          "tags": {k: v for k, v in tags.items() if k in selected}},
                               "streams": [{"codec_type": "video"}]}
                    return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(payload))

                # An existing harmless file stands in for media; only the probe is simulated.
                with patch.object(sys, "argv", ["probe", str(SCRIPT), "--expect-container", expected]), \
                     patch("shutil.which", return_value="ffprobe"), \
                     patch("subprocess.run", side_effect=ffprobe), \
                     contextlib.redirect_stdout(io.StringIO()) as out:
                    status = main()
                self.assertEqual(status, 0 if valid else 1)
                self.assertIs(json.loads(out.getvalue())["valid"], valid)


if __name__ == "__main__":
    unittest.main()
