"""FFmpeg command builders for the DCT perturbation pre-pass.

Decode and encode are deliberately separate commands. The decode side names the
input color matrix and range explicitly and hands raw ``rgb24`` frames to the
NumPy pipe; the encode side converts those frames back to the canonical
BT.709/tv YUV contract, so a later stage never has to guess the colorspace.
"""

from __future__ import annotations

from pathlib import Path

from video_uniq_engine.schemas.effect.models import DctPrepass
from video_uniq_engine.utils.ffmpeg import (
    CANONICAL_COLOR_RANGE,
    CANONICAL_COLORSPACE,
    CANONICAL_PIX_FMT,
    ffmpeg_binary,
)
from video_uniq_engine.utils.metadata import metadata_strip_args

__all__ = ["build_encode_command", "build_extract_command"]


def build_extract_command(input_path: Path, prepass: DctPrepass) -> list[str]:
    """Return the decode command that writes cropped raw RGB frames."""
    video_filter = (
        f"scale=in_color_matrix={prepass.input_matrix}:in_range={prepass.input_range}:"
        f"out_color_matrix={CANONICAL_COLORSPACE}:out_range={CANONICAL_COLOR_RANGE},"
        f"format=rgb24,crop={prepass.width}:{prepass.height}:0:0"
    )
    return [
        ffmpeg_binary(),
        "-v",
        "error",
        "-y",
        "-i",
        str(input_path),
        "-vf",
        video_filter,
        "-fps_mode",
        "passthrough",
        *metadata_strip_args(has_audio=False),
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "pipe:1",
    ]


def build_encode_command(
    input_path: Path,
    output_path: Path,
    prepass: DctPrepass,
) -> list[str]:
    """Return the encode command that reads raw RGB and restores audio."""
    command = _raw_input_args(prepass)
    if prepass.has_audio:
        command += ["-i", str(input_path)]
    command += ["-map", "0:v:0"]
    if prepass.has_audio:
        command += ["-map", "1:a:0"]
    command += _video_output_args(prepass.has_audio)
    if prepass.has_audio:
        audio_filter = (
            f"apad=whole_dur={prepass.video_duration:.6f},"
            f"atrim=duration={prepass.video_duration:.6f}"
        )
        command += ["-af", audio_filter, "-c:a", "aac", "-b:a", "192k"]
    command += ["-fps_mode", "vfr", "-movflags", "+faststart", str(output_path)]
    return command


def _raw_input_args(prepass: DctPrepass) -> list[str]:
    """Return the raw RGB stdin description and its frame rate."""
    return [
        ffmpeg_binary(),
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{prepass.width}x{prepass.height}",
        "-r",
        f"{prepass.fps:.6f}",
        "-i",
        "pipe:0",
    ]


def _video_output_args(has_audio: bool) -> list[str]:
    """Return the canonical BT.709/tv video encoding arguments.

    ``has_audio`` selects the matching audio stream bit-exact flag; both
    branches use the shared strip contract, so the source tags never reach the
    pre-pass output.
    """
    return [
        "-vf",
        f"scale=out_color_matrix={CANONICAL_COLORSPACE}:out_range={CANONICAL_COLOR_RANGE},"
        f"format={CANONICAL_PIX_FMT}",
        *metadata_strip_args(has_audio=has_audio),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-pix_fmt",
        CANONICAL_PIX_FMT,
        "-color_range",
        CANONICAL_COLOR_RANGE,
        "-colorspace",
        CANONICAL_COLORSPACE,
        "-color_primaries",
        CANONICAL_COLORSPACE,
        "-color_trc",
        CANONICAL_COLORSPACE,
    ]
