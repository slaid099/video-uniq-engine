# Combo tune v0.7.0

- Split: `tune`; copies: 1; tune videos: 8; cases: 6; comparisons: 48.
- Judge version: `2026-12-21.1`.
- Passed: 0; failed: 48; both_fingerprints_broken: false.
- Status: `no_pass`.

## Approved bounds

| lever | effect | approved bound | source |
| --- | --- | --- | --- |
| video | `cascade-all-no-edge` + `brightness` | cascade without `edge_detect`; brightness ≤ 1.18; `rotate` ≤ 4.0; `rotation_wobble` ≤ 2.0; SELF-BLUR 0.85/1.10–1.30/30–50 | `calibration/reports/v0.6.0/summary.json` |
| new audio | `audio_chorus` / `audio_flanger` / `audio_compression` | strong values from v0.6.0 | `calibration/reports/v0.6.0/combo-tune.json` |
| B | `audio_modulation` | weak only: depth 0.2, rate 4.0 Hz, echo_decay 0.1, reverb_room 0.15, compression_ratio 2.5 | `calibration/approvals/v0.6.0.json` |
| C | `audio_quiet_bed` | strong mix 25%: `audio_quiet_bed_level` 0.25 | `calibration/approvals/v0.6.0.json` |

## Cases

| case | kind | comparisons | passed | failed | video_broken | audio_broken | both_broken |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `combo-v070-video-all5` | video | 8 | 0 | 8 | 2 | 0 | 0 |
| `combo-v070-video-all5-reordered` | video | 8 | 0 | 8 | 3 | 0 | 0 |
| `combo-v070-audio-all5` | audio | 8 | 0 | 8 | 0 | 0 | 0 |
| `combo-v070-video-new3` | video | 8 | 0 | 8 | 5 | 0 | 0 |
| `combo-v070-video-modulation-quiet-bed` | video | 8 | 0 | 8 | 1 | 0 | 0 |
| `combo-v070-new3-audio` | audio | 8 | 0 | 8 | 0 | 0 | 0 |

## Matrix

Matrix 6×8:

| case | voice/53_02_04 | voice/53_02_05 | voice/53_02_06 | music/009 | music/010 | music/011 | music/022 | music/023 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `combo-v070-video-all5` | failed: audio_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match |
| `combo-v070-video-all5-reordered` | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match |
| `combo-v070-audio-all5` | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match |
| `combo-v070-video-new3` | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match |
| `combo-v070-video-modulation-quiet-bed` | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match |
| `combo-v070-new3-audio` | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match | failed: audio_fingerprint_match, video_fingerprint_match |

## Totals

- Comparisons: 48
- Passed: 0
- Failed: 48
- Skipped: 0
- `video_fingerprint_match`: 37
- `audio_fingerprint_match`: 48
- Video broken: 11
- Audio broken: 0
- Both broken: 0
- Unverified: 0; judge errors: 0; render errors: 0

## Joint application

The audio side never broke: `audio_fingerprint_match` is present in all 48 comparisons, including the joint five-lever cases in standard and reversed order, the audio-only five-lever case and the new three without B/C. Applying `audio_chorus` strong, `audio_flanger` strong, `audio_compression` strong, `audio_modulation` weak and `audio_quiet_bed` 0.25 together therefore does not break the audio fingerprint in this tune round. The order changed the video side only as observed: the standard joint case broke it on 2/8 tune videos, the reversed case on 3/8.

## Size, format and QC

- Format: 1080x1920 (9:16); frame_size pass 48/48.
- Size: S 3782355 B, M 50000000 B, L 7564710 B; maximum actual 10251976 B; all comparisons strictly below L; cap_hit 0.
- QC integrity: 48/48 pass, 0 fail; audio levers applied: {'audio_chorus': 40, 'audio_compression': 40, 'audio_flanger': 40, 'audio_modulation': 32, 'audio_quiet_bed': 32}; audio skip codes: {}.

## Result note

The content-id result is recorded honestly as observed: pass, fail and failure codes only, with no tuning against the judge. The judge pass is not required and does not block admission or release; `both_fingerprints_broken` true or false, `passed=0` and `failed>0` are recorded facts, not a request for a decision and not a blocker.

## External artifacts

- Sweep: `$OUT/sweep`; baseline: `$OUT/baseline`.
- Corpus: `$CORPUS_DIR`; content-id: `$CONTENT_ID_DIR`; FFmpeg: `$FFMPEG_DIR`; UV cache: `$UV_CACHE_DIR`; heavy lock: `$HEAVY_LOCK`.

## Rerun

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.7.0/combo-tune.json --output-dir $OUT/sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/baseline --split tune --copies 1 --renders-dir $OUT/sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
