"""Integration regression: segment-speed audio joins stay continuous."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from video_uniq_engine.cli import main
from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration

_RATE = 48000
_CHANNELS = 2
_DURATION = 4.0
_FPS = 30.0
_SEED = 1
_TWO_TONE_PARAMS: dict[str, Any] = {
    "intensity_min": 0.04,
    "intensity_max": 0.08,
    "factor_min": 0.96,
    "factor_max": 1.04,
    "distribution": "uniform",
}
# The lavfi sine source runs at -18 dBFS (1/8 amplitude); gain 3.6 restores
# the 0.45 per tone that leaves headroom below full scale after AAC encode.
_SINE_GAIN = 3.6


def _generate_two_tone_source(
    ffmpeg: str,
    destination: Path,
    *,
    duration: float = _DURATION,
    rate: int = _RATE,
    channels: int = _CHANNELS,
) -> Path:
    """Generate a continuous 440+660 Hz source at 0.5 amplitude per tone."""
    layout = "pan=stereo|c0=c0|c1=c0" if channels == 2 else "pan=mono|c0=c0"
    graph = (
        f"[1:a]volume={_SINE_GAIN}[a];[2:a]volume={_SINE_GAIN}[b];"
        f"[a][b]amix=inputs=2:normalize=0,{layout}[out]"
    )
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=320x240:rate={int(_FPS)}:duration={duration}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:sample_rate={rate}:duration={duration}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=660:sample_rate={rate}:duration={duration}",
            "-filter_complex",
            graph,
            "-map",
            "0:v:0",
            "-map",
            "[out]",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(destination),
        ],
        check=True,
        capture_output=True,
    )
    return destination


def _render(
    source: Path,
    output: Path,
    result: Path,
    params: dict[str, Any],
    *,
    seed: int = _SEED,
) -> dict[str, Any]:
    """Render one segment-speed job in-process and return its result."""
    job = result.with_suffix(".job.json")
    job.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "input": str(source),
                "output": str(output),
                "seed": seed,
                "recipe": {"effects": [{"name": "segment_speed", "params": params}]},
            }
        ),
        encoding="utf-8",
    )
    assert main(["render", "--job", str(job), "--result", str(result)]) == 0
    return json.loads(result.read_text(encoding="utf-8"))


def _decode_float(
    ffmpeg: str,
    path: Path,
    *,
    rate: int,
    channels: int,
) -> np.ndarray:
    """Decode the first audio stream to sample-aligned float PCM."""
    completed = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-f",
            "f32le",
            "-ac",
            str(channels),
            "-ar",
            str(rate),
            "-",
        ],
        check=True,
        capture_output=True,
    )
    if not completed.stdout:
        raise AssertionError(f"no float PCM decoded from {path}")
    return np.frombuffer(completed.stdout, dtype="<f4").reshape(-1, channels).astype(np.float64)


def _join_bounds(segments: list[dict[str, Any]], rate: int) -> np.ndarray:
    """Return the decoded sample index of every join between segments."""
    targets = [(segment["end"] - segment["start"]) / segment["speed"] for segment in segments]
    return np.round(np.cumsum(targets)[:-1] * rate).astype(int)


def _band_rms(samples: np.ndarray, rate: int) -> float:
    """Return the mean 1-8 kHz spectral RMS of consecutive 5 ms blocks."""
    size = max(1, round(0.005 * rate))
    frames = samples[: samples.size // size * size].reshape(-1, size)
    if frames.size == 0:
        return 0.0
    spectrum = np.abs(np.fft.rfft(frames * np.hanning(size), axis=1))
    freqs = np.fft.rfftfreq(size, 1 / rate)
    band = spectrum[:, (freqs >= 1000) & (freqs <= 8000)]
    return float(np.sqrt(np.mean(band**2))) if band.size else 0.0


def _longest_silence(samples: np.ndarray, threshold: float = 1e-4) -> int:
    """Return the longest run of samples below the digital-silence threshold."""
    run = longest = 0
    for silent in np.abs(samples) < threshold:
        run = run + 1 if silent else 0
        longest = max(longest, run)
    return longest


def _join_metrics(
    got: np.ndarray,
    reference: np.ndarray,
    bounds: np.ndarray,
    rate: int,
) -> tuple[float, float, float, float]:
    """Return the worst join RMS, step, band and silence values."""
    source_rms = float(np.sqrt(np.mean(reference**2)))
    source_band = _band_rms(reference, rate)
    window = max(1, round(0.001 * rate))
    square = np.concatenate(([0.0], np.cumsum(got**2)))
    rms = np.sqrt(np.maximum((square[window:] - square[:-window]) / window, 0.0))
    skip = np.zeros(got.size, dtype=bool)
    for bound in bounds:
        skip[max(0, bound - round(0.06 * rate)) : bound + round(0.06 * rate)] = True
    delta = np.abs(np.diff(got))
    steady = delta[~skip[1:]]
    p999 = float(np.percentile(steady, 99.9)) if steady.size else 0.0
    worst_rms = 0.0
    worst_step = 0.0
    worst_band = 0.0
    worst_silence = 0.0
    for bound in bounds:
        low = max(0, bound - round(0.01 * rate))
        high = min(got.size, bound + round(0.01 * rate))
        rms_high = min(rms.size, high - window + 1)
        min_rms = float(rms[low:rms_high].min()) if rms_high > low else 0.0
        worst_rms = min(worst_rms, 20 * float(np.log10(min_rms / source_rms + 1e-12)))
        near = round(0.002 * rate)
        step = float(
            np.max(np.abs(np.diff(got[max(0, bound - near) : min(got.size, bound + near)])))
        )
        worst_step = max(worst_step, step / max(p999, 1e-12))
        half = round(0.005 * rate)
        sample = got[max(0, bound - half) : min(got.size, bound + half)]
        worst_band = max(worst_band, _band_rms(sample, rate) / max(source_band, 1e-12))
        worst_silence = max(worst_silence, _longest_silence(got[low:high]) / rate * 1000)
    return worst_rms, worst_step, worst_band, worst_silence


def _assert_join_quality(
    source: Path,
    output: Path,
    payload: dict[str, Any],
    ffmpeg: str,
    *,
    rate: int,
    channels: int,
) -> None:
    """Assert that every join and the tail stay free of silence and steps."""
    reference = _decode_float(ffmpeg, source, rate=rate, channels=channels)
    got = _decode_float(ffmpeg, output, rate=rate, channels=channels)
    bounds = _join_bounds(payload["segments"], rate)
    assert np.abs(got).max() <= 1.0
    for channel in range(channels):
        worst_rms, worst_step, worst_band, worst_silence = _join_metrics(
            got[:, channel], reference[:, channel], bounds, rate
        )
        assert worst_silence < 1.0, f"channel {channel}: {worst_silence:.2f} ms of silence"
        assert worst_rms > -20.0, f"channel {channel}: join RMS {worst_rms:.1f} dB"
        assert worst_step <= 2.5, f"channel {channel}: step ratio {worst_step:.2f}"
        assert worst_band <= 2.0, f"channel {channel}: band ratio {worst_band:.2f}"
    tail_start = round((payload["expected_duration"] - 0.05) * rate)
    tail_end = round(payload["expected_duration"] * rate)
    tail = got[tail_start:tail_end, 0]
    assert np.sqrt(np.mean(tail**2)) > 0.01, "the continuing source ends in digital silence"


def test_acceptance_joins_have_no_silence_or_waveform_steps(
    ffmpeg_path: str,
    tmp_path: Path,
) -> None:
    """The issue's 17-segment two-tone regression passes every join metric."""
    source = _generate_two_tone_source(ffmpeg_path, tmp_path / "two-tone.mp4")
    output = tmp_path / "two-tone-out.mp4"
    payload = _render(source, output, tmp_path / "two-tone.json", _TWO_TONE_PARAMS)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert len(payload["segments"]) == 17
    assert abs(probe_media(output).audio_duration - payload["expected_duration"]) <= 0.02
    _assert_join_quality(
        source,
        output,
        payload,
        ffmpeg_path,
        rate=_RATE,
        channels=_CHANNELS,
    )


