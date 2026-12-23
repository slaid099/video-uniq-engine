# v0.2.0 integrity-only evidence (tune split)

Compact evidence record for the v0.2.0 calibration rebuild. It is not an approval record. Heldout split was not used. Media, contact sheets, baseline reports and raw judge output stay in external outputs.

## Baseline (v0.1.0 approval, real content-id judge)

| Fact | Value |
| --- | --- |
| judge_version | 2026-12-21.1 |
| ok | true |
| split | tune |
| profiles | 10 |
| copies | 1 |
| comparisons | 80 |
| passed | 0 |
| failed | 80 |
| unverified | 0 |
| judge_errors | 0 |
| render_errors | 0 |
| qc_passed | 80 |
| qc_failed | 0 |
| failure_codes | audio_fingerprint_match=80, video_fingerprint_match=80 |

Baseline is a measured fact. Every comparison was judged by content-id; similarity thresholds are not part of integrity-only QC.

## Candidate sweeps

| Case file | Runs | Successes | Failures |
| --- | ---: | ---: | ---: |
| candidates.json | 64 | 64 | 0 |
| overlay.json | 16 | 16 | 0 |
| ladders.json | 224 | 224 | 0 |
| overlay-ladders.json | 32 | 32 | 0 |
| control.json | 8 | 8 | 0 |

Cross-slot combinations stay outside the slot families:

| Combination | Status | Runs | Successes | Failures |
| --- | --- | ---: | ---: | ---: |
| candidate-segment-speed-audio-rate | candidate | 8 | 8 | 0 |
| candidate-speed-frame-repeat | candidate | 8 | 8 | 0 |

## Ladders (voice+music)

### ladder-segment-speed (segment_speed, family/segment-speed)

| Value | Runs | Successes | Failures |
| --- | ---: | ---: | ---: |
| factor 0.90 | 8 | 8 | 0 |
| factor 0.95 | 8 | 8 | 0 |
| factor 1.00 | 8 | 8 | 0 |
| factor 1.05 | 8 | 8 | 0 |
| factor 1.10 | 8 | 8 | 0 |

Status: passed; totals 40/40/0.

### ladder-speed (speed, family/speed)

| Value | Runs | Successes | Failures |
| --- | ---: | ---: | ---: |
| speed 0.95 | 8 | 8 | 0 |
| speed 0.975 | 8 | 8 | 0 |
| speed 1 | 8 | 8 | 0 |
| speed 1.025 | 8 | 8 | 0 |
| speed 1.05 | 8 | 8 | 0 |

Status: passed; totals 40/40/0.

### ladder-frame-repeat (frame_repeat, family/frame-repeat)

| Value | Runs | Successes | Failures |
| --- | ---: | ---: | ---: |
| probability 0.10 | 8 | 8 | 0 |
| probability 0.15 | 8 | 8 | 0 |
| probability 0.20 | 8 | 8 | 0 |
| probability 0.25 | 8 | 8 | 0 |

Status: passed; totals 32/32/0.

### ladder-color-grade (color, family/color-grade)

| Value | Runs | Successes | Failures |
| --- | ---: | ---: | ---: |
| contrast/gamma 0.94 | 8 | 8 | 0 |
| contrast/gamma 0.97 | 8 | 8 | 0 |
| contrast/gamma 1.00 | 8 | 8 | 0 |
| contrast/gamma 1.03 | 8 | 8 | 0 |
| contrast/gamma 1.06 | 8 | 8 | 0 |

Status: passed; totals 40/40/0.

### ladder-audio-rate (audio, family/audio-rate)

| Value | Runs | Successes | Failures |
| --- | ---: | ---: | ---: |
| rate 0.97 | 8 | 8 | 0 |
| rate 0.985 | 8 | 8 | 0 |
| rate 1 | 8 | 8 | 0 |
| rate 1.015 | 8 | 8 | 0 |
| rate 1.03 | 8 | 8 | 0 |

Status: passed; totals 40/40/0.

### ladder-audio-midrange-echo (audio, family/audio-midrange-echo)

| Value | Runs | Successes | Failures |
| --- | ---: | ---: | ---: |
| midrange 0.20 / echo 0.15 | 8 | 8 | 0 |
| midrange 0.27 / echo 0.20 | 8 | 8 | 0 |
| midrange 0.33 / echo 0.25 | 8 | 8 | 0 |
| midrange 0.40 / echo 0.30 | 8 | 8 | 0 |

