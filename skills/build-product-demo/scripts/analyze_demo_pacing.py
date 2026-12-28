#!/usr/bin/env python3
"""Measure audio silence and low-motion spans in a product demo with ffmpeg."""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path


SILENCE_START_RE = re.compile(r"silence_start:\s*([0-9.]+)")
SILENCE_END_RE = re.compile(r"silence_end:\s*([0-9.]+)")
SILENCE_DURATION_RE = re.compile(r"silence_duration:\s*([0-9.]+)")
FREEZE_START_RE = re.compile(r"freeze_start:\s*([0-9.]+)")
FREEZE_END_RE = re.compile(r"freeze_end:\s*([0-9.]+)")
FREEZE_DURATION_RE = re.compile(r"freeze_duration:\s*([0-9.]+)")
NOISE_LEVEL_RE = re.compile(r"^-?[0-9]+(\.[0-9]+)?dB$")


def validate_noise_level(value: str) -> str:
    """Accept only strict ffmpeg dB noise levels for filtergraph interpolation.

    Values are interpolated into -af/-vf filtergraphs. Reject anything that is
    not an allowlisted dB literal so filtergraph metacharacters cannot inject
    additional nodes (for example `,`, `;`, `[`, `]`, `:`, `=`).
    """
    if not isinstance(value, str) or not NOISE_LEVEL_RE.fullmatch(value):
        raise argparse.ArgumentTypeError(
            f"invalid noise level {value!r}; expected form like -35dB or 12.5dB"
        )
    return value


def finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise argparse.ArgumentTypeError("expected a finite number")
    return number


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path)
    parser.add_argument("--plan", type=Path, help="Validated beat plan containing hold intervals.")
    parser.add_argument("--silence-noise", type=validate_noise_level, default="-35dB")
    parser.add_argument("--silence-min-duration", type=finite_float, default=0.45)
    # Terminal and code demos often change only a small text region. A more
    # sensitive default keeps those real interactions from being mistaken for
    # a frozen full-screen slide while still catching long static holds.
    parser.add_argument("--freeze-noise", type=validate_noise_level, default="-50dB")
    parser.add_argument("--freeze-min-duration", type=finite_float, default=1.0)
    parser.add_argument("--max-silence-ratio", type=finite_float, default=0.18)
    parser.add_argument("--max-silence-segment", type=finite_float, default=1.75)
    parser.add_argument("--max-low-motion-ratio", type=finite_float, default=0.40)
    parser.add_argument("--max-low-motion-segment", type=finite_float, default=4.0)
    parser.add_argument("--json-out", type=Path)
    return parser.parse_args()


def run(command: list[str], *, timeout: float | None = None) -> str:
    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"command exited {result.returncode}")
    return result.stdout + result.stderr


def timed_segments(
    start_pattern: re.Pattern[str],
    end_pattern: re.Pattern[str],
    duration_pattern: re.Pattern[str],
    output: str,
    media_duration: float,
) -> list[tuple[float, float, float]]:
    starts = [float(match.group(1)) for match in start_pattern.finditer(output)]
    ends = [float(match.group(1)) for match in end_pattern.finditer(output)]
    durations = [float(match.group(1)) for match in duration_pattern.finditer(output)]
    if not starts and not ends and not durations:
        return []
    if len(starts) == len(ends) + 1 and len(durations) == len(ends):
        ends.append(media_duration)
        durations.append(media_duration - starts[-1])
    if not (len(starts) == len(ends) == len(durations)):
        raise RuntimeError("ffmpeg emitted incomplete interval metadata")
    segments = list(zip(starts, ends, durations))
    if any(end <= start or abs((end - start) - duration) > 0.1 for start, end, duration in segments):
        raise RuntimeError("ffmpeg emitted inconsistent interval metadata")
    return segments


def outside_duration_tolerance(actual: float, expected: float, tolerance: float) -> bool:
    """Compare reported decimal seconds without widening either endpoint."""
    try:
        return abs(Fraction(str(actual)) - Fraction(str(expected))) > Fraction(str(tolerance))
    except ValueError:  # A non-finite timestamp or tolerance cannot establish a match.
        return True


