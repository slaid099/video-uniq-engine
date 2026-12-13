"""Thin, argument-list-only wrappers around FFmpeg and FFprobe."""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.media.models import MediaInfo

__all__ = [
    "CANONICAL_COLOR_RANGE",
    "CANONICAL_COLORSPACE",
    "CANONICAL_PIX_FMT",
    "ffmpeg_binary",
    "ffmpeg_version",
    "ffprobe_binary",
    "parse_probe",
    "pix_fmt_has_alpha",
    "probe_media",
    "run_ffmpeg",
    "setpts_strip_fps_supported",
]

CANONICAL_PIX_FMT = "yuv420p"
CANONICAL_COLOR_RANGE = "tv"
CANONICAL_COLORSPACE = "bt709"

_STDERR_TAIL = 1500
# Prefixes cover planar, packed, float and bit-depth variants of FFmpeg alpha formats.
_ALPHA_PIX_FMT_PREFIX = re.compile(
    r"(?:yuva|rgba|rgbaf|bgra|argb|abgr|ya|gbrap|pal8|ayuv|vuya|uyva)",
)


def ffmpeg_binary() -> str:
    """Return the FFmpeg executable resolved from ``PATH``."""
    return _resolve("ffmpeg")


def ffprobe_binary() -> str:
    """Return the FFprobe executable resolved from ``PATH``."""
    return _resolve("ffprobe")


def _resolve(name: str) -> str:
    """Resolve one media tool or fail with a clear engine error."""
    path = shutil.which(name)
    if path is None:
        raise EngineError("ffmpeg_not_found", f"{name} was not found on PATH")
    return path


