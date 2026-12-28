# Blind audio probe-v2 v0.4.0

- Split: `tune`
- Judge version: `2026-12-21.1`
- Tune videos: 8
- Cases: 5
- Comparisons: 40
- Passed: 0
- Failed: 40
- Outcome: `needs-decision`
- Candidate rule (audio): audio_candidate is true when at least one tune comparison of the case passed or carries no audio_fingerprint_match failure code
- Candidate rule (both): both_candidate is true when at least one tune comparison of the case passed or carries neither video_fingerprint_match nor audio_fingerprint_match
- Audio candidates: 0
- Both candidates: 0

## Cases

| case | kind | comparisons | passed | failed | video_fingerprint_match | audio_fingerprint_match | audio_candidate | both_candidate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `probe-v2-combo-pitch-rate-bass-treble-loudnorm` | combo | 8 | 0 | 8 | 8 | 8 | false | false |
| `probe-v2-combo-reverb-noise-phaser-swap-widen-loudnorm` | combo | 8 | 0 | 8 | 8 | 8 | false | false |
| `probe-v2-combo-volume-bass-treble-mid-loudnorm` | combo | 8 | 0 | 8 | 8 | 8 | false | false |
| `probe-v2-extreme-high` | extreme | 8 | 0 | 8 | 8 | 8 | false | false |
| `probe-v2-extreme-low` | extreme | 8 | 0 | 8 | 8 | 8 | false | false |

## Matrix

| case | voice/53_02_04 | voice/53_02_05 | voice/53_02_06 | music/009 | music/010 | music/011 | music/022 | music/023 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `probe-v2-combo-pitch-rate-bass-treble-loudnorm` | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match |
| `probe-v2-combo-reverb-noise-phaser-swap-widen-loudnorm` | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match |
| `probe-v2-combo-volume-bass-treble-mid-loudnorm` | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match |
| `probe-v2-extreme-high` | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match |
| `probe-v2-extreme-low` | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match |

## Application

- Forced probability: 1.0
- Forced channel skip: 0.0
- Every gated effect in the probe-v2 cases is forced with probability min=max=1.0 and channel skip min=max=0.0; only engine-side mono/stereo and mutex rules may skip an effect and such skips are recorded below.

| case | effect | outcome |
| --- | --- | --- |
| `probe-v2-combo-pitch-rate-bass-treble-loudnorm` | `audio_pitch` | applied |
| `probe-v2-combo-pitch-rate-bass-treble-loudnorm` | `audio_rate` | applied |
| `probe-v2-combo-pitch-rate-bass-treble-loudnorm` | `audio_bass` | applied |
| `probe-v2-combo-pitch-rate-bass-treble-loudnorm` | `audio_treble` | applied |
| `probe-v2-combo-pitch-rate-bass-treble-loudnorm` | `loudnorm` | applied |
| `probe-v2-combo-reverb-noise-phaser-swap-widen-loudnorm` | `audio_reverb` | applied |
| `probe-v2-combo-reverb-noise-phaser-swap-widen-loudnorm` | `audio_noise` | applied |
| `probe-v2-combo-reverb-noise-phaser-swap-widen-loudnorm` | `audio_phaser` | applied |
| `probe-v2-combo-reverb-noise-phaser-swap-widen-loudnorm` | `audio_stereo_swap` | applied |
| `probe-v2-combo-reverb-noise-phaser-swap-widen-loudnorm` | `audio_stereo_widen` | applied |
| `probe-v2-combo-reverb-noise-phaser-swap-widen-loudnorm` | `loudnorm` | applied |
| `probe-v2-combo-volume-bass-treble-mid-loudnorm` | `audio_volume` | applied |
| `probe-v2-combo-volume-bass-treble-mid-loudnorm` | `audio_bass` | applied |
| `probe-v2-combo-volume-bass-treble-mid-loudnorm` | `audio_treble` | applied |
| `probe-v2-combo-volume-bass-treble-mid-loudnorm` | `audio_midrange` | applied |
| `probe-v2-combo-volume-bass-treble-mid-loudnorm` | `loudnorm` | applied |
| `probe-v2-extreme-high` | `audio_pitch` | applied |
| `probe-v2-extreme-high` | `audio_rate` | applied |
| `probe-v2-extreme-high` | `audio_volume` | applied |
| `probe-v2-extreme-high` | `audio_bass` | applied |
| `probe-v2-extreme-high` | `audio_midrange` | applied |
| `probe-v2-extreme-high` | `audio_treble` | applied |
| `probe-v2-extreme-high` | `audio_reverb` | applied |
| `probe-v2-extreme-high` | `audio_noise` | applied |
| `probe-v2-extreme-high` | `audio_stereo_swap` | applied |
| `probe-v2-extreme-high` | `audio_phaser` | applied |
| `probe-v2-extreme-high` | `audio_stereo_widen` | applied |
| `probe-v2-extreme-high` | `loudnorm` | applied |
| `probe-v2-extreme-high` | `audio_spectral_poison` | applied |
| `probe-v2-extreme-low` | `audio_pitch` | applied |
| `probe-v2-extreme-low` | `audio_rate` | applied |
| `probe-v2-extreme-low` | `audio_volume` | applied |
| `probe-v2-extreme-low` | `audio_bass` | applied |
| `probe-v2-extreme-low` | `audio_midrange` | applied |
| `probe-v2-extreme-low` | `audio_treble` | applied |
| `probe-v2-extreme-low` | `audio_echo` | applied |
| `probe-v2-extreme-low` | `audio_noise` | applied |
| `probe-v2-extreme-low` | `audio_stereo_swap` | applied |
| `probe-v2-extreme-low` | `audio_phaser` | applied |
| `probe-v2-extreme-low` | `audio_stereo_widen` | applied |
| `probe-v2-extreme-low` | `loudnorm` | applied |
| `probe-v2-extreme-low` | `audio_spectral_poison` | applied |

