# v0.5.0 audio album

Work order: `audio-album`. Split: `tune` (8 videos). Review clip: `voice/53_02_04`.
Case file: `calibration/cases/v0.5.0/audio-album.json`.

## Lever

`calibration/reports/v0.5.0/probe-audio.json` has no `audio_candidate`: all five
probe cascades x 8 tune videos carry `audio_fingerprint_match` and
`video_fingerprint_match` (0/40 comparisons without an audio match). Per R14 the
album therefore uses the clean `audio_time_warp` effect from `audio-clean-effect`
(slot `audio`), with `audio_time_warp_strength` as the ladder parameter.

Fixed parameters for all three values: `audio_time_warp_enabled=true`,
`audio_time_warp_probability_min=audio_time_warp_probability_max=1.0`.

| Label  | Case id                               | Strength | Window, s | Segments | Swaps  |
| ------ | ------------------------------------- | -------- | --------- | -------- | ------ |
| weak   | `album-audio-audio_time_warp-weak`    | 0.25     | 0.425     | 13       | 1..5   |
| medium | `album-audio-audio_time_warp-medium`  | 0.50     | 0.350     | 15       | 3..6   |
| strong | `album-audio-audio_time_warp-strong`  | 0.80     | 0.260     | 20       | 7..10  |

All 24 renders applied the effect (no probability/channel skips); sweep
`ok=true`, failures 0, QC 24/24.

## Tune measure

Judge `2026-12-21.1`. One baseline round with `--split tune --copies 1`:
24 comparisons, `ok=true`, `unverified=0`, `judge_errors=0`, `render_errors=0`.
Result: passed 0, failed 24. Failure codes only `video_fingerprint_match` (24)
and `audio_fingerprint_match` (24); `audio_broken=0`, `video_broken=0`,
`both_broken=0`.

Every value still matched the audio fingerprint on all 8 tune videos, so the
lever has no audio candidate under R15.

## Precheck of `voice/53_02_04`

| Label  | Format    | FPS | Duration, s | Audio                    | QC      | Bytes   | Limit   |
| ------ | --------- | --- | ----------- | ------------------------ | ------- | ------- | ------- |
| weak   | 1080x1920 | 24  | 5.167       | aac 32000 Hz, 2ch stereo | passed  | 3640720 | 7564710 |
| medium | 1080x1920 | 24  | 5.167       | aac 32000 Hz, 2ch stereo | passed  | 3640897 | 7564710 |
| strong | 1080x1920 | 24  | 5.167       | aac 32000 Hz, 2ch stereo | passed  | 3640796 | 7564710 |

Video is unchanged by the lever: the only effect is `audio_time_warp`, the video
chain is `[0:v:0]null[vout]`, and frame size, fps, frame count and duration match
the source contract. Audio is present and not silent (`audio_level` pass;
integrated loudness -18.8 / -18.0 / -17.7). Three technical frames per value were
extracted from the same renders, checked, and removed; none were sent or
committed.

Size gate for the review clip: source `S=3782355` B, `M=50000000` B,
`L=min(M,2*S)=7564710` B. All three files are strictly below `L` and `M`; no
`cap_hit`, no oversize, no unreadable size.

## Album and verdict

Not shown. `album.sent=false`, no message id, no files, no captions, no verdict.
R15 forbids showing a lever without an audio candidate; admission and held-out
did not start. Status: `no_candidate`; the cycle needs a product decision on the
next audio lever.

## External

Judge and corpus live outside the repository: `$CONTENT_ID_DIR`, `$CORPUS_DIR`,
`$FFMPEG_DIR`, `$UV_CACHE_DIR`, `$HEAVY_LOCK`, `$OUT_SWEEP`, `$OUT_BASELINE`,
`$OUT_PRECHECK`. Temporary renders, frames and output directories were removed.
