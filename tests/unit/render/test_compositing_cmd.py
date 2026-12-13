"""Unit tests for multi-input render argument construction."""

from __future__ import annotations

from pathlib import Path

from video_uniq_engine.render.ffmpeg_cmd import render_ffmpeg_args
from video_uniq_engine.schemas.effect.models import AssetInput


def test_extra_inputs_follow_the_main_input() -> None:
    """Every compositing asset becomes an ordered FFmpeg input."""
    extra = (
        AssetInput(Path("overlay.mp4"), 1),
        AssetInput(Path("background.mp4"), 2, loop="stream", trim=2.0),
    )

    args = render_ffmpeg_args(
        Path("main.mp4"),
        Path("out.mp4"),
        "[0:v:0]null[vout]",
        True,
        extra_inputs=extra,
    )

    assert args[:6] == ["-v", "error", "-y", "-i", "main.mp4", "-i"]
    assert args[6] == "overlay.mp4"
    assert args[7:11] == ["-stream_loop", "-1", "-i", "background.mp4"]
    assert "-shortest" not in args
    assert args[args.index("-filter_complex") + 1] == "[0:v:0]null[vout]"


def test_explicit_audio_mapping_is_kept() -> None:
    """Main audio is mapped through the composed audio label."""
    args = render_ffmpeg_args(
        Path("main.mp4"),
        Path("out.mp4"),
        "[0:v:0]null[vout];[0:a:0]anull[aout]",
        True,
    )

    maps = [args[index + 1] for index, value in enumerate(args) if value == "-map"]
    assert maps == ["[vout]", "[aout]"]


def test_silent_render_has_no_audio_map() -> None:
    """A silent source never asks FFmpeg for a missing audio stream."""
    args = render_ffmpeg_args(
        Path("main.mp4"),
        Path("out.mp4"),
        "[0:v:0]null[vout]",
        False,
    )

    maps = [args[index + 1] for index, value in enumerate(args) if value == "-map"]
    assert maps == ["[vout]"]
    assert "-c:a" not in args
