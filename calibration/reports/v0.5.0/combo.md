# Combo probe v0.5.0

- Split: `tune`; copies: 1; tune videos: 8; cases: 2; comparisons: 16.
- Judge version: `2026-12-21.1`.
- Passed: 0; failed: 16; both_fingerprints_broken: false.
- Status: `no_pass`.

## Approved levers

| lever | effect | approved bound | source |
| --- | --- | --- | --- |
| video | `cascade-all-no-edge` + `brightness` | cascade without `edge_detect`; brightness ≤ 1.18; `rotate` ≤ 4.0; `rotation_wobble` ≤ 2.0; SELF-BLUR 0.85/1.10–1.30/30–50 | `calibration/reports/v0.5.0/video-album.json` |
| B | `audio_modulation` | weak only: depth 0.2, rate 4.0 Hz, echo_decay 0.1, reverb_room 0.15, compression_ratio 2.5 | `calibration/reports/v0.5.0/audio-modulation.json` |
| C | `audio_quiet_bed` | strong mix 25%: `audio_quiet_bed_level` 0.25 | `calibration/reports/v0.5.0/audio-quiet-bed.json` |
| A | `audio_time_warp` | rejected wholly; not used | PR #124 / issue #116 closed |

## Verdicts

- A: «Текущий эффект отклоняю целиком. Давай следующее.» — rejected wholly.
- B: «Одобряю самый слабый.» — only weak is approved; the tune probe ended `no_candidate` and does not block the combo.
- C: «Одобряю самый сильный.» — strong mix 25%, `audio_quiet_bed_level` 0.25.

## Cases

| case | audio lever | comparisons | passed | failed | video_broken | audio_broken | both_broken |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `combo-v050-max` | C | 8 | 0 | 8 | 1 | 0 | 0 |
| `combo-v050-b-weak` | B | 8 | 0 | 8 | 1 | 0 | 0 |

## Matrix

Matrix 2×8:

| case | voice/53_02_04 | voice/53_02_05 | voice/53_02_06 | music/009 | music/010 | music/011 | music/022 | music/023 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `combo-v050-max` | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: audio_fingerprint_match |
| `combo-v050-b-weak` | fail: video_fingerprint_match, audio_fingerprint_match | fail: audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match | fail: video_fingerprint_match, audio_fingerprint_match |

## Totals

- Comparisons: 16
- Passed: 0
- Failed: 16
- `video_fingerprint_match`: 14
- `audio_fingerprint_match`: 16
- Video broken: 2
- Audio broken: 0
- Both broken: 0
- Unverified: 0; judge errors: 0; render errors: 0

## Size, format and QC

- Format: 1080x1920 (9:16); frame_size pass 16/16.
- Size: S 3782355 B, M 50000000 B, L 7564710 B; maximum actual 10146383 B; all comparisons strictly below L; cap_hit 0.
- QC integrity: 16/16 pass, 0 fail; audio levers applied: {'audio_modulation': 8, 'audio_quiet_bed': 8}, skips: {'group_skip': 6}.

## Result note

The content-id result is recorded honestly as observed: pass, fail and failure codes only, with no tuning against the judge. The judge pass is not required and does not block admission or release; `both_fingerprints_broken` true or false, `passed=0` and `failed>0` are recorded facts, not `needs-decision` and not a blocker.

## External artifacts

- Sweep: `$OUT/sweep`; baseline: `$OUT/baseline`.
- Corpus: `$CORPUS_DIR`; content-id: `$CONTENT_ID_DIR`; FFmpeg: `$FFMPEG_DIR`; UV cache: `$UV_CACHE_DIR`; heavy lock: `$HEAVY_LOCK`.

## Rerun

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.5.0/combo.json --output-dir $OUT/sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/baseline --split tune --copies 1 --renders-dir $OUT/sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
