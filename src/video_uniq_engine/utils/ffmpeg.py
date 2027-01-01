"""Thin, argument-list-only wrappers around FFmpeg and FFprobe."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.media.models import AudioInfo, MediaInfo
from video_uniq_engine.utils.probe_parse import parse_audio_probe, parse_probe

__all__ = [
    "CANONICAL_COLOR_RANGE",
    "CANONICAL_COLORSPACE",
    "CANONICAL_PIX_FMT",
    "count_video_frames",
    "ffmpeg_binary",
    "ffmpeg_version",
    "ffprobe_binary",
    "metadata_strip_args",
    "parse_probe",
    "pix_fmt_has_alpha",
    "probe_audio",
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


def _step(error: EngineError, step: str) -> EngineError:
    """Attach a pipeline step to an error raised without one."""
    if error.step != "internal":
        return error
    return EngineError(error.code, error.message, step)


def _raise_at_step(error: EngineError, step: str) -> None:
    """Re-raise one engine error with the given step when it is unclassified."""
    stepped = _step(error, step)
    if stepped is error:
        raise error
    raise stepped from error


def _tail(data: bytes, limit: int = _STDERR_TAIL) -> str:
    """Return a bounded, decoded tail of a process output stream."""
    return data.decode("utf-8", errors="replace").strip()[-limit:]


def ffmpeg_version() -> str:
    """Return the FFmpeg version token, for example ``7.0.2-static``."""
    try:
        completed = _execute([ffmpeg_binary(), "-version"])
    except EngineError as exc:
        _raise_at_step(exc, "probe")
    if completed.returncode != 0:
        raise EngineError(
            "ffmpeg_failed",
            f"ffmpeg -version failed: {_tail(completed.stderr)}",
            "probe",
        )
    first_line = completed.stdout.decode("utf-8", errors="replace").strip().splitlines()
    line = first_line[0] if first_line else ""
    marker = " version "
    if marker in line:
        return line.split(marker, 1)[1].split()[0]
    return line or "unknown"


def metadata_strip_args(*, has_audio: bool) -> list[str]:
    """Return output arguments that remove every inherited metadata field.

    ``-map_metadata -1`` clears container metadata, ``-map_metadata:s -1``
    clears per-stream tags and ``-map_chapters -1`` drops chapters. The
    explicit zero rotation tag replaces an inherited display matrix after
    FFmpeg already autorotated the decoded frames. ``-fflags +bitexact`` (and
    the stream-level flags) suppresses volatile muxer and encoder fields such
    as the creation time and the library version, so the output carries no
    source tag and stays reproducible.
    """
    args = [
        "-map_metadata",
        "-1",
        "-map_metadata:s",
        "-1",
        "-map_chapters",
        "-1",
        "-metadata:s:v:0",
        "rotate=0",
        "-fflags",
        "+bitexact",
        "-flags:v",
        "+bitexact",
    ]
    if has_audio:
        args.extend(["-flags:a", "+bitexact"])
    return args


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
    try:
        command = [ffmpeg_binary(), "-nostdin", "-hide_banner", *args]
        completed = _execute(command, timeout=timeout)
    except EngineError as exc:
        _raise_at_step(exc, "render")
    if completed.returncode != 0:
        raise EngineError(
            "ffmpeg_failed",
            f"ffmpeg exited with {completed.returncode}: {_tail(completed.stderr)}",
            "render",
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
    payload = _probe_json(path)
    return parse_probe(path, payload)


def probe_audio(path: Path) -> AudioInfo:
    """Probe one audio asset without requiring a video stream.

    Raises:
        EngineError: When FFprobe fails, returns invalid JSON, the file has no
            audio stream or its duration cannot be determined.
    """
    payload = _probe_json(path)
    return parse_audio_probe(path, payload)


def _probe_json(path: Path) -> dict[str, object]:
    """Run one FFprobe JSON call and return the decoded object."""
    try:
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
    except EngineError as exc:
        _raise_at_step(exc, "probe")
    if completed.returncode != 0:
        raise EngineError("probe_failed", f"ffprobe failed: {_tail(completed.stderr)}", "probe")
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise EngineError(
            "probe_failed", f"ffprobe returned invalid JSON: {exc.msg}", "probe"
        ) from exc
    if not isinstance(payload, dict):
        raise EngineError("probe_failed", "ffprobe returned unexpected JSON", "probe")
    return payload


def count_video_frames(path: Path) -> int:
    """Count decoded frames of the first video stream with FFprobe.

    ``nb_read_frames`` is produced by an actual decode pass (``-count_frames``),
    so QC never trusts container metadata or a duration formula when it checks
    a timeline effect.

    Args:
        path: Media file to decode.

    Returns:
        Number of decoded frames in the first video stream.

    Raises:
        EngineError: When FFprobe fails or reports no frame count.
    """
    try:
        command = [
            ffprobe_binary(),
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_frames",
            "-show_entries",
            "stream=nb_read_frames",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
        completed = _execute(command)
    except EngineError as exc:
        _raise_at_step(exc, "probe")
    if completed.returncode != 0:
        raise EngineError(
            "probe_failed",
            f"ffprobe frame count failed: {_tail(completed.stderr)}",
            "probe",
        )
    values = completed.stdout.decode("utf-8", errors="replace").split()
    if len(values) != 1 or not values[0].isdigit():
        raise EngineError("probe_failed", "ffprobe returned no usable frame count", "probe")
    return int(values[0])
