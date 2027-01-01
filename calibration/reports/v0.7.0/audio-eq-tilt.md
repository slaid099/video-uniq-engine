# audio_eq_tilt — tune probe v0.7.0

Clean audio effect: low and high shelves around one pivot reshape the original
timbre in place. No noise source, external asset or replacement is involved.
Tune split, review clip `voice/53_02_04`.

## Ladder

| label | case id | tilt, dB | mix | pivot, Hz |
|---|---|---:|---:|---:|
| weak | audio-eq-tilt-weak | 2.0 | 0.35 | 1000.0 |
| medium | audio-eq-tilt-medium | 4.0 | 0.60 | 1000.0 |
| strong | audio-eq-tilt-strong | 6.0 | 1.00 | 1000.0 |

Natural ranges: tilt `-6.0..+6.0` dB, pivot `200–4000` Hz, mix `0.1–1.0`.
Both gates are fixed open: probability `1.0`, channel skip `0.0`;
`enabled=true`. Every value applies the effect on every tune video. A zero tilt
is an exact identity: the effect emits no filter at all.

## Sweep and judge

- Sweep: 24 renders, 24 successes, 0 failures; QC integrity passed on all.
- Judge `2026-12-21.1`: 24 comparisons, 0 passed, 24 failed, 0 unverified,
  0 judge errors, 0 render errors.
- Both fingerprints matched on all 24 comparisons:
  `video_fingerprint_match` 24, `audio_fingerprint_match` 24.
- Audio broken 0, video broken 0, both broken 0, audio candidate false.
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
- Video frames decode identically across weak, medium and strong; the audio
  effect does not change the video stream.
- The dry branch bypasses the shelves and carries `1-mix` of the source
  (0.65 / 0.40 / 0.00); the filtered wet branch carries the rest. The original
  performance remains audible and dominant, and the source RMS falls by at most
  2.8 dB.
- The high-band minus low-band balance moves from `-33.06` dB (weak) through
  `-31.22` dB (medium) to `-27.32` dB (strong) against `-33.75` dB on the
  source, so the timbre changes in the declared direction and differs between
  values. Two 6 dB profiles that differ only in mix (0.1 vs 1.0) decode to
  different PCM and balance.
- No noise or hiss is added and no replacement is used.
- Three temporary frames were decoded for the technical check; they are not
  committed or sent.
- Source `S = 3,782,355 B`, `M = 50,000,000 B`,
  `L = min(M, 2*S) = 7,564,710 B`.

| label | actual bytes | ratio to S | ratio to L | cap hit | status |
|---|---:|---:|---:|---|---|
| weak | 3,639,721 | 0.9623 | 0.4811 | no | pass |
| medium | 3,638,336 | 0.9619 | 0.4810 | no | pass |
| strong | 3,638,922 | 0.9621 | 0.4810 | no | pass |

All 24 sweep renders stay strictly below their own `L`; no cap hits.

## Album and verdict

- One corrected Telegram album sent, message id `1978`, one batch, three real
  clips in order weak, medium, strong, with a short caption for the ladder,
  natural ranges, verdict format `ок / перебор / херня` and the upper-bound
  rule.
- The first album `1975` was superseded: its graph split the signal after the
  shelves, so every branch was wet and the mix values were not audible. The
  graph now splits before the shelves, only the wet branch is filtered, and the
  probe was re-run from scratch in new external output directories.
- No auto rejections: all three values passed format, size and integrity.
- No verbatim verdict has been received yet; the work order stops here.
- Status: `awaiting_verdict`. The next effect, admission and held-out do not
  start until the user answers.

## External artifacts and rerun

Sweep and judge artifacts stay outside the repository:
`$OUT/audio-eq-tilt-sweep` and `$OUT/audio-eq-tilt-baseline`. Corpus:
`$CORPUS_DIR`; content-id: `$CONTENT_ID_DIR`; tools: `$FFMPEG_DIR`,
`$UV_CACHE_DIR`, `$HEAVY_LOCK`.

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.7.0/audio-eq-tilt.json --output-dir $OUT/audio-eq-tilt-sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/audio-eq-tilt-baseline --split tune --copies 1 --renders-dir $OUT/audio-eq-tilt-sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
