"""Real FFmpeg segment-speed plus frame-repeat time-map regression."""

from __future__ import annotations

import math
import subprocess
from pathlib import Path

import pytest
from tests.integration.render.wave_helpers import read_result, register_chain, render

from video_uniq_engine.qc import frames, metric_checks, metrics
from video_uniq_engine.schemas.qc.models import QcProfile
from video_uniq_engine.schemas.result.models import Segment

pytestmark = pytest.mark.integration

_SEGMENT_SPEED_PARAMS = {
    "intensity_min": 0.04,
    "intensity_max": 0.08,
    "factor_min": 0.90,
    "factor_max": 1.10,
}


@pytest.fixture(scope="module")
def alternating_source(
    tmp_path_factory: pytest.TempPathFactory,
    ffmpeg_path: str,
) -> Path:
    """A four-second, 30 fps source with clearly alternating luma frames."""
    destination = tmp_path_factory.mktemp("segment-repeat") / "source.mp4"
    subprocess.run(
        [
            ffmpeg_path,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "nullsrc=s=320x240:r=30:d=4",
            "-vf",
            "geq=lum='if(mod(N,2),200,60)':cb=128:cr=128,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "10",
            str(destination),
        ],
        check=True,
        capture_output=True,
    )
    return destination


def test_segment_speed_with_frame_repeat_maps_quantized_pts_and_flicker(
    alternating_source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Quantized FFmpeg PTS map every repeated slot and keep flicker baseline green."""
    profile = register_chain(
        monkeypatch,
        [
            ("segment_speed", _SEGMENT_SPEED_PARAMS),
            (
                "frame_repeat",
                {
                    "frame_repeat_probability_min": 1.0,
                    "frame_repeat_probability_max": 1.0,
                },
            ),
        ],
    )
    output = tmp_path / "combo.mp4"
    result = tmp_path / "combo.json"

    assert render(alternating_source, output, result, profile, seed=0) == 0
    payload = read_result(result)

    assert payload["qc"]["passed"] is True
    qc_profile = QcProfile.model_validate(payload["qc"]["profile"])
    timeline = qc_profile.frame_timelines[0]
    segments = tuple(Segment.model_validate(segment) for segment in payload["segments"])
    assert timeline.grid_time_base is not None
    assert len(segments) > 1
    source_video = metrics.measure_video(alternating_source)
    output_video = metrics.measure_video(output)
    assert source_video.stats.ydif[1] > 100
    assert output_video.stats.ydif[1] > 100
    for slot, pts in enumerate(output_video.stats.pts):
        mapped = frames.map_output_time_to_source(
            pts,
            segments,
            frame_timelines=(timeline,),
            source_fps=30.0,
        )
        block = (slot // timeline.block) * timeline.block + timeline.frame_map[
            slot % timeline.block
        ]
        assert int(math.floor(mapped * 30.0 + 1e-3)) == block
    check = metric_checks.flicker_check(
        output_video,
        source_video.stats,
        qc_profile,
        segments=segments,
        source_fps=30.0,
        output_fps=qc_profile.expected_fps,
    )
    assert check.status == "pass"
