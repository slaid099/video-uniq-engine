# audio_stereo_expand — tune probe v0.7.0

Clean audio effect: the mid component stays at unity and the side component of
the original stereo track is scaled by `1 + width`, so the image gets wider
while the centre and the mono fold-down stay exactly where they were. No noise
source, channel swap, external asset or replacement is involved. Tune split,
review clip `voice/53_02_04`.

## Ladder

| label | case id | width | mix |
|---|---|---:|---:|
| weak | audio-stereo-expand-weak | 0.2 | 0.2 |
| medium | audio-stereo-expand-medium | 0.4 | 0.3 |
| strong | audio-stereo-expand-strong | 0.6 | 0.5 |

Natural ranges: width `0.0–0.6`, mix `0.1–0.5`. Both gates are fixed open:
probability `1.0`, channel skip `0.0`; `enabled=true`. Every value applies the
effect on every tune video. A zero width is an exact identity: the effect emits
no filter at all. Only two-channel stereo sources are widened; a mono source is
recorded as `mono_source` and keeps the source audio untouched.

## Sweep and judge

- Sweep: 24 renders, 24 successes, 0 failures; QC integrity passed on all.
- Judge `2026-12-21.1`: 24 comparisons, 0 passed, 24 failed, 0 unverified,
  0 judge errors, 0 render errors.
- Both fingerprints matched on all 24 comparisons:
  `video_fingerprint_match` 24, `audio_fingerprint_match` 24.
- Audio broken 0, video broken 0, both broken 0, audio candidate false: a
  comparison that kept a fingerprint is not broken, so these counters follow
  `failure_codes` and are not its negation.
- Judge pass is non-blocking for this cycle, so the album was sent.

| video | weak | medium | strong |
|---|---|---|---|
| music/009 | fail | fail | fail |
| music/010 | fail | fail | fail |
| music/011 | fail | fail | fail |
| music/022 | fail | fail | fail |
| music/023 | fail | fail | fail |
| voice/53_02_04 | fail | fail | fail |
| voice/53_02_05 | fail | fail | fail |
| voice/53_02_06 | fail | fail | fail |

## Precheck of the review clip

- Frame `1080x1920` (9:16), fps 24, duration 5.167 s on the source and every
  output; audio stream present, 32000 Hz, 2 channels, stereo layout.
- The video stream digest is identical across weak, medium and strong; the
  audio effect does not change the video stream.
- The wider side is real and ordered. Side RMS against the source runs
  `1.0347` (weak), `1.1134` (medium) and `1.2950` (strong), matching the
  construction `1 + mix * width`; the image differs between values.
- The centre is preserved and dominant. The mid gain is `0.9997 / 0.9998 /
  0.9996`, the mid correlation with the source is at least `0.99999`, and the
  mid RMS `0.0790` is far above the widened side RMS `0.0069` at strong. The
  250–4000 Hz band moves by at most `0.005 dB`, so speech stays audible and
  intelligible.
- The mono fold-down is safe. The mono-sum RMS ratio is `0.9997 / 0.9998 /
  0.9996`; both pan rows sum to one, so `L + R` is preserved and the fold-down
  cannot cancel or turn to mush. The side correlation with the source side is
  `0.9994 / 0.9992 / 0.9992`, so the channels are not swapped.
- No noise is added: no noise source appears in the graph and the
  `7–15.5 kHz` energy changes by `-0.09 / -0.10 / -0.11 dB`. The original track
  is never replaced: the dry branch bypasses the widener at `1-mix`
  (`0.80 / 0.70 / 0.50`) and the wet branch is the same stream.
- Three temporary frames were decoded at `0.5 / 1.5 / 2.5 s` for the technical
  check; they are not committed and not sent.
- Source `S = 3,782,355 B`, `M = 50,000,000 B`,
  `L = min(M, 2*S) = 7,564,710 B`.

| label | actual bytes | ratio to S | ratio to L | cap hit | status |
|---|---:|---:|---:|---|---|
| weak | 3,640,395 | 0.9624 | 0.4812 | no | pass |
| medium | 3,638,797 | 0.9621 | 0.4810 | no | pass |
| strong | 3,641,300 | 0.9627 | 0.4814 | no | pass |

All 24 sweep renders stay strictly below their own `L`; the largest output is
`1.0491` times its source and `0.5245` of its limit; no cap hits.

## Album and verdict

- One Telegram album sent, message id `1983`, one batch, three real clips in
  order weak, medium, strong, with a short caption for the ladder, natural
  ranges, the verdict format `ок / перебор / херня` and the upper-bound rule.
- No auto rejections: all three values passed format, size and integrity.
- No verbatim verdict has been received yet; the work order stops here.
- Status: `awaiting_verdict`. `verdicts` stays empty, nothing is accepted or
  rejected, and the next effect, admission and held-out do not start until the
  user answers.

## External artifacts and rerun

Sweep and judge artifacts stay outside the repository:
`$OUT/audio-stereo-expand-sweep` and `$OUT/audio-stereo-expand-baseline`.
Corpus: `$CORPUS_DIR`; content-id: `$CONTENT_ID_DIR`; tools: `$FFMPEG_DIR`,
`$UV_CACHE_DIR`, `$HEAVY_LOCK`.

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.7.0/audio-stereo-expand.json --output-dir $OUT/audio-stereo-expand-sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/audio-stereo-expand-baseline --split tune --copies 1 --renders-dir $OUT/audio-stereo-expand-sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
