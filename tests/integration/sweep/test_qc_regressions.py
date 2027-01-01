"""QC regression corpus: inherited defects, declared allowances and no-ops."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tests.integration.render.wave_helpers import read_result, register_effect, render

from video_uniq_engine.effects import EFFECT_REGISTRY
from video_uniq_engine.qc.checks import run_qc
from video_uniq_engine.schemas.qc.models import Geometry, QcExpectations, QcProfile
from video_uniq_engine.schemas.result.models import QcCheck, QcReport
from video_uniq_engine.utils.ffmpeg import probe_media

pytestmark = pytest.mark.integration

_SHA_A = "a" * 64
_SHA_B = "b" * 64
_FORMAT_TAG_KEYS = {"compatible_brands", "major_brand", "minor_version"}
_STREAM_TAG_KEYS = {
    "video": {"encoder", "handler_name", "language", "vendor_id"},
    "audio": {"handler_name", "language", "vendor_id"},
}
_SOURCE_TAG_KEYS = {
    "comment",
    "creation_time",
    "device",
    "encoder",
    "exif",
    "location",
    "title",
}


def _report(path: Path, expect: QcExpectations) -> QcReport:
    """Run QC on one file as both source and output, with a given contract."""
    info = probe_media(path)
    profile = QcProfile(expect=expect, expected_geometry=expect.size)
    return run_qc(
        source=info,
        output=info,
        segments=None,
        expected_duration=info.timeline_duration,
        input_sha256=_SHA_A,
        output_sha256=_SHA_B,
        qc_profile=profile,
    )


def _report_pair(source: Path, output: Path, expect: QcExpectations) -> QcReport:
    """Run QC for a different output file against the same contract."""
    source_info = probe_media(source)
    output_info = probe_media(output)
    profile = QcProfile(expect=expect, expected_geometry=expect.size)
    return run_qc(
        source=source_info,
        output=output_info,
        segments=None,
        expected_duration=output_info.timeline_duration,
        input_sha256=_SHA_A,
        output_sha256=_SHA_B,
        qc_profile=profile,
    )


def _check(report: QcReport, name: str) -> QcCheck:
    """Return one named check from a report."""
    return next(check for check in report.checks if check.name == name)


def _constant_clip(ffmpeg: str, destination: Path, color: str) -> Path:
    """Encode a three-second constant-colour clip with a moving audio track."""
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:size=320x240:rate=30:duration=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=3",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(destination),
        ],
        check=True,
        capture_output=True,
    )
    return destination


def test_clean_control_has_no_failures(synthetic_source: Path) -> None:
    """A clean moving source with audio passes every required check."""
    report = _report(synthetic_source, QcExpectations())

    assert report.passed is True
    assert all(check.status != "fail" for check in report.checks)
    assert _check(report, "black_frames").status == "pass"
    assert _check(report, "crop").status == "pass"


def test_donor_green_source_is_not_a_new_defect(green_source: Path) -> None:
    """A uniformly green input must not be reported as a donor defect."""
    report = _report(green_source, QcExpectations(static=True))

    assert report.passed is True
    assert _check(report, "uniform_frames").status != "fail"


def test_rotation_metadata_uses_the_display_size(rotated_source: Path) -> None:
    """A rotated source keeps its displayed geometry in QC."""
    info = probe_media(rotated_source)

    assert info.rotation is not None and info.rotation != 0
    assert (info.display_width, info.display_height) == (240, 320)
    report = _report(rotated_source, QcExpectations())
    assert _check(report, "frame_size").status == "pass"


def _probe_document(path: Path) -> dict[str, Any]:
    """Return the full FFprobe document, including tags and chapters."""
    ffprobe = shutil.which("ffprobe")
    assert ffprobe is not None
    completed = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            "-show_chapters",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    document: dict[str, Any] = json.loads(completed.stdout)
    return document


def _tagged_rotated_source(source: Path, destination: Path, ffmpeg: str, meta: Path) -> Path:
    """Remux a source with global tags, stream tags, chapters and rotation."""
    meta.write_text(
        ";FFMETADATA1\n"
        "title=SourceSecretTitle\n"
        "comment=SourceSecretComment\n"
        "location=SourceSecretPlace\n"
        "encoder=SourceSecretEncoder\n"
        "creation_time=2020-01-01T00:00:00Z\n"
        "\n"
        "[CHAPTER]\n"
        "TIMEBASE=1/1000\n"
        "START=0\n"
        "END=1000\n"
        "title=SourceSecretChapter\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-display_rotation",
            "90",
            "-i",
            str(source),
            "-i",
            str(meta),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-map_metadata",
            "1",
            "-map_chapters",
            "1",
            "-c",
            "copy",
            "-metadata:s:v:0",
            "handler_name=SourceVideoHandler",
            "-metadata:s:a:0",
            "handler_name=SourceAudioHandler",
            str(destination),
        ],
        check=True,
        capture_output=True,
    )
    return destination


def _tag_values(document: dict[str, Any]) -> list[str]:
    """Return every tag value of the container and its streams."""
    values = [str(value) for value in document.get("format", {}).get("tags", {}).values()]
    for stream in document.get("streams", []):
        values.extend(str(value) for value in stream.get("tags", {}).values())
    return values


def test_render_strips_metadata_from_a_tagged_rotated_source(
    synthetic_source: Path,
    tmp_path: Path,
    ffmpeg_path: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The DCT pre-pass and the main render leave no source metadata behind."""
    tagged = _tagged_rotated_source(
        synthetic_source,
        tmp_path / "tagged.mkv",
        ffmpeg_path,
        tmp_path / "source-metadata.txt",
    )
    source = _probe_document(tagged)
    source_info = probe_media(tagged)
    source_values = _tag_values(source)
    assert (source_info.display_width, source_info.display_height) == (240, 320)
    source_format_keys = {str(key).lower() for key in source.get("format", {}).get("tags", {})}
    assert {"comment", "creation_time", "encoder", "location", "title"} <= source_format_keys
    assert "SourceSecretTitle" in source_values
    assert "SourceSecretPlace" in source_values
    assert "SourceVideoHandler" in source_values
    assert "SourceAudioHandler" in source_values
    assert any("2020-01-01" in value for value in source_values)
    assert source.get("chapters")
    source_encoders = {
        str(value)
        for stream in source.get("streams", [])
        for key, value in stream.get("tags", {}).items()
        if str(key).lower() == "encoder"
    }
    assert source_encoders

    profile = register_effect(
        monkeypatch,
        "dct_perturb",
        {
            "dct_perturb_channel_skip_min": 0.0,
            "dct_perturb_channel_skip_max": 0.0,
            "dct_perturb_strength_min": 0.1,
            "dct_perturb_strength_max": 0.1,
        },
        profile_id="test/metadata-strip",
    )
    output = tmp_path / "output.mp4"
    result = tmp_path / "result.json"

    assert render(tagged, output, result, profile) == 0

    rendered = probe_media(output)
    assert (rendered.display_width, rendered.display_height) == (240, 320)
    assert rendered.rotation == 0
    document = _probe_document(output)
    assert document.get("chapters", []) == []
    format_tags = {
        str(key).lower(): str(value)
        for key, value in document.get("format", {}).get("tags", {}).items()
    }
    assert set(format_tags) <= _FORMAT_TAG_KEYS
    assert not _SOURCE_TAG_KEYS & set(format_tags)
    assert not any("Source" in value for value in format_tags.values())
    assert not any("2020-01-01" in value for value in format_tags.values())
    for stream in document.get("streams", []):
        stream_tags = {
            str(key).lower(): str(value) for key, value in stream.get("tags", {}).items()
        }
        assert set(stream_tags) <= _STREAM_TAG_KEYS[stream["codec_type"]]
        assert not {"creation_time", "title", "comment"} & set(stream_tags)
        assert not any(value.startswith("Source") for value in stream_tags.values())
        assert not any("2020-01-01" in value for value in stream_tags.values())
        assert not source_encoders & set(stream_tags.values())
        for side_data in stream.get("side_data_list", []):
            assert side_data.get("rotation", 0) in (0, None)


