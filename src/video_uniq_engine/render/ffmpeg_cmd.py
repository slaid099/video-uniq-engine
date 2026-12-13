"""Construction of the single FFmpeg render command."""

from __future__ import annotations

from pathlib import Path

from video_uniq_engine.schemas.qc.models import OutputColor
from video_uniq_engine.utils.ffmpeg import run_ffmpeg

__all__ = ["render_ffmpeg_args", "run_render_ffmpeg"]


def render_ffmpeg_args(
    input_path: Path,
    temporary: Path,
    filter_complex: str,
    has_audio: bool,
    *,
    output_color: OutputColor | None = None,
) -> list[str]:
    """Return the full argument list of the one render process.

    The engine output contract is yuv420p, tv range and BT.709. A profile may
    override it through its planned ``OutputColor``; the same values are then
    checked by QC, so encoder tags and expectations cannot drift apart.
    """
    color = output_color or OutputColor()
    args: list[str] = [
        "-v",
        "error",
        "-y",
        "-i",
        str(input_path),
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
    ]
    if has_audio:
        args.extend(["-map", "[aout]"])
    args.extend(
        [
            "-map_metadata",
            "0",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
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
        args.extend(["-c:a", "aac", "-b:a", "192k"])
    args.extend(["-fps_mode", "vfr", "-movflags", "+faststart", str(temporary)])
    return args


def run_render_ffmpeg(
    input_path: Path,
    temporary: Path,
    filter_complex: str,
    has_audio: bool,
    *,
    output_color: OutputColor | None = None,
) -> None:
    """Run the single FFmpeg process that writes the temporary output."""
    run_ffmpeg(
        render_ffmpeg_args(
            input_path,
            temporary,
            filter_complex,
            has_audio,
            output_color=output_color,
        )
    )
