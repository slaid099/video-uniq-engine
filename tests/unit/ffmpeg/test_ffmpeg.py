"""Unit tests for FFmpeg and FFprobe wrappers."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.utils import ffmpeg
from video_uniq_engine.utils.probe_parse import _rotation


def _probe_payload(
    *,
    streams: list[dict[str, Any]] | None = None,
    duration: str | None = "12.5",
) -> dict[str, Any]:
    """Build an FFprobe JSON payload with one video and optional audio."""
    default_streams: list[dict[str, Any]] = [
        {
            "codec_type": "video",
            "width": 640,
            "height": 360,
            "avg_frame_rate": "30000/1001",
            "r_frame_rate": "30/1",
            "duration": "12.4",
        },
        {
            "codec_type": "audio",
            "duration": "12.3",
        },
    ]
    chosen = streams if streams is not None else default_streams
    payload: dict[str, Any] = {"streams": chosen}
    if duration is not None:
        payload["format"] = {"duration": duration}
    return payload


def _completed(
    *,
    returncode: int = 0,
    stdout: bytes = b"",
    stderr: bytes = b"",
) -> subprocess.CompletedProcess[bytes]:
    """Build a CompletedProcess for monkeypatched subprocess calls."""
    return subprocess.CompletedProcess(
        args=["ffmpeg"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


def test_parse_probe_reads_video_and_audio_counts() -> None:
    """Parsing reports first-stream data, counts and format duration."""
    info = ffmpeg.parse_probe(Path("video.mp4"), _probe_payload())

    assert info.path == Path("video.mp4")
    assert info.duration == 12.5
    assert info.video_duration == 12.4
    assert info.audio_duration == 12.3
    assert info.width == 640
    assert info.height == 360
    assert info.fps == pytest.approx(30000 / 1001)
    assert info.nominal_fps == 30.0
    assert info.has_audio is True
    assert info.video_streams == 1
    assert info.audio_streams == 1
    assert info.other_streams == 0
    assert info.timeline_duration == 12.4


def test_parse_probe_reads_stream_bitrates_and_container_size() -> None:
    """Probed stream bit rates and container size expose measured output traffic."""
    payload = _probe_payload(
        streams=[
            {
                "codec_type": "video",
                "width": 640,
                "height": 360,
                "avg_frame_rate": "30/1",
                "r_frame_rate": "30/1",
                "duration": "12.4",
                "bit_rate": "1500000",
            },
            {
                "codec_type": "audio",
                "duration": "12.3",
                "bit_rate": "128000",
            },
        ],
        duration="12.5",
    )
    payload["format"]["size"] = "2345678"

    info = ffmpeg.parse_probe(Path("video.mp4"), payload)

    assert info.video_bit_rate_bps == 1500000
    assert info.audio_bit_rate_bps == 128000
    assert info.size_bytes == 2345678


def test_parse_probe_reads_pixel_format_range_and_colorspace() -> None:
    """Color QC needs the stream's pixel format, range and matrix."""
    payload = _probe_payload(
        streams=[
            {
                "codec_type": "video",
                "width": 640,
                "height": 360,
                "avg_frame_rate": "30/1",
                "r_frame_rate": "30/1",
                "duration": "12.4",
                "pix_fmt": "yuv420p10le",
                "color_range": "pc",
                "color_space": "bt709",
            }
        ]
    )

    info = ffmpeg.parse_probe(Path("video.mp4"), payload)

    assert info.pix_fmt == "yuv420p10le"
    assert info.color_range == "pc"
    assert info.colorspace == "bt709"


def test_parse_probe_leaves_absent_color_tags_empty() -> None:
    """An untagged stream has no invented color metadata."""
    payload = _probe_payload(
        streams=[
            {
                "codec_type": "video",
                "width": 320,
                "height": 240,
                "avg_frame_rate": "30/1",
                "r_frame_rate": "30/1",
                "pix_fmt": "yuv420p",
                "color_range": "unknown",
            }
        ]
    )

    info = ffmpeg.parse_probe(Path("video.mp4"), payload)

    assert info.pix_fmt == "yuv420p"
    assert info.color_range is None
    assert info.colorspace is None


