"""Integration tests for the timeline effect wave on real renders."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from tests.integration.render.wave_assertions import decode_stream, frame_count
from tests.integration.render.wave_helpers import (
    qcheck,
    read_result,
    register_chain,
    register_effect,
)

from video_uniq_engine.cli import main
from video_uniq_engine.render.planning import plan_profile
from video_uniq_engine.render.profiles import Profile
from video_uniq_engine.render.publish import sha256_file
from video_uniq_engine.render.seed import derive_seed
from video_uniq_engine.utils.ffmpeg import ffmpeg_version, probe_media

pytestmark = pytest.mark.integration

_TIMELINE_EFFECTS: list[tuple[str, dict[str, Any]]] = [
    ("speed", {"speed_min": 2.0, "speed_max": 2.0}),
    (
        "frame_blend",
        {
            "frame_blend_probability_min": 1.0,
            "frame_blend_probability_max": 1.0,
            "frame_blend_opacity_min": 0.4,
            "frame_blend_opacity_max": 0.4,
        },
    ),
    (
        "frame_repeat",
        {
            "frame_repeat_probability_min": 1.0,
            "frame_repeat_probability_max": 1.0,
        },
    ),
    (
        "frame_ghosting",
        {
            "frame_ghosting_channel_skip_min": 0.0,
            "frame_ghosting_channel_skip_max": 0.0,
        },
    ),
    ("time_trim", {}),
]


def _render(
    source: Path,
    output: Path,
    result: Path,
    profile: Profile,
    *,
    copy_index: int,
    attempt: int = 1,
) -> int:
    """Run the production CLI with an explicit copy index and attempt."""
    return main(
        [
            "render",
            "--input",
            str(source),
            "--output",
            str(output),
            "--profile",
            profile.id,
            "--copy-index",
            str(copy_index),
            "--attempt",
            str(attempt),
            "--result",
            str(result),
        ]
    )


def _plan_for(
    source: Path,
    profile: Profile,
    *,
    copy_index: int,
    attempt: int = 1,
):
    """Replay the production seed and planning for one request tuple."""
    info = probe_media(source)
    seed = derive_seed(
        sha256_file(source),
        profile.id,
        profile.recipe_version,
        copy_index,
        attempt,
    )
    return plan_profile(info, profile, seed, ffmpeg_version())


def _copy_for(
    source: Path,
    profile: Profile,
    *,
    applied: tuple[str, ...] = (),
    reasons: dict[str, str] | None = None,
    attempt: int = 1,
) -> int:
    """Find a copy index whose deterministic plan satisfies the expectation."""
    expected_reasons = reasons or {}
    for copy_index in range(64):
        plan = _plan_for(
            source,
            profile,
            copy_index=copy_index,
            attempt=attempt,
        )
        by_name = {effect.name: effect for effect in plan.effects}
        if not all(by_name[name].applied for name in applied):
            continue
        if all(by_name[name].reason == reason for name, reason in expected_reasons.items()):
            return copy_index
    raise AssertionError(f"no copy index activates {applied or expected_reasons}")


def _copy_for_attempts(
    source: Path,
    profile: Profile,
    name: str,
    *,
    attempts: tuple[int, ...] = (1, 2),
) -> int:
    """Find a copy index whose plan applies one effect on every attempt."""
    for copy_index in range(64):
        plans = [
            _plan_for(source, profile, copy_index=copy_index, attempt=attempt)
            for attempt in attempts
        ]
        if all(
            any(effect.name == name and effect.applied for effect in plan.effects) for plan in plans
        ):
            return copy_index
    raise AssertionError(f"no copy index activates {name} on attempts {attempts}")


def _raw_frames(path: Path, ffmpeg: str) -> np.ndarray:
    """Decode every RGB frame of one file into a NumPy array."""
    info = probe_media(path)
    completed = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        check=True,
        capture_output=True,
    )
    pixels = np.frombuffer(completed.stdout, dtype=np.uint8)
    return pixels.reshape(-1, info.height, info.width, 3)


def _frame_delta(source: Path, output: Path, ffmpeg: str) -> float:
    """Return the mean RGB difference over the frames both files share."""
    left = _raw_frames(source, ffmpeg)
    right = _raw_frames(output, ffmpeg)
    common = min(len(left), len(right))
    if common == 0:
        raise AssertionError("no frames to compare")
    return _frame_difference(left[:common], right[:common])


def _frame_difference(left: np.ndarray, right: np.ndarray) -> float:
    """Return the mean absolute RGB difference of two frame arrays."""
    return float(np.abs(left.astype(np.int16) - right.astype(np.int16)).mean())


def _assert_trim_matches_source(
    payload: dict[str, Any],
    source: Path,
    output: Path,
    ffmpeg: str,
) -> None:
    """Prove the decoded trim starts at ``source_start``, not at a keyframe."""
    source_frames = _raw_frames(source, ffmpeg)
    output_frames = _raw_frames(output, ffmpeg)
    fps = probe_media(source).fps
    expected_first = int(round(float(payload["source_start"]) * fps))
    selected = sorted({0, len(output_frames) // 2, len(output_frames) - 1})
    offsets = []
    for output_index in selected:
        expected = expected_first + output_index
        candidates = range(max(0, expected - 5), min(len(source_frames), expected + 6))
        if not candidates:
            raise AssertionError("trim frame is outside the source")
        best = min(
            candidates,
            key=lambda index: _frame_difference(
                source_frames[index],
                output_frames[output_index],
            ),
        )
        offsets.append(best - expected)

    assert all(abs(offset) <= 1 for offset in offsets)


def _assert_timeline_contract(
    payload: dict[str, Any],
    source: Path,
    output: Path,
    ffmpeg: str,
) -> None:
    """Assert timing, frame count, A/V sync and decode of one timeline render."""
    rendered = probe_media(output)
    source_info = probe_media(source)
    expected_count = payload["expected_frame_count"]
    assert expected_count is not None
    assert payload["expected_fps"] is not None
    assert payload["expected_audio_duration"] is not None
    assert payload["time_map_digest"] is not None or payload["frame_map"] is not None

    assert payload["status"] == "completed"
    assert payload["qc"]["passed"] is True
    assert payload["output_sha256"] == sha256_file(output)
    assert payload["source_sha256"] == sha256_file(source)
    assert payload["output_sha256"] != payload["source_sha256"]
    assert rendered.video_streams == 1 and rendered.audio_streams == 1
    assert (rendered.width, rendered.height) == (source_info.width, source_info.height)
    assert (rendered.pix_fmt, rendered.color_range, rendered.colorspace) == (
        "yuv420p",
        "tv",
        "bt709",
    )

    assert payload["duration_after"] == pytest.approx(payload["expected_duration"], abs=0.15)
    assert rendered.fps == pytest.approx(payload["expected_fps"], rel=0.05)
    assert payload["actual_fps"] == pytest.approx(rendered.fps, abs=1e-6)
    assert payload["actual_audio_duration"] == pytest.approx(
        payload["expected_audio_duration"], abs=0.2
    )
    assert rendered.video_duration is not None and rendered.audio_duration is not None
    assert abs(rendered.video_duration - rendered.audio_duration) <= 0.2

    actual = frame_count(ffmpeg, output)
    assert payload["actual_frame_count"] == actual
    tolerance = 1 if (payload["source_start"] or 0.0) > 0.0 else 0
    assert abs(actual - expected_count) <= tolerance
    assert qcheck(payload, "frame_count")["status"] == "pass"
    assert qcheck(payload, "frame_rate")["status"] == "pass"
    assert qcheck(payload, "duration")["status"] == "pass"
    assert qcheck(payload, "av_duration")["status"] == "pass"
    assert qcheck(payload, "audio_duration")["status"] == "pass"
    decode_stream(ffmpeg, output, "0:v:0")
    decode_stream(ffmpeg, output, "0:a:0")
    assert _frame_delta(source, output, ffmpeg) > 0.1


@pytest.mark.parametrize(("name", "params"), _TIMELINE_EFFECTS)
def test_timeline_effect_renders_and_reports_its_timing_plan(
    name: str,
    params: dict[str, Any],
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Every timeline effect renders with an exact frame, fps and audio plan."""
    profile = register_effect(monkeypatch, name, params, profile_id=f"test/timeline-{name}")
    copy_index = _copy_for(synthetic_source, profile, applied=(name,))
    output = tmp_path / f"{name}.mp4"
    result = tmp_path / f"{name}.json"

    assert (
        _render(
            synthetic_source,
            output,
            result,
            profile,
            copy_index=copy_index,
        )
        == 0
    )
    payload = read_result(result)

    effect = next(entry for entry in payload["effects"] if entry["name"] == name)
    assert effect["applied"] is True
    _assert_timeline_contract(payload, synthetic_source, output, ffmpeg_path)

    if name == "time_trim":
        assert payload["source_start"] > 0
        assert payload["source_duration"] == pytest.approx(payload["expected_duration"])
        assert payload["source_start"] + _trim_end(payload) <= (
            0.25 * payload["duration_before"] + 1e-6
        )
        _assert_trim_matches_source(payload, synthetic_source, output, ffmpeg_path)
    if name == "speed":
        assert effect["params"]["speed"] == pytest.approx(2.0)
        assert payload["expected_fps"] == pytest.approx(60.0)
    if name == "frame_repeat":
        assert payload["frame_map"] is not None
        assert len(payload["frame_map"]) >= 2


