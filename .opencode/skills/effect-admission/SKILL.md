---
name: effect-admission
description: Допуск нового эффекта или изменения диапазона параметров в production-профили через integrity-QC, визуальную лестницу, evidence и подтверждение пользователя.
---

# Допуск эффекта и диапазона

Скилл описывает единственный путь, которым новый эффект или изменённый
диапазон параметров попадает в generation-семейство профилей со статусом
`approved`. Ручное добавление в `FAMILIES` без стенда, evidence и
подтверждения пользователя запрещено; отдельного шага «править `FAMILIES`
руками» процесс не требует — admission-изменение вносится вместе с evidence и
approval. Изменение только текста навыка не запускает стенд.

## Когда применять

- новый эффект в `EFFECT_REGISTRY` или изменение его `*_min`/`*_max` и литеральных параметров;
- повышение семейства `candidate` → `approved`;
- добавление варианта в фиксированный слот профиля канала.

## Границы проверок

QC проверяет только техническую целостность: «видео не сломано». Порогов
визуального сходства, эталонных метрик и вердиктов по метрикам в admission
нет. Уникальность оценивает только локальный content-id: версия судьи,
failure codes, tune для проб и held-out для финального экзамена; результат
замера не подгоняется в admission. Визуальное качество оценивает только
пользователь: его вердикт важнее любых метрик, и отклонить эффект или QC без
показа видео нельзя.

## Судья уникальности — чёрный ящик

Локальный content-id — единственная планка уникальности и строго чёрный ящик
(black box).

- Запрещено читать, копировать и использовать исходники судьи, его пороги,
  веса, внутренние метрики, промежуточные значения и логику сравнения.
  Разрешён только запуск через `--judge-cmd` по CLI/JSON-контракту.
- Из замера берутся только pass/fail (`available`/`checked`/`passed`),
  failure codes `video_fingerprint_match` и `audio_fingerprint_match`,
  `judge_version`, `totals` и `failure_codes`. Scores, пороги и
  similarity-числа не читаются и не попадают в evidence, отчёты, матрицу
  пробы, summary и approval.
- Знания о реальном ContentID — только общие, не выведенные из чтения судьи,
  его кода или внутренностей.
- Эффекты, диапазоны и профили не подгоняются под внутренности судьи: решение
  принимается по факту pass/fail и вердикту пользователя. `judge_version`
  фиксируется в каждом замере; результаты разных версий не смешиваются.
- Провал судьи — факт для следующего круга, а не повод менять диапазон «на
  глаз» под судью и не admission-порог.

## Tune и held-out

- Tune-видео и `--split tune` — для проб, лестниц, итераций, spot-check,
  контроля и проверок admission. Все измерения до релиза идут только на tune.
- Held-out видео и `--split heldout` — один финальный экзамен на версию после
  admission/release. Held-out не участвует в probe, лестницах, sweep-кейсах и
  выборе опций; подгонка по held-out запрещена.
- После результатов held-out нельзя менять эффекты, диапазоны, слоты,
  `FAMILIES`, `SLOT_OPTIONS`, `PRODUCTION_PROFILES`, approval, summary и
  evidence этой версии.
- Повторный held-out на ту же версию при том же `judge_version` не делается:
  судья обновился (`judge_version` изменился) — это новый цикл, а не повод
  перемерить старую версию.

## Цикл при обновлении судьи

Обновление судьи (изменился `judge_version`) запускает новый круг; результаты
другого `judge_version` с новыми не смешиваются.

1. Перемерить probe и лестницы на tune под новой версией (`--split tune`,
   версия зафиксирована в отчёте).
2. По матрице pass/fail и failure codes усилить лестницы и опции: 4–6 значений
   от агрессивного минимума к максимуму для соло, max spot-check/control для
   комбинаций.
3. Показать результат пользователю (Telegram-альбом с подписями) и получить
   вердикт.
4. Только после вердикта — admission семейства/диапазона в слот и
   `visual_approval` в approval.
5. Релиз версии и один held-out замер.

Если проба и лестницы не дали bypass («не пробили»), фиксируются матрица и
факты, admission не выдумывается. Следующий круг начинается с новой пробы и
новых лестниц, а не с ручной правки admission, `FAMILIES` или `SLOT_OPTIONS`.
Порядок «проба → лестницы → визуальный вердикт → admission → релиз + held-out»
не обходится и повторяется для каждой новой версии судьи.

## Фиксированные слоты профиля канала

Порядок и названия слотов — из
`src/video_uniq_engine/render/channel_profiles.py` (`CHANNEL_SLOTS`):

```python
CHANNEL_SLOTS = (
    "color",
    "grain",
    "microgeometry",
    "overlay",
    "audio",
    "segment_speed",
    "speed",
    "frame_repeat",
    "encoding",
)
```

