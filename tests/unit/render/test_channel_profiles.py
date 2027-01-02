"""Unit tests for deterministic channel profiles assembled from fixed slots."""

from __future__ import annotations

import hashlib
import json
import shlex
from collections.abc import Callable
from pathlib import Path

import pytest
from tests.fixtures.profiles import build_family, segment_family_effects
from tests.unit.render.request_helpers import (
    completed_process,
    install_success_mocks,
    read_result,
    request,
)

from video_uniq_engine.calibration.baseline_judge import _build_judge_argv
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render import channel_profiles, dry_run, ffmpeg_cmd, service
from video_uniq_engine.render.channel_profiles import (
    CHANNEL_SLOTS,
    SLOT_OPTIONS,
    assemble_channel_profile,
)
from video_uniq_engine.render.planning import plan_profile
from video_uniq_engine.render.profile_family_data import FAMILIES
from video_uniq_engine.render.profiles import (
    PROFILE_REGISTRY,
    build_profile,
    recipe_version,
    resolve_profile,
)
from video_uniq_engine.render.seed import derive_seed
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.media.models import MediaInfo

_EXPECTED_SLOTS = (
    "color",
    "grain",
    "microgeometry",
    "overlay",
    "audio",
    "segment_speed",
    "speed",
    "frame_repeat",
    "encoding",
)
_EXPECTED_OPTIONS = {
    "color": ("family/color", "family/color-grade"),
    "grain": ("family/grain",),
    "microgeometry": (
        "family/microgeometry",
        "family/rotate",
        "family/rotation-wobble",
        "family/cascade-all-no-edge",
    ),
    "overlay": ("family/overlay-max", "family/pip-composite"),
    "audio": (
        "family/audio",
        "family/audio-rate",
        "family/audio-midrange-echo",
        "family/audio-modulation",
        "family/audio-quiet-bed",
        "family/audio-chorus",
        "family/audio-flanger",
        "family/audio-compression",
        "family/audio-modulation-quiet-bed",
        "family/audio-eq-tilt",
        "family/audio-stereo-expand",
        "family/audio-room-reverb",
        "family/audio-chorus-flanger-compression-modulation-quiet-bed",
    ),
    "segment_speed": ("family/segment-speed",),
    "speed": ("family/speed",),
    "frame_repeat": ("family/frame-repeat",),
    "encoding": ("family/encoding",),
}
_COMBINED_FAMILIES = {
    "family/color-grain",
    "family/microgeometry-encoding",
    "family/color-grain-audio",
}


