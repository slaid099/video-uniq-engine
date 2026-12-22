"""Deterministic FFmpeg metric parsing and measurement for integrity QC.

Every measurement is a separate, argument-list-only FFmpeg pass. The parsers
are pure functions over process output, so their formats are unit-tested
without a real encoder. This module only reports measured integrity numbers.
"""

from __future__ import annotations

import re
from pathlib import Path

from video_uniq_engine.schemas.qc.metrics import (
    AudioMetrics,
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
    "SignalStats",
    "VideoMetrics",
    "measure_audio",
    "measure_video",
    "parse_astats",
    "parse_blackdetect",
    "parse_cropdetect",
    "parse_ebur128",
    "parse_freezedetect",
    "parse_signalstats",
    "percentile",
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
_PTS_TIME = re.compile(r"\bpts_time:\s*([+-]?[0-9.]+)")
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
    """Collect per-frame YAVG, YDIF and output PTS values from metadata output."""
    yavg: list[float] = []
    ydif: list[float] = []
    pts: list[float | None] = []
    current_pts: float | None = None
    for line in stdout.splitlines():
        pts_match = _PTS_TIME.search(line)
        if "frame:" in line or pts_match is not None:
            current_pts = float(pts_match.group(1)) if pts_match is not None else None
        yavg_match = _YAVG.search(line)
        if yavg_match is not None:
            yavg.append(float(yavg_match.group(1)))
            pts.append(current_pts)
        ydif_match = _YDIF.search(line)
        if ydif_match is not None:
            ydif.append(float(ydif_match.group(1)))
    timestamps = tuple(value for value in pts if value is not None)
    return SignalStats(
        yavg=tuple(yavg),
        ydif=tuple(ydif),
        pts=timestamps if len(timestamps) == len(yavg) and yavg else (),
    )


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
