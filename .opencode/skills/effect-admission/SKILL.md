---
name: effect-admission
description: Допуск нового эффекта или изменения диапазона параметров в production-профили через калибровочный стенд, evidence и подтверждение пользователя.
---

# Допуск эффекта и диапазона

Скилл описывает единственный путь, которым новый эффект или изменённый
диапазон параметров попадает в generation-семейство профилей со статусом
`approved`. Ручное добавление в `FAMILIES` без стенда, evidence и
подтверждения пользователя запрещено.

## Когда применять

- новый эффект в `EFFECT_REGISTRY`;
- изменение существующих `*_min`/`*_max` или литеральных параметров эффекта;
- повышение семейства `candidate` → `approved`;
- расширение бюджета искажений семейства.

## Процесс

1. **Регистрация эффекта.** Добавить реализацию и типизированную модель
   параметров, зарегистрировать в `src/video_uniq_engine/effects/registry.py`
   (или в реестре волны). `build_profile` должен принимать эффект и все
   его диапазоны; неизвестный эффект и параметры вне контракта отклоняются.
2. **Соло-свип на корпусе.** Через калибровочный стенд прогнать эффект
   отдельно на всех роликах корпуса (`voice` и `music`), сохранив отчёт,
   контактные листы, аудио-метрики и все провалы с rerun-спецификациями.
3. **Границы и безопасный запас.** По соло-свипу определить рабочие границы
   параметров, отнять безопасный запас на худший ролик/категорию и записать
   диапазоны-кандидаты в `ProfileFamily(status="candidate")`.
4. **Комбинации и бюджет.** Проверить сочетания эффектов будущего семейства
   (и соседних семейств) на корпусе: integrity QC (time-map aware для
   временных эффектов), аудио-метрики и размер бюджета искажений. Семейство не
   шире подтверждённого бюджета; провалы воспроизводятся из сохранённых
   артефактов.
5. **Контактные листы и аудио на границах.** Отдельно просмотреть кадры
   контактных листов и аудио-метрики на нижней и верхней границах каждого
   диапазона; границы, где появился артефакт, не включать.
6. **Подтверждение пользователя и approval.** Показать пользователю отчёт,
   диапазоны, бюджет и границы; без явного подтверждения пользователя статус
   `approved` не выставляется и approval не записывается.
7. **Approved-семейство с evidence.** Записать итоговый отчёт в
   `calibration/reports/` (JSON), добавить/обновить `ProfileFamily` в
   `src/video_uniq_engine/render/profile_family_data.py` (`FAMILIES`):
   `status="approved"`, непустой `effects`, относительный `evidence` внутри
   `calibration/reports/`, неотрицательный `budget`, и зафиксировать approval в
   `calibration/approvals/` (для текущего релиза —
   `calibration/approvals/v0.1.0.json`). Gate в
   `src/video_uniq_engine/render/profile_families.py` отклоняет `approved` без
   существующего evidence, с пустым `effects` или невалидным профилем.
8. **Регрессионные тесты и CI.** Добавить unit/integration-тесты генерации и
   рендера с фикстурой семейства; проверить детерминизм `profile_id`,
   `profile_not_calibrated` для candidate-only, неизменность явных профилей.

## Чеклист команд

```bash
# 1. Корпус и smoke-кейс
uv run python -m video_uniq_engine.calibration verify \
  --manifest calibration/corpus/manifest.json \
  --corpus-dir "${VIDEO_UNIQ_ENGINE_CORPUS_DIR}"

# 2. Соло-свип и комбинации; output-dir должен быть новым или пустым
uv run python -m video_uniq_engine.calibration sweep \
  --manifest calibration/corpus/manifest.json \
  --corpus-dir "${VIDEO_UNIQ_ENGINE_CORPUS_DIR}" \
  --cases calibration/cases/smoke.json \
  --output-dir "<new-output-dir>"

# 3. Профили, генератор и контракт рендера
uv run pytest tests/unit/render -q --no-cov
uv run pytest tests/unit/cli -q --no-cov
uv run pytest tests/integration/render/test_production_contract.py -q --no-cov
uv run pytest -m live tests/integration/calibration -q --no-cov

# 4. Гейт репозитория и CI
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
```

## Обязательные артефакты

- `report.json`/`report.md` свипа, контактные листы (`contact_sheets/`),
  integrity- и аудио-метрики; ни один провал не удаляется.
- Каждый провал сохранён в `failures/` с `failure.json` и `rerun-case.json`,
  чтобы ошибка воспроизводилась одной командой стенда.
- Итоговый approval-отчёт лежит в `calibration/reports/` и указан в
  `ProfileFamily.evidence`; без него `approved` невозможен.
- Изменение диапазона или эффекта проходит процесс заново: старые evidence
  не переносятся молча.