def _slots(**overrides: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    """Build a complete slot table with optional slot overrides."""
    table = dict.fromkeys(CHANNEL_SLOTS, ())
    table.update(overrides)
    return table


def _index(channel_id: str, slot: str, count: int) -> int:
    """Compute the documented slot index independently of production code."""
    digest = hashlib.sha256(f"{channel_id}:{slot}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % count


def _family_effects(family_id: str) -> tuple[ProfileEffect, ...]:
    """Return canonical effects of one production family."""
    family = next(item for item in FAMILIES if item.id == family_id)
    return build_profile(family.id, family.effects).effects


def _media() -> MediaInfo:
    """Build a small source description for planning."""
    return MediaInfo(
        path=Path("/tmp/input.mp4"),
        duration=2.0,
        width=320,
        height=240,
        fps=30.0,
        nominal_fps=30.0,
        video_duration=2.0,
        audio_duration=2.0,
        video_streams=1,
        audio_streams=1,
        other_streams=0,
        pix_fmt="yuv420p",
        color_range="tv",
        colorspace="bt709",
    )


def _find_channel_id(predicate: Callable[[str], bool]) -> str:
    """Find the first small channel id satisfying a deterministic predicate."""
    for index in range(5000):
        channel_id = f"find-{index}"
        if predicate(channel_id):
            return channel_id
    raise AssertionError("no matching deterministic channel id")


def test_channel_slots_and_options_are_fixed_approved_data() -> None:
    """Slots and initial options are fixed, approved and exclude combinations."""
    assert CHANNEL_SLOTS == _EXPECTED_SLOTS
    assert SLOT_OPTIONS == _EXPECTED_OPTIONS
    assert set(SLOT_OPTIONS) == set(CHANNEL_SLOTS)

    approved = {family.id for family in FAMILIES if family.status == "approved"}
    options = {option for values in SLOT_OPTIONS.values() for option in values}
    assert options <= approved
    assert options.isdisjoint(_COMBINED_FAMILIES)


def test_assemble_channel_profile_is_deterministic_and_matches_pure_hash() -> None:
    """The same channel id always assembles the same profile and recipe version."""
    profile = assemble_channel_profile("ch-2")
    expected_effects: list[ProfileEffect] = []
    selected_names: set[str] = set()
    for slot in CHANNEL_SLOTS:
        slot_options = SLOT_OPTIONS[slot]
        index = _index("ch-2", slot, len(slot_options) + 1)
        if index > 0:
            for effect in _family_effects(slot_options[index - 1]):
                if effect.name in selected_names:
                    continue
                selected_names.add(effect.name)
                expected_effects.append(effect)
    prepass_names = {"audio_replace", "dct_perturb", "micro_cuts"}
    expected_effects = [
        *[effect for effect in expected_effects if effect.name in prepass_names],
        *[effect for effect in expected_effects if effect.name == "segment_speed"],
        *[
            effect
            for effect in expected_effects
            if effect.name not in prepass_names | {"segment_speed"}
        ],
    ]
    expected = build_profile(
        "channel/ch-2",
        tuple(expected_effects),
        with_resolution_class=True,
    )

    assert profile == assemble_channel_profile("ch-2")
    assert profile == resolve_profile("channel/ch-2")
    assert profile.id == "channel/ch-2"
    assert profile.effects == expected.effects
    assert profile.recipe_version == recipe_version(profile.effects, profile.id)
    names = [effect.name for effect in profile.effects]
    for later in ("speed", "frame_repeat"):
        if later in names and "segment_speed" in names:
            assert names.index("segment_speed") < names.index(later)


def test_registry_profile_still_takes_priority_over_channel_assembly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An explicitly registered id keeps priority over channel assembly."""
    explicit = build_profile(
        "channel/registered",
        (ProfileEffect(name="segment_speed", params={}),),
    )
    monkeypatch.setitem(PROFILE_REGISTRY, explicit.id, explicit)

    assert resolve_profile(explicit.id) == explicit


def test_each_slot_chooses_at_most_one_option_or_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Selection follows the pure hash with one option or nothing per slot."""
    monkeypatch.setattr(
        channel_profiles,
        "SLOT_OPTIONS",
        _slots(
            color=("family/color", "family/microgeometry"),
            grain=("family/grain",),
        ),
    )
    color_options = channel_profiles.SLOT_OPTIONS["color"]
    grain_options = channel_profiles.SLOT_OPTIONS["grain"]
    seen_color_nothing = False
    seen_grain_nothing = False
    seen_both_selected = False

    for index in range(80):
        channel_id = f"slot-{index}"
        color_index = _index(channel_id, "color", len(color_options) + 1)
        grain_index = _index(channel_id, "grain", len(grain_options) + 1)
        expected: list[ProfileEffect] = []
        if color_index > 0:
            expected.extend(_family_effects(color_options[color_index - 1]))
        if grain_index > 0:
            expected.extend(_family_effects(grain_options[grain_index - 1]))
        if not expected:
            expected.extend(_family_effects(color_options[0]))
            assert grain_index == 0
        else:
            seen_color_nothing = seen_color_nothing or color_index == 0
            seen_grain_nothing = seen_grain_nothing or grain_index == 0
            seen_both_selected = seen_both_selected or (color_index > 0 and grain_index > 0)

        profile = assemble_channel_profile(channel_id)

        assert profile.effects == tuple(expected)
        assert profile == build_profile(
            f"channel/{channel_id}",
            tuple(expected),
            with_resolution_class=True,
        )

    assert seen_color_nothing
    assert seen_grain_nothing
    assert seen_both_selected


def test_fallback_uses_first_option_of_first_non_empty_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An all-nothing draw falls back to the first approved option deterministically."""
    monkeypatch.setattr(
        channel_profiles,
        "SLOT_OPTIONS",
        _slots(color=(), grain=("family/grain",)),
    )
    grain_id = _find_channel_id(lambda channel_id: _index(channel_id, "grain", 2) == 0)

    grain_profile = assemble_channel_profile(grain_id)

    assert grain_profile.effects == _family_effects("family/grain")
    assert grain_profile == assemble_channel_profile(grain_id)

    monkeypatch.setattr(
        channel_profiles,
        "SLOT_OPTIONS",
        _slots(color=("family/color",), grain=("family/grain",)),
    )
    both_id = _find_channel_id(
        lambda channel_id: (
            _index(channel_id, "color", 2) == 0 and _index(channel_id, "grain", 2) == 0
        )
    )

    both_profile = assemble_channel_profile(both_id)

    assert both_profile.effects == _family_effects("family/color")
    assert both_profile == assemble_channel_profile(both_id)


@pytest.mark.parametrize(
    "channel_id",
    ["", "bad/id", "bad id", "плохой", "..", "a..b", "x" * 128],
)
def test_invalid_channel_ids_are_rejected(channel_id: str) -> None:
    """Empty, slashed, non-ASCII, parent and overlength ids are invalid_job."""
    with pytest.raises(EngineError) as excinfo:
        assemble_channel_profile(channel_id)

    assert excinfo.value.code == "invalid_job"
    assert excinfo.value.message


def test_resolve_invalid_channel_id_never_falls_back_to_generation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid channel ids fail validation and never reach generate_profile."""
    monkeypatch.setattr(
        "video_uniq_engine.render.profiles.generate_profile",
        lambda *_args, **_kwargs: pytest.fail("generate_profile must not run"),
    )

    for profile_id in ("channel/", "channel/bad id", "channel/a/b", "channel/.."):
        with pytest.raises(EngineError) as excinfo:
            resolve_profile(profile_id)
        assert excinfo.value.code == "invalid_job"

    assert resolve_profile("channel/ch-2").id == "channel/ch-2"


def test_bad_slot_options_fail_as_invalid_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing, candidate or malformed slot configuration is never skipped."""
    monkeypatch.setitem(channel_profiles.SLOT_OPTIONS, "color", ("family/missing",))
    with pytest.raises(EngineError) as missing:
        assemble_channel_profile("ch-2")
    assert missing.value.code == "invalid_job"
    assert "family/missing" in missing.value.message

    candidate = build_family("family/candidate", status="candidate", evidence="")
    monkeypatch.setattr(channel_profiles, "FAMILIES", (*FAMILIES, candidate))
    monkeypatch.setitem(channel_profiles.SLOT_OPTIONS, "color", ("family/candidate",))
    with pytest.raises(EngineError) as unapproved:
        assemble_channel_profile("ch-2")
    assert unapproved.value.code == "invalid_job"
    assert "family/candidate" in unapproved.value.message

    monkeypatch.setitem(channel_profiles.SLOT_OPTIONS, "color", ("family/color",))
    monkeypatch.setattr(channel_profiles, "SLOT_OPTIONS", {"color": ("family/color",)})
    with pytest.raises(EngineError) as incomplete:
        assemble_channel_profile("ch-2")
    assert incomplete.value.code == "invalid_job"


def test_empty_slots_are_nothing_until_an_option_is_added(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Empty slots contribute nothing; adding an approved option changes deterministically."""
    monkeypatch.setattr(channel_profiles, "SLOT_OPTIONS", _slots(grain=("family/grain",)))
    baseline = assemble_channel_profile("ch-2")
    assert {effect.name for effect in baseline.effects}.isdisjoint(
        {"overlay", "segment_speed", "speed", "frame_repeat"}
    )

    segment = build_family("family/segment", effects=segment_family_effects())
    monkeypatch.setattr(channel_profiles, "FAMILIES", (*FAMILIES, segment))
    monkeypatch.setitem(
        channel_profiles.SLOT_OPTIONS,
        "segment_speed",
        ("family/segment",),
    )
    selected_id = _find_channel_id(lambda channel_id: _index(channel_id, "segment_speed", 2) == 1)

    changed = assemble_channel_profile(selected_id)

    assert changed == assemble_channel_profile(selected_id)
    assert "segment_speed" in [effect.name for effect in changed.effects]


def test_existing_solo_options_are_selectable_from_their_slots() -> None:
    """Existing v0.2.0/v0.3.0 solo options can be selected by their slot hashes."""
    color_grade_id = _find_channel_id(lambda channel_id: _index(channel_id, "color", 3) == 2)
    color_profile = assemble_channel_profile(color_grade_id)
    color_names = {effect.name for effect in color_profile.effects}
    assert {"contrast", "gamma"} <= color_names
    assert "hue_shift" not in color_names

    audio_rate_id = _find_channel_id(
        lambda channel_id: _index(channel_id, "audio", len(SLOT_OPTIONS["audio"]) + 1) == 2
    )
    audio_rate_profile = assemble_channel_profile(audio_rate_id)
    assert "audio_rate" in {effect.name for effect in audio_rate_profile.effects}

    midrange_id = _find_channel_id(
        lambda channel_id: _index(channel_id, "audio", len(SLOT_OPTIONS["audio"]) + 1) == 3
    )
    midrange_profile = assemble_channel_profile(midrange_id)
    midrange_names = {effect.name for effect in midrange_profile.effects}
    assert {"audio_midrange", "audio_echo"} <= midrange_names


def test_v050_options_are_selectable_from_their_slots() -> None:
    """New v0.5.0 audio and microgeometry options stay inside approved bounds."""
    modulation_id = _find_channel_id(
        lambda channel_id: _index(channel_id, "audio", len(SLOT_OPTIONS["audio"]) + 1) == 4
    )
    modulation = next(
        effect
        for effect in assemble_channel_profile(modulation_id).effects
        if effect.name == "audio_modulation"
    )
    assert modulation.params["audio_modulation_depth_max"] <= 0.2

    quiet_bed_id = _find_channel_id(
        lambda channel_id: _index(channel_id, "audio", len(SLOT_OPTIONS["audio"]) + 1) == 5
    )
    quiet_bed = next(
        effect
        for effect in assemble_channel_profile(quiet_bed_id).effects
        if effect.name == "audio_quiet_bed"
    )
    assert quiet_bed.params["audio_quiet_bed_level_max"] <= 0.25

    overlay_id = _find_channel_id(lambda channel_id: _index(channel_id, "overlay", 3) == 1)
    overlay_profile = assemble_channel_profile(overlay_id)
    overlay = next(effect for effect in overlay_profile.effects if effect.name == "overlay")
    assert overlay.params["overlay_probability_min"] > 0.0

    rotate_id = _find_channel_id(lambda channel_id: _index(channel_id, "microgeometry", 5) == 2)
    rotate_profile = assemble_channel_profile(rotate_id)
    rotate = next(effect for effect in rotate_profile.effects if effect.name == "rotate")
    assert rotate.params["rotate_max"] <= 4.0

    wobble_id = _find_channel_id(lambda channel_id: _index(channel_id, "microgeometry", 5) == 3)
    wobble_profile = assemble_channel_profile(wobble_id)
    wobble = next(effect for effect in wobble_profile.effects if effect.name == "rotation_wobble")
    assert wobble.params["rotation_wobble_depth_max"] <= 2.0

    cascade_id = _find_channel_id(lambda channel_id: _index(channel_id, "microgeometry", 5) == 4)
    cascade = assemble_channel_profile(cascade_id)
    cascade_names = {effect.name for effect in cascade.effects}
    assert {"dct_perturb", "curves", "pip_composite", "brightness"} <= cascade_names
    brightness = next(effect for effect in cascade.effects if effect.name == "brightness")
    assert brightness.params["brightness_max"] <= 1.18

    pip_id = _find_channel_id(lambda channel_id: _index(channel_id, "overlay", 3) == 2)
    pip_profile = assemble_channel_profile(pip_id)
    assert "overlay" not in {effect.name for effect in pip_profile.effects}
    pip = next(effect for effect in pip_profile.effects if effect.name == "pip_composite")
    assert pip.params["pip_composite_mode"] == "self_blur"
    assert pip.params["pip_require_asset"] is False


def test_v060_audio_options_are_selectable_from_their_slots() -> None:
    """New v0.6.0 audio options keep their approved strong upper bounds."""
    count = len(SLOT_OPTIONS["audio"]) + 1
    expected = {
        6: ("audio_chorus", "audio_chorus_depth_max", 0.6),
        7: ("audio_flanger", "audio_flanger_feedback_max", 0.5),
        8: ("audio_compression", "audio_compression_ratio_max", 5.0),
    }
    for option_index, (effect_name, bound_key, bound) in expected.items():
        channel_id = _find_channel_id(
            lambda candidate, index=option_index: _index(candidate, "audio", count) == index
        )
        effects = assemble_channel_profile(channel_id).effects
        effect = next(effect for effect in effects if effect.name == effect_name)
        assert effect.params[bound_key] <= bound

    joint_id = _find_channel_id(lambda candidate: _index(candidate, "audio", count) == 9)
    joint_effects = assemble_channel_profile(joint_id).effects
    joint_names = {effect.name for effect in joint_effects}
    assert {"audio_modulation", "audio_quiet_bed"} <= joint_names
    bed = next(effect for effect in joint_effects if effect.name == "audio_quiet_bed")
    assert bed.params["audio_quiet_bed_level_max"] <= 0.25


def test_cascade_with_color_and_grain_plans_prepass_first() -> None:
    """Cascade plus earlier slots keep the pre-pass first and plan cleanly."""
    channel_id = _find_channel_id(
        lambda candidate: (
            _index(candidate, "microgeometry", 5) == 4
            and _index(candidate, "color", 3) in (1, 2)
            and _index(candidate, "grain", 2) == 1
            and _index(candidate, "overlay", 3) == 0
        )
    )

    profile = assemble_channel_profile(channel_id)
    names = [effect.name for effect in profile.effects]

    assert names[0] == "dct_perturb"
    assert {"noise_grain", "hue_shift"} & set(names)

    plan = plan_profile(_media(), profile, 42, "7.0.2")
    assert plan.effects[0].name == "dct_perturb"


def test_cascade_with_segment_speed_plans_segment_map_before_ghosting() -> None:
    """Cascade plus segment_speed keeps the map before duration-changing stages."""
    channel_id = _find_channel_id(
        lambda candidate: (
            _index(candidate, "microgeometry", 5) == 4
            and _index(candidate, "segment_speed", 2) == 1
            and _index(candidate, "frame_repeat", 2) == 1
            and _index(candidate, "overlay", 3) == 0
        )
    )

    profile = assemble_channel_profile(channel_id)
    names = [effect.name for effect in profile.effects]

    assert names[0] == "dct_perturb"
    assert names.index("segment_speed") < names.index("frame_ghosting")

    plan = plan_profile(_media(), profile, 42, "7.0.2")
    planned = [entry.name for entry in plan.effects]

    assert planned[0] == "dct_perturb"
    assert planned.index("segment_speed") < planned.index("frame_ghosting")
    assert planned.index("segment_speed") < planned.index("frame_repeat")


def test_prepass_and_segment_speed_split_the_class_frame_once() -> None:
    """A pre-pass without a filter graph still leaves one split for segment speed."""
    from video_uniq_engine.effects import compose_filter

    profile = assemble_channel_profile("chan-19")
    plan = plan_profile(_media(), profile, 42, "8.0.0")
    graph = compose_filter(plan.plans, has_audio=True)

    assert [effect.name for effect in profile.effects[:2]] == ["dct_perturb", "segment_speed"]
    assert plan.prepass_dct is not None
    assert plan.plans[0].filter_complex is not None
    assert plan.plans[1].filter_complex is None
    assert graph.count("[vstage0]split=") == 1
    assert graph.index("[vstage0]split=") < graph.index("trim=start=")


def test_cross_slot_temporal_and_audio_combinations_plan_segment_speed_first() -> None:
    """segment_speed pairs with audio_rate and speed+frame_repeat in slot order."""
    channel_id = _find_channel_id(
        lambda candidate: (
            _index(candidate, "overlay", 3) == 0
            and _index(candidate, "audio", len(SLOT_OPTIONS["audio"]) + 1) in (2, 3)
            and _index(candidate, "segment_speed", 2) == 1
            and _index(candidate, "speed", 2) == 1
            and _index(candidate, "frame_repeat", 2) == 1
        )
    )

    profile = assemble_channel_profile(channel_id)
    names = [effect.name for effect in profile.effects]

    assert "segment_speed" in names
    assert "speed" in names
    assert "frame_repeat" in names
    assert {"audio_rate", "audio_midrange"} & set(names)
    assert names.index("segment_speed") < names.index("speed")
    assert names.index("segment_speed") < names.index("frame_repeat")

    plan = plan_profile(_media(), profile, 42, "7.0.2")
    planned = [entry.name for entry in plan.effects]

    assert planned.index("segment_speed") < planned.index("speed")
    assert planned.index("segment_speed") < planned.index("frame_repeat")


@pytest.mark.parametrize(
    "names",
    [
        ("segment_speed", "speed", "frame_repeat"),
        ("segment_speed", "frame_repeat"),
    ],
)
def test_temporal_profile_combinations_plan_with_segment_speed_first(
    names: tuple[str, ...],
) -> None:
    """Temporal slot combinations plan in order with segment_speed first."""
    effects = tuple(ProfileEffect(name=name, params={}) for name in names)
    profile = build_profile("channel/temporal", effects)

    for seed in (42, 43):
        plan = plan_profile(_media(), profile, seed, "7.0.2")

        assert [entry.name for entry in plan.effects] == list(names)
        assert len(plan.plans) == 2


def test_channel_profile_request_seed_result_and_audio_video_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Channel requests derive per-copy seeds and keep the profile id out of FFmpeg."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    source_sha256 = hashlib.sha256(b"source bytes").hexdigest()
    install_success_mocks(monkeypatch, source)
    captured: list[list[str]] = []

    def capture_ffmpeg(
        args: list[str],
        *,
        timeout: float | None = None,
    ) -> object:
        del timeout
        captured.append(list(args))
        Path(args[-1]).write_bytes(b"rendered bytes")
        return completed_process()

    monkeypatch.setattr(ffmpeg_cmd, "run_ffmpeg", capture_ffmpeg)
    profile = assemble_channel_profile("ch-3")
    payloads: dict[tuple[int, str], dict[str, object]] = {}
    for copy_index, stem in ((0, "copy0-a"), (0, "copy0-b"), (1, "copy1"), (2, "copy2")):
        render_request = request(
            tmp_path,
            source,
            "channel/ch-3",
            copy_index=copy_index,
            attempt=0,
            stem=stem,
        )
        assert service.run_render_request(render_request) == 0
        payload = read_result(render_request.result)
        payloads[(copy_index, stem)] = payload

        assert payload["status"] == "completed"
        assert payload["profile"] == "channel/ch-3"
        assert payload["recipe_version"] == profile.recipe_version
        assert payload["copy_index"] == copy_index
        assert payload["attempt"] == 0
        assert payload["seed"] == derive_seed(
            source_sha256,
            profile.id,
            profile.recipe_version,
            copy_index,
            0,
        )
        repeat = shlex.split(str(payload["repeat_command"]))
        assert repeat[repeat.index("--profile") + 1] == "channel/ch-3"
        assert repeat[repeat.index("--copy-index") + 1] == str(copy_index)

    assert payloads[(0, "copy0-a")]["seed"] == payloads[(0, "copy0-b")]["seed"]
    assert payloads[(0, "copy0-a")]["filter_complex"] == payloads[(0, "copy0-b")]["filter_complex"]
    seeds = [
        payloads[(0, "copy0-a")]["seed"],
        payloads[(1, "copy1")]["seed"],
        payloads[(2, "copy2")]["seed"],
    ]
    assert len(set(seeds)) == 3

    assert captured
    for args in captured:
        assert "channel/ch-3" not in " ".join(args)
        assert args[args.index("-map_metadata") + 1] == "-1"
        assert args[args.index("-map_metadata:s") + 1] == "-1"
        assert args[args.index("-map_chapters") + 1] == "-1"
        assert args[args.index("-metadata:s:v:0") + 1] == "rotate=0"
        assert args[args.index("-fflags") + 1] == "+bitexact"
        assert args[args.index("-flags:v") + 1] == "+bitexact"
        assert args[args.index("-flags:a") + 1] == "+bitexact"
        assert [arg for arg in args if arg.startswith("-metadata")] == ["-metadata:s:v:0"]


def test_per_copy_seed_changes_with_channel_source_and_copy_index() -> None:
    """The channel seed tuple stays stable per copy and differs across channels/sources."""
    left = assemble_channel_profile("ch-2")
    right = assemble_channel_profile("ch-3")
    source_a = "a" * 64
    source_b = "b" * 64
    base = derive_seed(source_a, left.id, left.recipe_version, 0, 0)

    assert derive_seed(source_a, left.id, left.recipe_version, 0, 0) == base
    seeds = [
        derive_seed(source_a, left.id, left.recipe_version, copy_index, 0)
        for copy_index in range(3)
    ]
    assert len(set(seeds)) == 3

    assert derive_seed(source_b, left.id, left.recipe_version, 0, 0) != base
    assert derive_seed(source_a, right.id, right.recipe_version, 0, 0) != base


def test_channel_profile_dry_run_prints_internal_id_and_repeat(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Dry-run emits the internal channel profile id and a replay command."""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"source bytes")
    install_success_mocks(monkeypatch, source)
    render_request = request(
        tmp_path,
        source,
        "channel/ch-3",
        copy_index=2,
        attempt=0,
    )

    assert dry_run.run_dry_run(render_request) == 0
    payload = json.loads(capsys.readouterr().out)
    profile = resolve_profile("channel/ch-3")

    assert payload["profile"] == "channel/ch-3"
    assert payload["recipe_version"] == profile.recipe_version
    assert payload["seed"] == derive_seed(
        hashlib.sha256(b"source bytes").hexdigest(),
        profile.id,
        profile.recipe_version,
        2,
        0,
    )
    assert payload["repeat_command"] == shlex.join(
        [
            "video-uniq-engine",
            "render",
            "--seed",
            str(payload["seed"]),
            "--input",
            str(source),
            "--output",
            str(render_request.output),
            "--profile",
            "channel/ch-3",
            "--copy-index",
            "2",
            "--attempt",
            "0",
            "--result",
            str(render_request.result),
        ]
    )


def test_judge_argv_receives_only_original_and_candidate_paths(tmp_path: Path) -> None:
    """The baseline judge command contains only the two media paths."""
    original = tmp_path / "original.mp4"
    candidate = tmp_path / "candidate.mp4"

    argv = _build_judge_argv(["content-id"], original, candidate)

    assert argv == [
        "content-id",
        "judge",
        "--original",
        str(original.resolve()),
        "--candidate",
        str(candidate.resolve()),
        "--json",
    ]
    assert "channel/ch-2" not in argv


def test_channel_profile_is_deterministic_across_independent_rebuilds() -> None:
    """Rebuilding from the fixed table reproduces identical effects and ranges."""
    first = assemble_channel_profile("stable-channel")
    second = build_profile(
        first.id,
        first.effects,
        with_resolution_class=True,
    )

    assert first == second
    assert first.resolution_class == second.resolution_class
    assert first.target_geometry == second.target_geometry


def test_channel_classes_match_goldens_and_are_identical_for_every_copy() -> None:
    """A channel keeps one golden class and target frame across all copies."""
    from tests.fixtures.resolution_classes import CHANNEL_RESOLUTION_CLASS_GOLDENS

    from video_uniq_engine.render.resolution_class import (
        RESOLUTION_CLASS_VERSION,
        map_profile_resolution_class,
    )

    for channel_id, expected in CHANNEL_RESOLUTION_CLASS_GOLDENS.items():
        profile = assemble_channel_profile(channel_id)
        resolution_class = map_profile_resolution_class(f"channel/{channel_id}")

        assert profile.resolution_class == expected == resolution_class.id
        assert profile.resolution_class_version == RESOLUTION_CLASS_VERSION
        assert profile.target_geometry is not None
        assert (profile.target_geometry.width, profile.target_geometry.height) == (
            resolution_class.width,
            resolution_class.height,
        )
        for _ in range(3):
            repeat = assemble_channel_profile(channel_id)
            assert repeat.resolution_class == profile.resolution_class
            assert repeat.target_geometry == profile.target_geometry
            assert repeat.recipe_version == profile.recipe_version


def test_channel_plan_starts_with_the_class_cover_and_crop_stage() -> None:
    """An assembled channel plans the class normalization before its effects."""
    profile = assemble_channel_profile("ch-3")
    target = profile.target_geometry
    assert target is not None

    plan = plan_profile(_media(), profile, 42, "8.0.0")
    prefix_graph = plan.plans[0].filter_complex or ""

    assert plan.plans[0].geometry == target
    assert plan.qc_profile.expected_geometry == target
    assert f"scale={target.width}:{target.height}:force_original_aspect_ratio=increase" in (
        prefix_graph
    )
    assert f"crop={target.width}:{target.height}" in prefix_graph
    assert "pad=" not in prefix_graph