def test_intentional_bars_are_declared(bars_source: Path) -> None:
    """Letterbox bars declared by the profile are not defects."""
    report = _report(
        bars_source,
        QcExpectations(size=Geometry(width=320, height=320), bars="both"),
    )

    assert _check(report, "black_frames").status == "pass"
    assert _check(report, "crop").status == "pass"


def test_undeclared_bars_fail_the_crop_check(bars_source: Path) -> None:
    """Symmetric bars without a declaration are unexpected cropping."""
    report = _report(
        bars_source,
        QcExpectations(size=Geometry(width=320, height=320)),
    )

    assert _check(report, "crop").status == "fail"


def test_black_output_fails_against_a_moving_source(
    synthetic_source: Path,
    tmp_path: Path,
    ffmpeg_path: str,
) -> None:
    """A fully black render is a technical defect, not a scene change."""
    output = _constant_clip(ffmpeg_path, tmp_path / "black.mp4", "black")
    report = _report_pair(
        synthetic_source,
        output,
        QcExpectations(size=Geometry(width=320, height=240)),
    )

    assert _check(report, "black_frames").status == "fail"


def test_frozen_output_fails_against_a_moving_source(
    synthetic_source: Path,
    tmp_path: Path,
    ffmpeg_path: str,
) -> None:
    """A frozen render is a failure while the source itself keeps moving."""
    output = _constant_clip(ffmpeg_path, tmp_path / "frozen.mp4", "gray")
    report = _report_pair(
        synthetic_source,
        output,
        QcExpectations(size=Geometry(width=320, height=240)),
    )

    assert _check(report, "freeze").status == "fail"


