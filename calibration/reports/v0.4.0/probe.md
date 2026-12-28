# Blind audio probe v0.4.0

- Split: `tune`
- Judge version: `2026-12-21.1`
- Tune videos: 8
- Cases: 21
- Comparisons: 168
- Passed: 0
- Failed: 168
- Candidate rule: audio_candidate is true when at least one tune comparison of the case passed or carries no audio_fingerprint_match failure code
- Audio candidates: 3

## Cases

| case | kind | comparisons | passed | failed | video_fingerprint_match | audio_fingerprint_match | candidate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `probe-audio-bass-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-echo-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-midrange-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-noise-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-phaser-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-pitch-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-rate-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-replace-medium` | solo | 8 | 0 | 8 | 8 | 7 | true |
| `probe-audio-replace-strong` | solo | 8 | 0 | 8 | 8 | 5 | true |
| `probe-audio-replace-weak` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-reverb-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-spectral-poison-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-stereo-swap-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-stereo-widen-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-treble-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-audio-volume-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-combo-audio-pitch-rate` | combo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-combo-audio-replace-eq` | combo | 8 | 0 | 8 | 8 | 3 | true |
| `probe-combo-audio-replace-strong` | combo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-combo-audio-spectral-stereo` | combo | 8 | 0 | 8 | 8 | 8 | false |
| `probe-loudnorm-strong` | solo | 8 | 0 | 8 | 8 | 8 | false |

## Candidates

- `probe-audio-replace-medium`
- `probe-audio-replace-strong`
- `probe-combo-audio-replace-eq`

## Matrix

| case | voice/53_02_04 | voice/53_02_05 | voice/53_02_06 | music/009 | music/010 | music/011 | music/022 | music/023 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `probe-audio-bass-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-echo-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-midrange-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-noise-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-phaser-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-pitch-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-rate-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-replace-medium` | fail: video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-replace-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: video_fingerprint_match |
| `probe-audio-replace-weak` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-reverb-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-spectral-poison-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-stereo-swap-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-stereo-widen-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-treble-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-audio-volume-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-combo-audio-pitch-rate` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-combo-audio-replace-eq` | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: video_fingerprint_match |
| `probe-combo-audio-replace-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-combo-audio-spectral-stereo` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |
| `probe-loudnorm-strong` | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match | fail: audio_fingerprint_match, video_fingerprint_match |

## audio_replace application

| case | runs | applied | configured strength | observed strengths | skip reasons |
| --- | ---: | ---: | ---: | --- | --- |
| `probe-audio-replace-weak` | 8 | 8 | 0.4 | 0.4 | none |
| `probe-audio-replace-medium` | 8 | 8 | 0.7 | 0.7 | none |
| `probe-audio-replace-strong` | 8 | 8 | 1.0 | 1.0 | none |

## Skipped effects

| case | reason | count |
| --- | --- | ---: |
| `probe-audio-spectral-poison-strong` | nyquist_exceeded | 1 |
| `probe-combo-audio-spectral-stereo` | nyquist_exceeded | 2 |

## Integrity

- Sweep runs: 168
- QC passed: 168
- QC failed: 0
- Sweep failures: 0

## External artifacts

- Corpus: `$CORPUS_DIR`
- Audio assets: `$ASSETS`
- Content-id judge: `$CONTENT_ID_DIR` version `2026-12-21.1`
- FFmpeg: `$FFMPEG_DIR`
- UV cache: `$UV_CACHE_DIR`

## Rerun commands

```bash
VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.4.0/probe.json --output-dir $OUT/probe --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/probe-baseline --split tune --copies 1 --renders-dir $OUT/probe --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
