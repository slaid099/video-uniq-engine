"""Construction of the single FFmpeg render command."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from pathlib import Path

from video_uniq_engine.schemas.effect.models import AssetInput, EncodingSettings
from video_uniq_engine.schemas.qc.models import OutputColor, is_positive_int
from video_uniq_engine.utils.ffmpeg import run_ffmpeg
from video_uniq_engine.utils.metadata import metadata_strip_args

__all__ = ["render_ffmpeg_args", "run_render_ffmpeg"]


def render_ffmpeg_args(
    input_path: Path,
    temporary: Path,
    filter_complex: str,
    has_audio: bool,
    *,
    output_color: OutputColor | None = None,
    encoding: EncodingSettings | None = None,
    extra_inputs: Sequence[AssetInput] = (),
    source_start: float = 0.0,
    source_duration: float | None = None,
    size_limit_bytes: int | None = None,
    expected_duration: float | None = None,
) -> list[str]:
    """Return the full argument list of the one render process.

    The main video is input zero. Every compositing asset follows as an
    additional input; a streaming loop is requested with ``-stream_loop -1``
    before its ``-i``, while the graph owns the explicit trim. No
    ``-shortest`` is used: the main video alone defines the output length.

    ``source_start`` and ``source_duration`` become FFmpeg input options
    (``-ss`` and ``-t``) on the main input, so a ``time_trim`` interval is
    decoded from the requested position instead of filtering a complete copy.

    ``size_limit_bytes`` and ``expected_duration`` add a video bitrate ceiling
    estimated from the output size policy. They are optional so prepasses and
    direct calls keep their previous argument list byte for byte.

    The engine output contract is yuv420p, tv range and BT.709. A profile may
    override it through its planned ``OutputColor``; the same values are then
    checked by QC, so encoder tags and expectations cannot drift apart.
    """
    color = output_color or OutputColor()
    settings = encoding or EncodingSettings()
    args = _input_args(
        input_path,
        filter_complex,
        has_audio,
        extra_inputs,
        source_start,
        source_duration,
    )
    args.extend(
        _output_args(
            temporary,
            color,
            has_audio,
            settings,
            size_limit_bytes=size_limit_bytes,
            expected_duration=expected_duration,
        )
    )
    return args


def _input_args(
    input_path: Path,
    filter_complex: str,
    has_audio: bool,
    extra_inputs: Sequence[AssetInput],
    source_start: float,
    source_duration: float | None,
) -> list[str]:
    """Build the main input, compositing assets and explicit output maps."""
    args: list[str] = ["-v", "error", "-y"]
    if source_start > 0:
        args.extend(["-ss", f"{source_start:.6f}"])
    if source_duration is not None:
        args.extend(["-t", f"{source_duration:.6f}"])
    args.extend(["-i", str(input_path)])
    for asset in extra_inputs:
        if asset.loop == "stream":
            args.extend(["-stream_loop", "-1"])
        args.extend(["-i", str(asset.path)])
    # FFmpeg's averaged noise ("allf=a") has a slice-threading data race between
    # luma and chroma planes that makes repeated seeded renders differ. One
    # complex-filter thread keeps every seeded graph byte-for-byte repeatable.
    if re.search(r"allf=[^,:\[]*a", filter_complex):
        args.extend(["-filter_complex_threads", "1"])
    args.extend(["-filter_complex", filter_complex, "-map", "[vout]"])
    if has_audio:
        args.extend(["-map", "[aout]"])
    return args


def _output_args(
    temporary: Path,
    color: OutputColor,
    has_audio: bool,
    encoding: EncodingSettings,
    *,
    size_limit_bytes: int | None = None,
    expected_duration: float | None = None,
) -> list[str]:
    """Build the engine output contract and container arguments.

    Every output inherits the shared metadata-strip contract: no container or
    stream tags, no chapters and no inherited display matrix. The frames are
    already rotated by FFmpeg's autorotate before the graph, so the cleared
    rotation tag cannot double-rotate or lose the orientation.
    """
    vbv = _vbv_args(size_limit_bytes, expected_duration, encoding, has_audio)
    args: list[str] = [*metadata_strip_args(has_audio=has_audio), "-c:v", "libx264"]
    if vbv:
        # x264's VBV rate control is not byte-reproducible with frame threads;
        # one encoding thread keeps replay-identical outputs.
        args.extend(["-threads", "1"])
    args.extend(
        [
            "-preset",
            encoding.preset,
            "-crf",
            str(encoding.crf),
            *vbv,
            "-pix_fmt",
            color.pixel_format,
            "-color_range",
            color.color_range,
            "-colorspace",
            color.colorspace,
            "-color_primaries",
            color.colorspace,
            "-color_trc",
            color.colorspace,
        ]
    )
    if has_audio:
        args.extend(["-c:a", "aac", "-b:a", f"{encoding.audio_bitrate}k"])
    args.extend(["-fps_mode", "vfr"])
    if encoding.faststart:
        args.extend(["-movflags", "+faststart"])
    args.append(str(temporary))
    return args


def _vbv_args(
    size_limit_bytes: int | None,
    expected_duration: float | None,
    encoding: EncodingSettings,
    has_audio: bool,
) -> list[str]:
    """Estimate a ``-maxrate``/``-bufsize`` ceiling from the size policy.

    The ceiling is insurance, not the gate: QC still checks the real file
    size. A missing or invalid limit or duration keeps the argument list
    unchanged, so prepasses never inherit a render-wide cap.
    """
    if not is_positive_int(size_limit_bytes):
        return []
    if expected_duration is None or not math.isfinite(expected_duration) or expected_duration <= 0:
        return []
    total_kbps = math.floor(size_limit_bytes * 8 * 0.9 / (expected_duration * 1000))
    audio_kbps = encoding.audio_bitrate if has_audio else 0
    video_kbps = max(1, total_kbps - audio_kbps)
    bufsize_kbps = max(1, video_kbps // 2)
    return ["-maxrate", f"{video_kbps}k", "-bufsize", f"{bufsize_kbps}k"]


def run_render_ffmpeg(
    input_path: Path,
    temporary: Path,
    filter_complex: str,
    has_audio: bool,
    *,
    output_color: OutputColor | None = None,
    encoding: EncodingSettings | None = None,
    extra_inputs: Sequence[AssetInput] = (),
    source_start: float = 0.0,
    source_duration: float | None = None,
    size_limit_bytes: int | None = None,
    expected_duration: float | None = None,
) -> None:
    """Run the single FFmpeg process that writes the temporary output."""
    run_ffmpeg(
        render_ffmpeg_args(
            input_path,
            temporary,
            filter_complex,
            has_audio,
            output_color=output_color,
            encoding=encoding,
            extra_inputs=extra_inputs,
            source_start=source_start,
            source_duration=source_duration,
            size_limit_bytes=size_limit_bytes,
            expected_duration=expected_duration,
        )
    )
