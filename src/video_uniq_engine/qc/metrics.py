"""Deterministic FFmpeg metric parsing and measurement for objective QC.

Every measurement is a separate, argument-list-only FFmpeg pass. The parsers
are pure functions over process output, so their formats are unit-tested
without a real encoder. Thresholds live in :class:`QcProfile`; this module
only reports measured numbers.
"""

from __future__ import annotations

import functools
import math
import re
from pathlib import Path

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.qc.faces import measure_faces
from video_uniq_engine.schemas.qc.metrics import (
    AudioMetrics,
    FaceMetrics,
    SignalStats,
    VideoMetrics,
    percentile,
)
from video_uniq_engine.utils import ffmpeg

__all__ = [
    "BLACKDETECT",
    "CROPDETECT",
    "FREEZEDETECT",
    "AudioMetrics",
    "FaceMetrics",
    "SignalStats",
    "VideoMetrics",
    "measure_audio",
    "measure_faces",
    "measure_psnr",
    "measure_ssim",
    "measure_video",
    "measure_vmaf",
    "parse_astats",
    "parse_blackdetect",
    "parse_cropdetect",
    "parse_ebur128",
    "parse_freezedetect",
    "parse_psnr",
    "parse_signalstats",
    "parse_ssim",
    "parse_vmaf",
    "percentile",
    "vmaf_available",
]

BLACKDETECT = "blackdetect=d=0.1:pix_th=0.10"
FREEZEDETECT = "freezedetect=n=0.003:d=0.5"
CROPDETECT = "cropdetect=limit=24:round=2"
_AUDIO_FILTER = "ebur128,astats"
_STREAM = "0:v:0"
_BLACK_START = re.compile(r"black_start:\s*([0-9.]+)")
_BLACK_END = re.compile(r"black_end:\s*([0-9.]+)")
_BLACK_DURATION = re.compile(r"black_duration:\s*([0-9.]+)")
_FREEZE_START = re.compile(r"freeze_start:\s*(-?[0-9.]+)")
_FREEZE_END = re.compile(r"freeze_end:\s*(-?[0-9.]+)")
_FREEZE_DURATION = re.compile(r"freeze_duration:\s*(-?[0-9.]+)")
_CROP = re.compile(r"crop=(-?\d+):(-?\d+):(-?\d+):(-?\d+)")
_YAVG = re.compile(r"lavfi\.signalstats\.YAVG=(-?[0-9.]+)")
_YDIF = re.compile(r"lavfi\.signalstats\.YDIF=(-?[0-9.]+)")
_SSIM = re.compile(r"All:([0-9.]+)")
_PSNR = re.compile(r"average:([0-9.]+|inf)")
_VMAF = re.compile(r"VMAF score:\s*([0-9.]+)")
_LUFS = re.compile(r"I:\s*(-?[0-9.]+)\s*LUFS")
_PEAK = re.compile(r"Peak:\s*(-?[0-9.]+)\s*dBFS")
_ASTATS_PEAK = re.compile(r"Peak level dB:\s*(-?[0-9.]+)")
_ASTATS_RMS = re.compile(r"RMS level dB:\s*(-?[0-9.]+)")


def parse_blackdetect(stderr: str) -> tuple[tuple[float, float], ...]:
    """Parse closed ``black_start``/``black_end`` intervals from FFmpeg logs."""
    intervals: list[tuple[float, float]] = []
    start: float | None = None
    for line in stderr.splitlines():
        start_match = _BLACK_START.search(line)
        end_match = _BLACK_END.search(line)
        duration_match = _BLACK_DURATION.search(line)
        if start_match and end_match:
            intervals.append((float(start_match.group(1)), float(end_match.group(1))))
            start = None
        elif start_match:
            start = float(start_match.group(1))
            if duration_match:
                intervals.append((start, start + float(duration_match.group(1))))
                start = None
        elif end_match and start is not None:
            intervals.append((start, float(end_match.group(1))))
            start = None
        elif duration_match and start is not None:
            intervals.append((start, start + float(duration_match.group(1))))
            start = None
    return tuple(intervals)