def test_parse_probe_finds_streams_regardless_of_order() -> None:
    """The first audio stream may precede the video stream in the container."""
    payload = _probe_payload(
        streams=[
            {"codec_type": "audio", "duration": "4.0"},
            {
                "codec_type": "video",
                "width": 320,
                "height": 240,
                "avg_frame_rate": "24/1",
                "r_frame_rate": "24/1",
                "duration": "4.0",
            },
        ]
    )

    info = ffmpeg.parse_probe(Path("video.mp4"), payload)

    assert info.width == 320
    assert info.fps == 24.0


def test_parse_probe_falls_back_to_nominal_rate() -> None:
    """A zero average rate falls back to the nominal stream rate."""
    payload = _probe_payload(
        streams=[
            {
                "codec_type": "video",
                "width": 320,
                "height": 240,
                "avg_frame_rate": "0/0",
                "r_frame_rate": "25/1",
            }
        ]
    )

    info = ffmpeg.parse_probe(Path("video.mp4"), payload)

    assert info.fps == 25.0
    assert info.nominal_fps == 25.0
    assert info.timeline_duration == 12.5


def test_parse_probe_counts_other_streams() -> None:
    """Subtitle and data streams are counted, not silently ignored."""
    payload = _probe_payload(
        streams=[
            {
                "codec_type": "video",
                "width": 320,
                "height": 240,
                "avg_frame_rate": "30/1",
                "r_frame_rate": "30/1",
            },
            {"codec_type": "subtitle"},
            {"codec_type": "data"},
        ]
    )

    info = ffmpeg.parse_probe(Path("video.mp4"), payload)

    assert info.audio_streams == 0
    assert info.other_streams == 2
    assert info.has_audio is False


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        (_probe_payload(streams=[]), "no_video_stream"),
        (
            _probe_payload(
                streams=[
                    {
                        "codec_type": "video",
                        "width": 0,
                        "height": 240,
                        "avg_frame_rate": "30/1",
                        "r_frame_rate": "30/1",
                    }
                ]
            ),
            "invalid_video",
        ),
        (
            _probe_payload(
                streams=[
                    {
                        "codec_type": "video",
                        "width": 320,
                        "height": 240,
                        "avg_frame_rate": "0/0",
                        "r_frame_rate": "0/0",
                    }
                ]
            ),
            "unknown_fps",
        ),
        (
            _probe_payload(
                streams=[
                    {
                        "codec_type": "video",
                        "width": 320,
                        "height": 240,
                        "avg_frame_rate": "30/1",
                        "r_frame_rate": "30/1",
                    }
                ],
                duration=None,
            ),
            "invalid_video",
        ),
    ],
)
def test_parse_probe_rejects_unusable_video(
    payload: dict[str, Any],
    code: str,
) -> None:
    """Missing video, dimensions, FPS or duration are explicit errors."""
    with pytest.raises(EngineError) as excinfo:
        ffmpeg.parse_probe(Path("video.mp4"), payload)

    assert excinfo.value.code == code


def test_ffmpeg_version_parses_the_version_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The version is the token after ``ffmpeg version`` on the first line."""
    monkeypatch.setattr(ffmpeg, "ffmpeg_binary", lambda: "ffmpeg")
    monkeypatch.setattr(
        ffmpeg,
        "_execute",
        lambda command: _completed(stdout=b"ffmpeg version 7.0.2-static Copyright\n"),
    )

    assert ffmpeg.ffmpeg_version() == "7.0.2-static"


def test_ffmpeg_version_falls_back_to_the_first_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A non-standard banner is returned instead of crashing."""
    monkeypatch.setattr(ffmpeg, "ffmpeg_binary", lambda: "ffmpeg")
    monkeypatch.setattr(
        ffmpeg,
        "_execute",
        lambda command: _completed(stdout=b"custom build\n"),
    )

    assert ffmpeg.ffmpeg_version() == "custom build"