def _execute(
    command: Sequence[str],
    *,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run one command without a shell and capture both output streams."""
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise EngineError("ffmpeg_not_found", f"{command[0]} was not found") from exc
    except subprocess.TimeoutExpired as exc:
        raise EngineError("ffmpeg_timeout", f"{command[0]} timed out") from exc
    except OSError as exc:
        raise EngineError("ffmpeg_failed", f"{command[0]} could not start: {exc}") from exc
    return completed


def _tail(data: bytes, limit: int = _STDERR_TAIL) -> str:
    """Return a bounded, decoded tail of a process output stream."""
    return data.decode("utf-8", errors="replace").strip()[-limit:]


def ffmpeg_version() -> str:
    """Return the FFmpeg version token, for example ``7.0.2-static``."""
    completed = _execute([ffmpeg_binary(), "-version"])
    if completed.returncode != 0:
        raise EngineError("ffmpeg_failed", f"ffmpeg -version failed: {_tail(completed.stderr)}")
    first_line = completed.stdout.decode("utf-8", errors="replace").strip().splitlines()
    line = first_line[0] if first_line else ""
    marker = " version "
    if marker in line:
        return line.split(marker, 1)[1].split()[0]
    return line or "unknown"


def setpts_strip_fps_supported(version: str) -> bool:
    """Return whether ``setpts`` accepts the ``strip_fps`` option.

    FFmpeg 8 preserves the input frame rate in ``setpts`` by default, so a
    scaled timestamp is quantized to the source frame rate and ``-fps_mode
    vfr`` can drop frames with duplicate timestamps. Setting ``strip_fps=1``
    restores the finer filter timebase. The option does not exist in FFmpeg 7,
    which already keeps the finer timebase. Development builds report no
    release number and track current master, so they are treated as modern.
    """
    match = re.search(r"(?<!\d)(\d+)\.(\d+)", version)
    if match is None:
        return True
    return int(match.group(1)) >= 8


def pix_fmt_has_alpha(pixel_format: str | None) -> bool:
    """Return whether a probed pixel format carries a usable alpha plane."""
    if pixel_format is None:
        return False
    return _ALPHA_PIX_FMT_PREFIX.match(pixel_format.strip().lower()) is not None


def run_ffmpeg(
    args: Sequence[str],
    *,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run FFmpeg with an argument list, without a shell, and raise on failure.

    Args:
        args: FFmpeg arguments after the executable name.
        timeout: Optional wall-clock limit in seconds.

    Returns:
        The completed process with captured stdout and stderr.

    Raises:
        EngineError: When FFmpeg is missing or exits with a non-zero status.
    """
    command = [ffmpeg_binary(), "-nostdin", "-hide_banner", *args]
    completed = _execute(command, timeout=timeout)
    if completed.returncode != 0:
        raise EngineError(
            "ffmpeg_failed",
            f"ffmpeg exited with {completed.returncode}: {_tail(completed.stderr)}",
        )
    return completed


def probe_media(path: Path) -> MediaInfo:
    """Probe one media file with FFprobe and return its stream summary.

    Args:
        path: Existing media file.

    Returns:
        Parsed video, audio and container information.

    Raises:
        EngineError: When FFprobe fails, returns invalid JSON or the video
            stream is missing or has no usable frame rate.
    """
    command = [
        ffprobe_binary(),
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    completed = _execute(command)
    if completed.returncode != 0:
        raise EngineError("probe_failed", f"ffprobe failed: {_tail(completed.stderr)}")
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise EngineError("probe_failed", f"ffprobe returned invalid JSON: {exc.msg}") from exc
    if not isinstance(payload, dict):
        raise EngineError("probe_failed", "ffprobe returned unexpected JSON")
    return parse_probe(path, payload)


def parse_probe(path: Path, payload: Mapping[str, Any]) -> MediaInfo:
    """Parse an FFprobe JSON document into :class:`MediaInfo`.

    Args:
        path: File the document describes.
        payload: Decoded ``ffprobe -show_format -show_streams`` output.

    Returns:
        Stream counts and timing of the first video and audio streams.

    Raises:
        EngineError: When the video stream, its dimensions, duration or a
            usable frame rate cannot be determined.
    """
    raw_streams = payload.get("streams", [])
    streams = (
        [item for item in raw_streams if isinstance(item, dict)]
        if isinstance(raw_streams, list)
        else []
    )
    video = [stream for stream in streams if stream.get("codec_type") == "video"]
    audio = [stream for stream in streams if stream.get("codec_type") == "audio"]
    if not video:
        raise EngineError("no_video_stream", "input has no video stream")

    first_video = video[0]
    width = _as_int(first_video.get("width"))
    height = _as_int(first_video.get("height"))
    if width <= 0 or height <= 0:
        raise EngineError("invalid_video", "video stream has no usable dimensions")
    nominal_fps = _parse_rate(first_video.get("r_frame_rate"))
    fps = _parse_rate(first_video.get("avg_frame_rate")) or nominal_fps
    if fps is None:
        raise EngineError("unknown_fps", "video stream has no usable frame rate")
    video_duration = _positive_float(first_video.get("duration"))
    audio_duration = _positive_float(audio[0].get("duration")) if audio else None

    format_info = payload.get("format", {})
    raw_format_duration = format_info.get("duration") if isinstance(format_info, dict) else None
    duration = _positive_float(raw_format_duration) or video_duration
    if duration is None or duration <= 0:
        raise EngineError("invalid_video", "cannot determine a positive duration")

    return MediaInfo(
        path=path,
        duration=duration,
        width=width,
        height=height,
        fps=fps,
        nominal_fps=nominal_fps or fps,
        video_duration=video_duration,
        audio_duration=audio_duration,
        video_streams=len(video),
        audio_streams=len(audio),
        other_streams=len(streams) - len(video) - len(audio),
        pix_fmt=_optional_text(first_video.get("pix_fmt")),
        color_range=_optional_text(first_video.get("color_range")),
        colorspace=_optional_text(first_video.get("color_space")),
    )


def _optional_text(value: object) -> str | None:
    """Return one FFprobe text tag or ``None`` when it is unset."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or text.lower() == "unknown":
        return None
    return text


def _as_int(value: object) -> int:
    """Convert a JSON number to ``int``, returning zero for unusable values."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    if not math.isfinite(float(value)):
        return 0
    return int(value)


def _positive_float(value: object) -> float | None:
    """Return a finite positive float or ``None``."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value)
        except ValueError:
            return None
    else:
        return None
    if not math.isfinite(number) or number <= 0:
        return None
    return number


def _parse_rate(value: object) -> float | None:
    """Parse an FFprobe rational frame rate into a positive float."""
    if not isinstance(value, str) or not value:
        return None
    try:
        rate = Fraction(value)
    except (ValueError, ZeroDivisionError):
        return None
    if rate <= 0:
        return None
    return float(rate)