def _trim_end(payload: dict[str, Any]) -> float:
    """Return the resolved end trim of the manifest time-trim entry."""
    effect = next(entry for entry in payload["effects"] if entry["name"] == "time_trim")
    return float(effect["params"]["end"])


def test_ten_fps_source_scales_to_the_planned_rate(
    ten_fps_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A 10 fps source at 2x speed reports and renders 20 fps."""
    profile = register_effect(
        monkeypatch,
        "speed",
        {"speed_min": 2.0, "speed_max": 2.0},
        profile_id="test/timeline-ten-fps",
    )
    copy_index = _copy_for(ten_fps_source, profile, applied=("speed",))
    output = tmp_path / "ten-fps.mp4"
    result = tmp_path / "ten-fps.json"

    assert (
        _render(
            ten_fps_source,
            output,
            result,
            profile,
            copy_index=copy_index,
        )
        == 0
    )
    payload = read_result(result)

    _assert_timeline_contract(payload, ten_fps_source, output, ffmpeg_path)
    assert payload["expected_fps"] == pytest.approx(20.0)
    assert payload["expected_frame_count"] == 10
    assert frame_count(ffmpeg_path, output) == 10


def test_joint_trim_segment_speed_and_timeline_add_one_trim_and_one_speed(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A joint profile keeps a single input interval and one speed stage."""
    profile = register_chain(
        monkeypatch,
        [
            ("time_trim", {}),
            ("segment_speed", {}),
            ("speed", {"speed_min": 1.5, "speed_max": 1.5}),
        ],
    )
    copy_index = _copy_for(
        synthetic_source,
        profile,
        applied=("time_trim", "segment_speed", "speed"),
    )
    output = tmp_path / "joint.mp4"
    result = tmp_path / "joint.json"

    assert (
        _render(
            synthetic_source,
            output,
            result,
            profile,
            copy_index=copy_index,
        )
        == 0
    )
    payload = read_result(result)

    _assert_timeline_contract(payload, synthetic_source, output, ffmpeg_path)
    effects = {entry["name"]: entry for entry in payload["effects"]}
    assert effects["time_trim"]["applied"] is True
    assert effects["segment_speed"]["applied"] is True
    assert effects["speed"]["applied"] is True
    assert effects["speed"]["params"]["speed"] == pytest.approx(1.5)
    assert payload["source_start"] > 0
    assert payload["source_duration"] == pytest.approx(
        payload["duration_before"] - payload["source_start"] - _trim_end(payload),
        abs=1e-6,
    )
    assert payload["segments"] and len(payload["segments"]) >= 2
    assert payload["frame_map"] is None


@pytest.mark.parametrize(
    ("name", "params"),
    [
        (
            "frame_ghosting",
            {
                "frame_ghosting_channel_skip_min": 0.0,
                "frame_ghosting_channel_skip_max": 0.0,
            },
        ),
        (
            "frame_blend",
            {
                "frame_blend_probability_min": 1.0,
                "frame_blend_probability_max": 1.0,
                "frame_blend_opacity_min": 0.4,
                "frame_blend_opacity_max": 0.4,
            },
        ),
        (
            "frame_repeat",
            {
                "frame_repeat_probability_min": 1.0,
                "frame_repeat_probability_max": 1.0,
            },
        ),
    ],
)
def test_time_trim_combines_with_each_timeline_effect(
    name: str,
    params: dict[str, Any],
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A trim interval feeds every frame-timeline effect with one exact map."""
    profile = register_chain(monkeypatch, [("time_trim", {}), (name, params)])
    copy_index = _copy_for(synthetic_source, profile, applied=("time_trim", name))
    output = tmp_path / f"trim-{name}.mp4"
    result = tmp_path / f"trim-{name}.json"

    assert (
        _render(
            synthetic_source,
            output,
            result,
            profile,
            copy_index=copy_index,
        )
        == 0
    )
    payload = read_result(result)

    _assert_timeline_contract(payload, synthetic_source, output, ffmpeg_path)
    effects = {entry["name"]: entry for entry in payload["effects"]}
    assert effects["time_trim"]["applied"] is True
    assert effects[name]["applied"] is True
    assert payload["source_start"] > 0
    assert payload["source_duration"] == pytest.approx(
        payload["duration_before"] - payload["source_start"] - _trim_end(payload),
        abs=1e-6,
    )
    assert payload["time_map_digest"] is not None
    assert payload["expected_duration"] <= (
        payload["source_duration"] + 1.0 / payload["expected_fps"] + 1e-6
    )
    if name == "frame_repeat":
        assert payload["frame_map"] is not None
        assert len(payload["frame_map"]) >= 2
    else:
        assert payload["frame_map"] is None


def test_same_request_replays_the_graph_and_output_bytes(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Two identical requests produce one graph, frame map and output digest."""
    profile = register_effect(
        monkeypatch,
        "frame_repeat",
        {
            "frame_repeat_probability_min": 1.0,
            "frame_repeat_probability_max": 1.0,
        },
        profile_id="test/timeline-replay",
    )
    copy_index = _copy_for(synthetic_source, profile, applied=("frame_repeat",))
    outputs = [tmp_path / "first.mp4", tmp_path / "second.mp4"]
    results = [tmp_path / "first.json", tmp_path / "second.json"]

    for output, result in zip(outputs, results, strict=True):
        assert (
            _render(
                synthetic_source,
                output,
                result,
                profile,
                copy_index=copy_index,
            )
            == 0
        )

    first, second = (read_result(path) for path in results)
    assert first["filter_complex"] == second["filter_complex"]
    assert first["frame_map"] == second["frame_map"]
    assert first["time_map_digest"] == second["time_map_digest"]
    assert first["output_sha256"] == second["output_sha256"]
    assert sha256_file(outputs[0]) == sha256_file(outputs[1])
    _assert_timeline_contract(first, synthetic_source, outputs[0], ffmpeg_path)


def test_next_attempt_changes_the_active_timeline_params(
    synthetic_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A different attempt re-seeds the draws and changes the rendered bytes."""
    profile = register_effect(
        monkeypatch,
        "frame_blend",
        {
            "frame_blend_probability_min": 1.0,
            "frame_blend_probability_max": 1.0,
        },
        profile_id="test/timeline-attempt",
    )
    copy_index = _copy_for_attempts(synthetic_source, profile, "frame_blend")
    first_output = tmp_path / "attempt-1.mp4"
    first_result = tmp_path / "attempt-1.json"
    second_output = tmp_path / "attempt-2.mp4"
    second_result = tmp_path / "attempt-2.json"

    assert (
        _render(
            synthetic_source,
            first_output,
            first_result,
            profile,
            copy_index=copy_index,
            attempt=1,
        )
        == 0
    )
    assert (
        _render(
            synthetic_source,
            second_output,
            second_result,
            profile,
            copy_index=copy_index,
            attempt=2,
        )
        == 0
    )
    first = read_result(first_result)
    second = read_result(second_result)

    assert first["attempt"] == 1 and second["attempt"] == 2
    assert first["filter_complex"] != second["filter_complex"]
    assert first["output_sha256"] != second["output_sha256"]
    _assert_timeline_contract(first, synthetic_source, first_output, ffmpeg_path)
    _assert_timeline_contract(second, synthetic_source, second_output, ffmpeg_path)


@pytest.mark.parametrize(
    ("name", "params", "reason"),
    [
        (
            "frame_blend",
            {
                "frame_blend_probability_min": 1.0,
                "frame_blend_probability_max": 1.0,
            },
            "insufficient_frames",
        ),
        (
            "frame_repeat",
            {
                "frame_repeat_probability_min": 1.0,
                "frame_repeat_probability_max": 1.0,
            },
            "insufficient_frames",
        ),
    ],
)
def test_one_frame_source_is_an_explicit_timeline_skip(
    name: str,
    params: dict[str, Any],
    reason: str,
    one_frame_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """``tblend`` and ``shuffleframes`` refuse a one-frame input explicitly."""
    profile = register_effect(
        monkeypatch,
        name,
        params,
        profile_id=f"test/timeline-one-frame-{name}",
    )
    copy_index = _copy_for(
        one_frame_source,
        profile,
        reasons={name: reason},
    )
    output = tmp_path / f"one-frame-{name}.mp4"
    result = tmp_path / f"one-frame-{name}.json"

    assert (
        _render(
            one_frame_source,
            output,
            result,
            profile,
            copy_index=copy_index,
        )
        == 0
    )
    payload = read_result(result)

    effect = next(entry for entry in payload["effects"] if entry["name"] == name)
    assert effect["applied"] is False
    assert effect["reason"] == reason
    assert payload["expected_frame_count"] == 1
    assert payload["frame_map"] is None
    assert payload["expected_duration"] == pytest.approx(0.1)
    assert frame_count(ffmpeg_path, output) == 1
    assert payload["qc"]["passed"] is True


def test_two_frame_source_blends_to_one_output_frame(
    two_frame_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """Two frames are enough for one blended frame and a 0.1 s output."""
    profile = register_effect(
        monkeypatch,
        "frame_blend",
        {
            "frame_blend_probability_min": 1.0,
            "frame_blend_probability_max": 1.0,
        },
        profile_id="test/timeline-two-frame",
    )
    copy_index = _copy_for(two_frame_source, profile, applied=("frame_blend",))
    output = tmp_path / "two-frame.mp4"
    result = tmp_path / "two-frame.json"

    assert (
        _render(
            two_frame_source,
            output,
            result,
            profile,
            copy_index=copy_index,
        )
        == 0
    )
    payload = read_result(result)

    assert payload["expected_frame_count"] == 1
    assert payload["expected_duration"] == pytest.approx(0.1)
    assert frame_count(ffmpeg_path, output) == 1
    assert payload["qc"]["passed"] is True
    _assert_timeline_contract(payload, two_frame_source, output, ffmpeg_path)


def test_time_trim_on_a_one_frame_source_is_an_explicit_skip(
    one_frame_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ffmpeg_path: str,
) -> None:
    """A 0.1 s input cannot lose the minimum 0.1 s output."""
    profile = register_effect(
        monkeypatch,
        "time_trim",
        {},
        profile_id="test/timeline-trim-one-frame",
    )
    output = tmp_path / "trim-one-frame.mp4"
    result = tmp_path / "trim-one-frame.json"

    assert (
        _render(
            one_frame_source,
            output,
            result,
            profile,
            copy_index=0,
        )
        == 0
    )
    payload = read_result(result)

    effect = next(entry for entry in payload["effects"] if entry["name"] == "time_trim")
    assert effect["applied"] is False
    assert effect["reason"] == "insufficient_duration"
    assert payload["source_start"] == 0.0
    assert payload["source_duration"] is None
    assert payload["time_map_digest"] is None
    assert payload["expected_frame_count"] == 1
    assert frame_count(ffmpeg_path, output) == 1
    assert payload["qc"]["passed"] is True
