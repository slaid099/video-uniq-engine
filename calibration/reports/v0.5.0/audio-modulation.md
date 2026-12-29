# audio_modulation: tune-проба v0.5.0

Новый чистый аудио-эффект `audio_modulation` (61-й эффект каталога, слот `audio`, не pre-pass). Лестница weak/medium/strong меняет глубину модуляции, затухание эха, долю реверба и степень компрессии; частота фиксирована 4.0 Гц. Все значения внутри естественных окон схемы.

## Значения

| label | case | depth | rate | echo decay | reverb room | compression ratio |
| --- | --- | --- | --- | --- | --- | --- |
| weak | audio-modulation-weak | 0.2 | 4.0 | 0.1 | 0.15 | 2.5 |
| medium | audio-modulation-medium | 0.45 | 4.0 | 0.35 | 0.4 | 4.0 |
| strong | audio-modulation-strong | 0.7 | 4.0 | 0.6 | 0.7 | 6.0 |

Естественные диапазоны: depth 0.1–0.7, echo decay ≤0.6, reverb room ≤0.7, compression ratio 2–6, rate 0.5–8.0 Гц; probability=1.0, skip=0.0, enabled=true. Без `audio_replace`, без шума, без замены дорожки.

## Проба: 3 × 8 = 24 сравнения

- judge: `2026-12-21.1`
- сравнений: 24, passed: 0, failed: 24
- audio_broken: 0, video_broken: 0, both_broken: 0
- failure codes: `audio_fingerprint_match` 24/24, `video_fingerprint_match` 24/24

| video | weak | medium | strong |
| --- | --- | --- | --- |
| voice/53_02_04 | fail | fail | fail |
| voice/53_02_05 | fail | fail | fail |
| voice/53_02_06 | fail | fail | fail |
| music/009 | fail | fail | fail |
| music/010 | fail | fail | fail |
| music/011 | fail | fail | fail |
| music/022 | fail | fail | fail |
| music/023 | fail | fail | fail |

Ни одно сравнение не потеряло `audio_fingerprint_match`: кандидатов на аудио-рычаг нет, поэтому альбом не собирался и в Telegram не отправлялся. Это честный `no_candidate`, а не отрицательный вердикт.

## Размер

Все 24 рендера строго ниже `L = min(50 000 000, 2 × S)`; `cap_hit` отсутствует. Для `voice/53_02_04` (S = 3 782 355 Б) L = 7 564 710 Б, максимальный фактический размер 3 640 646 Б.

| label | video | actual | L | ratio | cap_hit | status |
| --- | --- | --- | --- | --- | --- | --- |
| weak | voice/53_02_04 | 3640646 | 7564710 | 0.4813 | False | below_limit |
| weak | voice/53_02_05 | 4265945 | 8686258 | 0.4911 | False | below_limit |
| weak | voice/53_02_06 | 4582575 | 9153476 | 0.5006 | False | below_limit |
| weak | music/009 | 6390973 | 12380054 | 0.5162 | False | below_limit |
| weak | music/010 | 2560592 | 5195270 | 0.4929 | False | below_limit |
| weak | music/011 | 7748960 | 14771682 | 0.5246 | False | below_limit |
| weak | music/022 | 8029233 | 16050074 | 0.5003 | False | below_limit |
| weak | music/023 | 7604164 | 15279414 | 0.4977 | False | below_limit |
| medium | voice/53_02_04 | 3638793 | 7564710 | 0.481 | False | below_limit |
| medium | voice/53_02_05 | 4265802 | 8686258 | 0.4911 | False | below_limit |
| medium | voice/53_02_06 | 4584028 | 9153476 | 0.5008 | False | below_limit |
| medium | music/009 | 6391697 | 12380054 | 0.5163 | False | below_limit |
| medium | music/010 | 2560485 | 5195270 | 0.4928 | False | below_limit |
| medium | music/011 | 7747813 | 14771682 | 0.5245 | False | below_limit |
| medium | music/022 | 8029597 | 16050074 | 0.5003 | False | below_limit |
| medium | music/023 | 7605538 | 15279414 | 0.4978 | False | below_limit |
| strong | voice/53_02_04 | 3638491 | 7564710 | 0.481 | False | below_limit |
| strong | voice/53_02_05 | 4265989 | 8686258 | 0.4911 | False | below_limit |
| strong | voice/53_02_06 | 4584365 | 9153476 | 0.5008 | False | below_limit |
| strong | music/009 | 6391076 | 12380054 | 0.5162 | False | below_limit |
| strong | music/010 | 2560375 | 5195270 | 0.4928 | False | below_limit |
| strong | music/011 | 7747952 | 14771682 | 0.5245 | False | below_limit |
| strong | music/022 | 8028789 | 16050074 | 0.5002 | False | below_limit |
| strong | music/023 | 7602559 | 15279414 | 0.4976 | False | below_limit |

## Предпроверка и альбом

Предпроверка не запускалась: автоматический гейт не дал ни одного кандидата. Формат всех рендеров 1080x1920, fps/duration/audio stream проходят QC integrity, audio_level pass.

Альбом: не отправлен (`album.sent=false`), сообщений и файлов нет. Вердиктов нет (`verdicts=[]`), статус `no_candidate` → `needs-decision`.

## Что дальше

Решение за пользователем: показать эффект вне судейского гейта, изменить лестницу или закрыть рычаг. Combo/admission/held-out не начинались.

## Повтор

```bash
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration sweep --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --cases calibration/cases/v0.5.0/audio-modulation.json --output-dir $OUT/audio-modulation-sweep --split tune --no-contact-sheets
PATH=$FFMPEG_DIR:$PATH UV_CACHE_DIR=$UV_CACHE_DIR flock $HEAVY_LOCK nice -n 10 uv run python -m video_uniq_engine.calibration baseline --manifest calibration/corpus/manifest.json --corpus-dir $CORPUS_DIR --output-dir $OUT/audio-modulation-baseline --split tune --copies 1 --renders-dir $OUT/audio-modulation-sweep --judge-cmd "uv run --directory $CONTENT_ID_DIR --no-sync content-id" --timeout 120
```

Внешние артефакты: `$OUT/audio-modulation-sweep`, `$OUT/audio-modulation-baseline`, корпус `$CORPUS_DIR`, судья `$CONTENT_ID_DIR`, ffmpeg `$FFMPEG_DIR`, кэш `$UV_CACHE_DIR`.
