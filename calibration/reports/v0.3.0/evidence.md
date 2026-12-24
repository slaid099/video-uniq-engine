# Ladders and visual album v0.3.0

- Split: `tune`
- Status: `needs-decision`
- Probe: `calibration/reports/v0.3.0/probe.json`
- Judge version: `2026-12-21.1`
- Probe comparisons: 296
- Probe passed: 0
- Probe failed: 296
- Candidate cases: 12

## Ladders

| effect | slot | values | runs | successes | failures | status |
| --- | --- | --- | ---: | ---: | ---: | --- |
| `aspect_ratio_fill` | `microgeometry` | target_height=1600, target_height=1400, target_height=1200, target_height=1080 | 32 | 32 | 0 | passed |
| `audio_replace` | `audio` | audio_replace_probability=0.4, audio_replace_probability=0.6, audio_replace_probability=0.8, audio_replace_probability=1 | 32 | 32 | 0 | passed |
| `brightness_flicker` | `color` | brightness_flicker_amplitude=0.05, brightness_flicker_amplitude=0.15, brightness_flicker_amplitude=0.3, brightness_flicker_amplitude=0.5 | 32 | 32 | 0 | passed |
| `curves` | `color` | curves_probability=0.25, curves_probability=0.5, curves_probability=0.75, curves_probability=1 | 32 | 32 | 0 | passed |
| `pad` | `microgeometry` | pad=5, pad=25, pad=60, pad=100 | 32 | 32 | 0 | passed |
| `pip_composite` | `microgeometry` | pip_scale=0.1, pip_scale=0.2, pip_scale=0.4, pip_scale=0.8 | 32 | 32 | 0 | passed |
| `rotate` | `microgeometry` | rotate=2, rotate=5, rotate=8, rotate=12 | 32 | 32 | 0 | passed |
| `rotation_wobble` | `microgeometry` | rotation_wobble_depth=2, rotation_wobble_depth=4, rotation_wobble_depth=7, rotation_wobble_depth=10 | 32 | 32 | 0 | passed |

## Spot checks

- `spot-combo-color-audio`: 8/8 (failures 0), videos: 8, samples: voice/53_02_04, music/022
- `spot-combo-geometry`: 8/8 (failures 0), videos: 8, samples: voice/53_02_04, music/022
- `spot-combo-jitter`: 8/8 (failures 0), videos: 8, samples: voice/53_02_04, music/022
- `spot-combo-particles-cuts`: 8/8 (failures 0), videos: 8, samples: voice/53_02_04, music/022

## Control max slots

- Case: `control-max-slots`
- Status: `needs-decision`
- Params source: `calibration/cases/v0.2.0/control.json`
- pip scale: 0.1
- Slots: color, grain, microgeometry, overlay, audio, segment_speed, speed, frame_repeat, encoding
- Runs: 8, successes: 7, failures: 1
- Overlay applied runs: 7
- Failed checks: frame_count
- Excluded: micro_cuts

| video | attempt | expected frames | actual frames | delta | tolerance | segments | speed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `voice/53_02_04` | 0 | 124 | 122 | 2 | 1 | 18 | 1.05 |

## Blockers

- `control_frame_count_qc_failed`: control-max-slots с параметрами v0.2 и pip_scale=0.1 отклонён integrity-QC по frame_count на voice/53_02_04: delta 2 при допуске 1. причина: pip_scale=0.1 меняет digest кейса, а с ним profile id и derived seed; на этих видео временная стадия дала другой поток кадров, чем ожидает plan; voice/53_02_04: segment_speed 18 сегментов, speed применён 1.05. Нужно решение: принять исключение, исправить движок или откатить pip_scale.

## Needs decision

- `control_frame_count_qc_failed`: control-max-slots не проходит integrity-QC по frame_count: voice/53_02_04. Принять исключение, исправить движок или откатить pip_scale=0.1?
  Options: accepted_exception, engine_frame_timing_fix, revert_pip_scale

## Overlay decisions

- Decisions: {'apply': 7}
- Skip reasons: {}
- Asset ids: cal-a
- Manifest sha256: 2510557f4b81af6a812cdc18042759ac1464d4e972f76a3cd2112dc28677e3f7

## Album

- Sent: True
- Case ids: 37
- Messages: 37
- Revised sent: True
- Revised case ids: 5
- Revised messages: 5
- Revised superseded case ids: control-max-slots
- Control correction sent: True
- Control correction messages: 1
- Verdict format: ок / перебор / херня (вердикт важнее метрик)

## Control caption

control-max-slots · v0.2 params + pip_scale=0.1 · 9 slots at max · tune (8 clips) · runs 8, successes 7, failures 1 · frame_count voice/53_02_04 122/124 (delta 2, допуск 1) · status needs-decision · verdict: ок / перебор / херня

## Control correction caption

исправленная версия после ревью 2 · control-max-slots · v0.2 params + pip_scale=0.1 · 9 slots at max · tune (8 clips) · runs 8, successes 7, failures 1 · frame_count voice/53_02_04 122/124 (delta 2, допуск 1) · status needs-decision · verdict: ок / перебор / херня

## External artifacts

- `content_id_judge_version`: `2026-12-21.1`
- `corpus_dir`: `$CORPUS_DIR`
- `assets_dir`: `$ASSETS`
- `content_id_dir`: `$CONTENT_ID_DIR`
- `ffmpeg_dir`: `$FFMPEG_DIR`
- `uv_cache_dir`: `$UV_CACHE_DIR`
- `ladders_output`: `$OUT/ladders-v0.3.0`
- `control_output`: `$OUT/control-v0.3.0`
- `contact_sheets`: `$OUT/ladders-v0.3.0/contact_sheets`
- `control_contact_sheets`: `$OUT/control-v0.3.0/contact_sheets`

## Rerun commands

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.3.0/ladders.json --output-dir $OUT/ladders-v0.3.0 --split tune
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR VIDEO_UNIQ_ENGINE_ASSET_ROOTS=$ASSETS flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.3.0/control.json --output-dir $OUT/control-v0.3.0 --split tune --overlay-manifest $ASSETS/overlay-manifest.json
```
