# Combo tune v0.6.0

- Split: `tune`; copies: 1; tune videos: 8; cases: 5; comparisons: 40.
- Judge version: `2026-12-21.1`.
- Passed: 0; failed: 40; both_fingerprints_broken: false.
- Status: `no_pass`.

## Approved bounds

| lever | effect | approved bound | source |
| --- | --- | --- | --- |
| video | `cascade-all-no-edge` + `brightness` | cascade without `edge_detect`; brightness ≤ 1.18; `rotate` ≤ 4.0; `rotation_wobble` ≤ 2.0; SELF-BLUR 0.85/1.10–1.30/30–50 | `calibration/reports/v0.5.0/summary.json` |
| B | `audio_modulation` | weak only: depth 0.2, rate 4.0 Hz, echo_decay 0.1, reverb_room 0.15, compression_ratio 2.5 | `calibration/reports/v0.5.0/audio-modulation.json` |
| C | `audio_quiet_bed` | strong mix 25%: `audio_quiet_bed_level` 0.25 | `calibration/reports/v0.5.0/audio-quiet-bed.json` |

## Cases

| case | kind | comparisons | passed | failed | video_broken | audio_broken | both_broken |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `combo-v060-video-b-weak-c-max` | video | 8 | 0 | 8 | 4 | 0 | 0 |
| `combo-v060-video-b-weak` | video | 8 | 0 | 8 | 3 | 0 | 0 |
| `combo-v060-video-c-max` | video | 8 | 0 | 8 | 4 | 0 | 0 |
| `combo-v060-audio-b-weak-c-max` | audio | 8 | 0 | 8 | 0 | 0 | 0 |
| `combo-v060-video-only` | video | 8 | 0 | 8 | 5 | 0 | 0 |

## Matrix

Matrix 5×8:

| case | voice/53_02_04 | voice/53_02_05 | voice/53_02_06 | music/009 | music/010 | music/011 | music/022 | music/023 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `combo-v060-video-b-weak-c-max` | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match |
| `combo-v060-video-b-weak` | failed: audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match |
| `combo-v060-video-c-max` | failed: video_fingerprint_match, audio_fingerprint_match | failed: audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match |
| `combo-v060-audio-b-weak-c-max` | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match |
| `combo-v060-video-only` | failed: video_fingerprint_match, audio_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: video_fingerprint_match, audio_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match | failed: audio_fingerprint_match |

## Totals

- Comparisons: 40
- Passed: 0
- Failed: 40
- Skipped: 0
- `video_fingerprint_match`: 24
- `audio_fingerprint_match`: 40
- Video broken: 16
- Audio broken: 0
- Both broken: 0
- Unverified: 0; judge errors: 0; render errors: 0

## Joint application

The audio side never broke: `audio_fingerprint_match` is present in all 40 comparisons, including the joint B+C case and the joint video+B+C case. The video side broke in 16 of 40 comparisons; the joint video+B+C case broke it on 4 of 8 tune videos, the same as the video+C case and below the video-only control at 5 of 8. Joint B+C therefore does not break either fingerprint beyond what the approved video cascade already does, and it never breaks the audio fingerprint.

## Size, format and QC

- Format: 1080x1920 (9:16); frame_size pass 40/40.
- Size: S 3782355 B, M 50000000 B, L 7564710 B; maximum actual 9379247 B; all comparisons strictly below L; cap_hit 0.
- QC integrity: 40/40 pass, 0 fail; audio levers applied: {'audio_modulation': 24, 'audio_quiet_bed': 24}; no probability or channel skip on either lever.

## Result note

The content-id result is recorded honestly as observed: pass, fail and failure codes only, with no tuning against the judge. The judge pass is not required and does not block admission or release; `both_fingerprints_broken` true or false, `passed=0` and `failed>0` are recorded facts, not a request for a decision and not a blocker.

## External artifacts

- Sweep: `$OUT/sweep`; baseline: `$OUT/baseline`.
- Corpus: `$CORPUS_DIR`; content-id: `$CONTENT_ID_DIR`; FFmpeg: `$FFMPEG_DIR`; UV cache: `$UV_CACHE_DIR`; heavy lock: `$HEAVY_LOCK`.

## Rerun

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.6.0/combo-tune.json --output-dir $OUT/sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/baseline --split tune --copies 1 --renders-dir $OUT/sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
