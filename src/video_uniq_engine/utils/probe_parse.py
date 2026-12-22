"""Parsing of FFprobe JSON documents into :class:`MediaInfo`.

The parser is separate from the process wrappers so probe payload rules stay
small, testable and independent of executable resolution.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from fractions import Fraction
from pathlib import Path
from typing import Any

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.schemas.media.models import AudioInfo, MediaInfo

__all__ = ["parse_audio_probe", "parse_probe"]


def parse_probe(path: Path, payload: Mapping[str, Any]) -> MediaInfo:
    """Parse an FFprobe JSON document into :class:`MediaInfo`.

    Args:
        path: File the document describes.
        payload: Decoded ``ffprobe -show_format -show_streams`` output.

    Returns:
        Stream counts and timing of the first video and audio streams.

    Raises:
        EngineError: When the video stream, its dimensions, duration or a
            usable frame rate cannot be determined.
    """
    streams, video, audio = _split_streams(payload)
    if not video:
        raise EngineError("no_video_stream", "input has no video stream", "probe")
    first_video = video[0]
    width, height = _dimensions(first_video)
    nominal_fps, fps = _frame_rate(first_video)
    video_duration = _positive_float(first_video.get("duration"))
    audio_duration = _positive_float(audio[0].get("duration")) if audio else None
    first_audio = audio[0] if audio else None

    duration = _media_duration(payload, video_duration)
    sample_rate, channels, layout = _audio_stream_fields(first_audio)
    format_info = payload.get("format")
    raw_size = format_info.get("size") if isinstance(format_info, Mapping) else None
    return MediaInfo(
        path=path,
        duration=duration,
        width=width,
        height=height,
        fps=fps,
        nominal_fps=nominal_fps,
        video_duration=video_duration,
        audio_duration=audio_duration,
        video_streams=len(video),
        audio_streams=len(audio),
        other_streams=len(streams) - len(video) - len(audio),
        pix_fmt=_optional_text(first_video.get("pix_fmt")),
        color_range=_optional_text(first_video.get("color_range")),
        colorspace=_optional_text(first_video.get("color_space")),
        color_primaries=_optional_text(first_video.get("color_primaries")),
        color_transfer=_optional_text(first_video.get("color_transfer")),
        field_order=_field_order(first_video.get("field_order")),
        rotation=_rotation(first_video),
        frame_count=_positive_int(first_video.get("nb_frames")),
        video_time_base=_parse_rate(first_video.get("time_base")),
        audio_sample_rate=sample_rate,
        audio_channels=channels,
        audio_channel_layout=layout,
        size_bytes=_positive_int(raw_size),
        video_bit_rate_bps=_positive_int(first_video.get("bit_rate")),
        audio_bit_rate_bps=(
            _positive_int(first_audio.get("bit_rate")) if first_audio is not None else None
        ),
    )


def _dimensions(video: Mapping[str, Any]) -> tuple[int, int]:
    """Return usable coded dimensions of the first video stream."""
    width = _as_int(video.get("width"))
    height = _as_int(video.get("height"))
    if width <= 0 or height <= 0:
        raise EngineError("invalid_video", "video stream has no usable dimensions", "probe")
    return width, height


def _frame_rate(video: Mapping[str, Any]) -> tuple[float, float]:
    """Return the nominal and playback frame rates of the first video stream."""
    nominal = _parse_rate(video.get("r_frame_rate"))
    fps = _parse_rate(video.get("avg_frame_rate")) or nominal
    if fps is None:
        raise EngineError("unknown_fps", "video stream has no usable frame rate", "probe")
    return nominal or fps, fps


def _audio_stream_fields(
    audio: Mapping[str, Any] | None,
) -> tuple[int | None, int | None, str | None]:
    """Return sample rate, channel count and layout of an optional audio stream."""
    if audio is None:
        return None, None, None
    return (
        _positive_int(audio.get("sample_rate")),
        _positive_int(audio.get("channels")),
        _optional_text(audio.get("channel_layout")),
    )


def parse_audio_probe(path: Path, payload: Mapping[str, Any]) -> AudioInfo:
    """Parse an FFprobe document for a file that is used as an audio asset.

    Unlike :func:`parse_probe`, this parser does not require a video stream.
    It does require at least one audio stream and a positive duration, because
    a replacement asset without usable sound must be rejected as broken.

    Raises:
        EngineError: When there is no audio stream or the duration is unusable.
    """
    _, _, audio = _split_streams(payload)
    if not audio:
        raise EngineError("no_audio_stream", "asset has no audio stream", "probe")
    first_audio = audio[0]
    duration = _positive_float(first_audio.get("duration"))
    if duration is None:
        try:
            duration = _media_duration(payload, None)
        except EngineError as exc:
            raise EngineError("invalid_audio", "asset has no positive duration", "probe") from exc
    return AudioInfo(
        path=path,
        duration=duration,
        sample_rate=_positive_int(first_audio.get("sample_rate")),
        channels=_positive_int(first_audio.get("channels")),
        channel_layout=_optional_text(first_audio.get("channel_layout")),
        audio_streams=len(audio),
    )


def _split_streams(
    payload: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return all valid streams split into video and audio lists."""
    raw_streams = payload.get("streams", [])
    streams = (
        [item for item in raw_streams if isinstance(item, dict)]
        if isinstance(raw_streams, list)
        else []
    )
    video = [stream for stream in streams if stream.get("codec_type") == "video"]
    audio = [stream for stream in streams if stream.get("codec_type") == "audio"]
    return streams, video, audio


