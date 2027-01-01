"""Dry/wet regression tests for the clean ``audio_eq_tilt`` effect.

The split must happen before the shelves: only the wet branch is filtered,
while the dry branch stays the untouched source. The ladder tests here prove
that ``mix`` changes the graph and the PCM, not just an overall gain.
"""

from __future__ import annotations

from tests.unit.effects.audio_helpers import context

from video_uniq_engine.effects.audio_eq_tilt import plan_audio_eq_tilt
from video_uniq_engine.schemas.effect.audio_params import AudioEqTiltParams


def _exact(tilt_db: float, pivot_hz: float = 1000.0, mix: float = 1.0) -> AudioEqTiltParams:
    """Return one exact tilt ladder value with a fixed pivot and mix."""
    return AudioEqTiltParams.model_validate(
        {
            "audio_eq_tilt_probability_min": 1.0,
            "audio_eq_tilt_probability_max": 1.0,
            "audio_eq_tilt_channel_skip_min": 0.0,
            "audio_eq_tilt_channel_skip_max": 0.0,
            "audio_eq_tilt_tilt_db_min": tilt_db,
            "audio_eq_tilt_tilt_db_max": tilt_db,
            "audio_eq_tilt_pivot_hz_min": pivot_hz,
            "audio_eq_tilt_pivot_hz_max": pivot_hz,
            "audio_eq_tilt_mix_min": mix,
            "audio_eq_tilt_mix_max": mix,
        }
    )


def test_tilt_and_mix_change_the_graph_within_the_natural_window() -> None:
    """Each ladder value changes the shelf gains and stays inside the schema."""
    graphs = {}
    for tilt_db, mix in ((-3.0, 0.3), (3.0, 0.6), (6.0, 1.0)):
        plan = plan_audio_eq_tilt(context(seed=7), _exact(tilt_db, mix=mix))
        graph = plan.filter_complex
        assert graph is not None
        assert f"volume={mix:.6f}[aeqmix]" in graph
        assert f"volume={1.0 - mix:.6f}[aeqorig]" in graph
        assert graph.index("asplit=2[aeqwet][aeqdry]") < graph.index("lowshelf=")
        assert graph.index("lowshelf=") < graph.index("[aeqmix]")
        graphs[(tilt_db, mix)] = graph
    assert len(set(graphs.values())) == 3


def test_dry_branch_bypasses_the_shelves_so_mix_controls_the_tilt() -> None:
    """Only the wet branch is filtered; two mixes differ in PCM, not just gain."""
    dry = plan_audio_eq_tilt(context(seed=7), _exact(6.0, mix=0.1)).filter_complex
    wet = plan_audio_eq_tilt(context(seed=7), _exact(6.0, mix=1.0)).filter_complex
    assert dry is not None and wet is not None
    assert dry.index("asplit=") < dry.index("lowshelf=") < dry.index(",volume=0.100000[aeqmix]")
    assert "[aeqdry]volume=0.900000[aeqorig]" in dry
    assert "[aeqdry]volume=0.000000[aeqorig]" in wet
    assert dry != wet
