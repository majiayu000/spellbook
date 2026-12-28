from __future__ import annotations

import argparse
import importlib.util
import io
import json
import math
from pathlib import Path
import subprocess
import sys
from types import ModuleType
from unittest import mock

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = REPO_ROOT / "skills" / "build-product-demo" / "scripts"


def _load_script(name: str) -> ModuleType:
    path = SCRIPT_DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VALIDATOR = _load_script("validate_demo_plan")
PROBE = _load_script("probe_demo_media")
PACING = _load_script("analyze_demo_pacing")


def _beat(
    beat_id: str,
    start: float,
    end: float,
    *,
    beat_type: str = "normal",
    truth_mode: str = "live",
    surface: str = "native",
    events: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    return {
        "id": beat_id,
        "type": beat_type,
        "start_seconds": start,
        "end_seconds": end,
        "claim": "The product changes state.",
        "visible_action": "Show the state changing.",
        "audience_before": f"Before {beat_id}",
        "audience_after": f"After {beat_id}",
        "entry_state": f"Entry {beat_id}",
        "exit_state": f"Exit {beat_id}",
        "narration": "Watch the result.",
        "audio_intent": "Action and narration land together.",
        "truth_mode": truth_mode,
        "surface": surface,
        "events": events
        or [
            {
                "at_seconds": start + 0.5,
                "kind": "product_action",
                "description": "The product responds.",
            }
        ],
        "evidence": [] if beat_type == "title" else ["evidence/result.json"],
        "cut_reason": "The audience is ready for the next proof.",
    }


def _valid_plan() -> dict[str, object]:
    return {
        "schema_version": 2,
        "product": {
            "name": "Example",
            "repository": "https://example.com/repository",
            "revision": "abc123",
        },
        "audience": "Developers",
        "proof_proposition": "The product produces a visible result.",
        "reference_benchmark": "reference/demo.mp4",
        "duration_seconds": 4,
        "max_information_gap_seconds": 5,
        "max_attention_gap_seconds": 5,
        "first_product_action_seconds": 1,
        "native_surface_target_ratio": 1.0,
        "delivery": {
            "width": 1920,
            "height": 1080,
            "fps": 29.97,
            "container": "mp4",
            "video_codec": "h264",
            "audio_codec": "aac",
            "duration_tolerance_seconds": 0.25,
        },
        "truth_boundary": {
            "live": ["real product path"],
            "deterministic": [],
            "composite": [],
            "excluded": [],
        },
        "beats": [_beat("proof", 0, 4)],
    }


def test_validator_requires_integer_schema_version() -> None:
    plan = _valid_plan()
    plan["schema_version"] = 2.0

    errors = VALIDATOR.validate_plan(plan)

    assert "schema_version must be integer 2" in errors


@pytest.mark.parametrize(
    ("path", "bad_value"),
    [
        (("beats", 0, "type"), []),
        (("beats", 0, "truth_mode"), {}),
        (("beats", 0, "surface"), []),
        (("beats", 0, "events", 0, "kind"), {}),
    ],
)
def test_validator_reports_non_string_enums(
    path: tuple[object, ...], bad_value: object
) -> None:
    plan = _valid_plan()
    target: object = plan
    for part in path[:-1]:
        target = target[part]  # type: ignore[index]
    target[path[-1]] = bad_value  # type: ignore[index]

    errors = VALIDATOR.validate_plan(plan)

    assert any("must be one of" in error for error in errors)


@pytest.mark.parametrize(("field", "value"), [("width", 1920.0), ("height", 1080.5)])
def test_validator_requires_integer_dimensions(field: str, value: float) -> None:
    plan = _valid_plan()
    plan["delivery"][field] = value  # type: ignore[index]

    errors = VALIDATOR.validate_plan(plan)

    assert f"delivery.{field} must be a positive integer" in errors


@pytest.mark.parametrize("field", ["video_codec", "audio_codec"])
def test_validator_requires_delivery_codecs(field: str) -> None:
    plan = _valid_plan()
    del plan["delivery"][field]  # type: ignore[index]

    errors = VALIDATOR.validate_plan(plan)

    assert f"delivery.{field} must be a non-empty string" in errors


def test_validator_requires_reason_for_duration_tolerance_override() -> None:
    plan = _valid_plan()
    plan["delivery"]["duration_tolerance_seconds"] = 0.5  # type: ignore[index]

    errors = VALIDATOR.validate_plan(plan)

    assert "delivery.duration_tolerance_reason must be a non-empty string" in errors


@pytest.mark.parametrize("truth_mode", ["live", "deterministic", "composite"])
def test_validator_requires_disclosure_for_used_truth_mode(truth_mode: str) -> None:
    plan = _valid_plan()
    plan["truth_boundary"][truth_mode] = []  # type: ignore[index]
    plan["beats"] = [
        _beat(
            "proof",
            0,
            4,
            truth_mode=truth_mode,
            surface="native" if truth_mode != "composite" else "composite",
        )
    ]

    errors = VALIDATOR.validate_plan(plan)

    assert f"truth_boundary.{truth_mode} must disclose the used truth mode" in errors


def test_validator_rejects_unbounded_integer_without_traceback() -> None:
    plan = _valid_plan()
    plan["duration_seconds"] = 10**1000

    errors = VALIDATOR.validate_plan(plan)

    assert "duration_seconds must be a positive number" in errors


def test_validator_rejects_event_at_final_media_endpoint() -> None:
    plan = _valid_plan()
    plan["beats"] = [
        _beat(
            "proof",
            0,
            4,
            events=[
                {
                    "at_seconds": 4,
                    "kind": "product_action",
                    "description": "An unrenderable endpoint action.",
                }
            ],
        )
    ]

    errors = VALIDATOR.validate_plan(plan)

    assert "beats[0].events[0].at_seconds must fall inside its beat" in errors
    assert "plan must contain at least one product_action event" in errors


@pytest.mark.parametrize("when", [4, 4.02])
def test_rounded_beat_end_cannot_extend_the_product_action_window(when: float) -> None:
    plan = _valid_plan()
    plan["first_product_action_seconds"] = 4
    plan["beats"] = [
        _beat(
            "proof",
            0,
            4.04,
            events=[
                {"at_seconds": when, "kind": "product_action", "description": "Too late."}
            ],
        )
    ]

    errors = VALIDATOR.validate_plan(plan)

    assert "beats[0].events[0].at_seconds must fall inside the declared duration" in errors
    assert "plan must contain at least one product_action event" in errors


def test_rounded_beat_end_still_accepts_in_range_events_only() -> None:
    plan = _valid_plan()
    events: list[dict[str, object]] = [
        {"at_seconds": 0.5, "kind": "product_action", "description": "Start."},
        {"at_seconds": math.nextafter(4, 0), "kind": "result", "description": "Visible result."},
    ]
    plan["beats"] = [_beat("proof", 0, 4.04, events=events)]

    assert VALIDATOR.validate_plan(plan) == []

    events[1]["at_seconds"] = 4
    assert VALIDATOR.validate_plan(plan) == [
        "beats[0].events[1].at_seconds must fall inside the declared duration"
    ]


def test_title_or_composite_events_do_not_satisfy_first_native_product_action() -> None:
    plan = _valid_plan()
    plan["duration_seconds"] = 4
    plan["native_surface_target_ratio"] = 0.75
    plan["beats"] = [
        _beat(
            "title",
            0,
            1,
            beat_type="title",
            truth_mode="title",
            surface="title",
            events=[
                {
                    "at_seconds": 0.2,
                    "kind": "product_action",
                    "description": "A claim card animates.",
                }
            ],
        ),
        _beat(
            "native-proof",
            1,
            4,
            events=[
                {
                    "at_seconds": 2,
                    "kind": "product_action",
                    "description": "The native product responds.",
                }
            ],
        ),
    ]

    errors = VALIDATOR.validate_plan(plan)

    assert any("first product action occurs at 2.000s" in error for error in errors)


def test_declared_native_surface_exception_allows_a_lower_target() -> None:
    plan = _valid_plan()
    plan["truth_boundary"]["composite"] = ["physical installation composite"]  # type: ignore[index]
    plan["native_surface_target_ratio"] = 0.25
    plan["native_surface_exception"] = (
        "The physical installation is the proof surface; native UI appears only for setup."
    )
    plan["beats"] = [
        _beat("native-setup", 0, 1),
        _beat(
            "installation",
            1,
            4,
            truth_mode="composite",
            surface="composite",
            events=[
                {
                    "at_seconds": 2,
                    "kind": "reveal",
                    "description": "The installation changes visibly.",
                }
            ],
        ),
    ]

    assert VALIDATOR.validate_plan(plan) == []


def test_zero_native_exception_allows_composite_product_action() -> None:
    plan = _valid_plan()
    plan["truth_boundary"]["composite"] = ["physical installation composite"]  # type: ignore[index]
    plan["native_surface_target_ratio"] = 0
    plan["native_surface_exception"] = "The physical installation is the proof surface."
    plan["beats"] = [
        _beat(
            "installation",
            0,
            4,
            truth_mode="composite",
            surface="composite",
        )
    ]

    assert VALIDATOR.validate_plan(plan) == []


def test_native_exception_is_rejected_without_a_lower_target() -> None:
    plan = _valid_plan()
    plan["native_surface_target_ratio"] = 0.6
    plan["native_surface_exception"] = "This exception is not needed for the target."
    plan["beats"] = [
        _beat(
            "title",
            0,
            1.6,
            beat_type="title",
            truth_mode="title",
            surface="title",
            events=[
                {"at_seconds": 0.5, "kind": "reveal", "description": "A title appears."}
            ],
        ),
        _beat("native-proof", 1.6, 4),
    ]

    errors = VALIDATOR.validate_plan(plan)

    assert "native_surface_exception is only allowed for a target below 0.6" in errors
    assert any("explanatory surface ratio is 0.400" in error for error in errors)


def test_validator_bounds_cumulative_boundary_gaps() -> None:
    plan = _valid_plan()
    plan["duration_seconds"] = 0.3
    plan["native_surface_target_ratio"] = 0.6
    plan["beats"] = [
        _beat(
            "first",
            0,
            0.06,
            events=[
                {"at_seconds": 0.01, "kind": "product_action", "description": "First action."}
            ],
        ),
        _beat(
            "second",
            0.10,
            0.16,
            events=[
                {"at_seconds": 0.11, "kind": "result", "description": "Second result."}
            ],
        ),
        _beat(
            "third",
            0.20,
            0.30,
            events=[
                {"at_seconds": 0.21, "kind": "result", "description": "Third result."}
            ],
        ),
    ]

    errors = VALIDATOR.validate_plan(plan)

    assert "aggregate beat gaps total 0.080s, above tolerance 0.050s" in errors


def test_explanatory_surface_limit_requires_a_declared_exception() -> None:
    plan = _valid_plan()
    plan["first_product_action_seconds"] = 3
    plan["native_surface_target_ratio"] = 0.6
    plan["beats"] = [
        _beat(
            "title",
            0,
            1.6,
            beat_type="title",
            truth_mode="title",
            surface="title",
            events=[
                {
                    "at_seconds": 0.5,
                    "kind": "reveal",
                    "description": "A claim card appears.",
                }
            ],
        ),
        _beat("native-proof", 1.6, 4),
    ]

    errors = VALIDATOR.validate_plan(plan)

    assert any("explanatory surface ratio is 0.400" in error for error in errors)


def test_title_beat_cannot_claim_the_native_surface() -> None:
    plan = _valid_plan()
    title = _beat(
        "title",
        0,
        4,
        beat_type="title",
        truth_mode="title",
        surface="native",
        events=[
            {
                "at_seconds": 0.5,
                "kind": "reveal",
                "description": "A title appears.",
            }
        ],
    )
    plan["beats"] = [title]

    errors = VALIDATOR.validate_plan(plan)

    assert "beats[0].surface must be 'title' for a title beat" in errors


def test_title_truth_mode_requires_a_title_beat_and_surface() -> None:
    plan = _valid_plan()
    beat = _beat("fake-native-proof", 0, 4, truth_mode="title", surface="native")
    beat["evidence"] = []
    plan["beats"] = [beat]

    errors = VALIDATOR.validate_plan(plan)

    assert "beats[0].type must be 'title' when truth_mode is 'title'" in errors
    assert "beats[0].surface must be 'title' when truth_mode is 'title'" in errors


def test_title_beat_requires_title_truth_mode() -> None:
    plan = _valid_plan()
    beat = _beat(
        "misclassified-title",
        0,
        4,
        beat_type="title",
        truth_mode="live",
        surface="title",
    )
    beat["evidence"] = ["evidence/title.json"]
    plan["beats"] = [beat]

    errors = VALIDATOR.validate_plan(plan)

    assert "beats[0].truth_mode must be 'title' for a title beat" in errors


def test_title_surface_requires_title_beat_and_truth_mode() -> None:
    plan = _valid_plan()
    plan["beats"] = [_beat("claim-card", 0, 4, truth_mode="live", surface="title")]

    errors = VALIDATOR.validate_plan(plan)

    assert "beats[0].type must be 'title' for a title surface" in errors
    assert "beats[0].truth_mode must be 'title' for a title surface" in errors


def test_validator_counts_both_endpoint_gaps_in_global_tolerance() -> None:
    plan = _valid_plan()
    plan["beats"] = [_beat("proof", 0.04, 3.96)]

    errors = VALIDATOR.validate_plan(plan)

    assert "aggregate beat gaps total 0.080s, above tolerance 0.050s" in errors


def test_plan_validation_report_uses_plan_basename(tmp_path: Path) -> None:
    plan_path = tmp_path / "client-name" / "beat-plan.json"
    plan_path.parent.mkdir()
    plan_path.write_text(json.dumps(_valid_plan()), encoding="utf-8")
    stdout = io.StringIO()
    with (
        mock.patch.object(sys, "argv", ["validate_demo_plan.py", str(plan_path)]),
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = VALIDATOR.main()

    report = json.loads(stdout.getvalue())
    assert result == 0
    assert report["plan"] == "beat-plan.json"


def _probe_args(media: Path, **overrides: object) -> argparse.Namespace:
    values: dict[str, object] = {
        "media": media,
        "expect_width": 1920,
        "expect_height": 1080,
        "expect_fps": 30.0,
        "fps_tolerance": 0.1,
        "expect_duration": 60.0,
        "duration_tolerance": 0.25,
        "min_duration": None,
        "max_duration": None,
        "expect_container": "mp4",
        "expect_video_codec": None,
        "expect_audio_codec": None,
        "require_audio": True,
        "json_out": None,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def _ffprobe_result(
    *,
    duration: float = 60.0,
    container: str = "mov,mp4,m4a,3gp,3g2,mj2",
    average_frame_rate: str = "30/1",
    real_frame_rate: str = "30/1",
) -> subprocess.CompletedProcess[str]:
    payload = {
        "format": {"duration": str(duration), "format_name": container},
        "streams": [
            {
                "index": 0,
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1920,
                "height": 1080,
                "avg_frame_rate": average_frame_rate,
                "r_frame_rate": real_frame_rate,
            },
            {
                "index": 1,
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "48000",
                "channels": 2,
            },
        ],
    }
    return subprocess.CompletedProcess([], 0, json.dumps(payload), "")


def _probe_with_cover(has_video: bool) -> str:
    payload = json.loads(_ffprobe_result().stdout)
    video, audio = payload["streams"]
    cover = {
        "index": 0,
        "codec_type": "video",
        "codec_name": "mjpeg",
        "disposition": {"attached_pic": 1},
        "duration": "60",
    }
    audio["duration"] = "60"
    # Index 2 can be e.g. a subtitle track. Never renumber after filtering.
    video.update(index=3, duration="60", disposition={"attached_pic": 0})
    payload["streams"] = [cover, audio, video] if has_video else [cover, audio]
    return json.dumps(payload)


@pytest.mark.parametrize("has_video", [False, True])
def test_probe_does_not_count_cover_art_as_video(tmp_path: Path, has_video: bool) -> None:
    media = tmp_path / "demo.mp4"
    media.touch()
    stdout = io.StringIO()
    with (
        mock.patch.object(sys, "argv", ["probe_demo_media.py", str(media), "--require-audio"]),
        mock.patch.object(PROBE.shutil, "which", return_value="/usr/bin/ffprobe"),
        mock.patch.object(
            PROBE.subprocess, "run",
            return_value=subprocess.CompletedProcess([], 0, _probe_with_cover(has_video), ""),
        ) as run,
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = PROBE.main()

    command = run.call_args.args[0]
    assert "stream_disposition=attached_pic" in command[command.index("-show_entries") + 1]
    report = json.loads(stdout.getvalue())
    if has_video:
        assert result == 0
        assert report["video"]["codec"] == "h264"
    else:
        assert result == 1
        assert report["video"] is None
        assert "no video stream" in report["errors"]


@pytest.mark.parametrize("has_video", [False, True])
def test_pacing_maps_only_non_cover_streams(tmp_path: Path, has_video: bool) -> None:
    media = tmp_path / "demo.mp4"
    media.touch()
    stdout = io.StringIO()
    with (
        mock.patch.object(sys, "argv", ["analyze_demo_pacing.py", str(media)]),
        mock.patch.object(PACING.shutil, "which", return_value="/usr/bin/ffmpeg"),
        mock.patch.object(PACING, "run", side_effect=[_probe_with_cover(has_video), "", ""]) as run,
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = PACING.main()

    probe, *commands = [call.args[0] for call in run.call_args_list]
    assert "stream_disposition=attached_pic" in probe[probe.index("-show_entries") + 1]
    mapped = [command[command.index("-map") + 1] for command in commands]
    assert mapped == (["0:1", "0:3"] if has_video else ["0:1"])
    report = json.loads(stdout.getvalue())
    assert [s["index"] for s in report["stream_durations_seconds"]] == ([1, 3] if has_video else [1])
    if has_video:
        assert result == 0
        assert report["valid"] is True
    else:
        assert result == 1
        assert "media has no video stream" in report["errors"]


def test_probe_validates_average_frame_rate_for_variable_rate_media(tmp_path: Path) -> None:
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"video")
    stdout = io.StringIO()
    with (
        mock.patch.object(PROBE, "parse_cli_args", return_value=_probe_args(media)),
        mock.patch.object(PROBE.shutil, "which", return_value="/usr/bin/ffprobe"),
        mock.patch.object(
            PROBE.subprocess,
            "run",
            return_value=_ffprobe_result(average_frame_rate="15/1", real_frame_rate="30/1"),
        ),
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = PROBE.main()

    report = json.loads(stdout.getvalue())
    assert result == 1
    assert any("frame rate is 15.0" in error for error in report["errors"])


@pytest.mark.parametrize(
    ("rate", "duration", "error"),
    [
        ("299/10", 59.9, None),
        ("301/10", 60.1, None),
        ("29899999/1000000", 59.9, "frame rate"),
        ("30100001/1000000", 60.1, "frame rate"),
        ("299/10", 59.899999, "duration"),
        ("301/10", 60.100001, "duration"),
    ],
)
def test_probe_includes_decimal_tolerance_endpoints(
    tmp_path: Path, rate: str, duration: float, error: str | None
) -> None:
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"video")
    stdout = io.StringIO()
    argv = [
        "probe_demo_media.py", str(media), "--expect-fps", "30",
        "--expect-duration", "60", "--duration-tolerance", "0.1",
    ]
    with (
        mock.patch.object(sys, "argv", argv),
        mock.patch.object(PROBE.shutil, "which", return_value="/usr/bin/ffprobe"),
        mock.patch.object(
            PROBE.subprocess,
            "run",
            return_value=_ffprobe_result(average_frame_rate=rate, duration=duration),
        ),
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = PROBE.main()

    report = json.loads(stdout.getvalue())
    assert result == (0 if error is None else 1)
    assert report["valid"] == (error is None)
    if error is None:
        assert report["errors"] == []
    else:
        assert len(report["errors"]) == 1
        assert report["errors"][0].startswith(error)


def test_probe_refuses_to_overwrite_media_with_report(tmp_path: Path) -> None:
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"video")
    with (
        mock.patch.object(
            PROBE,
            "parse_cli_args",
            return_value=_probe_args(media, json_out=media),
        ),
        mock.patch.object(PROBE.subprocess, "run") as run_probe,
    ):
        result = PROBE.main()

    assert result == 2
    assert media.read_bytes() == b"video"
    run_probe.assert_not_called()


def test_probe_refuses_hard_link_to_media_as_report(tmp_path: Path) -> None:
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"video")
    report = tmp_path / "report.json"
    report.hardlink_to(media)
    with (
        mock.patch.object(
            PROBE,
            "parse_cli_args",
            return_value=_probe_args(media, json_out=report),
        ),
        mock.patch.object(PROBE.subprocess, "run") as run_probe,
    ):
        result = PROBE.main()

    assert result == 2
    assert media.read_bytes() == b"video"
    run_probe.assert_not_called()


def test_probe_checks_declared_duration_and_container_without_exposing_path(
    tmp_path: Path,
) -> None:
    media = tmp_path / "client-name" / "demo.webm"
    media.parent.mkdir()
    media.write_bytes(b"video")
    stdout = io.StringIO()
    with (
        mock.patch.object(PROBE, "parse_cli_args", return_value=_probe_args(media)),
        mock.patch.object(PROBE.shutil, "which", return_value="/usr/bin/ffprobe"),
        mock.patch.object(
            PROBE.subprocess,
            "run",
            return_value=_ffprobe_result(duration=61.0, container="matroska,webm"),
        ),
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = PROBE.main()

    report = json.loads(stdout.getvalue())
    assert result == 1
    assert report["media"] == "demo.webm"
    assert any("container" in error for error in report["errors"])
    assert any("expected 60.000s" in error for error in report["errors"])


def test_probe_passes_dash_prefixed_media_after_end_of_options(tmp_path: Path) -> None:
    media = tmp_path / "-show_entries"
    media.write_bytes(b"video")
    captured: dict[str, list[str]] = {}

    def capture_run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        captured["command"] = list(command)
        return _ffprobe_result()

    with (
        mock.patch.object(PROBE, "parse_cli_args", return_value=_probe_args(media)),
        mock.patch.object(PROBE.shutil, "which", return_value="/usr/bin/ffprobe"),
        mock.patch.object(PROBE.subprocess, "run", side_effect=capture_run),
        mock.patch.object(sys, "stdout", io.StringIO()),
    ):
        result = PROBE.main()

    command = captured["command"]
    assert result == 0
    assert "--" in command
    assert command[command.index("--") + 1 :] == [str(media.resolve())]
    assert command[-1] != media.name
    assert not command[-1].startswith("-")


def test_probe_parser_accepts_all_plan_delivery_constraints(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "probe_demo_media.py",
            "demo.mp4",
            "--expect-fps",
            "30",
            "--expect-duration",
            "60",
            "--expect-container",
            "mp4",
            "--expect-video-codec",
            "h264",
            "--expect-audio-codec",
            "aac",
        ],
    )

    args = PROBE.parse_cli_args()

    assert args.expect_duration == 60
    assert args.expect_container == "mp4"
    assert args.expect_video_codec == "h264"
    assert args.expect_audio_codec == "aac"


def test_pacing_report_uses_media_basename(tmp_path: Path) -> None:
    media = tmp_path / "client-name" / "demo.mp4"
    media.parent.mkdir()
    media.write_bytes(b"video")
    args = argparse.Namespace(
        media=media,
        silence_noise="-35dB",
        silence_min_duration=0.45,
        freeze_noise="-50dB",
        freeze_min_duration=1.0,
        max_silence_ratio=0.18,
        max_silence_segment=1.75,
        max_low_motion_ratio=0.40,
        max_low_motion_segment=4.0,
        plan=None,
        json_out=None,
    )
    probe_payload = json.dumps(
        {
            "format": {"duration": "60"},
            "streams": [
                {"codec_type": "video", "duration": "60"},
                {"codec_type": "audio", "duration": "60"},
            ],
        }
    )
    stdout = io.StringIO()
    with (
        mock.patch.object(PACING, "parse_args", return_value=args),
        mock.patch.object(PACING.shutil, "which", return_value="/usr/bin/tool"),
        mock.patch.object(PACING, "run", side_effect=[probe_payload, "", ""]),
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = PACING.main()

    report = json.loads(stdout.getvalue())
    assert result == 0
    assert report["media"] == "demo.mp4"


def test_pacing_uses_safe_media_argv_for_dash_prefixed_names(tmp_path: Path) -> None:
    media = tmp_path / "-show_entries"
    media.write_bytes(b"video")
    args = argparse.Namespace(
        media=media,
        silence_noise="-35dB",
        silence_min_duration=0.45,
        freeze_noise="-50dB",
        freeze_min_duration=1.0,
        max_silence_ratio=0.18,
        max_silence_segment=1.75,
        max_low_motion_ratio=0.40,
        max_low_motion_segment=4.0,
        plan=None,
        json_out=None,
    )
    probe_payload = json.dumps(
        {
            "format": {"duration": "60"},
            "streams": [
                {"codec_type": "video", "duration": "60"},
                {"codec_type": "audio", "duration": "60"},
            ],
        }
    )
    commands: list[list[str]] = []

    def capture_run(command: list[str]) -> str:
        commands.append(list(command))
        if command and command[0] == "ffprobe":
            return probe_payload
        return ""

    with (
        mock.patch.object(PACING, "parse_args", return_value=args),
        mock.patch.object(PACING.shutil, "which", return_value="/usr/bin/tool"),
        mock.patch.object(PACING, "run", side_effect=capture_run),
        mock.patch.object(sys, "stdout", io.StringIO()),
    ):
        result = PACING.main()

    assert result == 0
    assert len(commands) == 3
    ffprobe_command, silence_command, freeze_command = commands
    resolved = str(media.resolve())
    assert "--" in ffprobe_command
    assert ffprobe_command[ffprobe_command.index("--") + 1 :] == [resolved]
    assert silence_command[silence_command.index("-i") + 1] == resolved
    assert freeze_command[freeze_command.index("-i") + 1] == resolved
    assert not resolved.startswith("-")
    assert "%" not in silence_command[silence_command.index("-i") + 1]


def test_pacing_ffmpeg_input_keeps_spaces_unencoded(tmp_path: Path) -> None:
    media = tmp_path / "Product Demo.mp4"
    media.write_bytes(b"video")
    resolved = PACING.media_ffmpeg_input(media)
    assert resolved == str(media.resolve())
    assert " " in resolved
    assert "%20" not in resolved
    assert not resolved.startswith("file:")


def _aac_probe() -> dict:
    return {
        "format": {"format_name": "mov,mp4,m4a", "start_time": "0", "duration": "3"},
        "streams": [
            {"codec_type": "video", "start_time": "0", "duration": "3"},
            {
                "codec_type": "audio", "codec_name": "aac", "profile": "LC",
                "start_time": "0", "duration": "3", "duration_ts": 132300,
                "sample_rate": "44100", "time_base": "1/44100",
            },
        ],
    }


def test_pacing_trims_proven_aac_padding_before_silence_detection(tmp_path: Path) -> None:
    media = tmp_path / "demo.mp4"
    media.touch()
    tail = {"frames": [{"pts": 132096, "duration": 204, "nb_samples": 1024}]}
    stdout = io.StringIO()

    def run(command: list[str], **kwargs: object) -> str:
        if "-read_intervals" in command:
            assert kwargs["timeout"] == 3
            assert command[command.index("-protocol_whitelist") + 1] == "file"
            assert command[command.index("-read_intervals") + 1] == "2.900000%+#32"
            assert command[command.index("-show_entries") + 1] == "frame=pts,duration,nb_samples"
            assert command[-2:] == ["--", str(media.resolve())]
            return json.dumps(tail)
        if command[0] == "ffprobe":
            return json.dumps(_aac_probe())
        if "-af" in command:
            graph = command[command.index("-af") + 1]
            if graph == "atrim=end_pts=132300,silencedetect=noise=-35dB:d=0.45":
                return "silence_start: 2.473424\nsilence_end: 3 | silence_duration: 0.526576"
            return "silence_start: 2.473424\nsilence_end: 3.018594 | silence_duration: 0.54517"
        return ""

    with (
        mock.patch.object(sys, "argv", ["analyze_demo_pacing.py", str(media)]),
        mock.patch.object(PACING.shutil, "which", return_value="/usr/bin/tool"),
        mock.patch.object(PACING, "run", side_effect=run),
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = PACING.main()

    report = json.loads(stdout.getvalue())
    assert result == 0
    assert report["checked_duration_seconds"] == 3
    assert report["silence"]["ratio"] == 0.1755
    assert report["thresholds"]["max_silence_ratio"] == 0.18


@pytest.mark.parametrize(
    ("target", "changes"),
    [
        ("format", {"format_name": "matroska,webm"}),
        ("format", {"start_time": "0.01"}),
        ("video", {"duration": "2.99"}),
        ("audio", {"codec_name": "alac"}),
        ("audio", {"profile": "HE-AAC"}),
        ("audio", {"start_time": "0.01"}),
        ("audio", {"duration": "2.99"}),
        ("audio", {"time_base": "1/1000"}),
        ("audio", {"duration_ts": 132299}),
        ("audio", {"sample_rate": "N/A"}),
    ],
)
def test_pacing_skips_tail_probe_for_unmatched_timelines(
    tmp_path: Path, target: str, changes: dict
) -> None:
    probe = _aac_probe()
    video, audio = probe["streams"]
    {"format": probe["format"], "video": video, "audio": audio}[target].update(changes)
    with mock.patch.object(PACING, "run") as run:
        assert PACING.padded_aac_end_pts(tmp_path / "demo.mp4", probe["format"], audio, video) is None
    run.assert_not_called()


@pytest.mark.parametrize(
    "tail",
    [
        '{"frames": []}',
        '{"frames": [{"pts": 132096, "duration": 204}]}',
        '{"frames": [{"pts": 132096, "duration": 204, "nb_samples": 204}]}',
        '{"frames": [{"pts": 132096, "duration": 1024, "nb_samples": 1024}]}',
        '{"frames": [{"pts": 132096, "duration": 203, "nb_samples": 1024}]}',
        '{"frames": [{"pts": 132095, "duration": 205, "nb_samples": 1024}]}',
        '{"frames": [',
        subprocess.TimeoutExpired("ffprobe", 3),
    ],
)
def test_pacing_leaves_uncertain_aac_tails_alone(tmp_path: Path, tail: object) -> None:
    probe = _aac_probe()
    video, audio = probe["streams"]
    with mock.patch.object(PACING, "run", side_effect=[tail]):
        assert PACING.padded_aac_end_pts(tmp_path / "demo.mp4", probe["format"], audio, video) is None


def test_pacing_validates_every_audio_stream_duration(tmp_path: Path) -> None:
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"video")
    args = argparse.Namespace(
        media=media,
        plan=None,
        silence_noise="-35dB",
        silence_min_duration=0.45,
        freeze_noise="-50dB",
        freeze_min_duration=1.0,
        max_silence_ratio=0.18,
        max_silence_segment=1.75,
        max_low_motion_ratio=0.40,
        max_low_motion_segment=4.0,
        json_out=None,
    )
    probe_payload = json.dumps(
        {
            "format": {"duration": "60"},
            "streams": [
                {"index": 0, "codec_type": "video", "duration": "60"},
                {"index": 1, "codec_type": "audio", "duration": "12"},
                {"index": 2, "codec_type": "audio", "duration": "60"},
            ],
        }
    )
    stdout = io.StringIO()
    with (
        mock.patch.object(PACING, "parse_args", return_value=args),
        mock.patch.object(PACING.shutil, "which", return_value="/usr/bin/tool"),
        mock.patch.object(PACING, "run", side_effect=[probe_payload, "", ""]),
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = PACING.main()

    report = json.loads(stdout.getvalue())
    assert result == 1
    assert any("audio stream 1 duration 12.000s" in error for error in report["errors"])


def test_pacing_rejects_unverified_alternate_streams(tmp_path: Path) -> None:
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"video")
    args = argparse.Namespace(
        media=media,
        plan=None,
        silence_noise="-35dB",
        silence_min_duration=0.45,
        freeze_noise="-50dB",
        freeze_min_duration=1.0,
        max_silence_ratio=0.18,
        max_silence_segment=1.75,
        max_low_motion_ratio=0.40,
        max_low_motion_segment=4.0,
        json_out=None,
    )
    probe_payload = json.dumps(
        {
            "format": {"duration": "60"},
            "streams": [
                {"index": 0, "codec_type": "video", "duration": "60"},
                {"index": 1, "codec_type": "video", "duration": "60"},
                {"index": 2, "codec_type": "audio", "duration": "60"},
                {"index": 3, "codec_type": "audio", "duration": "60"},
            ],
        }
    )
    stdout = io.StringIO()
    with (
        mock.patch.object(PACING, "parse_args", return_value=args),
        mock.patch.object(PACING.shutil, "which", return_value="/usr/bin/tool"),
        mock.patch.object(PACING, "run", side_effect=[probe_payload, "", ""]),
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = PACING.main()

    report = json.loads(stdout.getvalue())
    assert result == 1
    assert "alternate video streams are not pacing-verified" in report["errors"]
    assert "alternate audio streams are not pacing-verified" in report["errors"]


def test_pacing_accepts_streams_without_duration_metadata(tmp_path: Path) -> None:
    media = tmp_path / "demo.webm"
    media.write_bytes(b"video")
    args = argparse.Namespace(
        media=media,
        plan=None,
        silence_noise="-35dB",
        silence_min_duration=0.45,
        freeze_noise="-50dB",
        freeze_min_duration=1.0,
        max_silence_ratio=0.18,
        max_silence_segment=1.75,
        max_low_motion_ratio=0.40,
        max_low_motion_segment=4.0,
        json_out=None,
    )
    probe_payload = json.dumps(
        {
            "format": {"duration": "60"},
            "streams": [
                {"index": 0, "codec_type": "video", "duration_ts": 60000, "time_base": "1/1000"},
                {"index": 1, "codec_type": "audio", "duration_ts": 2880000, "time_base": "1/48000"},
            ],
        }
    )
    stdout = io.StringIO()
    with (
        mock.patch.object(PACING, "parse_args", return_value=args),
        mock.patch.object(PACING.shutil, "which", return_value="/usr/bin/tool"),
        mock.patch.object(PACING, "run", side_effect=[probe_payload, "", ""]),
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = PACING.main()

    report = json.loads(stdout.getvalue())
    assert result == 0
    assert report["errors"] == []
    assert [stream["duration_seconds"] for stream in report["stream_durations_seconds"]] == [
        60.0,
        60.0,
    ]


def test_pacing_rejects_streams_without_any_timing_metadata(tmp_path: Path) -> None:
    media = tmp_path / "demo.webm"
    media.write_bytes(b"video")
    args = argparse.Namespace(
        media=media,
        plan=None,
        silence_noise="-35dB",
        silence_min_duration=0.45,
        freeze_noise="-50dB",
        freeze_min_duration=1.0,
        max_silence_ratio=0.18,
        max_silence_segment=1.75,
        max_low_motion_ratio=0.40,
        max_low_motion_segment=4.0,
        json_out=None,
    )
    probe_payload = json.dumps(
        {
            "format": {"duration": "60"},
            "streams": [
                {"index": 0, "codec_type": "video"},
                {"index": 1, "codec_type": "audio"},
            ],
        }
    )
    stdout = io.StringIO()
    with (
        mock.patch.object(PACING, "parse_args", return_value=args),
        mock.patch.object(PACING.shutil, "which", return_value="/usr/bin/tool"),
        mock.patch.object(PACING, "run", side_effect=[probe_payload, "", ""]),
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = PACING.main()

    report = json.loads(stdout.getvalue())
    assert result == 1
    assert any("duration cannot be established" in error for error in report["errors"])


@pytest.mark.parametrize("output_target", ["media", "plan"])
def test_pacing_refuses_to_overwrite_input_artifacts(
    tmp_path: Path, output_target: str
) -> None:
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"video")
    plan_path = tmp_path / "beat-plan.json"
    plan_path.write_text('{"beats": []}', encoding="utf-8")
    json_out = media if output_target == "media" else plan_path
    args = argparse.Namespace(
        media=media,
        plan=plan_path,
        silence_noise="-35dB",
        silence_min_duration=0.45,
        freeze_noise="-50dB",
        freeze_min_duration=1.0,
        max_silence_ratio=0.18,
        max_silence_segment=1.75,
        max_low_motion_ratio=0.40,
        max_low_motion_segment=4.0,
        json_out=json_out,
    )
    with (
        mock.patch.object(PACING, "parse_args", return_value=args),
        mock.patch.object(PACING, "run") as run_tool,
    ):
        result = PACING.main()

    assert result == 2
    assert media.read_bytes() == b"video"
    assert plan_path.read_text(encoding="utf-8") == '{"beats": []}'
    run_tool.assert_not_called()


def test_pacing_refuses_hard_link_to_media_as_report(tmp_path: Path) -> None:
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"video")
    report = tmp_path / "report.json"
    report.hardlink_to(media)
    args = argparse.Namespace(
        media=media,
        plan=None,
        silence_noise="-35dB",
        silence_min_duration=0.45,
        freeze_noise="-50dB",
        freeze_min_duration=1.0,
        max_silence_ratio=0.18,
        max_silence_segment=1.75,
        max_low_motion_ratio=0.40,
        max_low_motion_segment=4.0,
        json_out=report,
    )
    with (
        mock.patch.object(PACING, "parse_args", return_value=args),
        mock.patch.object(PACING, "run") as run_tool,
    ):
        result = PACING.main()

    assert result == 2
    assert media.read_bytes() == b"video"
    run_tool.assert_not_called()


def _freeze_output(*segments: tuple[float, float]) -> str:
    lines: list[str] = []
    for start, end in segments:
        lines.extend(
            [
                f"[freezedetect] lavfi.freezedetect.freeze_start: {start}",
                f"[freezedetect] lavfi.freezedetect.freeze_duration: {end - start}",
                f"[freezedetect] lavfi.freezedetect.freeze_end: {end}",
            ]
        )
    return "\n".join(lines)


def _run_pacing_with_freezes(
    tmp_path: Path, *segments: tuple[float, float]
) -> tuple[int, dict[str, object]]:
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"video")
    plan_path = tmp_path / "beat-plan.json"
    plan_path.write_text(
        json.dumps(
            {
                "duration_seconds": 60,
                "delivery": {"duration_tolerance_seconds": 0.25},
                "beats": [
                    {
                        "type": "hold",
                        "start_seconds": 0,
                        "end_seconds": 6,
                        "hold_reason": "The audience needs to read the completed result.",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    args = argparse.Namespace(
        media=media,
        plan=plan_path,
        silence_noise="-35dB",
        silence_min_duration=0.45,
        freeze_noise="-50dB",
        freeze_min_duration=1.0,
        max_silence_ratio=0.18,
        max_silence_segment=1.75,
        max_low_motion_ratio=0.40,
        max_low_motion_segment=4.0,
        json_out=None,
    )
    probe_payload = json.dumps(
        {
            "format": {"duration": "60"},
            "streams": [
                {"codec_type": "video", "duration": "60"},
                {"codec_type": "audio", "duration": "60"},
            ],
        }
    )
    stdout = io.StringIO()
    with (
        mock.patch.object(PACING, "parse_args", return_value=args),
        mock.patch.object(PACING.shutil, "which", return_value="/usr/bin/tool"),
        mock.patch.object(
            PACING,
            "run",
            side_effect=[probe_payload, "", _freeze_output(*segments)],
        ),
        mock.patch.object(sys, "stdout", stdout),
    ):
        result = PACING.main()
    return result, json.loads(stdout.getvalue())


def test_declared_hold_exempts_only_its_low_motion_interval(tmp_path: Path) -> None:
    result, report = _run_pacing_with_freezes(tmp_path, (0, 6))

    assert result == 0
    assert report["low_motion"]["exempt_seconds"] == 6


def test_low_motion_outside_declared_hold_still_fails(tmp_path: Path) -> None:
    result, report = _run_pacing_with_freezes(tmp_path, (0, 6), (10, 15))

    assert result == 1
    assert any("longest low-motion span 5.000s" in error for error in report["errors"])


def test_contiguous_hold_intervals_exempt_their_union(tmp_path: Path) -> None:
    plan_path = tmp_path / "beat-plan.json"
    plan_path.write_text(
        json.dumps(
            {
                "beats": [
                    {
                        "type": "hold",
                        "start_seconds": 1,
                        "end_seconds": 3,
                        "hold_reason": "Read the first result.",
                    },
                    {
                        "type": "hold",
                        "start_seconds": 3,
                        "end_seconds": 6,
                        "hold_reason": "Read the second result.",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    holds = PACING.load_hold_intervals(plan_path)
    checked, exempt = PACING.split_exempt_segments([(1, 6, 5)], holds)

    assert holds == [(1.0, 6.0)]
    assert checked == []
    assert exempt == [(1, 6, 5)]


def test_hold_plan_duration_must_match_media(tmp_path: Path) -> None:
    plan_path = tmp_path / "stale-plan.json"
    plan_path.write_text(
        json.dumps(
            {
                "duration_seconds": 100,
                "delivery": {"duration_tolerance_seconds": 0.25},
                "beats": [
                    {
                        "type": "hold",
                        "start_seconds": 1,
                        "end_seconds": 100,
                        "hold_reason": "Stale timing.",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="duration does not match media"):
        PACING.load_hold_intervals(plan_path, media_duration=60)


@pytest.mark.parametrize(("total", "plan_seconds", "audio", "expected"), [
    ("60", 59.9, {"duration": "60"}, 0),
    ("60", 60.1, {"duration": "60"}, 0),
    ("60", 59.899999, {"duration": "60"}, 2),
    ("60", 60.100001, {"duration": "60"}, 2),
    ("60", 60, {"duration": "59.8"}, 0),
    ("60", 60, {"duration": "60.2"}, 0),
    ("60", 60, {"duration": "59.799999"}, 1),
    ("60", 60, {"duration": "60.200001"}, 1),
    ("1", 1, {"duration_ts": 38400, "time_base": "1/48000"}, 0),
    ("1", 1, {"duration_ts": 38399, "time_base": "1/48000"}, 1),
])
def test_pacing_includes_only_exact_duration_endpoints(tmp_path, total, plan_seconds, audio, expected):
    media = tmp_path / "demo.mp4"
    media.touch()
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({
        "beats": [], "duration_seconds": plan_seconds, "delivery": {"duration_tolerance_seconds": 0.1},
    }), encoding="utf-8")
    probe = json.dumps({"format": {"duration": total}, "streams": [
        {"codec_type": "video", "duration": total}, {"codec_type": "audio", **audio},
    ]})
    with (
        mock.patch.object(sys, "argv", ["pacing", str(media), "--plan", str(plan)]),
        mock.patch.object(PACING.shutil, "which", return_value="/tool"),
        mock.patch.object(PACING, "run", side_effect=[probe, "", ""]),
    ):
        assert PACING.main() == expected


def test_open_ended_low_motion_segment_extends_to_media_end() -> None:
    segments = PACING.timed_segments(
        PACING.FREEZE_START_RE,
        PACING.FREEZE_END_RE,
        PACING.FREEZE_DURATION_RE,
        "lavfi.freezedetect.freeze_start: 1.5",
        10.0,
    )

    assert segments == [(1.5, 10.0, 8.5)]


@pytest.mark.parametrize(
    "value",
    ["-35dB", "-50dB", "0dB", "12.5dB", "-12.5dB"],
)
def test_validate_noise_level_accepts_allowlisted_db(value: str) -> None:
    assert PACING.validate_noise_level(value) == value


@pytest.mark.parametrize(
    "value",
    [
        "x[out];nullsink",
        "-35dB,anull",
        "-35dB;nullsink",
        "-35dB[out]",
        "-35dB:d=1",
        "-35dB=evil",
        "35db",
        "-35",
        "",
        " -35dB",
        "-35dB ",
        "--35dB",
    ],
)
def test_validate_noise_level_rejects_filtergraph_payloads(value: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        PACING.validate_noise_level(value)


def test_pacing_rejects_malicious_silence_noise_before_subprocess(tmp_path: Path) -> None:
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"video")
    args = argparse.Namespace(
        media=media,
        plan=None,
        silence_noise="x[out];nullsink",
        silence_min_duration=0.45,
        freeze_noise="-50dB",
        freeze_min_duration=1.0,
        max_silence_ratio=0.18,
        max_silence_segment=1.75,
        max_low_motion_ratio=0.40,
        max_low_motion_segment=4.0,
        json_out=None,
    )
    run_mock = mock.Mock()
    stderr = io.StringIO()
    with (
        mock.patch.object(PACING, "parse_args", return_value=args),
        mock.patch.object(PACING.shutil, "which", return_value="/usr/bin/tool"),
        mock.patch.object(PACING, "run", run_mock),
        mock.patch.object(sys, "stderr", stderr),
    ):
        result = PACING.main()

    assert result == 2
    assert run_mock.call_count == 0
    assert "invalid noise level" in stderr.getvalue()


def test_pacing_rejects_malicious_freeze_noise_before_subprocess(tmp_path: Path) -> None:
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"video")
    args = argparse.Namespace(
        media=media,
        plan=None,
        silence_noise="-35dB",
        silence_min_duration=0.45,
        freeze_noise="-50dB;nullsink",
        freeze_min_duration=1.0,
        max_silence_ratio=0.18,
        max_silence_segment=1.75,
        max_low_motion_ratio=0.40,
        max_low_motion_segment=4.0,
        json_out=None,
    )
    run_mock = mock.Mock()
    stderr = io.StringIO()
    with (
        mock.patch.object(PACING, "parse_args", return_value=args),
        mock.patch.object(PACING.shutil, "which", return_value="/usr/bin/tool"),
        mock.patch.object(PACING, "run", run_mock),
        mock.patch.object(sys, "stderr", stderr),
    ):
        result = PACING.main()

    assert result == 2
    assert run_mock.call_count == 0
    assert "invalid noise level" in stderr.getvalue()


def test_pacing_cli_rejects_malicious_noise_flags(tmp_path: Path) -> None:
    media = tmp_path / "demo.mp4"
    media.write_bytes(b"video")
    with mock.patch.object(
        sys,
        "argv",
        [
            "analyze_demo_pacing.py",
            str(media),
            "--silence-noise",
            "x[out];nullsink",
        ],
    ):
        with pytest.raises(SystemExit) as exc_info:
            PACING.parse_args()
    assert exc_info.value.code == 2
