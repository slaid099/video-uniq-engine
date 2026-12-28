# Audio-video combo probe v0.4.0

- Split: `tune`
- Judge version: `2026-12-21.1`
- Copies: 1
- Tune videos: 8
- Cases: 4
- Comparisons: 32
- Passed: 0
- Failed: 32
- Audio candidate: `probe-audio-replace-strong` (strength 1.0, probability 1.0, channel skip 0.0)
- Approved video bounds: rotate 4.0 deg, rotation_wobble 2.0 deg, SELF-BLUR 0.85/1.10-1.30/30-50
- Both fingerprints broken: 0/32

## Cases

| case | kind | comparisons | passed | failed | video_broken | audio_broken | both_broken |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `combo-v040-audio-solo` | solo_audio | 8 | 0 | 8 | 0 | 7 | 0 |
| `combo-v040-audio-rotate-wobble` | combo | 8 | 0 | 8 | 0 | 5 | 0 |
| `combo-v040-audio-self-blur` | combo | 8 | 0 | 8 | 0 | 2 | 0 |
| `combo-v040-audio-all-video` | combo | 8 | 0 | 8 | 0 | 6 | 0 |

## Matrix

| case | voice/53_02_04 | voice/53_02_05 | voice/53_02_06 | music/009 | music/010 | music/011 | music/022 | music/023 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `combo-v040-audio-solo` | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match |
| `combo-v040-audio-rotate-wobble` | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match |
| `combo-v040-audio-self-blur` | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match |
| `combo-v040-audio-all-video` | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match | fail: video_fingerprint_match |

## Solo audio control

- Case: `combo-v040-audio-solo`
- Comparisons: 8
- Audio broken: 7/8
- Video broken: 0/8
- Both broken: 0/8
- Note: video_fingerprint_match may stay matched at the audio stage and is reported as is.

## Both fingerprints

- Comparisons with both fingerprints broken: 0/32
- `combo-v040-audio-solo`: 0/8
- `combo-v040-audio-rotate-wobble`: 0/8
- `combo-v040-audio-self-blur`: 0/8
- `combo-v040-audio-all-video`: 0/8

## Historical context (past facts, not measured in this report)

These values come from earlier probes and releases. They are not rewritten by this
report and do not feed its counts.

| fact | comparisons/videos | video_fingerprint_match | audio_fingerprint_match | both_broken |
| --- | ---: | ---: | ---: | ---: |
| self-blur alone probe | 3 | 3 | 3 | 0 |
| v0.3.0 held-out | 456 | - | - | 0 |
| v0.3.0 audio_replace solo | 8 | 8 | 3 | 0 |

## Integrity

- Sweep runs: 32
- QC passed: 32
- QC failed: 0
- Sweep failures: 0

## External artifacts

- Corpus: `$CORPUS_DIR`
- Audio assets: `$ASSETS`
- Content-id judge: `$CONTENT_ID_DIR`
- FFmpeg: `$FFMPEG_DIR`
- UV cache: `$UV_CACHE_DIR`

## Rerun commands

```bash
VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.4.0/combo.json --output-dir $OUT/sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/baseline --split tune --copies 1 --renders-dir $OUT/sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
