"""FFmpeg pre-pass for deterministic external audio replacement."""

from __future__ import annotations

from pathlib import Path

from video_uniq_engine.schemas.effect.models import AudioReplacePrepass
from video_uniq_engine.utils.ffmpeg import run_ffmpeg

__all__ = ["audio_prepass_args", "run_audio_prepass"]


def audio_prepass_args(
    input_path: Path,
    temporary: Path,
    prepass: AudioReplacePrepass,
) -> list[str]:
    """Build the looped-audio pre-pass that copies the source video stream.

    The replacement audio is looped and normalized to the source sample rate
    and layout, so the main render still consumes one predictable audio stream.
    The Matroska container accepts any copied video codec, unlike MP4. Audio is
    written as PCM so the single main render encodes AAC once: encoding it here
    gives AVC sources an encoder-priming offset that shifts the copied video.
    """
    audio_filter = f"aresample=osr={prepass.output_sample_rate}"
    if prepass.output_channel_layout is not None:
        audio_filter = f"{audio_filter}:ochl={prepass.output_channel_layout}"
    return [
        "-v",
        "error",
        "-y",
        "-i",
        str(input_path),
        "-stream_loop",
        "-1",
        "-i",
        str(prepass.asset_path),
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "copy",
        "-af",
        audio_filter,
        "-ac",
        str(prepass.output_channels),
        "-c:a",
        "pcm_s16le",
        "-shortest",
        "-f",
        "matroska",
        str(temporary),
    ]


def run_audio_prepass(
    input_path: Path,
    temporary: Path,
    prepass: AudioReplacePrepass,
) -> None:
    """Run the external audio replacement before the main render pass."""
    run_ffmpeg(audio_prepass_args(input_path, temporary, prepass))