def test_ffmpeg_version_failure_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed version probe is an engine failure, not a silent fallback."""
    monkeypatch.setattr(ffmpeg, "ffmpeg_binary", lambda: "ffmpeg")
    monkeypatch.setattr(
        ffmpeg,
        "_execute",
        lambda command: _completed(returncode=1, stderr=b"broken"),
    )

    with pytest.raises(EngineError) as excinfo:
        ffmpeg.ffmpeg_version()

    assert excinfo.value.code == "ffmpeg_failed"


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("7.0.2-static", False),
        ("7.1.1", False),
        ("8.0.1-3ubuntu2", True),
        ("n8.1.4-18-g22b33bc196-20261212", True),
        ("N-12345-gabcdef", True),
        ("custom build", True),
    ],
)
def test_setpts_strip_fps_supported_maps_ffmpeg_versions(
    version: str,
    expected: bool,
) -> None:
    """The option exists from FFmpeg 8; older releases keep the timebase."""
    assert ffmpeg.setpts_strip_fps_supported(version) is expected


@pytest.mark.parametrize(
    "pixel_format",
    [
        "yuva420p",
        "yuva444p10le",
        "rgba",
        "rgba64le",
        "rgbaf32le",
        "bgra",
        "argb",
        "abgr",
        "ya8",
        "ya16le",
        "gbrap",
        "gbrapf32le",
        "pal8",
        "ayuv",
        "ayuv64le",
        "vuya",
        "uyva",
        " AYUV ",
    ],
)
def test_pix_fmt_has_alpha_accepts_every_alpha_layout(pixel_format: str) -> None:
    """Planar, packed, float and 16-bit alpha layouts are all recognized."""
    assert ffmpeg.pix_fmt_has_alpha(pixel_format) is True


@pytest.mark.parametrize("pixel_format", ["yuv420p", "nv12", "rgb24", None])
def test_pix_fmt_has_alpha_rejects_formats_without_alpha(
    pixel_format: str | None,
) -> None:
    """Plain color layouts without an alpha plane keep the black key."""
    assert ffmpeg.pix_fmt_has_alpha(pixel_format) is False


def test_run_ffmpeg_returns_the_process_on_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Successful FFmpeg calls return captured output."""
    monkeypatch.setattr(ffmpeg, "ffmpeg_binary", lambda: "ffmpeg")
    monkeypatch.setattr(
        ffmpeg,
        "_execute",
        lambda command, timeout=None: _completed(stdout=b"frames"),
    )

    completed = ffmpeg.run_ffmpeg(["-i", "input.mp4", "-f", "null", "-"])

    assert completed.returncode == 0
    assert completed.stdout == b"frames"


def test_run_ffmpeg_raises_on_non_zero_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    """FFmpeg failures surface with a bounded stderr tail."""
    monkeypatch.setattr(ffmpeg, "ffmpeg_binary", lambda: "ffmpeg")
    monkeypatch.setattr(
        ffmpeg,
        "_execute",
        lambda command, timeout=None: _completed(returncode=1, stderr=b"bad filter"),
    )

    with pytest.raises(EngineError) as excinfo:
        ffmpeg.run_ffmpeg(["-i", "input.mp4"])

    assert excinfo.value.code == "ffmpeg_failed"
    assert "bad filter" in excinfo.value.message


def test_probe_media_reports_probe_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """A non-zero FFprobe status becomes ``probe_failed``."""
    monkeypatch.setattr(ffmpeg, "ffprobe_binary", lambda: "ffprobe")
    monkeypatch.setattr(
        ffmpeg,
        "_execute",
        lambda command: _completed(returncode=1, stderr=b"no file"),
    )

    with pytest.raises(EngineError) as excinfo:
        ffmpeg.probe_media(Path("missing.mp4"))

    assert excinfo.value.code == "probe_failed"


def test_probe_media_rejects_invalid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    """Invalid FFprobe output is a probe failure with no traceback."""
    monkeypatch.setattr(ffmpeg, "ffprobe_binary", lambda: "ffprobe")
    monkeypatch.setattr(
        ffmpeg,
        "_execute",
        lambda command: _completed(stdout=b"not json"),
    )

    with pytest.raises(EngineError) as excinfo:
        ffmpeg.probe_media(Path("video.mp4"))

    assert excinfo.value.code == "probe_failed"


