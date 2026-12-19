"""Test-only profile and effect fixtures; production code never imports them."""

from __future__ import annotations

from typing import Literal

from video_uniq_engine.effects import EffectContext, EffectDefinition, EffectPlan
from video_uniq_engine.render.profiles import Profile, build_profile
from video_uniq_engine.schemas.common.models import StrictModel
from video_uniq_engine.schemas.job.models import ProfileEffect
from video_uniq_engine.schemas.qc.models import Geometry, QcProfile, QcThresholdOverrides

TEST_EFFECT_NAME = "test/flip"
TEST_PROFILE_ID = "test/profile"


class FlipParams(StrictModel):
    """Parameters of the test-only flip effect."""

    axis: Literal["horizontal", "vertical"] = "horizontal"


def plan_flip(context: EffectContext, params: FlipParams) -> EffectPlan:
    """Plan a duration-preserving flip that composes after another effect."""
    flip = "hflip" if params.axis == "horizontal" else "vflip"
    graph = f"[vin]{flip}[vout]"
    if context.has_audio:
        graph = f"{graph};[ain]anull[aout]"
    geometry = Geometry(width=context.source.width, height=context.source.height)
    return EffectPlan(
        segments=None,
        filter_complex=graph,
        expected_duration=context.input_duration,
        geometry=geometry,
        qc_profile=QcProfile(
            temporal_mapping="identity",
            expected_geometry=geometry,
            audio="preserve",
        ),
    )


# The test-only flip deliberately mirrors the picture, so its explicit
# overrides sit on the schema floors and VMAF is declared inapplicable instead
# of relaxing any guard to zero. The always-on SSIM/PSNR checks still reject a
# corrupted render.
TEST_EFFECT_DEFINITION = EffectDefinition(
    params_model=FlipParams,
    planner=plan_flip,
    qc_thresholds=QcThresholdOverrides(ssim_min=0.25, psnr_min=5.0, vmaf_min=1.0),
    vmaf_applicable=False,
)


def build_test_profile() -> Profile:
    """Build the deterministic ``test/profile`` recipe after its effect is registered."""
    return build_profile(
        TEST_PROFILE_ID,
        (
            ProfileEffect(
                name="segment_speed",
                params={
                    "intensity_min": 0.1,
                    "intensity_max": 0.2,
                    "factor_min": 0.9,
                    "factor_max": 1.1,
                    "distribution": "uniform",
                },
            ),
            ProfileEffect(name=TEST_EFFECT_NAME, params={"axis": "horizontal"}),
        ),
    )