def parse_freezedetect(stderr: str) -> tuple[tuple[float, float | None], ...]:
    """Pair freeze-detector start and end events, leaving an open tail."""
    intervals: list[tuple[float, float | None]] = []
    start: float | None = None
    for line in stderr.splitlines():
        start_match = _FREEZE_START.search(line)
        end_match = _FREEZE_END.search(line)
        duration_match = _FREEZE_DURATION.search(line)
        if start_match and end_match:
            intervals.append((float(start_match.group(1)), float(end_match.group(1))))
            start = None
        elif start_match:
            start = float(start_match.group(1))
            if duration_match:
                intervals.append((start, start + float(duration_match.group(1))))
                start = None
        elif end_match and start is not None:
            intervals.append((start, float(end_match.group(1))))
            start = None
        elif duration_match and start is not None:
            intervals.append((start, start + float(duration_match.group(1))))
            start = None
    if start is not None:
        intervals.append((start, None))
    return tuple(intervals)


def parse_cropdetect(stderr: str) -> tuple[int, int, int, int] | None:
    """Return the final ``crop=w:h:x:y`` box reported by ``cropdetect``."""
    matches = _CROP.findall(stderr)
    if not matches:
        return None
    width, height, x, y = matches[-1]
    return int(width), int(height), int(x), int(y)


def parse_signalstats(stdout: str) -> SignalStats:
    """Collect per-frame YAVG and YDIF values from metadata output."""
    return SignalStats(
        yavg=tuple(float(value) for value in _YAVG.findall(stdout)),
        ydif=tuple(float(value) for value in _YDIF.findall(stdout)),
    )


def parse_ssim(stderr: str) -> float | None:
    """Return the overall SSIM value, or ``None`` when it is absent."""
    match = _SSIM.search(stderr)
    return float(match.group(1)) if match else None


def parse_psnr(stderr: str) -> float | None:
    """Return the average PSNR in dB, mapping ``inf`` to a large number."""
    match = _PSNR.search(stderr)
    if not match:
        return None
    return math.inf if match.group(1) == "inf" else float(match.group(1))


def parse_vmaf(stderr: str) -> float | None:
    """Return the VMAF score, or ``None`` when the filter printed none."""
    match = _VMAF.search(stderr)
    return float(match.group(1)) if match else None


def parse_ebur128(stderr: str) -> tuple[float | None, float | None]:
    """Return the last integrated loudness and true peak of ``ebur128``."""
    return _last_float(_LUFS, stderr), _last_float(_PEAK, stderr)


def parse_astats(stderr: str) -> tuple[float | None, float | None]:
    """Return the overall peak and RMS level of ``astats``."""
    return _last_float(_ASTATS_PEAK, stderr), _last_float(_ASTATS_RMS, stderr)


def _last_float(pattern: re.Pattern[str], text: str) -> float | None:
    """Return the last numeric match of a log pattern."""
    matches = pattern.findall(text)
    return float(matches[-1]) if matches else None


def measure_video(path: Path) -> VideoMetrics:
    """Measure black, freeze, crop and luma statistics in one decode pass."""
    spec = f"signalstats,metadata=print:file=-,{BLACKDETECT},{FREEZEDETECT},{CROPDETECT}"
    completed = ffmpeg.run_ffmpeg(
        ["-v", "info", "-i", str(path), "-map", _STREAM, "-vf", spec, "-f", "null", "-"]
    )
    stderr = completed.stderr.decode("utf-8", errors="replace")
    stdout = completed.stdout.decode("utf-8", errors="replace")
    return VideoMetrics(
        black=parse_blackdetect(stderr),
        freeze=parse_freezedetect(stderr),
        crop=parse_cropdetect(stderr),
        stats=parse_signalstats(stdout),
    )


