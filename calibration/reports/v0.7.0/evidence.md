# v0.7.0 admission evidence

- Version: `v0.7.0`; work order `admit-v070`; split `tune`.
- Corpus manifest `calibration/corpus/manifest.json`; review clip `voice/53_02_04`.
- Frame `1080x1920` (9:16); judge `2026-12-21.1`.
- Reports: `calibration/reports/v0.7.0/combo-tune.json`, `calibration/reports/v0.7.0/audio-eq-tilt.json`, `calibration/reports/v0.7.0/audio-stereo-expand.json`, `calibration/reports/v0.7.0/audio-room-reverb.json`.
- Approved families: 29; deterministic profiles: 40; non-overlay: 38.
- Historical snapshots stay frozen: `calibration/reports/v0.6.0/summary.json`, `calibration/approvals/v0.6.0.json`, `calibration/reports/v0.6.0/evidence.json`, `calibration/reports/v0.5.0/summary.json`, `calibration/approvals/v0.5.0.json`.

## Judge facts

| probe | comparisons | passed | failed | video broken | audio broken | both broken |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| audio effects | 72 | 0 | 72 | 0 | 0 | 0 |
| combo tune | 48 | 0 | 48 | 11 | 0 | 0 |

`both_fingerprints_broken=false`; judge pass is not an admission precondition: `passed=0` and `failed>0` are recorded honestly and do not block.

### Combo cases

| case | comparisons | passed | failed | video broken | audio broken | both broken |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `combo-v070-video-all5` | 8 | 0 | 8 | 2 | 0 | 0 |
| `combo-v070-video-all5-reordered` | 8 | 0 | 8 | 3 | 0 | 0 |
| `combo-v070-audio-all5` | 8 | 0 | 8 | 0 | 0 | 0 |
| `combo-v070-video-new3` | 8 | 0 | 8 | 5 | 0 | 0 |
| `combo-v070-video-modulation-quiet-bed` | 8 | 0 | 8 | 1 | 0 | 0 |
| `combo-v070-new3-audio` | 8 | 0 | 8 | 0 | 0 | 0 |

## Verdicts and upper bounds

| lever | effect | status | upper bound | verdict |
| --- | --- | --- | --- | --- |
| A | `audio_time_warp` | rejected | none | `Текущий эффект отклоняю целиком. Давай следующее.` |
| B | `audio_modulation` | approved | weak | `Одобряю самый слабый.` |
| C | `audio_quiet_bed` | approved | 0.25 | `Одобряю самый сильный.` |
| new | `audio_chorus` | approved | strong | `Одобряю самый сильный` |
| new | `audio_flanger` | approved | strong | `Одобряю самый жёсткий` |
| new | `audio_compression` | approved | strong | `Одобряю самый сильный` |
| new | `audio_eq_tilt` | approved | strong | `Он несколько эффектов не прислал в телегу, одобряя всё по самому сильному.` |
| new | `audio_stereo_expand` | approved | strong | `Он мне в телегу сейчас прислал, одобряю самый сильный вариант.` |
| new | `audio_room_reverb` | approved | strong | `Одобряю по самому сильному.` |

Weaker and equal strong values are allowed; settings stronger than the approved album are excluded.
The joint audio family pins B weak and lets C move in `[0.10, 0.25]`.

## Accepted ranges