def _media_duration(payload: Mapping[str, Any], video_duration: float | None) -> float:
    """Return the container duration, falling back to the video stream."""
    format_info = payload.get("format", {})
    raw_format_duration = format_info.get("duration") if isinstance(format_info, dict) else None
    duration = _positive_float(raw_format_duration) or video_duration
    if duration is None or duration <= 0:
        raise EngineError("invalid_video", "cannot determine a positive duration", "probe")
    return duration


def _field_order(value: object) -> str | None:
    """Return field order, leaving progressive/unknown unset."""
    text = _optional_text(value)
    if text is None or text.lower() in {"progressive", "unknown"}:
        return None
    return text


def _rotation(stream: Mapping[str, Any]) -> int:
    """Return the normalized display-matrix rotation of one video stream."""
    raw: object = None
    side_data = stream.get("side_data_list", [])
    if isinstance(side_data, list):
        for item in side_data:
            if isinstance(item, dict) and "rotation" in item:
                raw = item.get("rotation")
                break
    if raw is None:
        tags = stream.get("tags")
        if isinstance(tags, dict):
            raw = tags.get("rotate")
    if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
        return 0
    try:
        degrees = int(round(float(raw)))
    except (TypeError, ValueError):
        return 0
    return degrees % 360


def _optional_text(value: object) -> str | None:
    """Return one FFprobe text tag or ``None`` when it is unset."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or text.lower() == "unknown":
        return None
    return text


def _as_int(value: object) -> int:
    """Convert a JSON number to ``int``, returning zero for unusable values."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    if not math.isfinite(float(value)):
        return 0
    return int(value)


def _positive_int(value: object) -> int | None:
    """Return a positive integer from a JSON number or numeric string."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = int(value) if math.isfinite(float(value)) else 0
    elif isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
    else:
        return None
    return number if number > 0 else None


def _positive_float(value: object) -> float | None:
    """Return a finite positive float or ``None``."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value)
        except ValueError:
            return None
    else:
        return None
    if not math.isfinite(number) or number <= 0:
        return None
    return number


def _parse_rate(value: object) -> float | None:
    """Parse an FFprobe rational frame rate into a positive float."""
    if not isinstance(value, str) or not value:
        return None
    try:
        rate = Fraction(value)
    except (ValueError, ZeroDivisionError):
        return None
    if rate <= 0:
        return None
    return float(rate)
