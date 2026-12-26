"""Integration tests for the configurable output ``encoding`` effect."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from tests.integration.render.wave_helpers import (
    read_result,
    register_chain,
    register_effect,
    render,
)

from video_uniq_engine.cli import main as cli_main
from video_uniq_engine.effects.config import ASSET_ROOTS_ENV
from video_uniq_engine.render import ffmpeg_cmd
from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration

_PASSTHROUGH = "[0:v:0]null[vout];[0:a:0]anull[aout]"


def _fixed_params(
    *,
    crf: int,
    preset: str,
    bitrate: int,
    faststart: bool,
) -> dict[str, object]:
    """Return pinned encoding parameters for one integration render."""
    return {
        "crf_min": crf,
        "crf_max": crf,
        "preset": preset,
        "audio_bitrate_min": bitrate,
        "audio_bitrate_max": bitrate,
        "faststart": faststart,
    }


def _probe_streams(ffmpeg_path: str, path: Path) -> list[dict[str, Any]]:
    """Return FFprobe stream records for one rendered file."""
    completed = subprocess.run(
        [
            str(Path(ffmpeg_path).with_name("ffprobe")),
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_streams",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    streams = json.loads(completed.stdout)["streams"]
    return list(streams)


def _audio_bit_rate(ffmpeg_path: str, path: Path) -> int:
    """Return the encoded audio bitrate reported by FFprobe."""
    stream = next(
        item for item in _probe_streams(ffmpeg_path, path) if item["codec_type"] == "audio"
    )
    assert stream["codec_name"] == "aac"
    return int(stream["bit_rate"])


def _top_level_atoms(path: Path) -> list[str]:
    """List the top-level MP4 atoms in file order."""
    payload = path.read_bytes()
    atoms: list[str] = []
    offset = 0
    while offset + 8 <= len(payload):
        size = int.from_bytes(payload[offset : offset + 4], "big")
        kind = payload[offset + 4 : offset + 8].decode("latin1")
        if size == 1 and offset + 16 <= len(payload):
            size = int.from_bytes(payload[offset + 8 : offset + 16], "big")
        elif size == 0:
            break
        if size < 8:
            break
        atoms.append(kind)
        offset += size
    return atoms


def _assert_encoding_entry(payload: dict[str, Any]) -> dict[str, Any]:
    """Return the single encoding manifest entry after common assertions."""
    entries = [effect for effect in payload["effects"] if effect["name"] == "encoding"]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["applied"] is True
    assert entry["reason"] is None
    return dict(entry)


def test_encoding_parameters_change_output_and_pass_qc(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """CRF, preset, AAC bitrate and faststart reach the output with clean QC."""
    fast = register_effect(
        monkeypatch,
        "encoding",
        _fixed_params(crf=18, preset="ultrafast", bitrate=320, faststart=True),
        profile_id="test/encoding-fast",
    )
    slow = register_effect(
        monkeypatch,
        "encoding",
        _fixed_params(crf=51, preset="veryslow", bitrate=64, faststart=False),
        profile_id="test/encoding-slow",
    )
    fast_output = tmp_path / "fast.mp4"
    slow_output = tmp_path / "slow.mp4"
    fast_result = tmp_path / "fast.json"
    slow_result = tmp_path / "slow.json"

    assert render(synthetic_source, fast_output, fast_result, fast) == 0
    assert render(synthetic_source, slow_output, slow_result, slow) == 0
    fast_payload = read_result(fast_result)
    slow_payload = read_result(slow_result)

    assert fast_payload["status"] == "completed"
    assert slow_payload["status"] == "completed"
    assert fast_payload["qc"]["passed"] is True
    assert slow_payload["qc"]["passed"] is True
    assert fast_payload["filter_complex"] == _PASSTHROUGH
    assert slow_payload["filter_complex"] == _PASSTHROUGH
    assert _assert_encoding_entry(fast_payload)["params"]["crf"] == 18
    assert _assert_encoding_entry(slow_payload)["params"]["crf"] == 51
    assert fast_output.stat().st_size > slow_output.stat().st_size
    assert _audio_bit_rate(ffmpeg_path, fast_output) > _audio_bit_rate(ffmpeg_path, slow_output)

    fast_atoms = _top_level_atoms(fast_output)
    assert fast_atoms.index("moov") < fast_atoms.index("mdat")
    slow_atoms = _top_level_atoms(slow_output)
    assert "moov" in slow_atoms and "mdat" in slow_atoms
    assert slow_atoms.index("mdat") < slow_atoms.index("moov")


def test_preset_changes_compression_at_fixed_quality(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A slower x264 preset produces a smaller file at the same CRF and scope."""
    fast = register_effect(
        monkeypatch,
        "encoding",
        _fixed_params(crf=23, preset="ultrafast", bitrate=192, faststart=True),
        profile_id="test/encoding-ultrafast",
    )
    efficient = register_effect(
        monkeypatch,
        "encoding",
        _fixed_params(crf=23, preset="veryslow", bitrate=192, faststart=True),
        profile_id="test/encoding-veryslow",
    )
    fast_output = tmp_path / "ultrafast.mp4"
    efficient_output = tmp_path / "veryslow.mp4"
    fast_result = tmp_path / "ultrafast.json"
    efficient_result = tmp_path / "veryslow.json"

    assert render(synthetic_source, fast_output, fast_result, fast) == 0
    assert render(synthetic_source, efficient_output, efficient_result, efficient) == 0

    assert read_result(fast_result)["qc"]["passed"] is True
    assert read_result(efficient_result)["qc"]["passed"] is True
    assert fast_output.stat().st_size > efficient_output.stat().st_size