def test_probe_media_rejects_non_object_json(monkeypatch: pytest.MonkeyPatch) -> None:
    """A JSON array is not a valid FFprobe document."""
    monkeypatch.setattr(ffmpeg, "ffprobe_binary", lambda: "ffprobe")
    monkeypatch.setattr(ffmpeg, "_execute", lambda command: _completed(stdout=b"[]"))

    with pytest.raises(EngineError) as excinfo:
        ffmpeg.probe_media(Path("video.mp4"))

    assert excinfo.value.code == "probe_failed"


def test_probe_media_parses_successful_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """A successful FFprobe call is parsed into media info."""
    monkeypatch.setattr(ffmpeg, "ffprobe_binary", lambda: "ffprobe")
    monkeypatch.setattr(
        ffmpeg,
        "_execute",
        lambda command: _completed(stdout=b'{"streams": [], "format": {"duration": "1"}}'),
    )

    with pytest.raises(EngineError) as excinfo:
        ffmpeg.probe_media(Path("video.mp4"))

    assert excinfo.value.code == "no_video_stream"


def test_binary_resolution_fails_when_tool_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing media tool is an explicit ``ffmpeg_not_found`` error."""
    monkeypatch.setattr(ffmpeg.shutil, "which", lambda name: None)

    with pytest.raises(EngineError) as excinfo:
        ffmpeg.ffmpeg_binary()

    assert excinfo.value.code == "ffmpeg_not_found"


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (FileNotFoundError("ffmpeg"), "ffmpeg_not_found"),
        (subprocess.TimeoutExpired("ffmpeg", 1), "ffmpeg_timeout"),
        (OSError("denied"), "ffmpeg_failed"),
    ],
)
def test_execute_wraps_process_start_errors(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    code: str,
) -> None:
    """Missing, timed-out and unstartable processes get stable error codes."""

    def fail(*args: object, **kwargs: object) -> None:
        raise error

    monkeypatch.setattr(ffmpeg.subprocess, "run", fail)

    with pytest.raises(EngineError) as excinfo:
        ffmpeg._execute(["ffmpeg", "-version"])

    assert excinfo.value.code == code


@pytest.mark.parametrize(
    ("stream", "expected"),
    [
        ({"side_data_list": [{"rotation": 90}], "tags": {"rotate": "180"}}, 90),
        ({"side_data_list": [{"rotation": -90}], "tags": {"rotate": "180"}}, 270),
        ({"side_data_list": [{"rotation": 0}], "tags": {"rotate": "90"}}, 0),
        (
            {"side_data_list": [{"side_data_type": "Display Matrix"}], "tags": {"rotate": "180"}},
            180,
        ),
        ({"tags": {"rotate": "90"}}, 90),
        ({"tags": {"rotate": -90}}, 270),
        ({"tags": {"rotate": "450"}}, 90),
        ({"tags": {"rotate": "720"}}, 0),
        ({"tags": {"rotate": "-450"}}, 270),
        ({"tags": {"rotate": "not-a-number"}}, 0),
        ({"side_data_list": [{"rotation": "inf"}], "tags": {"rotate": "90"}}, 0),
        ({}, 0),
        ({"tags": {}}, 0),
        ({"tags": {"rotate": True}}, 0),
    ],
)
def test_rotation_reads_side_data_first_and_normalizes_tags(
    stream: dict[str, Any],
    expected: int,
) -> None:
    """Side-data rotation wins; a tag fallback is reduced modulo 360."""
    assert _rotation(stream) == expected


@pytest.mark.parametrize(
    ("rotation", "display"),
    [
        (0, (640, 360)),
        (90, (360, 640)),
        (180, (640, 360)),
        (270, (360, 640)),
        (-90, (360, 640)),
    ],
)
def test_display_dimensions_follow_the_normalized_rotation(
    rotation: int,
    display: tuple[int, int],
) -> None:
    """A quarter turn swaps width and height exactly like FFmpeg autorotate."""
    payload = _probe_payload(
        streams=[
            {
                "codec_type": "video",
                "width": 640,
                "height": 360,
                "avg_frame_rate": "30/1",
                "r_frame_rate": "30/1",
                "side_data_list": [{"rotation": rotation}],
            }
        ]
    )

    info = ffmpeg.parse_probe(Path("video.mp4"), payload)

    assert (info.display_width, info.display_height) == display
