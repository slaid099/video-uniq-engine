# audio_quiet_bed — tune probe v0.5.0

## Lever

- Effect: `audio_quiet_bed`, slot `audio`, regular audio stage (not pre-pass).
- Behaviour: the source track stays at mix weight `1.0`; a deterministic synthesized music pad is added below it at `audio_quiet_bed_level` 0.10–0.25. No noise source, no external asset, no replacement track.
- Case file: `calibration/cases/v0.5.0/audio-quiet-bed.json`.
- Review clip: `voice/53_02_04` (1080x1920, 9:16).

## Ladder

| Label | Case | Level | Bed | Seed (review clip) |
| --- | --- | --- | --- | --- |
| weak | audio-quiet-bed-weak | 0.10 | 10.0% | 5604072836024232586 |
| medium | audio-quiet-bed-medium | 0.175 | 17.5% | 3674149366267895459 |
| strong | audio-quiet-bed-strong | 0.25 | 25.0% | 288010977315314486 |

All three cases force `probability=1.0`, `skip=0`, `enabled=true`; the effect applied in 24/24 renders.

## Probe

- Judge version: `2026-12-21.1`.
- Tune videos: 8 (repo manifest), cases: 3, comparisons: 24, copies: 1.
- Result: 0 passed, 24 failed.
- Broken audio fingerprint: 0; broken video fingerprint: 0; both broken: 0.
- Failure codes: `video_fingerprint_match` 24, `audio_fingerprint_match` 24.
- Applied: 24; skipped: 0; render errors: 0; unverified: 0; judge errors: 0.
- The matrix is identical for all 8 videos: each of weak/medium/strong keeps both fingerprints.

The quiet bed leaves the original track dominant by design, so the audio fingerprint stays matched. No case is an audio candidate.

## Precheck, size and album

- Precheck: not run. Reason: `no_candidate`; no album candidate existed.
- Technical sweep gate: 24/24 renders completed, QC integrity 24/24, frame format 1080x1920, audio stream and `audio_level` pass.
- Size gate for the review clip: S 3782355 B, M 50000000 B, L 7564710 B. Actual: weak 3639713 B, medium 3640323 B, strong 3640946 B; all strictly below L and M, no `cap_hit`.
- Across all 24 renders: maximum actual 8030263 B, maximum limit ratio 0.5246, none `cap_hit`.
- Album: not sent (`sent=false`, no message id, no files). A fake album was not built.
- Verdict: none. No combo, admission or held-out was started.

## Status and next step

- Status: `no_candidate`.
- Auto-rejections: none.
- The audio lever C has no candidate. Per the cycle contract, combo and admission stay closed until another explicitly approved audio lever exists or the user decides the next step.

## External artifacts

- Sweep output: `$OUT/audio-quiet-bed-sweep`.
- Baseline output: `$OUT/audio-quiet-bed-baseline`.
- Corpus: `$CORPUS_DIR`; FFmpeg tools: `$FFMPEG_DIR`; UV cache: `$UV_CACHE_DIR`.
- Media, frames and external reports are not committed.

## Rerun

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.5.0/audio-quiet-bed.json --output-dir $OUT/audio-quiet-bed-sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/audio-quiet-bed-baseline --split tune --copies 1 --renders-dir $OUT/audio-quiet-bed-sweep --judge-cmd "content-id" --timeout 120
```