def test_mono_44100_source_with_unit_speed_stays_continuous(
    ffmpeg_path: str,
    tmp_path: Path,
) -> None:
    """Mono 44.1 kHz audio and speed 1.0 keep the crossfade contract."""
    source = _generate_two_tone_source(
        ffmpeg_path,
        tmp_path / "mono.mp4",
        duration=2.0,
        rate=44100,
        channels=1,
    )
    output = tmp_path / "mono-out.mp4"
    params = {**_TWO_TONE_PARAMS, "factor_min": 1.0, "factor_max": 1.0}
    payload = _render(source, output, tmp_path / "mono.json", params)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    rendered = probe_media(output)
    assert rendered.audio_sample_rate == 44100
    assert rendered.audio_channels == 1
    _assert_join_quality(source, output, payload, ffmpeg_path, rate=44100, channels=1)


def test_short_audio_is_padded_only_at_the_real_eof(
    short_audio_source: Path,
    ffmpeg_path: str,
    tmp_path: Path,
) -> None:
    """Half a second of source audio is followed by silence, never replaced."""
    output = tmp_path / "short-audio-out.mp4"
    payload = _render(short_audio_source, output, tmp_path / "short-audio.json", _TWO_TONE_PARAMS)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert abs(probe_media(output).audio_duration - payload["expected_duration"]) <= 0.02
    samples = _decode_float(ffmpeg_path, output, rate=48000, channels=1)[:, 0]
    content = samples[round(0.05 * 48000) : round(0.35 * 48000)]
    silence = samples[round(1.0 * 48000) : round(1.9 * 48000)]
    assert np.sqrt(np.mean(content**2)) > 0.01
    assert np.sqrt(np.mean(silence**2)) < 1e-3


def test_two_frame_source_renders_one_segment(
    two_frame_source: Path,
    ffmpeg_path: str,
    tmp_path: Path,
) -> None:
    """The two-frame minimum still renders one segment with audio."""
    output = tmp_path / "two-frame-out.mp4"
    payload = _render(two_frame_source, output, tmp_path / "two-frame.json", _TWO_TONE_PARAMS)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert len(payload["segments"]) == 1
    assert _decode_float(ffmpeg_path, output, rate=48000, channels=1).size > 0


def test_no_audio_source_stays_video_only(
    silent_source: Path,
    tmp_path: Path,
) -> None:
    """A source without audio still gets no empty audio stream or filter."""
    output = tmp_path / "silent-out.mp4"
    payload = _render(silent_source, output, tmp_path / "silent.json", _TWO_TONE_PARAMS)

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert "atrim" not in payload["filter_complex"]
    assert "atempo" not in payload["filter_complex"]
    assert probe_media(output).has_audio is False
