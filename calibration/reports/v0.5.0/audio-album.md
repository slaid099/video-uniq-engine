# v0.5.0 audio album

Work order: `audio-album`. Split: `tune` (8 videos). Review clip: `voice/53_02_04`.
Case file: `calibration/cases/v0.5.0/audio-album.json`.

## Lever

`calibration/reports/v0.5.0/probe-audio.json` has no `audio_candidate`: all five
probe cascades x 8 tune videos carry `audio_fingerprint_match` and
`video_fingerprint_match` (0/40 comparisons without an audio match). R14 keeps the
existing clean `audio_time_warp` effect (slot `audio`) and moves its ladder
parameter to the schema maximum.

| Case id                    | Effect            | Strength | Max  | Probability | Window, s | Segments |
| -------------------------- | ----------------- | -------- | ---- | ----------- | --------- | -------- |
| `album-audio-time-warp-max` | `audio_time_warp` | 1.0      | 1.0  | 1.0         | 0.2       | 26       |

Exactly one case and one shown value. All 8 tune renders applied the effect
(no probability or channel skips); sweep `ok=true`, failures 0, QC 8/8.

## Previous #116 probe

The earlier probe of strengths 0.25 / 0.50 / 0.80 is history, not a candidate:
24 comparisons, passed 0, `audio_broken=0`, `both_broken=0`, no album
(`album.sent=false`), no verdict, status `no_candidate`. It is not mixed with the
strength 1.0 measurement.

## Tune measure

Judge `2026-12-21.1`. One baseline round with `--split tune --copies 1`:
8 comparisons, `ok=true`, `unverified=0`, `judge_errors=0`, `render_errors=0`,
QC 8/8. Result: passed 0, failed 8. Failure codes only
`video_fingerprint_match` (8) and `audio_fingerprint_match` (8);
`audio_broken=0`, `video_broken=0`, `both_broken=0`.

| Video         | Judge  | Codes                                   | Audio broken | Both broken |
| ------------- | ------ | --------------------------------------- | ------------ | ----------- |
| `voice/53_02_04` | failed | video + audio fingerprint match      | no           | no          |
| `voice/53_02_05` | failed | video + audio fingerprint match      | no           | no          |
| `voice/53_02_06` | failed | video + audio fingerprint match      | no           | no          |
| `music/022`      | failed | video + audio fingerprint match      | no           | no          |
| `music/023`      | failed | video + audio fingerprint match      | no           | no          |
| `music/009`      | failed | video + audio fingerprint match      | no           | no          |
| `music/010`      | failed | video + audio fingerprint match      | no           | no          |
| `music/011`      | failed | video + audio fingerprint match      | no           | no          |

Every max-strength render still matched the audio fingerprint, so the lever has
no audio candidate under R15.

## Precheck of `voice/53_02_04`

The review render is 1080x1920 (9:16), 24 fps, 124 frames, 5.166667 s, audio
`aac` 32000 Hz, 2 channels, stereo. Frame size, fps, frame count, duration and
audio stream match the source. The only effect is `audio_time_warp`; the video
chain is the identity `[0:v:0]null[vout]`, so the audio lever adds no video
filter and no compositing. Audio is present and not silent (`audio_level` pass,
integrated loudness -17.7, no clipping). No `audio_replace`, no track
replacement, no noise effect.

Three frames were extracted from the same render for a technical check
(1080x1920), then removed; none were sent or committed. Speech audibility and
intelligibility are the user verdict and were not assessed automatically because
no album was shown.

Size gate: source `S=3782355` B, `M=50000000` B, `L=min(M,2*S)=7564710` B.
Actual `3641390` B, ratio to source 0.962731, ratio to limit 0.481365, strictly
below `L` and `M`; no `cap_hit`, no oversize, no unreadable size.

## Album and verdict

Not shown. `album.sent=false`, no message id, no files, no captions, no verdict.
R15 forbids showing a lever without an audio candidate; admission and held-out
did not start. Status: `no_candidate`; the cycle needs a product decision on the
next audio lever. Auto-rejections: none.

## External

Judge and corpus live outside the repository: `$CONTENT_ID_DIR`, `$CORPUS_DIR`,
`$FFMPEG_DIR`, `$UV_CACHE_DIR`, `$HEAVY_LOCK`, `$OUT_SWEEP`, `$OUT_BASELINE`,
`$OUT_FRAMES`. Temporary renders, frames and output directories were removed.

## Rerun

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 \
  uv run python -m video_uniq_engine.calibration sweep \
  --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR \
  --cases calibration/cases/v0.5.0/audio-album.json --output-dir $OUT_SWEEP \
  --split tune --no-contact-sheets

PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 \
  uv run python -m video_uniq_engine.calibration baseline \
  --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR \
  --output-dir $OUT_BASELINE --split tune --copies 1 --renders-dir $OUT_SWEEP \
  --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
