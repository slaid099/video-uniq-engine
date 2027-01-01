"""Unit tests for configurable encoding arguments and render threading."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from tests.unit.render.request_helpers import media_info, read_result, request

from video_uniq_engine.render import ffmpeg_cmd, qc_stage, service
from video_uniq_engine.render.ffmpeg_cmd import render_ffmpeg_args
from video_uniq_engine.render.profiles import PROFILE_REGISTRY, build_profile
from video_uniq_engine.schemas.effect.models import EncodingSettings
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.result.models import QcReport

_DEFAULT_TAIL = [
    "-map_metadata",
    "-1",
    "-map_metadata:s",
    "-1",
    "-map_chapters",
    "-1",
    "-metadata:s:v:0",
    "rotate=0",
    "-fflags",
    "+bitexact",
    "-flags:v",
    "+bitexact",
    "-flags:a",
    "+bitexact",
    "-c:v",
    "libx264",
    "-preset",
    "veryfast",
    "-crf",
    "18",
    "-pix_fmt",
    "yuv420p",
    "-color_range",
    "tv",
    "-colorspace",
    "bt709",
    "-color_primaries",
    "bt709",
    "-color_trc",
    "bt709",
    "-c:a",
    "aac",
    "-b:a",
    "192k",
    "-fps_mode",
    "vfr",
    "-movflags",
    "+faststart",
]


def _assert_strip_contract(args: list[str], *, has_audio: bool) -> None:
    """Assert the shared metadata-strip contract of one output command."""
    values = [args[index + 1] for index, arg in enumerate(args) if arg == "-map_metadata"]
    assert values == ["-1"]
    assert args[args.index("-map_metadata:s") + 1] == "-1"
    assert args[args.index("-map_chapters") + 1] == "-1"
    assert args[args.index("-metadata:s:v:0") + 1] == "rotate=0"
    assert args[args.index("-fflags") + 1] == "+bitexact"
    assert args[args.index("-flags:v") + 1] == "+bitexact"
    assert ("-flags:a" in args) is has_audio
    assert [arg for arg in args if arg.startswith("-metadata")] == ["-metadata:s:v:0"]


def test_default_output_args_match_the_previous_contract(tmp_path: Path) -> None:
    """Without encoding the command is byte-for-byte the previous argument list."""
    temporary = tmp_path / "temp.mp4"
    args = render_ffmpeg_args(tmp_path / "input.mp4", temporary, "graph", True)

    assert args[:11] == [
        "-v",
        "error",
        "-y",
        "-i",
        str(tmp_path / "input.mp4"),
        "-filter_complex",
        "graph",
        "-map",
        "[vout]",
        "-map",
        "[aout]",
    ]
    assert args[11:] == [*_DEFAULT_TAIL, str(temporary)]


def test_output_command_strips_source_metadata_with_audio(tmp_path: Path) -> None:
    """The audio branch clears tags, chapters and rotation before encoding."""
    args = render_ffmpeg_args(tmp_path / "input.mp4", tmp_path / "temp.mp4", "graph", True)

    _assert_strip_contract(args, has_audio=True)
    assert args[args.index("-c:a") + 1] == "aac"
    assert args[args.index("-fps_mode") + 1] == "vfr"


def test_output_command_strips_source_metadata_without_audio(tmp_path: Path) -> None:
    """The silent branch strips exactly the same source metadata."""
    args = render_ffmpeg_args(tmp_path / "input.mp4", tmp_path / "temp.mp4", "graph", False)

    _assert_strip_contract(args, has_audio=False)
    assert "-c:a" not in args
    assert args[args.index("-fps_mode") + 1] == "vfr"


def test_output_command_never_copies_metadata_or_chapters(tmp_path: Path) -> None:
    """Metadata and chapters are cleared exactly once and never mapped."""
    args = render_ffmpeg_args(tmp_path / "input.mp4", tmp_path / "temp.mp4", "graph", True)

    assert [args[index + 1] for index, arg in enumerate(args) if arg == "-map_metadata"] == ["-1"]
    assert [args[index + 1] for index, arg in enumerate(args) if arg == "-map_metadata:s"] == ["-1"]
    assert [args[index + 1] for index, arg in enumerate(args) if arg == "-map_chapters"] == ["-1"]


def test_averaged_noise_forces_single_filter_thread(tmp_path: Path) -> None:
    """Averaged noise graphs request one filter thread for repeatable output."""
    graph = "[0:v:0]noise=alls=13:allf=a:all_seed=7,format=yuv420p[vout];[0:a:0]anull[aout]"
    args = render_ffmpeg_args(tmp_path / "input.mp4", tmp_path / "temp.mp4", graph, True)

    index = args.index("-filter_complex_threads")
    assert args[index + 1] == "1"
    assert index < args.index("-filter_complex")


def test_temporal_noise_keeps_default_filter_threads(tmp_path: Path) -> None:
    """Non-averaged noise graphs do not pay the single-thread penalty."""
    graph = "[0:v:0]noise=alls=13:allf=t+u:all_seed=7,format=yuv420p[vout];[0:a:0]anull[aout]"
    args = render_ffmpeg_args(tmp_path / "input.mp4", tmp_path / "temp.mp4", graph, True)

    assert "-filter_complex_threads" not in args


def test_default_encoding_settings_reproduce_the_default_args(tmp_path: Path) -> None:
    """The internal default settings object emits the same fixed contract."""
    implicit = render_ffmpeg_args(
        tmp_path / "input.mp4",
        tmp_path / "temp.mp4",
        "graph",
        True,
    )
    explicit = render_ffmpeg_args(
        tmp_path / "input.mp4",
        tmp_path / "temp.mp4",
        "graph",
        True,
        encoding=EncodingSettings(),
    )

    assert explicit == implicit


def test_explicit_encoding_values_reach_ffmpeg(tmp_path: Path) -> None:
    """CRF, preset, AAC bitrate and faststart map to their exact flags."""
    args = render_ffmpeg_args(
        tmp_path / "input.mp4",
        tmp_path / "temp.mp4",
        "graph",
        True,
        encoding=EncodingSettings(
            crf=51,
            preset="ultrafast",
            audio_bitrate=64,
            faststart=False,
        ),
    )

    assert args[args.index("-c:v") + 1] == "libx264"
    assert args[args.index("-preset") + 1] == "ultrafast"
    assert args[args.index("-crf") + 1] == "51"
    assert args[args.index("-c:a") + 1] == "aac"
    assert args[args.index("-b:a") + 1] == "64k"
    assert args[args.index("-fps_mode") + 1] == "vfr"
    assert "-movflags" not in args
    assert args[-1] == str(tmp_path / "temp.mp4")


def test_faststart_and_audio_bitrate_flags_are_independent(tmp_path: Path) -> None:
    """Faststart adds only +faststart; audio flags stay off for silent input."""
    with_faststart = render_ffmpeg_args(
        tmp_path / "input.mp4",
        tmp_path / "temp.mp4",
        "graph",
        False,
        encoding=EncodingSettings(crf=0, preset="placebo", audio_bitrate=320),
    )

    assert with_faststart[with_faststart.index("-crf") + 1] == "0"
    assert with_faststart[with_faststart.index("-preset") + 1] == "placebo"
    assert with_faststart[with_faststart.index("-movflags") + 1] == "+faststart"
    assert "-c:a" not in with_faststart
    assert "-b:a" not in with_faststart


def test_service_threads_planned_encoding_to_ffmpeg_and_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A production request with encoding passes the resolved values end to end."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    profile = build_profile(
        "test/encoding-request",
        (
            ProfileEffect(
                name="encoding",
                params={
                    "crf_min": 0,
                    "crf_max": 0,
                    "preset": "ultrafast",
                    "audio_bitrate_min": 64,
                    "audio_bitrate_max": 64,
                    "faststart": False,
                },
            ),
        ),
    )
    monkeypatch.setitem(PROFILE_REGISTRY, profile.id, profile)
    render_request = request(tmp_path, source, profile.id)
    commands: list[list[str]] = []

    def fake_ffmpeg(
        args: list[str],
        *,
        timeout: float | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        commands.append(args)
        Path(args[-1]).write_bytes(b"rendered bytes")
        return subprocess.CompletedProcess(args=["ffmpeg"], returncode=0, stdout=b"", stderr=b"")

    monkeypatch.setattr(service, "ffmpeg_version", lambda: "8.0.1-test")
    monkeypatch.setattr(service, "probe_media", lambda path: _media_info(path))
    monkeypatch.setattr(qc_stage, "probe_media", lambda path: _media_info(path))
    monkeypatch.setattr(ffmpeg_cmd, "run_ffmpeg", fake_ffmpeg)
    monkeypatch.setattr(
        qc_stage,
        "run_qc",
        lambda **kwargs: QcReport(passed=True, checks=(), suspicious_timestamps=()),
    )

    assert service.run_render_request(render_request) == 0
    payload = read_result(render_request.result)
    args = commands[0]

    assert args[args.index("-crf") + 1] == "0"
    assert args[args.index("-preset") + 1] == "ultrafast"
    assert args[args.index("-b:a") + 1] == "64k"
    assert args[args.index("-threads") + 1] == "1"
    assert args.index("-threads") < args.index("-crf")
    assert args[args.index("-crf") + 2 : args.index("-crf") + 6] == [
        "-maxrate",
        "7136k",
        "-bufsize",
        "3568k",
    ]
    assert "-movflags" not in args
    assert payload["filter_complex"] == "[0:v:0]null[vout];[0:a:0]anull[aout]"
    assert payload["effects"] == [
        {
            "name": "encoding",
            "params": {
                "crf_min": 0,
                "crf_max": 0,
                "preset": "ultrafast",
                "audio_bitrate_min": 64,
                "audio_bitrate_max": 64,
                "faststart": False,
                "crf": 0,
                "audio_bitrate": 64,
            },
            "applied": True,
            "reason": None,
        }
    ]
    assert payload["params"] == payload["effects"][0]["params"]
    assert render_request.output.exists()


def _media_info(path: Path):
    """Build media info for mocked probes."""
    from tests.unit.render.request_helpers import media_info

    return media_info(path)


def test_vbv_flags_follow_the_limit_and_duration(tmp_path: Path) -> None:
    """Exactly 90 percent of the limit is split into video and audio bitrate."""
    args = render_ffmpeg_args(
        tmp_path / "input.mp4",
        tmp_path / "temp.mp4",
        "graph",
        True,
        size_limit_bytes=20_000_000,
        expected_duration=10.0,
    )

    index = args.index("-crf")
    assert args[index - 4 : index] == ["-threads", "1", "-preset", "veryfast"]
    assert args[index + 1] == "18"
    assert args[index + 2 : index + 6] == ["-maxrate", "14208k", "-bufsize", "7104k"]
    assert args[index + 6] == "-pix_fmt"


def test_vbv_without_audio_uses_the_whole_budget(tmp_path: Path) -> None:
    """A silent render reserves no audio bitrate inside the cap."""
    args = render_ffmpeg_args(
        tmp_path / "input.mp4",
        tmp_path / "temp.mp4",
        "graph",
        False,
        size_limit_bytes=20_000_000,
        expected_duration=10.0,
    )

    index = args.index("-crf")
    assert args[index + 2 : index + 6] == ["-maxrate", "14400k", "-bufsize", "7200k"]


@pytest.mark.parametrize(
    ("size_limit_bytes", "expected_duration"),
    [
        (None, 10.0),
        (20_000_000, None),
        (0, 10.0),
        (-1, 10.0),
        (20_000_000, 0.0),
        (20_000_000, -1.0),
        (20_000_000, float("nan")),
        (20_000_000, float("inf")),
    ],
)
def test_vbv_is_absent_without_a_valid_limit_and_duration(
    size_limit_bytes: int | None,
    expected_duration: float | None,
    tmp_path: Path,
) -> None:
    """An invalid limit or duration keeps the previous argument list."""
    args = render_ffmpeg_args(
        tmp_path / "input.mp4",
        tmp_path / "temp.mp4",
        "graph",
        True,
        size_limit_bytes=size_limit_bytes,
        expected_duration=expected_duration,
    )

    assert "-maxrate" not in args
    assert "-bufsize" not in args
    assert "-threads" not in args
    assert args[11:] == [*_DEFAULT_TAIL, str(tmp_path / "temp.mp4")]


def test_prepass_shaped_render_arguments_keep_no_vbv(tmp_path: Path) -> None:
    """A prepass renders through the same builder without the size options."""
    args = render_ffmpeg_args(
        tmp_path / "input.mp4",
        tmp_path / "temp.mp4",
        "graph",
        True,
    )

    assert "-maxrate" not in args
    assert "-bufsize" not in args
    assert args[11:] == [*_DEFAULT_TAIL, str(tmp_path / "temp.mp4")]


def test_service_honours_an_explicit_output_cap(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An explicit cap reaches the render arguments as the tighter limit."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    profile = build_profile(
        "test/capped-encoding-request",
        (
            ProfileEffect(
                name="encoding",
                params={
                    "crf_min": 18,
                    "crf_max": 18,
                    "audio_bitrate_min": 64,
                    "audio_bitrate_max": 64,
                },
            ),
        ),
    )
    monkeypatch.setitem(PROFILE_REGISTRY, profile.id, profile)
    render_request = request(tmp_path, source, profile.id, max_output_bytes=1_000_000)
    commands: list[list[str]] = []

    def fake_ffmpeg(
        args: list[str],
        *,
        timeout: float | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        commands.append(args)
        Path(args[-1]).write_bytes(b"rendered bytes")
        return subprocess.CompletedProcess(args=["ffmpeg"], returncode=0, stdout=b"", stderr=b"")

    monkeypatch.setattr(service, "ffmpeg_version", lambda: "8.0.1-test")
    monkeypatch.setattr(service, "probe_media", media_info)
    monkeypatch.setattr(qc_stage, "probe_media", media_info)
    monkeypatch.setattr(ffmpeg_cmd, "run_ffmpeg", fake_ffmpeg)
    monkeypatch.setattr(
        qc_stage,
        "run_qc",
        lambda **kwargs: QcReport(passed=True, checks=(), suspicious_timestamps=()),
    )

    assert service.run_render_request(render_request) == 0
    args = commands[0]

    assert args[args.index("-crf") + 2 : args.index("-crf") + 6] == [
        "-maxrate",
        "3536k",
        "-bufsize",
        "1768k",
    ]
    assert "--max-output-bytes 1000000" in read_result(render_request.result)["repeat_command"]