`SLOT_OPTIONS` содержит только approved id из `FAMILIES`; текущее состояние
(источник истины — код):

| Слот | Варианты |
| --- | --- |
| `color` | `family/color`, `family/color-grade` |
| `grain` | `family/grain` |
| `microgeometry` | `family/microgeometry` |
| `overlay` | `family/overlay-max` |
| `audio` | `family/audio`, `family/audio-rate`, `family/audio-midrange-echo` |
| `segment_speed` | `family/segment-speed` |
| `speed` | `family/speed` |
| `frame_repeat` | `family/frame-repeat` |
| `encoding` | `family/encoding` |

Правила слотов:

- один approved-вариант (семейство) на слот или неявное «ничего» (`nothing`);
  семейство может содержать 1+ эффектов;
- никаких category-if правил в коде и автоматических комбинаций сверх
  фиксированных слотов;
- комбинация — только выбор вариантов из разных слотов; альтернативы одного
  слота (`family/color`/`family/color-grade`, варианты `audio`) никогда не
  комбинируются;
- новый вариант попадает в слот только после полного admission; до этого он
  остаётся `candidate` и в `SLOT_OPTIONS` отсутствует;
- `SLOT_OPTIONS` не должен ссылаться на unapproved семейство: сборка падает с
  `invalid_job`.

Временной порядок стадий: `segment_speed` → `speed` → `frame_repeat`.
`segment_speed` всегда раньше `speed`/`frame_repeat`; `speed` и
`frame_repeat` могут комбинироваться, а `segment_speed` + `frame_repeat` —
отдельные стадии с `segment_speed` первой. Поздний duration-changing stage
отклоняется планировщиком.

### Сборка профиля канала

`assemble_channel_profile(channel_id)` детерминированно выбирает по SHA-256
от `channel_id:slot` один вариант на слот или `nothing` в порядке
`CHANNEL_SLOTS`. Профиль канала имеет внутренний id `channel/<channel_id>` и
не является публичным namespace; диапазоны под `channel_id` не сужаются,
per-copy значения приходят из seed, производного от
`(channel_id, source_id, copy_index 0..2)`, а набор семейств канала один для
всех копий. Profile id никогда не пишется в mp4; content-id и baseline
получают только пути original/candidate, без profile id и рецепта.

Учёт «≤3 копии на источник» и «2 видео в день на канал» ведёт Content Factory, а не движок.

Исторические legacy combo-семейства v0.1 (`family/color-grain`,
`family/microgeometry-encoding`, `family/color-grain-audio`) — только
замороженные данные v0.1. В слоты они не входят; новые combo-варианты не
добавляются, комбинация собирается выбором вариантов из разных слотов.

## Процесс

1. **Регистрация эффекта.** Реализация, модель параметров, регистрация в
   `effects/registry.py`; `build_profile` отклоняет неизвестное/вне контракта.
2. **Соло-свип под integrity-QC.** Tune-ролики `voice` и `music`, `report.ok`,
   отсутствие integrity-`failures`, overlay-результат, детерминизм и
   контактные листы; провалы сохраняются с rerun-спецификациями.
3. **Слепая проба на tune.** Сильные неиспользованные эффекты, комбо и
   max-контроль, один прогон content-id чёрным ящиком; результат — матрица
   pass/fail и failure codes по видео и звуку, без scores.
4. **Границы, бюджет и range validation.** Рабочие границы по соло-свипу и
   безопасный запас на худший ролик/категорию; конечные допустимые диапазоны в
   `ProfileFamily(status="candidate")`. Для v0.2 `budget` = `0.0` с
   пояснением, что это совместимость схемы, а не порог искажений; поле
   остаётся конечным и неотрицательным.
5. **Визуальная лестница.** 4–6 пороговых значений на tune voice+music,
   явный вердикт пользователя и запись `visual_approval` (разделы ниже).
6. **Контроль всех слотов.** Один рендер всех слотов на максимуме voice+music;
   если пользователь принял контроль, любая комбинация слабее.
7. **Явное подтверждение и approval.** Без явного подтверждения `approved` не
   выставляется и approval не пишется; неоднозначный ответ — `needs-decision`.
8. **Approved-семейство с evidence.** Отчёт в `calibration/reports/`;
   `ProfileFamily` (`FAMILIES`): `approved`, непустой `effects`, относительный
   `evidence`, конечный `budget` >= 0; gate `profile_families.py` отклоняет
   approved без evidence/с пустым `effects`. В approval — существующие ключи,
   `visual_approval` и хэши `summary.json`/`summary.md`.
9. **Тесты и CI.** Unit/integration на генерацию и рендер с фикстурой
   семейства; детерминизм `profile_id`, `profile_not_calibrated` для
   candidate-only, неизменность явных профилей, сборка `channel/<channel_id>`.