def load_hold_intervals(
    path: Path | None, media_duration: float | None = None
) -> list[tuple[float, float]]:
    if path is None:
        return []
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"cannot read beat plan: {exc}") from exc
    if not isinstance(plan, dict) or not isinstance(plan.get("beats"), list):
        raise RuntimeError("beat plan must contain a beats array")
    if media_duration is not None:
        delivery = plan.get("delivery")
        duration_tolerance = (
            delivery.get("duration_tolerance_seconds")
            if isinstance(delivery, dict)
            else None
        )
        if (
            isinstance(duration_tolerance, bool)
            or not isinstance(duration_tolerance, (int, float))
            or duration_tolerance <= 0
        ):
            raise RuntimeError("beat plan must declare a positive duration tolerance")
        plan_duration = plan.get("duration_seconds")
        if (
            isinstance(plan_duration, bool)
            or not isinstance(plan_duration, (int, float))
            or outside_duration_tolerance(plan_duration, media_duration, duration_tolerance)
        ):
            raise RuntimeError("beat plan duration does not match media duration")
    intervals: list[tuple[float, float]] = []
    for index, beat in enumerate(plan["beats"]):
        if not isinstance(beat, dict) or beat.get("type") != "hold":
            continue
        start = beat.get("start_seconds")
        end = beat.get("end_seconds")
        reason = beat.get("hold_reason")
        if (
            isinstance(start, bool)
            or not isinstance(start, (int, float))
            or isinstance(end, bool)
            or not isinstance(end, (int, float))
            or start < 0
            or end <= start
            or (media_duration is not None and end > media_duration + 0.05)
            or not isinstance(reason, str)
            or not reason.strip()
        ):
            raise RuntimeError(f"beats[{index}] has an invalid hold interval")
        intervals.append((float(start), float(end)))
    merged: list[tuple[float, float]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1] + 0.05:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def split_exempt_segments(
    segments: list[tuple[float, float, float]],
    holds: list[tuple[float, float]],
) -> tuple[list[tuple[float, float, float]], list[tuple[float, float, float]]]:
    checked: list[tuple[float, float, float]] = []
    exempt: list[tuple[float, float, float]] = []
    for segment in segments:
        start, end, _ = segment
        target = exempt if any(start >= left - 0.05 and end <= right + 0.05 for left, right in holds) else checked
        target.append(segment)
    return checked, exempt


def stream_duration_seconds(stream: dict[object, object]) -> float | None:
    raw_duration = stream.get("duration")
    try:
        if raw_duration is not None:
            return float(raw_duration)
        duration_ts = stream.get("duration_ts")
        time_base = stream.get("time_base")
        if duration_ts is not None and isinstance(time_base, str):
            return float(Fraction(str(duration_ts)) * Fraction(time_base))
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None
    return None


def paths_alias(first: Path, second: Path) -> bool:
    return first.resolve() == second.resolve() or (
        first.exists() and first.samefile(second)
    )


def media_ffprobe_argv(path: Path) -> list[str]:
    """Return ffprobe trailing input args that cannot be parsed as options."""
    return ["--", str(path.resolve())]


def media_ffmpeg_input(path: Path) -> str:
    """Return a resolved absolute path for ffmpeg -i.

    Absolute paths keep dash-prefixed basenames from being parsed as options.
    Do not use Path.as_uri(): FFmpeg's file: protocol treats the suffix as a
    literal filename and does not decode percent-encoded characters.
    """
    return str(path.resolve())


def padded_aac_end_pts(
    path: Path, container: dict, audio: dict, video: dict
) -> int | None:
    """Return a sample endpoint only for a proven partial AAC-LC tail frame."""
    if (
        audio.get("codec_name") != "aac"
        or audio.get("profile") != "LC"
        or "mp4" not in str(container.get("format_name", "")).split(",")
    ):
        return None
    try:
        duration = float(container["duration"])
        if not all(
            float(item["start_time"]) == 0 and float(item["duration"]) == duration
            for item in (container, audio, video)
        ):
            return None
        rate = int(str(audio["sample_rate"]))
        end_pts = audio["duration_ts"]
        # ffprobe prints seconds to six decimal places. Only use integer
        # sample ticks, never infer a cut from the stream mismatch tolerance.
        if (
            type(end_pts) is not int
            or end_pts <= 0
            or end_pts % 1024 == 0
            or rate <= 0
            or audio["time_base"] != f"1/{rate}"
            or round(end_pts / rate, 6) != duration
        ):
            return None
        # Seek near EOF and bound the optional probe. Frame duration is the
        # presentation length; nb_samples includes the decoded AAC padding.
        frames = json.loads(run([
            "ffprobe", "-v", "error", "-protocol_whitelist", "file",
            "-probesize", "1048576", "-analyzeduration", "200000",
            "-select_streams", "a:0",
            "-read_intervals", f"{max(0.0, duration - 0.1):.6f}%+#32",
            "-show_entries", "frame=pts,duration,nb_samples",
            "-of", "json", *media_ffprobe_argv(path),
        ], timeout=3))["frames"]
        if not isinstance(frames, list) or not frames or len(frames) >= 32:
            return None
        last = frames[-1]
        # An edit-list offset can shift the AAC frame grid. Leave it alone.
        if (
            all(type(last[key]) is int for key in ("pts", "duration", "nb_samples"))
            and last["nb_samples"] == 1024
            and 0 < last["duration"] < 1024
            and last["pts"] % 1024 == 0
            and last["pts"] + last["duration"] == end_pts
        ):
            return end_pts
    except (
        KeyError, TypeError, ValueError, OverflowError, RuntimeError, OSError,
        subprocess.TimeoutExpired,
    ):
        # Missing frame metadata or unsupported seeking: keep the original gate.
        pass
    return None