| family | effect | accepted range |
| --- | --- | --- |
| `family/audio-eq-tilt` | `audio_eq_tilt` | `audio_eq_tilt_probability` [1.0, 1.0]; `audio_eq_tilt_channel_skip` [0.0, 0.0]; `audio_eq_tilt_tilt_db` [-6.0, 6.0]; `audio_eq_tilt_pivot_hz` [1000.0, 1000.0]; `audio_eq_tilt_mix` [0.1, 1.0] |
| `family/audio-stereo-expand` | `audio_stereo_expand` | `audio_stereo_expand_probability` [1.0, 1.0]; `audio_stereo_expand_channel_skip` [0.0, 0.0]; `audio_stereo_expand_width` [0.0, 0.6]; `audio_stereo_expand_mix` [0.1, 0.5] |
| `family/audio-room-reverb` | `audio_room_reverb` | `audio_room_reverb_probability` [1.0, 1.0]; `audio_room_reverb_channel_skip` [0.0, 0.0]; `audio_room_reverb_decay` [0.1, 0.6]; `audio_room_reverb_pre_delay_ms` [45.0, 45.0]; `audio_room_reverb_mix` [0.1, 0.4] |
| `family/audio-chorus-flanger-compression-modulation-quiet-bed` | `audio_chorus` | `audio_chorus_probability` [1.0, 1.0]; `audio_chorus_channel_skip` [0.0, 0.0]; `audio_chorus_depth` [0.1, 0.6]; `audio_chorus_rate` [1.0, 1.0]; `audio_chorus_delay_ms` [15.0, 15.0]; `audio_chorus_mix` [0.1, 0.45] |
| `family/audio-chorus-flanger-compression-modulation-quiet-bed` | `audio_flanger` | `audio_flanger_probability` [1.0, 1.0]; `audio_flanger_channel_skip` [0.0, 0.0]; `audio_flanger_depth` [0.1, 0.6]; `audio_flanger_rate` [0.5, 0.5]; `audio_flanger_delay_ms` [3.0, 3.0]; `audio_flanger_feedback` [0.0, 0.5]; `audio_flanger_mix` [0.1, 0.45] |
| `family/audio-chorus-flanger-compression-modulation-quiet-bed` | `audio_compression` | `audio_compression_probability` [1.0, 1.0]; `audio_compression_channel_skip` [0.0, 0.0]; `audio_compression_threshold_db` [-24.0, -5.0]; `audio_compression_ratio` [1.5, 5.0]; `audio_compression_attack_ms` [5.0, 50.0]; `audio_compression_release_ms` [60.0, 400.0]; `audio_compression_makeup_db` [0.0, 4.0] |
| `family/audio-chorus-flanger-compression-modulation-quiet-bed` | `audio_modulation` | `audio_modulation_probability` [1.0, 1.0]; `audio_modulation_channel_skip` [0.0, 0.0]; `audio_modulation_depth` [0.2, 0.2]; `audio_modulation_rate` [4.0, 4.0]; `audio_modulation_echo_decay` [0.1, 0.1]; `audio_modulation_reverb_room` [0.15, 0.15]; `audio_modulation_compression_ratio` [2.5, 2.5] |
| `family/audio-chorus-flanger-compression-modulation-quiet-bed` | `audio_quiet_bed` | `audio_quiet_bed_probability` [1.0, 1.0]; `audio_quiet_bed_level` [0.1, 0.25] |

## Rejected

| effect | status | shown | reason |
| --- | --- | --- | --- |
| `edge_detect` | rejected | true | rejected wholly by the user; excluded from the cascade and every profile |
| `audio_time_warp` | rejected | true | rejected wholly by the user; the effect stays in the catalog but not as a lever |
| `audio_replace` | rejected | true | rejected wholly in v0.4.0; never proposed again |
| `audio_noise` | rejected | false | noise, whisper and wholesale track replacement were not approved in this cycle |
| `aspect_ratio_fill` | rejected_by_user | true | format-changing; the user rejected the 1080x1600/1080x1300/1080x1080 variants |
| `pad` | rejected_format | false | format-changing; auto-rejected for 1086x1926/1120x1960/1180x2020 |
| `brightness_flicker` | rejected_by_size | false | auto-rejected by the strict size gate; no rendering was shown |

`audio_time_warp` was shown before rejection (`1.0`, `0.25`, `0.5`, `0.8`); none of its values is approved.

## Size and format

S 3782355 B, M 50000000 B, L 7564710 B.
Every shown strong album render is strictly below L with `cap_hit=false` and `status=passed`.
Format `1080x1920` passed for every shown album.

| effect | case | actual | ratio to source | cap hit | status |
| --- | --- | ---: | ---: | --- | --- |
| `audio_chorus` | `audio-chorus-strong` | 3639276 | 0.962172 | false | passed |
| `audio_flanger` | `audio-flanger-strong` | 3642007 | 0.962894 | false | passed |
| `audio_compression` | `audio-compression-strong` | 3640662 | 0.962538 | false | passed |
| `audio_eq_tilt` | `audio-eq-tilt-strong` | 3638922 | 0.962078 | false | passed |
| `audio_stereo_expand` | `audio-stereo-expand-strong` | 3641300 | 0.962707 | false | passed |
| `audio_room_reverb` | `audio-room-reverb-strong` | 3638628 | 0.962001 | false | passed |

## Rerun

Commands use `$CORPUS_DIR`, `$OUT`, `$ASSETS`, `$FFMPEG_DIR`, `$UV_CACHE_DIR`, `$HEAVY_LOCK` and `$CONTENT_ID_DIR` placeholders; no media or absolute paths live here.

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.6.0/combo-tune.json --output-dir $OUT/sweep-combo-v060 --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/baseline-combo-v060 --split tune --copies 1 --renders-dir $OUT/sweep-combo-v060 --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.7.0/audio-eq-tilt.json --output-dir $OUT/audio-eq-tilt-sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/audio-eq-tilt-baseline --split tune --copies 1 --renders-dir $OUT/audio-eq-tilt-sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.7.0/audio-stereo-expand.json --output-dir $OUT/audio-stereo-expand-sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/audio-stereo-expand-baseline --split tune --copies 1 --renders-dir $OUT/audio-stereo-expand-sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.7.0/audio-room-reverb.json --output-dir $OUT/audio-room-reverb-sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/audio-room-reverb-baseline --split tune --copies 1 --renders-dir $OUT/audio-room-reverb-sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.7.0/combo-tune.json --output-dir $OUT/sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/baseline --split tune --copies 1 --renders-dir $OUT/sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```
