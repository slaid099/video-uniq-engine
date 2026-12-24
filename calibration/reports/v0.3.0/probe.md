# Blind content-id probe v0.3.0

- Split: `tune`
- Judge version: `2026-12-21.1`
- Tune videos: 8
- Cases: 37
- Comparisons: 296
- Passed: 0
- Failed: 296
- Candidate cases: 12

## Cases

| case | kind | comparisons | passed | failed | video_fingerprint_match | audio_fingerprint_match | candidate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `probe-aspect-ratio-fill` | solo | 8 | 0 | 8 | 0 | 8 | true |
| `probe-audio-noise` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-phaser` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-replace` | solo | 8 | 0 | 8 | 8 | 3 | true |
| `probe-audio-reverb` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-stereo-swap` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-brightness-flicker` | solo | 8 | 0 | 8 | 0 | 8 | true |
| `probe-camera-jitter` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-colorbalance-midtones` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-colorbalance-shadows` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-combo-audio-replace` | combo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-combo-audio-strong` | combo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-combo-color-audio` | combo | 8 | 0 | 8 | 6 | 8 | true |
| `probe-combo-dct-strong` | combo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-combo-geometry` | combo | 8 | 0 | 8 | 0 | 8 | true |
| `probe-combo-jitter` | combo | 8 | 0 | 8 | 0 | 8 | true |
| `probe-combo-particles-cuts` | combo | 8 | 0 | 8 | 0 | 8 | true |
| `probe-combo-trim` | combo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-control-max-slots` | control | 8 | 0 | 8 | 8 | 8 | false |
| `probe-crop` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-curves` | solo | 8 | 0 | 8 | 6 | 8 | true |
| `probe-dct-perturb` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-frame-ghosting` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-gate-weave` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-ghost-composite` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-hue-saturation` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-micro-cuts` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-pad` | solo | 8 | 0 | 8 | 7 | 8 | true |
| `probe-particles` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-pip-composite` | solo | 8 | 0 | 8 | 0 | 8 | true |
| `probe-pixel-perturb` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-random-zoom-jumps` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-rotate` | solo | 8 | 0 | 8 | 4 | 8 | true |
| `probe-rotation-wobble` | solo | 8 | 0 | 8 | 7 | 8 | true |
| `probe-time-trim` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-vignette` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-zoom-breathing` | solo | 8 | 0 | 8 | 8 | 8 | false |

## Control and overlay

- Control case: `probe-control-max-slots`
- Control runs: 8
- Overlay applied runs: 8
- Overlay decision: `apply`
- Overlay asset: `cal-a`
- Overlay manifest sha256: `2510557f4b81af6a812cdc18042759ac1464d4e972f76a3cd2112dc28677e3f7`
- Decisions: {"apply": 8}
- Skip reasons: {}

## External artifacts

- Corpus: `$CORPUS_DIR`
- Overlay assets: `$ASSETS`
- Content-id judge: `$CONTENT_ID_DIR` version `2026-12-21.1`
- FFmpeg: `$FFMPEG_DIR`
- UV cache: `$UV_CACHE_DIR`

## Rerun commands

```bash
VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.3.0/probe.json --output-dir $OUT/probe --split tune
VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.3.0/probe-overlay.json --output-dir $OUT/probe-overlay --split tune --overlay-manifest $ASSETS/overlay-manifest.json
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/probe-baseline --split tune --copies 1 --renders-dir $OUT/probe --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/probe-overlay-baseline --split tune --copies 1 --renders-dir $OUT/probe-overlay --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