## Визуальная лестница

Лестница обязательна для каждого нового эффекта, семейства и изменения
диапазона до admission.

- 4–6 пороговых значений от агрессивного минимума до агрессивного максимума;
  материал — tune-клипы корпуса, обязательно voice и music.
- Один `CalibrationCase` на одно значение, `attempts: [0]`; для range-параметра
  фиксировать endpoint через `*_min = *_max = value`, остальные параметры —
  кандидатные значения по умолчанию. Для range-эффекта обязательны чистый
  минимум, чистый максимум и промежуточные значения. Пример `segment_speed`:
  `factor_min = factor_max` = 0.90, 0.95, 1.00, 1.05, 1.10; при фиксированном
  factor все сегменты получают именно этот factor.
- Соло-эффекты всегда показываются лестницей. Для комбинации достаточно max
  spot-check: 2 клипа (voice+music) на максимуме, либо показ не выполняется.
  Отдельный combo-вариант в слот не добавляется.
- Конфликтующие пары одного слота не показываются и не комбинируются.
- Overlay-лестница требует `--overlay-manifest` и
  `VIDEO_UNIQ_ENGINE_ASSET_ROOTS`. При `overlay_probability < 1` допустим
  `probability_skip`; для max ожидается `apply`. В approval/evidence
  фиксируются case id и результат применения, без абсолютных путей.

Проверки свипа: `report.ok`, отсутствие integrity-`failures`, для overlay —
`decision`/`asset_id`/`manifest_sha256`, детерминизм повторного прогона и
просмотр контактных листов. Метрики сходства и визуальные пороги не
используются. Content-id запускается отдельно как судья уникальности и не
превращается в admission-порог.

### Показ и вердикт

Альбом отправляется пользователю во внешний Telegram с подписью на каждое
значение: эффект/семейство, слот, значение/диапазон, voice/music и case id.
Пользователь отвечает явно в формате «ок / перебор / херня» или
корректировкой:

- «ок» — значение/диапазон принят;
- «перебор» — слишком сильное значение или эффект отклонён: не включать и не
  превышать;
- «херня» — эффект/значение отклонён;
- корректировка записывается дословно и переводится в принятый диапазон;
  неоднозначность или неполнота — `needs-decision`.

Самое сильное принятое значение задаёт итоговый диапазон; отклонённые
значения исключаются. Если не принято ни одно значение, эффект отклоняется
или готовится более слабая лестница; approval не создаётся. «Перебор» уже на
минимуме — тот же исход; утверждать непоказанное значение нельзя.

## Запись visual_approval

Approval-файл `calibration/approvals/<version>.json` сохраняет существующие
ключи (`schema_version`, `version`, `status`, `approver`, `date`,
`confirmation`, `report`, `report_sha256`, `report_markdown`,
`report_markdown_sha256`, `approved_family_ids`, `approved_profile_ids`) и
добавляет объект `visual_approval`:

```json
{
  "visual_approval": {
    "date": "2026-12-22",
    "messages": ["дословное сообщение пользователя с вердиктом"],
    "ladders": [{
      "family_id": "family/segment-speed",
      "effect": "segment_speed",
      "slot": "segment_speed",
      "values": [
        {"case_id": "ladder-segment-speed-090", "params": {"factor_min": 0.90, "factor_max": 0.90}},
        {"case_id": "ladder-segment-speed-095", "params": {"factor_min": 0.95, "factor_max": 0.95}},
        {"case_id": "ladder-segment-speed-100", "params": {"factor_min": 1.00, "factor_max": 1.00}},
        {"case_id": "ladder-segment-speed-105", "params": {"factor_min": 1.05, "factor_max": 1.05}},
        {"case_id": "ladder-segment-speed-110", "params": {"factor_min": 1.10, "factor_max": 1.10}}
      ],
      "accepted": {"factor_min": 0.90, "factor_max": 1.05},
      "verdict": "дословный вердикт по лестнице"
    }],
    "control": {
      "case_id": "control-all-slots-max",
      "description": "все слоты на максимуме, voice+music",
      "date": "2026-12-22",
      "verdict": "ок",
      "message": "дословное сообщение пользователя"
    }
  }
}
```

Правила записи:

- `date` — ISO-дата фактического подтверждения; `messages` — дословные
  сообщения/вердикты пользователя, без пересказа;
- `ladders` — по объекту на лестницу: `family_id`/`effect`, `slot`, `values`
  (4–6 значений с case id и параметрами), `accepted` (принятый диапазон или
  значение) и `verdict`; `accepted` совпадает с фактическими
  ranges/params семейства;
- `control` — `case_id`/описание, `date`, `verdict`, `message`;
- метрики сходства и визуальные пороги в approval не записываются; approval
  без `visual_approval` или без явного подтверждения пользователя не
  считается approved;