def test_ranged_encoding_is_deterministic_and_reports_resolved_values(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An encoding-only profile resolves seed ranges, replays and passes QC."""
    profile = register_effect(
        monkeypatch,
        "encoding",
        {
            "crf_min": 20,
            "crf_max": 30,
            "preset": "fast",
            "audio_bitrate_min": 96,
            "audio_bitrate_max": 160,
            "faststart": False,
        },
        profile_id="test/encoding-ranged",
    )
    first_output = tmp_path / "ranged-1.mp4"
    first_result = tmp_path / "ranged-1.json"
    second_output = tmp_path / "ranged-2.mp4"
    second_result = tmp_path / "ranged-2.json"

    assert render(synthetic_source, first_output, first_result, profile) == 0
    assert render(synthetic_source, second_output, second_result, profile) == 0
    first = read_result(first_result)
    second = read_result(second_result)
    entry = _assert_encoding_entry(first)

    assert first["status"] == "completed"
    assert first["qc"]["passed"] is True
    assert first["filter_complex"] == _PASSTHROUGH
    assert first["recipe_version"] == profile.recipe_version
    assert entry["params"]["preset"] == "fast"
    assert entry["params"]["faststart"] is False
    assert 20 <= entry["params"]["crf"] <= 30
    assert 96 <= entry["params"]["audio_bitrate"] <= 160
    assert first["output_sha256"] == second["output_sha256"]
    assert first["effects"] == second["effects"]
    assert probe_media(first_output).has_audio is True


def test_encoding_with_audio_replace_keeps_prepass_and_final_bitrate(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """The audio replacement pre-pass stays intact and output uses the AAC target."""
    asset_root = tmp_path / "assets"
    (asset_root / "audio").mkdir(parents=True)
    tone = asset_root / "audio" / "tone.wav"
    subprocess.run(
        [
            ffmpeg_path,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=660:sample_rate=48000:duration=3",
            "-ac",
            "2",
            str(tone),
        ],
        check=True,
        capture_output=True,
    )
    monkeypatch.setenv(ASSET_ROOTS_ENV, str(asset_root))
    replace_params: dict[str, object] = {
        "audio_replace_dir": "audio",
        "audio_replace_probability_min": 1.0,
        "audio_replace_probability_max": 1.0,
        "audio_replace_channel_skip_min": 0.0,
        "audio_replace_channel_skip_max": 0.0,
        "audio_replace_required": True,
    }
    outputs: list[tuple[Path, dict[str, Any], int]] = []
    for bitrate in (64, 320):
        profile = register_chain(
            monkeypatch,
            [
                ("audio_replace", replace_params),
                (
                    "encoding",
                    _fixed_params(crf=28, preset="veryfast", bitrate=bitrate, faststart=True),
                ),
            ],
        )
        output = tmp_path / f"replace-{bitrate}.mp4"
        result = tmp_path / f"replace-{bitrate}.json"
        assert render(synthetic_source, output, result, profile) == 0
        payload = read_result(result)
        assert payload["status"] == "completed"
        assert payload["qc"]["passed"] is True
        assert [effect["name"] for effect in payload["effects"]] == ["audio_replace", "encoding"]
        assert all(effect["applied"] is True for effect in payload["effects"])
        entry = _assert_encoding_entry(payload)
        assert entry["params"]["crf"] == 28
        assert entry["params"]["audio_bitrate"] == bitrate
        outputs.append((output, payload, bitrate))

    low, high = outputs
    assert probe_media(high[0]).has_audio is True
    assert _audio_bit_rate(ffmpeg_path, high[0]) > _audio_bit_rate(ffmpeg_path, low[0])


def test_render_uses_vbv_and_reports_the_size_gate(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real render carries VBV flags and stays below twice its source."""
    profile = register_effect(
        monkeypatch,
        "encoding",
        _fixed_params(crf=23, preset="veryfast", bitrate=128, faststart=True),
        profile_id="test/encoding-size-gate",
    )
    output = tmp_path / "gated.mp4"
    result = tmp_path / "gated.json"
    commands: list[list[str]] = []
    original = ffmpeg_cmd.run_ffmpeg

    def recording(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        commands.append(list(args))
        return original(args, **kwargs)

    monkeypatch.setattr(ffmpeg_cmd, "run_ffmpeg", recording)

    assert render(synthetic_source, output, result, profile) == 0
    payload = read_result(result)
    source_size = synthetic_source.stat().st_size
    actual_size = output.stat().st_size

    assert payload["qc"]["passed"] is True
    size_check = next(check for check in payload["qc"]["checks"] if check["name"] == "output_size")
    assert size_check["status"] == "pass"
    assert size_check["metrics"]["actual_size_bytes"] == actual_size
    assert size_check["metrics"]["source_size_bytes"] == source_size
    assert size_check["metrics"]["limit_bytes"] == 2 * source_size
    assert actual_size < 2 * source_size

    main_args = commands[-1]
    assert "-maxrate" in main_args
    assert "-bufsize" in main_args
    crf_index = main_args.index("-crf")
    assert main_args[crf_index + 2] == "-maxrate"
    assert main_args[crf_index + 4] == "-bufsize"
    assert main_args.index("-pix_fmt") > main_args.index("-bufsize")


def test_oversize_output_is_rejected_and_deleted(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cap below the real output rejects the file with the size code."""
    profile = register_effect(
        monkeypatch,
        "encoding",
        _fixed_params(crf=23, preset="veryfast", bitrate=128, faststart=True),
        profile_id="test/encoding-oversize",
    )
    output = tmp_path / "oversize.mp4"
    result = tmp_path / "oversize.json"

    code = cli_main(
        [
            "render",
            "--input",
            str(synthetic_source),
            "--output",
            str(output),
            "--profile",
            profile.id,
            "--copy-index",
            "0",
            "--attempt",
            "1",
            "--max-output-bytes",
            "1000",
            "--result",
            str(result),
        ]
    )
    payload = read_result(result)

    assert code == 1
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "output_too_large"
    assert payload["error"]["step"] == "qc"
    assert payload["error"]["retryable"] is False
    assert "actual " in payload["error"]["message"]
    assert "limit 1000 B" in payload["error"]["message"]
    assert payload["qc"]["passed"] is False
    assert not output.exists()
    assert list(tmp_path.glob(".*.tmp.mp4")) == []
