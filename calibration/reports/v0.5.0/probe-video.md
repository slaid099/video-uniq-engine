# Content ID video probe v0.5.0

- Split: `tune`
- Judge version: `2026-12-21.1`
- Tune videos: 8
- Cases: 30
- Comparisons: 240
- Passed: 0
- Failed: 240
- Skipped: 0
- Video candidates: 8
- Both-fingerprint candidates: 0

## Cases

| case | kind | comparisons | passed | failed | video_fingerprint_match | audio_fingerprint_match | video_broken | both_broken | video_candidate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `probe-video-dct-perturb` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-pixel-perturb` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-frame-blend` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-frame-ghosting` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-micro-cuts` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-time-trim` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-gate-weave` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-camera-jitter` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-zoom-breathing` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-ghost-composite` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-particles` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-edge-detect` | solo | 8 | 0 | 8 | 0 | 8 | 8 | 0 | true |
| `probe-video-unsharp` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-brightness` | solo | 8 | 0 | 8 | 0 | 8 | 8 | 0 | true |
| `probe-video-saturation` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-gamma-rgb` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-hue-saturation` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-curves` | solo | 8 | 0 | 8 | 5 | 8 | 3 | 0 | true |
| `probe-video-colorbalance-shadows` | solo | 8 | 0 | 8 | 7 | 8 | 1 | 0 | true |
| `probe-video-colorbalance-midtones` | solo | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-cascade-dct-pixel-ghost` | cascade | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-cascade-temporal` | cascade | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-cascade-particles-edge` | cascade | 8 | 0 | 8 | 0 | 8 | 8 | 0 | true |
| `probe-video-cascade-color` | cascade | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-cascade-jitter-gate` | cascade | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-cascade-dct-particles-color` | cascade | 8 | 0 | 8 | 7 | 8 | 1 | 0 | true |
| `probe-video-cascade-all-with-approved` | cascade | 8 | 0 | 8 | 2 | 8 | 6 | 0 | true |
| `probe-video-cascade-approved-rotate-selfblur` | cascade | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-cascade-approved-temporal` | cascade | 8 | 0 | 8 | 8 | 8 | 0 | 0 | false |
| `probe-video-cascade-approved-color` | cascade | 8 | 0 | 8 | 0 | 8 | 8 | 0 | true |

## Matrix

| case | `voice/53_02_04` | `voice/53_02_05` | `voice/53_02_06` | `music/009` | `music/010` | `music/011` | `music/022` | `music/023` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `probe-video-dct-perturb` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-pixel-perturb` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-frame-blend` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-frame-ghosting` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-micro-cuts` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-time-trim` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-gate-weave` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-camera-jitter` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-zoom-breathing` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-ghost-composite` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-particles` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-edge-detect` | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match |
| `probe-video-unsharp` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-brightness` | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match |
| `probe-video-saturation` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-gamma-rgb` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-hue-saturation` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-curves` | fail: audio_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match |
| `probe-video-colorbalance-shadows` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-colorbalance-midtones` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-cascade-dct-pixel-ghost` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-cascade-temporal` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-cascade-particles-edge` | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match |
| `probe-video-cascade-color` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-cascade-jitter-gate` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-cascade-dct-particles-color` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-cascade-all-with-approved` | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-cascade-approved-rotate-selfblur` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-cascade-approved-temporal` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-video-cascade-approved-color` | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match | fail: audio_fingerprint_match |

## Candidates

- Video: `probe-video-edge-detect`, `probe-video-brightness`, `probe-video-curves`, `probe-video-colorbalance-shadows`, `probe-video-cascade-particles-edge`, `probe-video-cascade-dct-particles-color`, `probe-video-cascade-all-with-approved`, `probe-video-cascade-approved-color`
- Both fingerprints: none

## Rejections

None: every rendered pair passed the format, size and integrity gates.

## External artifacts

- `content_id_judge_version`: `2026-12-21.1`
- `corpus_dir`: `$CORPUS_DIR`
- `assets_dir`: `$ASSETS`
- `content_id_dir`: `$CONTENT_ID_DIR`
- `ffmpeg_dir`: `$FFMPEG_DIR`
- `uv_cache_dir`: `$UV_CACHE_DIR`
- `heavy_lock`: `$HEAVY_LOCK`
- `sweep_output_dir`: `$OUT_SWEEP`
- `baseline_output_dir`: `$OUT_BASELINE`

## Rerun

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.5.0/probe-video.json --output-dir $OUT_SWEEP --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT_BASELINE --split tune --copies 1 --renders-dir $OUT_SWEEP --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