## Skips

| reason | count |
| --- | ---: |
| none | 0 |

## Audible floor

- Case: `probe-v2-extreme-low`
- Effect: `audio_rate`
- Schema value: 0.1
- Used value: 0.15
- audio_volume used: 0.5
- Evidence: audio_rate 0.1 in the full low stack failed audio_level with integrated -70 LUFS on voice/53_02_05 even at audio_volume 1.0 and loudnorm I=-20; audio_rate 0.15 passed QC on 8 of 8 tune clips.

## Bounds

| case | effect | schema value | used value | reason |
| --- | --- | --- | --- | --- |
| `probe-v2-combo-volume-bass-treble-mid-loudnorm` | `loudnorm` | lra 0 | lra 1 | FFmpeg loudnorm accepts LRA in [1, 50]; schema-valid 0 aborts the render |
| `probe-v2-combo-pitch-rate-bass-treble-loudnorm` | `loudnorm` | lra 0 | lra 1 | FFmpeg loudnorm accepts LRA in [1, 50]; schema-valid 0 aborts the render |
| `probe-v2-combo-reverb-noise-phaser-swap-widen-loudnorm` | `loudnorm` | lra 0 | lra 1 | FFmpeg loudnorm accepts LRA in [1, 50]; schema-valid 0 aborts the render |
| `probe-v2-extreme-low` | `audio_rate` | 0.1 | 0.15 | Nearest tested audible rate: 0.1 hit audio_level silence on voice/53_02_05 even at volume 1.0 and loudnorm I=-20; 0.15 passed QC on all 8 tune clips |
| `probe-v2-extreme-low` | `audio_volume` | 0.1 | 0.5 | Audible floor inside the schema while the slow rate extreme stays audible |
| `probe-v2-extreme-low` | `loudnorm` | lra 0 | lra 1 | FFmpeg loudnorm accepts LRA in [1, 50]; schema-valid 0 aborts the render |
| `probe-v2-extreme-high` | `loudnorm` | i 0 | i -5 | FFmpeg loudnorm accepts I in [-70, -5]; schema-valid 0 aborts the render |
| `probe-v2-extreme-high` | `loudnorm` | tp 0 | tp -1 | tp 0 tripped the QC audio peak limit; -1 stays inside the schema |

## External

| key | placeholder |
| --- | --- |
| corpus_dir | `$CORPUS_DIR` |
| assets_dir | `$ASSETS` |
| content_id_dir | `$CONTENT_ID_DIR` |
| ffmpeg_dir | `$FFMPEG_DIR` |
| uv_cache_dir | `$UV_CACHE_DIR` |
| heavy_lock | `$HEAVY_LOCK` |
| sweep_dir | `$SWEEP_OUT` |
| baseline_dir | `$BASELINE_OUT` |

## Rerun

```bash
VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.4.0/probe-v2.json --output-dir $SWEEP_OUT --split tune --no-contact-sheets
```

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $BASELINE_OUT --split tune --copies 1 --renders-dir $SWEEP_OUT --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