def test_static_source_freeze_is_skipped(green_source: Path) -> None:
    """A frozen interval on a static source is reported with a reason."""
    report = _report(green_source, QcExpectations(static=True))

    freeze = _check(report, "freeze")
    assert freeze.status in {"pass", "skip"}
    if freeze.status == "skip":
        assert freeze.reason == "static_source"


def test_no_audio_output_is_a_reasoned_skip(silent_source: Path) -> None:
    """A silent source does not produce an audio-level failure."""
    report = _report(silent_source, QcExpectations(no_audio=True))

    audio = _check(report, "audio_level")
    assert audio.status == "skip"
    assert audio.reason == "no_audio_expected"
    assert report.passed is True


def test_inherited_rotation_corners_are_not_flagged(cornered_source: Path) -> None:
    """Black corners already present in the source are not QC defects."""
    report = _report(cornered_source, QcExpectations())

    black = _check(report, "black_frames")
    assert black.status == "pass"
    assert black.metrics["source_dark_corner_frames"] > 0


def test_tiny_frames_get_reasoned_metric_skips(tiny_source: Path) -> None:
    """Tiny frames skip edge-sensitive metrics instead of failing them."""
    report = _report(tiny_source, QcExpectations())

    for name in ("black_frames", "crop"):
        check = _check(report, name)
        assert check.status == "skip"
        assert check.reason == "frame_too_small"


def test_odd_frame_source_reports_its_own_size(odd_source: Path) -> None:
    """An odd source width is measured by its real dimensions."""
    info = probe_media(odd_source)
    report = _report(odd_source, QcExpectations())

    assert info.width % 2 == 1
    assert _check(report, "frame_size").status == "pass"


def test_new_flicker_fails_qc(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A flicker effect without a declaration is caught by the metric check."""
    definition = EFFECT_REGISTRY["brightness_flicker"]
    monkeypatch.setitem(
        EFFECT_REGISTRY,
        "brightness_flicker",
        replace(definition, qc_expectations=QcExpectations()),
    )
    profile = register_effect(
        monkeypatch,
        "brightness_flicker",
        {
            "brightness_flicker_probability_min": 1.0,
            "brightness_flicker_probability_max": 1.0,
            "brightness_flicker_amplitude_min": 0.2,
            "brightness_flicker_amplitude_max": 0.2,
        },
    )
    output = tmp_path / "flicker.mp4"
    result = tmp_path / "flicker.json"

    assert render(synthetic_source, output, result, profile) != 0
    payload = read_result(result)

    assert payload["qc"]["passed"] is False
    flicker = next(check for check in payload["qc"]["checks"] if check["name"] == "flicker")
    assert flicker["status"] == "fail"


def test_noop_branch_does_not_fail_qc(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stereo-only effect on mono audio records its reason and stays green."""
    profile = register_effect(
        monkeypatch,
        "audio_stereo_widen",
        {
            "audio_stereo_widen_probability_min": 1.0,
            "audio_stereo_widen_probability_max": 1.0,
        },
    )
    output = tmp_path / "noop.mp4"
    result = tmp_path / "noop.json"

    assert render(synthetic_source, output, result, profile) == 0
    payload: dict[str, Any] = read_result(result)

    assert payload["effects"][0]["applied"] is False
    assert payload["effects"][0]["reason"] == "mono_source"
    assert payload["qc"]["passed"] is True
    assert all(check["status"] != "fail" for check in payload["qc"]["checks"])
