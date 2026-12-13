"""Unit tests for the DCT pre-pass command builders."""

from __future__ import annotations

from pathlib import Path

import pytest

from video_uniq_engine.effects.dct_commands import (
    build_encode_command,
    build_extract_command,
)
from video_uniq_engine.schemas.effect.models import DctPrepass


@pytest.fixture(autouse=True)
def _fake_ffmpeg(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep command assertions independent of an installed FFmpeg."""
    monkeypatch.setattr(
        "video_uniq_engine.effects.dct_commands.ffmpeg_binary",
        lambda: "ffmpeg",
    )


def _prepass(*, has_audio: bool = True) -> DctPrepass:
    """Build a pre-pass description for command assertions."""
    return DctPrepass(
        block_size=8,
        strength=0.3,
        freq_threshold=0.5,
        seed=7,
        width=320,
        height=240,
        fps=30.0,
        video_duration=1.5,
        has_audio=has_audio,
        input_matrix="bt709",
        input_range="tv",
    )


def test_extract_command_keeps_source_frame_timing() -> None:
    """Decode passes every source frame through without duplication."""
    command = build_extract_command(Path("/tmp/in.mp4"), _prepass())

    assert command[command.index("-fps_mode") + 1] == "passthrough"
    assert "crop=320:240:0:0" in command[command.index("-vf") + 1]


def test_encode_command_pads_and_trims_audio_to_the_video_timeline() -> None:
    """Source audio always ends at the planned video duration."""
    command = build_encode_command(Path("/tmp/in.mp4"), Path("/tmp/out.mp4"), _prepass())
    audio_filter = command[command.index("-af") + 1]

    assert "apad=whole_dur=1.500000" in audio_filter
    assert "atrim=duration=1.500000" in audio_filter
    assert "-shortest" not in command


def test_encode_command_omits_audio_options_for_silent_sources() -> None:
    """A silent source never gains an audio stream from the encode command."""
    command = build_encode_command(
        Path("/tmp/in.mp4"),
        Path("/tmp/out.mp4"),
        _prepass(has_audio=False),
    )

    assert "-af" not in command
    assert "-c:a" not in command