def main() -> int:
    args = parse_args()
    try:
        # Re-validate before filter construction so Namespace/test paths cannot
        # bypass argparse typing and inject filtergraph metacharacters.
        args.silence_noise = validate_noise_level(args.silence_noise)
        args.freeze_noise = validate_noise_level(args.freeze_noise)
    except (argparse.ArgumentTypeError, TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not args.media.is_file():
        print(f"error: media not found: {args.media}", file=sys.stderr)
        return 2
    if args.json_out is not None:
        try:
            input_paths = [args.media]
            if args.plan is not None:
                input_paths.append(args.plan)
            if any(paths_alias(args.json_out, input_path) for input_path in input_paths):
                print("error: json output must not overwrite an input artifact", file=sys.stderr)
                return 2
        except OSError as exc:
            print(f"error: cannot compare input and json output paths: {exc}", file=sys.stderr)
            return 2
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        print("error: ffmpeg and ffprobe are required", file=sys.stderr)
        return 2
    try:
        media_input = media_ffmpeg_input(args.media)
        probe = json.loads(run([
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration,start_time,format_name:stream=index,codec_type,codec_name,"
            "profile,sample_rate,start_time,duration,duration_ts,time_base"
            ":stream_disposition=attached_pic",
            "-of", "json", *media_ffprobe_argv(args.media),
        ]))
        duration = float(probe["format"]["duration"])
        hold_intervals = load_hold_intervals(args.plan, media_duration=duration)
        streams = probe.get("streams", [])
        stream_details: list[tuple[str, int, float | None]] = []
        stream_indexes: dict[str, int] = {}
        source_streams: dict[str, dict] = {}
        for position, stream in enumerate(streams):
            if not isinstance(stream, dict):
                continue
            stream_type = stream.get("codec_type")
            if stream_type not in {"audio", "video"}:
                continue
            # Embedded covers have codec_type=video but no timed frames to check.
            if stream_type == "video" and stream.get("disposition", {}).get("attached_pic") == 1:
                continue
            stream_index = stream.get("index", position)
            stream_indexes.setdefault(stream_type, stream_index)
            source_streams.setdefault(stream_type, stream)
            stream_duration = stream_duration_seconds(stream)
            stream_details.append((stream_type, stream_index, stream_duration))
        # Map the exact probed streams, even when a larger cover comes first.
        silence_output = ""
        if "audio" in stream_indexes:
            silence_filter = f"silencedetect=noise={args.silence_noise}:d={args.silence_min_duration}"
            if len(stream_details) == 2 and "video" in source_streams:
                end_pts = padded_aac_end_pts(
                    args.media, probe["format"], source_streams["audio"], source_streams["video"]
                )
                if end_pts is not None:
                    silence_filter = f"atrim=end_pts={end_pts},{silence_filter}"
            silence_output = run([
                "ffmpeg", "-hide_banner", "-nostats", "-i", media_input,
                "-map", f"0:{stream_indexes['audio']}",
                "-af", silence_filter,
                "-f", "null", "-",
            ])
        freeze_output = ""
        if "video" in stream_indexes:
            freeze_output = run([
                "ffmpeg", "-hide_banner", "-nostats", "-i", media_input,
                "-map", f"0:{stream_indexes['video']}",
                "-vf", f"freezedetect=n={args.freeze_noise}:d={args.freeze_min_duration}",
                "-f", "null", "-",
            ])
        silence_segments = timed_segments(
            SILENCE_START_RE, SILENCE_END_RE, SILENCE_DURATION_RE, silence_output, duration
        )
        low_motion_segments = timed_segments(
            FREEZE_START_RE, FREEZE_END_RE, FREEZE_DURATION_RE, freeze_output, duration
        )
    except (RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    checked_silence, exempt_silence = split_exempt_segments(silence_segments, hold_intervals)
    checked_low_motion, exempt_low_motion = split_exempt_segments(
        low_motion_segments, hold_intervals
    )
    silence_total = sum(segment[2] for segment in silence_segments)
    low_motion_total = sum(segment[2] for segment in low_motion_segments)
    checked_silence_total = sum(segment[2] for segment in checked_silence)
    checked_low_motion_total = sum(segment[2] for segment in checked_low_motion)
    checked_duration = max(0.0, duration - sum(end - start for start, end in hold_intervals))
    silence_ratio = checked_silence_total / checked_duration if checked_duration else 0.0
    low_motion_ratio = checked_low_motion_total / checked_duration if checked_duration else 0.0
    silence_durations = [segment[2] for segment in checked_silence]
    low_motion_durations = [segment[2] for segment in checked_low_motion]
    errors: list[str] = []
    if "video" not in stream_indexes:
        errors.append("media has no video stream")
    if "audio" not in stream_indexes:
        errors.append("media has no audio stream")
    for stream_type in ("video", "audio"):
        if sum(item_type == stream_type for item_type, _, _ in stream_details) > 1:
            errors.append(f"alternate {stream_type} streams are not pacing-verified")
    for stream_type, stream_index, stream_duration in stream_details:
        stream_label = f"{stream_type} stream {stream_index}"
        if stream_duration is None:
            errors.append(f"{stream_label} duration cannot be established")
        elif outside_duration_tolerance(stream_duration, duration, 0.2):
            errors.append(
                f"{stream_label} duration {stream_duration:.3f}s differs from "
                f"container duration {duration:.3f}s"
            )
    if silence_ratio > args.max_silence_ratio:
        errors.append(f"silence ratio {silence_ratio:.3f} exceeds {args.max_silence_ratio:.3f}")
    if silence_durations and max(silence_durations) > args.max_silence_segment:
        errors.append(f"longest silence {max(silence_durations):.3f}s exceeds {args.max_silence_segment:.3f}s")
    if low_motion_ratio > args.max_low_motion_ratio:
        errors.append(f"low-motion ratio {low_motion_ratio:.3f} exceeds {args.max_low_motion_ratio:.3f}")
    if low_motion_durations and max(low_motion_durations) > args.max_low_motion_segment:
        errors.append(f"longest low-motion span {max(low_motion_durations):.3f}s exceeds {args.max_low_motion_segment:.3f}s")

    report = {
        "valid": not errors,
        "media": args.media.name,
        "duration_seconds": duration,
        "checked_duration_seconds": round(checked_duration, 3),
        "stream_durations_seconds": [
            {
                "index": stream_index,
                "type": stream_type,
                "duration_seconds": None if stream_duration is None else round(stream_duration, 3),
            }
            for stream_type, stream_index, stream_duration in stream_details
        ],
        "silence": {
            "total_seconds": round(silence_total, 3),
            "checked_seconds": round(checked_silence_total, 3),
            "exempt_seconds": round(sum(segment[2] for segment in exempt_silence), 3),
            "ratio": round(silence_ratio, 4),
            "longest_segment_seconds": round(max(silence_durations, default=0.0), 3),
            "segments": len(silence_segments),
            "exempt_segments": len(exempt_silence),
        },
        "low_motion": {
            "total_seconds": round(low_motion_total, 3),
            "checked_seconds": round(checked_low_motion_total, 3),
            "exempt_seconds": round(sum(segment[2] for segment in exempt_low_motion), 3),
            "ratio": round(low_motion_ratio, 4),
            "longest_segment_seconds": round(max(low_motion_durations, default=0.0), 3),
            "segments": len(low_motion_segments),
            "exempt_segments": len(exempt_low_motion),
        },
        "thresholds": {
            "max_silence_ratio": args.max_silence_ratio,
            "max_silence_segment": args.max_silence_segment,
            "max_low_motion_ratio": args.max_low_motion_ratio,
            "max_low_motion_segment": args.max_low_motion_segment,
        },
        "errors": errors,
    }
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(rendered + "\n", encoding="utf-8")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