def measure_ssim(
    source: Path,
    output: Path,
    *,
    scale: tuple[int, int] | None = None,
    frame_aligned: bool = False,
) -> float | None:
    """Measure overall SSIM after aligning both inputs to one optional scale."""
    return parse_ssim(_comparison_log(source, output, "ssim", scale, frame_aligned=frame_aligned))


def measure_psnr(
    source: Path,
    output: Path,
    *,
    scale: tuple[int, int] | None = None,
    frame_aligned: bool = False,
) -> float | None:
    """Measure average PSNR after aligning both inputs to one optional scale."""
    return parse_psnr(_comparison_log(source, output, "psnr", scale, frame_aligned=frame_aligned))


def measure_vmaf(
    source: Path,
    output: Path,
    *,
    scale: tuple[int, int] | None = None,
    frame_aligned: bool = False,
) -> float | None:
    """Measure VMAF when the filter and its model are available."""
    log = _comparison_log(
        source, output, "libvmaf", scale, distorted_first=True, frame_aligned=frame_aligned
    )
    return parse_vmaf(log)


def _comparison_log(
    source: Path,
    output: Path,
    filter_name: str,
    scale: tuple[int, int] | None,
    *,
    distorted_first: bool = False,
    frame_aligned: bool = False,
) -> str:
    """Run a two-input comparison filter and return its stderr log.

    ``libvmaf`` expects the distorted stream as its main input and the source
    as the reference, while SSIM and PSNR are symmetric. The option flips the
    labels so every filter receives its inputs in the documented order.
    ``frame_aligned`` replaces timestamps with a uniform frame grid so a
    frame-preserving retime compares equal frame indices.
    """
    suffix = f",scale={scale[0]}:{scale[1]}" if scale is not None else ""
    timing = "settb=1/1000,setpts=N" if frame_aligned else "setpts=PTS-STARTPTS"
    if distorted_first:
        graph = f"[0:v]{timing}{suffix}[ref];[1:v]{timing}{suffix}[dist];[dist][ref]{filter_name}"
    else:
        graph = f"[0:v]{timing}{suffix}[ref];[1:v]{timing}{suffix}[dist];[ref][dist]{filter_name}"
    completed = ffmpeg.run_ffmpeg(
        ["-v", "info", "-i", str(source), "-i", str(output), "-lavfi", graph, "-f", "null", "-"]
    )
    return completed.stderr.decode("utf-8", errors="replace")


@functools.lru_cache(maxsize=1)
def vmaf_available() -> bool:
    """Preflight the ``libvmaf`` filter and a loadable model without crashing CI."""
    try:
        filters = ffmpeg.run_ffmpeg(["-v", "error", "-filters"])
        if not _lists_filter(filters.stdout.decode("utf-8", errors="replace"), "libvmaf"):
            return False
        help_text = ffmpeg.run_ffmpeg(["-v", "error", "-h", "filter=libvmaf"])
    except EngineError:
        return False
    return "model" in help_text.stdout.decode("utf-8", errors="replace")


def _lists_filter(listing: str, name: str) -> bool:
    """Return whether a filter listing names exactly ``name``, not a substring."""
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[1] == name:
            return True
    return False


def measure_audio(path: Path) -> AudioMetrics:
    """Measure integrated loudness, true peak and RMS of the first audio stream."""
    completed = ffmpeg.run_ffmpeg(
        ["-v", "info", "-i", str(path), "-map", "0:a:0", "-af", _AUDIO_FILTER, "-f", "null", "-"]
    )
    stderr = completed.stderr.decode("utf-8", errors="replace")
    integrated, peak = parse_ebur128(stderr)
    astats_peak, rms = parse_astats(stderr)
    return AudioMetrics(
        integrated_lufs=integrated,
        peak_dbfs=peak if peak is not None else astats_peak,
        rms_dbfs=rms,
    )