Status: passed; totals 32/32/0.

### ladder-overlay (overlay, family/overlay-min)

| Value | Runs | Successes | Failures |
| --- | ---: | ---: | ---: |
| probability 0.50 | 8 | 8 | 0 |
| probability 0.65 | 8 | 8 | 0 |
| probability 0.80 | 8 | 8 | 0 |
| probability 1.00 | 8 | 8 | 0 |

Status: passed; totals 32/32/0.

## Control max slots

Case: control-max-slots. Effects: contrast, gamma, noise_grain, crop_zoom, segment_speed, speed, frame_repeat, overlay, audio_midrange, audio_echo, encoding.

Runs: 8, successes: 8, failures: 0, overlay applies: 8.

## Rejected / QC integrity

None. Every candidate and ladder value passed integrity QC.

## Overlay decisions

| Case | Runs | Apply | Skip | Skip reasons | Asset |
| --- | ---: | ---: | ---: | --- | --- |
| ladder-overlay-065 | 8 | 7 | 1 | probability_skip=1 | cal-a |
| ladder-overlay-100 | 8 | 8 | 0 | none | cal-a |
| ladder-overlay-050 | 8 | 4 | 4 | probability_skip=4 | cal-a |
| control-max-slots | 8 | 8 | 0 | none | cal-a |
| ladder-overlay-080 | 8 | 5 | 3 | probability_skip=3 | cal-a |
| candidate-overlay-max | 8 | 8 | 0 | none | cal-a |
| candidate-overlay-min | 8 | 5 | 3 | probability_skip=3 | cal-a |

## Range validation and budget

Budget is zero: budget = 0.0; similarity/quality budget removed with integrity-only QC. uniqueness judged by content-id; visual quality by user verdict.

| Case | Runs | Successes | Failures | Bounds |
| --- | ---: | ---: | ---: | --- |
| candidate-segment-speed | 8 | 8 | 0 | factor=0.9..1.1, intensity=0.04..0.08 |
| candidate-speed | 8 | 8 | 0 | speed=0.95..1.05 |
| candidate-frame-repeat | 8 | 8 | 0 | frame_repeat_probability=0.1..0.25 |
| candidate-color-grade | 8 | 8 | 0 | contrast=0.94..1.06, gamma=0.94..1.06 |
| candidate-audio-rate | 8 | 8 | 0 | audio_rate=0.97..1.03 |
| candidate-audio-midrange-echo | 8 | 8 | 0 | audio_echo_decay=0.02..0.05, audio_echo_delay=40..80, audio_echo_probability=0.15..0.3, audio_midrange=-2..2, audio_midrange_probability=0.2..0.4 |
| candidate-segment-speed-audio-rate | 8 | 8 | 0 | audio_rate=0.97..1.03, factor=0.9..1.1, intensity=0.04..0.08 |
| candidate-speed-frame-repeat | 8 | 8 | 0 | frame_repeat_probability=0.1..0.25, speed=0.95..1.05 |
| candidate-overlay-min | 8 | 8 | 0 | overlay_opacity=0.15..0.35, overlay_probability=0.5..0.5, overlay_scale=0.8..1.2 |
| candidate-overlay-max | 8 | 8 | 0 | overlay_opacity=0.15..0.35, overlay_probability=1..1, overlay_scale=0.8..1.2 |

## External artifacts and rerun commands

Contact sheets and renders are external. Placeholders: `$CORPUS_DIR`, `$OUT`, `$ASSETS`, `$FFMPEG_DIR`, `$UV_CACHE_DIR`, `$JUDGE_DIR`.

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/baseline-v0.1.0-tune --approvals calibration/approvals/v0.1.0.json --split tune --copies 1 --judge-cmd "uv run --directory $JUDGE_DIR --no-sync content-id" --timeout 120
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.2.0/candidates.json --output-dir $OUT/sweep-candidates --split tune
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.2.0/overlay.json --output-dir $OUT/sweep-overlay --split tune --overlay-manifest $ASSETS/overlay-manifest.json
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.2.0/ladders.json --output-dir $OUT/sweep-ladders --split tune
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.2.0/overlay-ladders.json --output-dir $OUT/sweep-overlay-ladders --split tune --overlay-manifest $ASSETS/overlay-manifest.json
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.2.0/control.json --output-dir $OUT/sweep-control --split tune --overlay-manifest $ASSETS/overlay-manifest.json
```
