"""Integration tests for the streaming DCT pre-pass pipe."""

from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

import pytest

from video_uniq_engine.effects.dct_pipe import run_dct_perturb
from video_uniq_engine.exceptions import EngineError, is_retryable
from video_uniq_engine.schemas.effect.models import DctPrepass
from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration


def _prepass(source: Path, *, seed: int = 1234, strength: float = 0.3) -> DctPrepass:
    """Build a pre-pass description from the probed source."""
    info = probe_media(source)
    return DctPrepass(
        block_size=8,
        strength=strength,
        freq_threshold=0.5,
        seed=seed,
        width=info.width // 8 * 8,
        height=info.height // 8 * 8,
        fps=info.fps,
        video_duration=info.video_duration or info.duration,
        has_audio=info.has_audio,
        input_matrix="bt709",
        input_range="tv",
    )


def _sha256(path: Path) -> str:
    """Hash the encoded output independently of the engine helper."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _frame_count(ffmpeg: str, path: Path) -> int:
    """Count decoded video frames with the matching ffprobe."""
    completed = subprocess.run(
        [
            str(Path(ffmpeg).parent / "ffprobe"),
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_frames",
            "-show_entries",
            "stream=nb_read_frames",
            "-of",
            "csv=p=0",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return int(completed.stdout.strip())


def _ssim(source: Path, output: Path, ffmpeg: str) -> float:
    """Return FFmpeg's overall SSIM between source and DCT output."""
    completed = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-i",
            str(source),
            "-i",
            str(output),
            "-lavfi",
            "ssim",
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    match = re.search(r"All:([0-9.]+)", completed.stderr)
    if match is None:
        raise AssertionError("SSIM output is missing the All value")
    return float(match.group(1))


def test_dct_pipe_writes_a_perturbed_canonical_file(
    synthetic_source: Path,
    tmp_path: Path,
    ffmpeg_path: str,
) -> None:
    """The pipe keeps geometry, frames and audio while changing the image."""
    prepass = _prepass(synthetic_source)
    output = tmp_path / "dct.mp4"

    run_dct_perturb(synthetic_source, output, prepass)

    source_info = probe_media(synthetic_source)
    rendered = probe_media(output)
    assert (rendered.width, rendered.height) == (source_info.width, source_info.height)
    assert rendered.video_streams == 1 and rendered.audio_streams == 1
    assert rendered.pix_fmt == "yuv420p"
    assert (rendered.color_range, rendered.colorspace) == ("tv", "bt709")
    assert rendered.video_duration == pytest.approx(source_info.video_duration, abs=0.15)
    assert _frame_count(ffmpeg_path, output) == _frame_count(ffmpeg_path, synthetic_source)
    assert _ssim(synthetic_source, output, ffmpeg_path) < 0.999


def test_dct_pipe_keeps_video_when_audio_is_shorter(
    short_audio_source: Path,
    tmp_path: Path,
    ffmpeg_path: str,
) -> None:
    """Short audio is padded instead of truncating the video tail."""
    source_info = probe_media(short_audio_source)
    assert source_info.audio_duration is not None
    assert source_info.video_duration is not None
    assert source_info.audio_duration < source_info.video_duration
    prepass = _prepass(short_audio_source)
    output = tmp_path / "short-audio.mp4"

    run_dct_perturb(short_audio_source, output, prepass)

    rendered = probe_media(output)
    assert rendered.video_duration == pytest.approx(source_info.video_duration, abs=0.15)
    assert rendered.audio_streams == 1
    assert _frame_count(ffmpeg_path, output) == _frame_count(ffmpeg_path, short_audio_source)


def test_dct_pipe_is_deterministic_and_seed_sensitive(
    synthetic_source: Path,
    tmp_path: Path,
) -> None:
    """One seed replays identical bytes; another seed changes the frame data."""
    first = tmp_path / "first.mp4"
    second = tmp_path / "second.mp4"
    other = tmp_path / "other.mp4"

    run_dct_perturb(synthetic_source, first, _prepass(synthetic_source, seed=7))
    run_dct_perturb(synthetic_source, second, _prepass(synthetic_source, seed=7))
    run_dct_perturb(synthetic_source, other, _prepass(synthetic_source, seed=8))

    assert _sha256(first) == _sha256(second)
    assert _sha256(first) != _sha256(other)


def test_dct_pipe_failure_cleans_up_and_is_retryable(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A mid-pipe exception becomes a retryable ``effect_failed`` and no output."""
    output = tmp_path / "broken.mp4"

    def _fail(*_: object, **__: object) -> None:
        raise RuntimeError("synthetic frame failure")

    monkeypatch.setattr("video_uniq_engine.effects.dct_pipe.perturb_frame", _fail)

    with pytest.raises(EngineError) as failure:
        run_dct_perturb(synthetic_source, output, _prepass(synthetic_source))

    assert failure.value.code == "effect_failed"
    assert is_retryable(failure.value.code) is True
    assert not output.exists()

    monkeypatch.undo()
    run_dct_perturb(synthetic_source, output, _prepass(synthetic_source))
    assert output.is_file() and output.stat().st_size > 0


def test_dct_pipe_timeout_fails_and_leaves_no_output(
    synthetic_source: Path,
    tmp_path: Path,
) -> None:
    """The watchdog turns a hung pipe into a retryable failure, not a partial file."""
    output = tmp_path / "timeout.mp4"

    with pytest.raises(EngineError) as failure:
        run_dct_perturb(synthetic_source, output, _prepass(synthetic_source), timeout=0.001)

    assert failure.value.code == "effect_failed"
    assert not output.exists()


def test_dct_pipe_handles_a_silent_source(
    silent_source: Path,
    tmp_path: Path,
) -> None:
    """A source without audio keeps exactly one video stream and no audio."""
    output = tmp_path / "silent.mp4"

    run_dct_perturb(silent_source, output, _prepass(silent_source))

    source_info = probe_media(silent_source)
    rendered = probe_media(output)
    assert rendered.video_streams == 1
    assert rendered.audio_streams == 0
    assert rendered.video_duration == pytest.approx(source_info.video_duration, abs=0.15)


def test_dct_pipe_rejects_a_missing_input_and_leaves_no_output(tmp_path: Path) -> None:
    """A decode failure fails explicitly instead of forwarding a passthrough."""
    output = tmp_path / "missing.mp4"
    prepass = DctPrepass(
        block_size=8,
        strength=0.2,
        freq_threshold=0.5,
        seed=1,
        width=64,
        height=64,
        fps=30.0,
        video_duration=1.0,
        has_audio=False,
        input_matrix="bt709",
        input_range="tv",
    )

    with pytest.raises(EngineError) as failure:
        run_dct_perturb(tmp_path / "missing.mp4", output, prepass)

    assert failure.value.code == "effect_failed"
    assert not output.exists()
