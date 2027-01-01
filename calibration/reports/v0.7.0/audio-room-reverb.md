# audio_room_reverb — tune probe v0.7.0

Clean audio effect: a short natural small-room tail built from six early
reflections. The wet branch carries reflections only (`aecho` with `in_gain=0`),
so the original track stays at unity and dominant. Decay controls the reflection
gain ladder (`0.7 * decay ^ (k + 1)`) and the spacing (`10 + 25 * decay` ms),
pre-delay moves the first reflection and mix scales the wet path. No external
impulse, no convolution asset, no noise source and no replacement is involved.
Tune split, review clip `voice/53_02_04`.

## Ladder

| label | case id | decay | pre-delay, ms | mix |
|---|---|---:|---:|---:|
| weak | audio-room-reverb-weak | 0.15 | 15.0 | 0.15 |
| medium | audio-room-reverb-medium | 0.35 | 30.0 | 0.28 |
| strong | audio-room-reverb-strong | 0.6 | 45.0 | 0.4 |

Natural ranges: decay `0.1–0.6`, pre-delay `5.0–60.0` ms, mix `0.1–0.4`. Both
gates are fixed open: probability `1.0`, channel skip `0.0`; `enabled=true`.
Every value applies the effect on every tune video and no render reports
`probability_skip` or `channel_skip`.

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
- The video stream digest is identical across weak, medium and strong; the audio
  effect does not change the video stream.
- The original is kept exactly and dominates. The dry branch runs at volume
  `1.0`, `amix` runs with `normalize=0` and the wet branch is reflections only,
  so the room residual against the source is `-35.3` (weak), `-22.4` (medium)
  and `-13.7` dB (strong) while the output RMS `-22.04 / -22.05 / -21.82` dBFS
  stays at the source `-22.02` dBFS.
- Speech stays audible and intelligible: the `250–4000 Hz` band moves by
  `-0.034 / -0.019 / +0.283 dB` and the correlation with the source is `0.99985
  / 0.99710 / 0.97959`.
- The room is real and ordered: the added energy grows from `-35.3` dB at weak
  to `-13.7` dB at strong, so the three values differ from the source and from
  each other.
- The tail never extends the duration: the graph trims with
  `atrim=duration=5.166667`, and the audio duration is 5.167 s on the source and
  on every value.
- No noise is added: no noise source appears in the graph and the
  `7–15.5 kHz` energy changes by `-0.096 / -0.129 / +0.114 dB`.
- Nothing is replaced: the original track stays in place and the wet branch
  holds reflections only; there is no `audio_replace`, no channel swap and no
  second track.
- Three temporary frames were decoded at `0.5 / 1.5 / 2.5 s` for the technical
  check; they are not committed and not sent.
- Source `S = 3,782,355 B`, `M = 50,000,000 B`,
  `L = min(M, 2*S) = 7,564,710 B`.

| label | actual bytes | ratio to S | ratio to L | cap hit | status |
|---|---:|---:|---:|---|---|
| weak | 3,639,444 | 0.962216 | 0.481108 | no | pass |
| medium | 3,640,242 | 0.962427 | 0.481214 | no | pass |
| strong | 3,638,628 | 0.962001 | 0.481000 | no | pass |

All 24 sweep renders stay strictly below their own `L`; the largest output is
`1.049027` times its source and `0.524513` of its limit; no cap hits.

## Album and verdict

- One Telegram album sent, message id `1986`, one batch, three real clips in
  order weak, medium, strong, with a short caption for the ladder, natural
  ranges, the verdict format `ок / перебор / херня` and the upper-bound rule.
- No auto rejections: all three values passed format, size and integrity.
- No verbatim verdict has been received yet; the work order stops here.
- Status: `awaiting_verdict`. `verdicts` stays empty, nothing is accepted or
  rejected, and admission and held-out do not start until the user answers.

## External artifacts and rerun

Sweep and judge artifacts stay outside the repository:
`$OUT/audio-room-reverb-sweep` and `$OUT/audio-room-reverb-baseline`.
Corpus: `$CORPUS_DIR`; content-id: `$CONTENT_ID_DIR`; tools: `$FFMPEG_DIR`,
`$UV_CACHE_DIR`, `$HEAVY_LOCK`.

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.7.0/audio-room-reverb.json --output-dir $OUT/audio-room-reverb-sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/audio-room-reverb-baseline --split tune --copies 1 --renders-dir $OUT/audio-room-reverb-sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
