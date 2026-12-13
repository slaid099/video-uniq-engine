"""Unit tests for ``audio_replace`` selection, pre-pass policy and skips."""

from __future__ import annotations

import hashlib
import random
from pathlib import Path

import pytest
from pydantic import ValidationError
from tests.unit.effects.audio_helpers import context

from video_uniq_engine.effects import config as asset_config
from video_uniq_engine.effects.audio_replace import plan_audio_replace, replace_prepass_graph
from video_uniq_engine.exceptions import EngineError
from video_uniq_engine.render.audio_prepass import audio_prepass_args
from video_uniq_engine.schemas.effect.audio_params import AudioReplaceParams
from video_uniq_engine.schemas.media.models import AudioInfo


def _params(**overrides: object) -> AudioReplaceParams:
    """Return replacement parameters forced to apply by default."""
    values: dict[str, object] = {
        "audio_replace_probability_min": 1.0,
        "audio_replace_probability_max": 1.0,
        "audio_replace_channel_skip_min": 0.0,
        "audio_replace_channel_skip_max": 0.0,
    }
    values.update(overrides)
    return AudioReplaceParams.model_validate(values)


def _fake_probe(path: Path) -> AudioInfo:
    """Return a valid audio probe without invoking FFprobe."""
    return AudioInfo(
        path=path,
        duration=1.0,
        sample_rate=44100,
        channels=2,
        channel_layout="stereo",
    )


def _root(tmp_path: Path, names: tuple[str, ...]) -> tuple[Path, Path]:
    """Create an asset root with a top-level ``audio`` directory."""
    root = tmp_path / "assets"
    audio = root / "audio"
    audio.mkdir(parents=True)
    for name in names:
        (audio / name).write_bytes(name.encode())
    return root, audio


