# audio_compression — tune probe v0.6.0

Clean audio effect: the original track is compressed in place by a
deterministic threshold/ratio/attack/release/makeup chain. No noise source,
external asset or replacement is involved. Tune split, review clip
`voice/53_02_04`.

## Ladder

| label | case id | threshold, dB | ratio | makeup, dB | attack, ms | release, ms |
|---|---|---:|---:|---:|---:|---:|
| weak | audio-compression-weak | -12 | 2.0 | 0.5 | 25 | 250 |
| medium | audio-compression-medium | -18 | 3.5 | 2.0 | 10 | 120 |
| strong | audio-compression-strong | -24 | 5.0 | 4.0 | 5 | 60 |

Natural ranges: threshold `-30..-5` dB, ratio `1.5–6.0`, attack `5–50` ms,
release `50–400` ms, makeup `0–6` dB. Both gates are fixed open: probability
`1.0`, channel skip `0.0`; `enabled=true`. Every value applies the effect on
every tune video.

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
- Audio level check passed; the only source track is compressed in place, so
  the original remains audible and dominant. Lag-aligned decoded PCM
  correlation stays at 0.87–0.93 and output RMS stays within 4.6 dB of the
  source. Speech stays audible, no noise or hiss is added, no replacement is
  used.
- Three temporary frames were decoded for the technical check; they are not
  committed or sent.
- Source `S = 3,782,355 B`, `M = 50,000,000 B`,
  `L = min(M, 2*S) = 7,564,710 B`.

| label | actual bytes | ratio to S | ratio to L | cap hit | status |
|---|---:|---:|---:|---|---|
| weak | 3,641,570 | 0.9628 | 0.4814 | no | pass |
| medium | 3,641,252 | 0.9627 | 0.4813 | no | pass |
| strong | 3,640,662 | 0.9625 | 0.4813 | no | pass |

All 24 sweep renders stay strictly below their own `L`; no cap hits. The
largest source ratio is 1.0491 and the largest limit ratio is 0.5246.

## Album and verdict

- One Telegram album sent, message id `1972`, one batch, three real clips in
  order weak, medium, strong, with a short caption for the ladder, natural
  ranges, verdict format `ок / перебор / херня` and the upper-bound rule.
- No auto rejections: all three values passed format, size and integrity.
- Verdict: `Одобряю самый сильный` (verbatim, 2026-12-31, album message `1972`).
- Status: `verdict_received`. The shown strong value is the approved upper
  bound; weaker and equal strong values are allowed.

## External artifacts and rerun

Sweep and judge artifacts stay outside the repository:
`$OUT/audio-compression-sweep` and `$OUT/audio-compression-baseline`. Corpus:
`$CORPUS_DIR`; content-id: `$CONTENT_ID_DIR`; tools: `$FFMPEG_DIR`,
`$UV_CACHE_DIR`, `$HEAVY_LOCK`.

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.6.0/audio-compression.json --output-dir $OUT/audio-compression-sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/audio-compression-baseline --split tune --copies 1 --renders-dir $OUT/audio-compression-sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
