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
| audio_replace | audio | audio_replace_probability | 0.4 | 0.7 | 1.0 | 3 | 3 | 0 | rejected | rejected |
| brightness_flicker | color | brightness_flicker_amplitude | 0.05 | 0.2 | 0.5 | 3 | 3 | 0 | passed | passed |
| curves | color | curves_probability | 0.25 | 0.6 | 1.0 | 3 | 3 | 0 | rejected | rejected |
| pad | microgeometry | pad | 5 | 40 | 100 | 3 | 3 | 0 | passed | passed |
| pip_composite | overlay | pip_scale | 0.85 | 0.55 | 0.1 | 3 | 3 | 0 | passed | passed |
| rotate | microgeometry | rotate | 2.0 | 6.0 | 12.0 | 3 | 3 | 0 | passed | passed |
| rotation_wobble | microgeometry | rotation_wobble_depth | 2.0 | 5.0 | 10.0 | 3 | 3 | 0 | passed | passed |

Все лестницы отрендерены на `voice/53_02_04`; предпроверка кадров: начало/середина/конец из этих же роликов.

## SELF-BLUR

- Mode: `self_blur`; effect: `pip_composite`; slot: `overlay`
- Review clip: `voice/53_02_04`; frame format: `1080x1920`
- Case file: `calibration/cases/v0.3.0/self-blur.json`
- Judge version: `2026-12-21.1`; split: `tune`
- Comparisons: 3; passed: 0; failed: 3
- Failure codes: `video_fingerprint_match` 3, `audio_fingerprint_match` 3

| Case | Seed | Zoom | Blur sigma | Scale | Status | Failure codes |
| --- | --- | --- | --- | --- | --- | --- |
| self-blur-weak-1 | 17463178074485051488 | 1.253120 | 32.534073 | 0.85 | failed | video_fingerprint_match, audio_fingerprint_match |
| self-blur-weak-2 | 5744834439224494102 | 1.192518 | 35.435202 | 0.85 | failed | video_fingerprint_match, audio_fingerprint_match |
| self-blur-weak-3 | 8295037998924632613 | 1.214105 | 44.662159 | 0.85 | failed | video_fingerprint_match, audio_fingerprint_match |

- Album: sent, message id `1942`, 3 weak clips with distinct seeds and zoom/blur
- Caption: SELF-BLUR `pip_composite`, slot `overlay`, 3 weak case ids, scale `0.85` as the strength upper bound (below `0.85` forbidden), zoom `1.10–1.30`, blur `30.0–50.0`, verdict format «ок / перебор / херня»
- Size: S `3782355` B, M `50000000` B, L `7564710` B, actual `3154525`, `3139583`, `3142037` B, ratios `0.834`, `0.830`, `0.831`, cap_hit false, status passed
- Previous asset album: message id `1938`, status INVALID, asset-based test grid rejected in favor of SELF-BLUR, not shown and not repeated
- Status: `awaiting_verdict`; no verdict is invented before the user answers

## Rejected effects

- `audio_replace` (`ladder-audio-replace-weak`): probability only gates application (skipped values); no strength parameter for a weak/medium/strong ladder.
- `curves` (`ladder-curves-weak`): probability only gates application (skipped values); no strength parameter for a weak/medium/strong ladder.

## Album

- Sent: true
- Batches: 6
- Values: 18
- Verdict format: ок / перебор / херня

### Batches

1. `aspect_ratio_fill` — sent: `ladder-aspect-ratio-fill-weak`, `ladder-aspect-ratio-fill-medium`, `ladder-aspect-ratio-fill-strong`
2. `brightness_flicker` — sent: `ladder-brightness-flicker-weak`, `ladder-brightness-flicker-medium`, `ladder-brightness-flicker-strong`
3. `pad` — sent: `ladder-pad-weak`, `ladder-pad-medium`, `ladder-pad-strong`
4. `pip_composite` — sent: `ladder-pip-composite-weak`, `ladder-pip-composite-medium`, `ladder-pip-composite-strong`
5. `rotate` — sent: `ladder-rotate-weak`, `ladder-rotate-medium`, `ladder-rotate-strong`
6. `rotation_wobble` — sent: `ladder-rotation-wobble-weak`, `ladder-rotation-wobble-medium`, `ladder-rotation-wobble-strong`

### Captions

