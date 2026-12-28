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

    A full-strength replacement loops the asset and normalizes it to the source
    sample rate and layout. A partial strength mixes both tracks with weights
    ``1-strength``/``strength`` through one non-normalizing ``amix``; the first
    video input is always stream-copied without filters. The Matroska container
    accepts any copied video codec, unlike MP4. Audio is written as PCM so the
    single main render encodes AAC once: encoding it here gives AVC sources an
    encoder-priming offset that shifts the copied video.
    """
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
        *_audio_output_args(prepass),
        "-shortest",
        "-f",
        "matroska",
        str(temporary),
    ]


def _audio_output_args(prepass: AudioReplacePrepass) -> list[str]:
    """Return the mapped audio filter and codec for the replacement mode."""
    if prepass.mixes_source():
        return [
            "-map",
            "0:v",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-filter_complex",
            prepass.audio_filter(),
            "-ac",
            str(prepass.output_channels),
            "-c:a",
            "pcm_s16le",
        ]
    return [
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "copy",
        "-af",
        prepass.audio_filter(),
        "-ac",
        str(prepass.output_channels),
        "-c:a",
        "pcm_s16le",
    ]


def run_audio_prepass(
    input_path: Path,
    temporary: Path,
    prepass: AudioReplacePrepass,
) -> None:
    """Run the external audio replacement before the main render pass."""
    run_ffmpeg(audio_prepass_args(input_path, temporary, prepass))
