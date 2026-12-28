"""Non-finite delivery expectations must not disable numeric video checks."""

import importlib.util
import json
from pathlib import Path
import sys
from unittest import mock

import pytest


SCRIPT = (Path(__file__).resolve().parents[1] / "skills" / "build-product-demo"
          / "scripts" / "probe_demo_media.py")
SPEC = importlib.util.spec_from_file_location("probe_demo_limits", SCRIPT)
PROBE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROBE)

OPTIONS = (
    "--expect-fps", "--fps-tolerance", "--expect-duration", "--duration-tolerance",
    "--min-duration", "--max-duration",
)


@pytest.mark.parametrize("option", OPTIONS)
@pytest.mark.parametrize("value", ["NaN", "inf", "-inf", "1e999"])
def test_nonfinite_options_fail_before_media_probe(tmp_path, capsys, option, value):
    media = tmp_path / "demo.mp4"
    media.touch()
    report = tmp_path / "delivery.json"
    argv = [str(SCRIPT), str(media), "--json-out", str(report), f"{option}={value}"]
    # The mock is only a fallback if parsing wrongly allows the request.
    payload = {"format": {"duration": "2"}, "streams": [
        {"codec_type": "video", "width": 160, "height": 96, "avg_frame_rate": "24/1"},
    ]}
    with (mock.patch.object(sys, "argv", argv),
          mock.patch.object(PROBE.shutil, "which", return_value="ffprobe"),
          mock.patch.object(PROBE.subprocess, "run") as ffprobe):
        ffprobe.return_value.stdout = json.dumps(payload)
        with pytest.raises(SystemExit) as exc:
            PROBE.main()
        assert exc.value.code == 2
        ffprobe.assert_not_called()
    captured = capsys.readouterr()
    assert captured.out == ""
    assert option + ": expected a finite number" in captured.err
    assert not report.exists()


@pytest.mark.parametrize("option", OPTIONS)
@pytest.mark.parametrize("text,expected", [("0", 0.0), ("2.4e1", 24.0), ("0.125", 0.125)])
def test_finite_option_values_unchanged(option, text, expected):
    with mock.patch.object(sys, "argv", [str(SCRIPT), "demo.mp4", f"{option}={text}"]):
        args = PROBE.parse_cli_args()
    assert getattr(args, option[2:].replace("-", "_")) == expected
