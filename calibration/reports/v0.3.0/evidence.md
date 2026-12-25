# v0.3.0 ladder review evidence

- Version: `v0.3.0`
- Corpus manifest: `calibration/corpus/manifest.json`
- Split: `tune`
- Review clip: `voice/53_02_04`
- Status: `ready`

## Probe summary

- Probe: `calibration/reports/v0.3.0/probe.json`
- Judge version: `2026-12-21.1`
- Comparisons: 296
- Passed: 0
- Failed: 296
- Solo candidates: 8

## Ladders

| Effect | Slot | Parameter | Weak | Medium | Strong | Runs | Successes | Failures | Screen | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| aspect_ratio_fill | microgeometry | target_height | 1600 | 1300 | 1080 | 3 | 3 | 0 | passed | passed |
| audio_replace | audio | audio_replace_probability | 0.4 | 0.7 | 1.0 | 3 | 3 | 0 | passed | passed |
| brightness_flicker | color | brightness_flicker_amplitude | 0.05 | 0.2 | 0.5 | 3 | 3 | 0 | passed | passed |
| curves | color | curves_probability | 0.25 | 0.6 | 1.0 | 3 | 3 | 0 | passed | passed |
| pad | microgeometry | pad | 5 | 40 | 100 | 3 | 3 | 0 | passed | passed |
| pip_composite | overlay | pip_scale | 1.0 | 0.55 | 0.1 | 3 | 3 | 0 | passed | passed |
| rotate | microgeometry | rotate | 2.0 | 6.0 | 12.0 | 3 | 3 | 0 | passed | passed |
| rotation_wobble | microgeometry | rotation_wobble_depth | 2.0 | 5.0 | 10.0 | 3 | 3 | 0 | passed | passed |

Все лестницы отрендерены на `voice/53_02_04`; предпроверка кадров: начало/середина/конец из этих же роликов, все значения passed.

## Rejected effects

Нет.

## Album

- Sent: true
- Batches: 8
- Values: 24
- Verdict format: ок / перебор / херня

### Batches

1. `aspect_ratio_fill` — sent: `ladder-aspect-ratio-fill-weak`, `ladder-aspect-ratio-fill-medium`, `ladder-aspect-ratio-fill-strong`
2. `audio_replace` — sent: `ladder-audio-replace-weak`, `ladder-audio-replace-medium`, `ladder-audio-replace-strong`
3. `brightness_flicker` — sent: `ladder-brightness-flicker-weak`, `ladder-brightness-flicker-medium`, `ladder-brightness-flicker-strong`
4. `curves` — sent: `ladder-curves-weak`, `ladder-curves-medium`, `ladder-curves-strong`
5. `pad` — sent: `ladder-pad-weak`, `ladder-pad-medium`, `ladder-pad-strong`
6. `pip_composite` — sent: `ladder-pip-composite-weak`, `ladder-pip-composite-medium`, `ladder-pip-composite-strong`
7. `rotate` — sent: `ladder-rotate-weak`, `ladder-rotate-medium`, `ladder-rotate-strong`
8. `rotation_wobble` — sent: `ladder-rotation-wobble-weak`, `ladder-rotation-wobble-medium`, `ladder-rotation-wobble-strong`

### Captions

Лестница aspect_ratio_fill (семейство ladder-aspect-ratio-fill), слот microgeometry. review_clip: voice/53_02_04. Значения: weak — ladder-aspect-ratio-fill-weak, target_height=1600. medium — ladder-aspect-ratio-fill-medium, target_height=1300. strong — ladder-aspect-ratio-fill-strong, target_height=1080. Ключевые параметры: target_height weak/medium/strong; target_width=1080, background_scale_factor=3.0. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

Лестница audio_replace (семейство ladder-audio-replace), слот audio. review_clip: voice/53_02_04. Значения: weak — ladder-audio-replace-weak, audio_replace_probability=0.4. medium — ladder-audio-replace-medium, audio_replace_probability=0.7. strong — ladder-audio-replace-strong, audio_replace_probability=1.0. Ключевые параметры: audio_replace_probability weak/medium/strong; audio_replace_dir=audio, required=true. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

Лестница brightness_flicker (семейство ladder-brightness-flicker), слот color. review_clip: voice/53_02_04. Значения: weak — ladder-brightness-flicker-weak, brightness_flicker_amplitude=0.05. medium — ladder-brightness-flicker-medium, brightness_flicker_amplitude=0.2. strong — ladder-brightness-flicker-strong, brightness_flicker_amplitude=0.5. Ключевые параметры: brightness_flicker_amplitude weak/medium/strong; probability=1.0. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

Лестница curves (семейство ladder-curves), слот color. review_clip: voice/53_02_04. Значения: weak — ladder-curves-weak, curves_probability=0.25. medium — ladder-curves-medium, curves_probability=0.6. strong — ladder-curves-strong, curves_probability=1.0. Ключевой параметр: curves_probability weak/medium/strong. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

Лестница pad (семейство ladder-pad), слот microgeometry. review_clip: voice/53_02_04. Значения: weak — ladder-pad-weak, pad=5. medium — ladder-pad-medium, pad=40. strong — ladder-pad-strong, pad=100. Ключевой параметр: pad weak/medium/strong. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

Лестница pip_composite (семейство ladder-pip-composite), слот overlay. review_clip: voice/53_02_04. Значения: weak — ladder-pip-composite-weak, pip_scale=1.0. medium — ladder-pip-composite-medium, pip_scale=0.55. strong — ladder-pip-composite-strong, pip_scale=0.1. Ключевые параметры: pip_scale weak/medium/strong; position=center, mode=pip, require_asset=true. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

Лестница rotate (семейство ladder-rotate), слот microgeometry. review_clip: voice/53_02_04. Значения: weak — ladder-rotate-weak, rotate=2.0. medium — ladder-rotate-medium, rotate=6.0. strong — ladder-rotate-strong, rotate=12.0. Ключевой параметр: rotate weak/medium/strong. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

Лестница rotation_wobble (семейство ladder-rotation-wobble), слот microgeometry. review_clip: voice/53_02_04. Значения: weak — ladder-rotation-wobble-weak, rotation_wobble_depth=2.0. medium — ladder-rotation-wobble-medium, rotation_wobble_depth=5.0. strong — ladder-rotation-wobble-strong, rotation_wobble_depth=10.0. Ключевые параметры: rotation_wobble_depth weak/medium/strong; duration_intensity=1.0, gap_intensity=1.0. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

## External artifacts and rerun commands

- Content ID judge version: `2026-12-21.1`
- Sweep output: external placeholder, media not committed.
- Telegram batches: external placeholder, media not committed.

```bash
uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir <corpus-dir> --cases calibration/cases/v0.3.0/ladders.json --output-dir <external-output-dir> --split tune --video-id voice/53_02_04 --no-contact-sheets
uv run pytest tests/unit/calibration/test_v030_evidence.py -q --no-cov
```