Лестница aspect_ratio_fill (семейство ladder-aspect-ratio-fill), слот microgeometry. review_clip: voice/53_02_04. Значения: weak — ladder-aspect-ratio-fill-weak, target_height=1600. medium — ladder-aspect-ratio-fill-medium, target_height=1300. strong — ladder-aspect-ratio-fill-strong, target_height=1080. Ключевые параметры: target_height weak/medium/strong; target_width=1080, background_scale_factor=3.0. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

Лестница brightness_flicker (семейство ladder-brightness-flicker), слот color. review_clip: voice/53_02_04. Значения: weak — ladder-brightness-flicker-weak, brightness_flicker_amplitude=0.05. medium — ladder-brightness-flicker-medium, brightness_flicker_amplitude=0.2. strong — ladder-brightness-flicker-strong, brightness_flicker_amplitude=0.5. Ключевые параметры: brightness_flicker_amplitude weak/medium/strong; probability=1.0. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

Лестница pad (семейство ladder-pad), слот microgeometry. review_clip: voice/53_02_04. Значения: weak — ladder-pad-weak, pad=5. medium — ladder-pad-medium, pad=40. strong — ladder-pad-strong, pad=100. Ключевой параметр: pad weak/medium/strong. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

Лестница pip_composite (семейство ladder-pip-composite), слот overlay. review_clip: voice/53_02_04. Значения: weak — ladder-pip-composite-weak, pip_scale=0.85. medium — ladder-pip-composite-medium, pip_scale=0.55. strong — ladder-pip-composite-strong, pip_scale=0.1. Ключевые параметры: pip_scale weak/medium/strong; position=center, mode=pip, require_asset=true. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

Лестница rotate (семейство ladder-rotate), слот microgeometry. review_clip: voice/53_02_04. Значения: weak — ladder-rotate-weak, rotate=2.0. medium — ladder-rotate-medium, rotate=6.0. strong — ladder-rotate-strong, rotate=12.0. Ключевой параметр: rotate weak/medium/strong. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

Лестница rotation_wobble (семейство ladder-rotation-wobble), слот microgeometry. review_clip: voice/53_02_04. Значения: weak — ladder-rotation-wobble-weak, rotation_wobble_depth=2.0. medium — ladder-rotation-wobble-medium, rotation_wobble_depth=5.0. strong — ladder-rotation-wobble-strong, rotation_wobble_depth=10.0. Ключевые параметры: rotation_wobble_depth weak/medium/strong; duration_intensity=1.0, gap_intensity=1.0. Формат вердикта: ок / перебор / херня. Вердикт важнее метрик: сильнейшее принятое значение задаёт диапазон, «перебор» исключает это значение и более сильные.

## Size policy and size facts

- Limit formula: `L = min(max_output_bytes, 2 * source_size_bytes)`; `max_output_bytes` default `50000000` B, source `default`; the engine has no upper cap and does not hardcode a 200 MB limit.
- Review clip: `voice/53_02_04`; source size S `3782355` B; L `7564710` B; strict pass is `size < L`.
- `brightness_flicker` (slot `color`, album message id `1929`): weak `66159995` B, medium `119424553` B, strong `127955375` B; ratios to source `17.5`, `31.6`, `33.8`; status `rejected_by_size`, files deleted, not shown, album not repeated, date `2026-12-27`.
- `rotate` (slot `microgeometry`, album message id `1932`): weak `3634734` B, medium `3584023` B, strong `3398474` B; ratios `0.96`, `0.95`, `0.90`; cap_hit false, status passed, shown, verdict received, date `2026-12-27`.
- `rotation_wobble` (slot `microgeometry`, album message id `1935`): weak `4310463` B, medium `4446801` B, strong `4407331` B; ratios `1.14`, `1.18`, `1.17`; cap_hit false, status passed, shown, verdict received, date `2026-12-27`.
- `pip_composite` SELF-BLUR (slot `overlay`, album message id `1942`): weak `3154525` / `3139583` / `3142037` B; ratios `0.834`, `0.830`, `0.831`; cap_hit false, status passed, shown, verdict received, date `2026-12-28`; the previous asset-based album `1938` stays INVALID.

## External artifacts and rerun commands

- Content ID judge version: `2026-12-21.1`
- Sweep output: external placeholder, media not committed.
- Telegram batches: external placeholder, media not committed.

```bash
uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir <corpus-dir> --cases calibration/cases/v0.3.0/ladders.json --output-dir <external-output-dir> --split tune --video-id voice/53_02_04 --no-contact-sheets
uv run pytest tests/unit/calibration/test_v030_evidence.py -q --no-cov
```