def _set_root(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    """Point the engine asset roots at one test directory."""
    monkeypatch.setenv(asset_config.ASSET_ROOTS_ENV, str(root))


def test_probability_and_file_choice_use_the_donor_seeds(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Probability uses ``+1200`` and the file uses the plain job seed."""
    root, audio = _root(tmp_path, ("b.wav", "a.wav"))
    _set_root(monkeypatch, root)
    monkeypatch.setattr(asset_config, "probe_audio", _fake_probe)
    seed = 99
    plan = plan_audio_replace(context(seed=seed), _params())
    prepass = plan.prepass_audio

    assert prepass is not None
    expected = random.Random(seed).choice([audio / "a.wav", audio / "b.wav"])
    assert prepass.asset_path == expected.resolve()
    rng = random.Random(seed + 1200)
    assert prepass.probability == rng.uniform(1.0, 1.0)
    assert prepass.roll == rng.random()
    assert prepass.skip_threshold == rng.uniform(0.0, 0.0)
    assert prepass.skip_roll == rng.random()


def test_manifest_carries_the_asset_digest_and_output_contract(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """The applied entry records the asset, graph and normalized properties."""
    root, audio = _root(tmp_path, ("a.wav",))
    _set_root(monkeypatch, root)
    monkeypatch.setattr(asset_config, "probe_audio", _fake_probe)
    plan = plan_audio_replace(context(), _params())
    entry = plan.applied_effects[0]

    assert plan.provides_audio is True
    assert entry.applied is True
    assert entry.params["asset_id"] == "audio/a.wav"
    assert entry.params["asset_sha256"] == hashlib.sha256(b"a.wav").hexdigest()
    assert entry.params["asset_duration"] == 1.0
    assert entry.params["source_sample_rate"] == 48000
    assert entry.params["output_sample_rate"] == 48000
    assert entry.params["output_channels"] == 2
    assert entry.params["output_channel_layout"] == "stereo"
    assert entry.params["skip_threshold"] == 0.0
    assert 0.0 <= entry.params["skip_roll"] < 1.0
    assert "-stream_loop -1 -map 0:v -map 1:a -c:v copy" in entry.params["graph"]
    assert "-c:a pcm_s16le" in entry.params["graph"]
    assert plan.qc_profile.expected_audio_streams == 1
    assert plan.qc_profile.expected_audio_sample_rate == 48000
    assert plan.qc_profile.expected_audio_channels == 2
    assert plan.prepass_audio is not None
    assert replace_prepass_graph(plan.prepass_audio) == entry.params["graph"]


def test_silent_source_declares_one_new_audio_stream(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A silent source explicitly gains one normalized audio stream."""
    root, _ = _root(tmp_path, ("a.wav",))
    _set_root(monkeypatch, root)
    monkeypatch.setattr(asset_config, "probe_audio", _fake_probe)
    plan = plan_audio_replace(context(has_audio=False), _params())
    prepass = plan.prepass_audio

    assert prepass is not None
    assert prepass.source_sample_rate is None
    assert prepass.output_sample_rate == 48000
    assert prepass.output_channels == 2
    assert plan.qc_profile.expected_audio_streams == 1
    assert plan.qc_profile.expected_audio_sample_rate == 48000
    assert plan.qc_profile.expected_audio_channels == 2


def test_replace_normalizes_to_a_mono_44100_source(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """The pre-pass keeps the source sample rate, channels and layout."""
    root, _ = _root(tmp_path, ("a.wav",))
    _set_root(monkeypatch, root)
    monkeypatch.setattr(asset_config, "probe_audio", _fake_probe)
    plan = plan_audio_replace(
        context(sample_rate=44100, channels=1, layout="mono"),
        _params(),
    )
    prepass = plan.prepass_audio
    assert prepass is not None

    args = audio_prepass_args(Path("/tmp/input.mp4"), Path("/tmp/out.mkv"), prepass)
    assert prepass.output_sample_rate == 44100
    assert prepass.output_channels == 1
    assert prepass.output_channel_layout == "mono"
    assert "aresample=osr=44100:ochl=mono" in args
    assert args[args.index("-ac") + 1] == "1"
    assert args[args.index("-c:a") + 1] == "pcm_s16le"
    assert "-b:a" not in args


def test_probability_skip_never_touches_the_asset_pool() -> None:
    """skip=1 records the donor roll and leaves the source untouched."""
    plan = plan_audio_replace(
        context(seed=5),
        _params(audio_replace_probability_min=0.0, audio_replace_probability_max=0.0),
    )
    entry = plan.applied_effects[0]

    assert plan.prepass_audio is None
    assert plan.provides_audio is False
    assert entry.applied is False
    assert entry.reason == "probability_skip"
    assert entry.params["probability"] == 0.0
    assert 0.0 <= entry.params["roll"] < 1.0


def test_channel_skip_never_touches_the_asset_pool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """skip=1 records the skip draw and does not look for an asset root."""
    monkeypatch.delenv(asset_config.ASSET_ROOTS_ENV, raising=False)
    plan = plan_audio_replace(
        context(seed=5),
        _params(audio_replace_channel_skip_min=1.0, audio_replace_channel_skip_max=1.0),
    )
    entry = plan.applied_effects[0]

    assert plan.prepass_audio is None
    assert plan.provides_audio is False
    assert entry.applied is False
    assert entry.reason == "channel_skip"
    assert entry.params["skip_threshold"] == 1.0
    assert 0.0 <= entry.params["skip_roll"] < 1.0


def test_required_replace_channel_skip_is_not_a_preflight_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A required replacement only demands a pool when it would actually run."""
    monkeypatch.delenv(asset_config.ASSET_ROOTS_ENV, raising=False)
    plan = plan_audio_replace(
        context(seed=5),
        _params(
            audio_replace_required=True,
            audio_replace_channel_skip_min=1.0,
            audio_replace_channel_skip_max=1.0,
        ),
    )

    assert plan.applied_effects[0].reason == "channel_skip"


def test_missing_or_empty_pool_is_an_explicit_skip(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """An absent root or empty directory yields a reason, not a false success."""
    monkeypatch.delenv(asset_config.ASSET_ROOTS_ENV, raising=False)
    no_root = plan_audio_replace(context(), _params())
    assert no_root.applied_effects[0].reason == "asset_root_unavailable"

    root, audio = _root(tmp_path, ())
    _set_root(monkeypatch, root)
    empty = plan_audio_replace(context(), _params())
    assert empty.applied_effects[0].reason == "asset_missing"

    wrong_name = audio / "note.txt"
    wrong_name.write_text("not audio", encoding="utf-8")
    still_empty = plan_audio_replace(context(), _params())
    assert still_empty.applied_effects[0].reason == "asset_missing"
    assert still_empty.prepass_audio is None


def test_required_asset_missing_is_a_preflight_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A required replacement fails planning when no usable pool exists."""
    monkeypatch.delenv(asset_config.ASSET_ROOTS_ENV, raising=False)
    with pytest.raises(EngineError) as excinfo:
        plan_audio_replace(context(), _params(audio_replace_required=True))

    assert excinfo.value.code == "audio_asset_missing"

    root, _ = _root(tmp_path, ("broken.wav",))
    _set_root(monkeypatch, root)

    def broken(path: Path) -> AudioInfo:
        raise EngineError("probe_failed", "broken")

    monkeypatch.setattr(asset_config, "probe_audio", broken)
    with pytest.raises(EngineError) as invalid:
        plan_audio_replace(context(), _params(audio_replace_required=True))
    assert invalid.value.code == "audio_asset_invalid"


def test_broken_audio_without_required_flag_is_a_reason(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A broken candidate is reported as ``asset_invalid`` and never applied."""
    root, _ = _root(tmp_path, ("broken.wav",))
    _set_root(monkeypatch, root)

    def broken(path: Path) -> AudioInfo:
        raise EngineError("probe_failed", "broken")

    monkeypatch.setattr(asset_config, "probe_audio", broken)
    plan = plan_audio_replace(context(), _params())

    assert plan.applied_effects[0].applied is False
    assert plan.applied_effects[0].reason == "asset_invalid"
    assert plan.prepass_audio is None
    assert plan.provides_audio is False


def test_symlink_escape_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A directory symlink that leaves the root is a hard asset error."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "evil.wav").write_bytes(b"evil")
    root = tmp_path / "assets"
    root.mkdir()
    (root / "audio").symlink_to(outside, target_is_directory=True)
    _set_root(monkeypatch, root)

    with pytest.raises(EngineError) as excinfo:
        plan_audio_replace(context(), _params())
    assert excinfo.value.code == "asset_invalid"


@pytest.mark.parametrize(
    "directory",
    ["../audio", "/abs/audio", "audio/../../escape", "audio\\win"],
)
def test_replace_directory_rejects_traversal_and_absolute_paths(directory: str) -> None:
    """The typed parameter rejects every path that is not root-relative."""
    with pytest.raises(ValidationError):
        AudioReplaceParams(audio_replace_dir=directory)


def test_disabled_replace_does_not_draw_or_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``enabled=false`` records a skip before any RNG or asset access."""
    monkeypatch.delenv(asset_config.ASSET_ROOTS_ENV, raising=False)
    plan = plan_audio_replace(
        context(),
        AudioReplaceParams(audio_replace_enabled=False),
    )

    assert plan.prepass_audio is None
    assert plan.provides_audio is False
    assert plan.applied_effects[0].reason == "disabled_by_default"
    assert "probability" not in plan.applied_effects[0].params


def test_two_identical_requests_plan_the_same_prepass(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Repeated planning selects the same file, digest and parameters."""
    root, _ = _root(tmp_path, ("b.wav", "a.wav"))
    _set_root(monkeypatch, root)
    monkeypatch.setattr(asset_config, "probe_audio", _fake_probe)
    first = plan_audio_replace(context(seed=1234), _params())
    second = plan_audio_replace(context(seed=1234), _params())

    assert first.prepass_audio == second.prepass_audio
    assert first.applied_effects == second.applied_effects
    assert first.qc_profile == second.qc_profile
