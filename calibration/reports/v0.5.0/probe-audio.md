# v0.5.0 audio probe: full cascades

Tune-only blind measurement of five audio cascades (12 effects each) on eight tune clips with the external content-id judge. Only pass/fail and failure codes are recorded in this report.

## Counts

- Cases: 5
- Tune videos: 8
- Comparisons: 40
- Judge version: 2026-12-21.1
- QC runs passed: 40 / 40

## Cascades

| case | passed | failed | audio broken | both broken | audio candidate |
| --- | ---: | ---: | ---: | ---: | --- |
| probe-audio-v050-cascade-echo | 0 | 8 | 0 | 0 | no |
| probe-audio-v050-cascade-reverb | 0 | 8 | 0 | 0 | no |
| probe-audio-v050-cascade-extreme-low | 0 | 8 | 0 | 0 | no |
| probe-audio-v050-cascade-extreme-high | 0 | 8 | 0 | 0 | no |
| probe-audio-v050-cascade-stereo-phaser | 0 | 8 | 0 | 0 | no |

## Totals

- Passed: 0
- Failed: 40
- Skipped comparisons: 0
- video_fingerprint_match: 40
- audio_fingerprint_match: 40
- Audio-broken comparisons: 0
- Both-broken comparisons: 0
- Outcome: no_candidate

## Candidates

Audio candidates: none; this is the honest input for the next step.
Both-broken candidates: none.

## Applied and skipped

- probe-audio-v050-cascade-echo: applied audio_bass x8, audio_echo x8, audio_midrange x8, audio_phaser x8, audio_pitch x8, audio_rate x8, audio_spectral_poison x8, audio_stereo_swap x8, audio_stereo_widen x8, audio_treble x8, audio_volume x8, loudnorm x8; skipped none
- probe-audio-v050-cascade-reverb: applied audio_bass x8, audio_midrange x8, audio_phaser x8, audio_pitch x8, audio_rate x8, audio_reverb x8, audio_spectral_poison x8, audio_stereo_swap x8, audio_stereo_widen x8, audio_treble x8, audio_volume x8, loudnorm x8; skipped none
- probe-audio-v050-cascade-extreme-low: applied audio_bass x8, audio_midrange x8, audio_phaser x8, audio_pitch x8, audio_rate x8, audio_reverb x8, audio_spectral_poison x8, audio_stereo_swap x8, audio_stereo_widen x8, audio_treble x8, audio_volume x8, loudnorm x8; skipped none
- probe-audio-v050-cascade-extreme-high: applied audio_bass x8, audio_midrange x8, audio_phaser x8, audio_pitch x8, audio_rate x8, audio_reverb x8, audio_spectral_poison x8, audio_stereo_swap x8, audio_stereo_widen x8, audio_treble x8, audio_volume x8, loudnorm x8; skipped none
- probe-audio-v050-cascade-stereo-phaser: applied audio_bass x8, audio_echo x8, audio_midrange x8, audio_phaser x8, audio_pitch x8, audio_rate x8, audio_spectral_poison x8, audio_stereo_swap x8, audio_stereo_widen x8, audio_treble x8, audio_volume x8, loudnorm x8; skipped none

## External artifacts and rerun

Sweep output: $OUT_SWEEP; baseline output: $OUT_BASELINE; corpus: $CORPUS_DIR; content-id: $CONTENT_ID_DIR; FFmpeg: $FFMPEG_DIR; uv cache: $UV_CACHE_DIR; heavy lock: $HEAVY_LOCK. Media and external reports are not committed.

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.5.0/probe-audio.json --output-dir $OUT_SWEEP --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT_BASELINE --split tune --copies 1 --renders-dir $OUT_SWEEP --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