- approval v0.1.0 не изменяется; для v0.2 используется отдельный файл
  `calibration/approvals/v0.2.0.json`.

## Граничные случаи

- **Частичное подтверждение.** Диапазон ограничен самым сильным принятым
  значением; отклонённые исключены; сообщения и вердикты — дословно.
- **«Перебор» на минимуме.** Эффект отклоняется или показывается более слабая
  лестница; непоказанное значение не утверждается, вердикт фиксируется.
- **Range-эффект.** Чистые min/max — отдельные endpoint-кейсы; промежуточные
  значения обязательны.
- **Overlay.** Без манифеста и `VIDEO_UNIQ_ENGINE_ASSET_ROOTS` лестница
  недействительна; `probability_skip` только при вероятности меньше 1, для max
  ожидается `apply`.
- **Комбинации.** Max spot-check — 2 клипа voice+music на максимуме или
  пропуск; конфликтующие пары одного слота не показываются; контроль всех
  слотов на максимуме покрывает худший случай. Если контроль отклонён, любая
  комбинация не считается слабее без коррекции.
- **Неоднозначное подтверждение.** Нет даты, явного вердикта или ответ не
  относится к конкретной лестнице — `visual_approval` не заполняется,
  admission возвращает `needs-decision`; старое «всё одобряю» без контекста
  подтверждением не является.
- **Не пробили.** Матрица pass/fail зафиксирована, admission не выдумывается;
  следующий круг — новая проба и новые лестницы.
- **Пересечение с qc-WO.** Удалённые проверки не возвращаются; QC остаётся
  integrity-only.

## Чеклист команд

```bash
# 1. Корпус и smoke-кейс
uv run python -m video_uniq_engine.calibration verify \
  --manifest calibration/corpus/manifest.json \
  --corpus-dir "${VIDEO_UNIQ_ENGINE_CORPUS_DIR}"

# 2. Лестница: cases-файл с одним CalibrationCase на значение, только tune
uv run python -m video_uniq_engine.calibration sweep \
  --manifest calibration/corpus/manifest.json --split tune \
  --corpus-dir "${VIDEO_UNIQ_ENGINE_CORPUS_DIR}" \
  --cases "<ladder-cases.json>" --output-dir "<new-output-dir>"
# Для overlay: --overlay-manifest "<overlay-manifest.json>" и VIDEO_UNIQ_ENGINE_ASSET_ROOTS

# 3. Финальный held-out — один раз на версию, после admission
uv run python -m video_uniq_engine.calibration baseline \
  --manifest calibration/corpus/manifest.json --split heldout \
  --corpus-dir "${VIDEO_UNIQ_ENGINE_CORPUS_DIR}" \
  --approvals calibration/approvals/<version>.json \
  --output-dir "<new-output-dir>"

# 4. Профили, генератор и контракт рендера
uv run pytest tests/unit/render tests/unit/cli -q --no-cov
uv run pytest tests/integration/render/test_production_contract.py -q --no-cov
uv run pytest -m live tests/integration/calibration -q --no-cov

# 5. Гейт репозитория и CI
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
```

## Обязательные артефакты и инварианты

- `report.json`/`report.md` свипа, контактные листы (`contact_sheets/`),
  integrity-проверки и размеры; ни один провал не удаляется. Каждый провал
  сохранён в `failures/` с `failure.json` и `rerun-case.json`, чтобы ошибка
  воспроизводилась одной командой стенда.
- Матрица пробы: pass/fail по парам и failure codes (`video_fingerprint_match`,
  `audio_fingerprint_match`), `judge_version`; без scores и порогов.
- Итоговый evidence лежит в `calibration/reports/` и указан в
  `ProfileFamily.evidence`; без него `approved` невозможен.
- Approval содержит хэши `summary.json` и `summary.md`, относительные пути и
  `visual_approval`; отсутствие подтверждения — `needs-decision`.
- Изменение диапазона или эффекта проходит процесс заново: старые evidence не
  переносятся молча; при смене `judge_version` замеры и лестницы перемеряются.
- `FAMILIES`, `SLOT_OPTIONS`, approvals, summary, evidence и case JSON не
  редактируются вручную в обход admission.

## Самопроверка навыка

- Названия и порядок слотов совпадают с `CHANNEL_SLOTS` и `SLOT_OPTIONS` в
  `src/video_uniq_engine/render/channel_profiles.py`.
- Поля `visual_approval` (`date`, `messages`, `ladders`, `control`) совпадают с
  admission-контрактом; формат вердикта — «ок / перебор / херня».
- Судья описан как чёрный ящик: только pass/fail, failure codes и
  `judge_version`; tune отделён от held-out; цикл обновления судьи на месте;
  формулировки не противоречат integrity-only QC.
