# AGENTS.md

Проект: `video-uniq-engine` — публичная библиотека и CLI для
детерминированной обработки видео. Профиль: library + cli.
Версия первого публичного релиза — `0.1.0`, тег `v0.1.0`.

## Стек и layout

Python 3.12, hatchling, `src/`-layout, пакет `video_uniq_engine`. Публичный
вход — `video_uniq_engine.cli:main`, console script `video-uniq-engine`.
Runtime-зависимости: `pydantic>=2`, `numpy>=2`, `opencv-python-headless>=4.10,<5`;
pytest, pytest-cov, ruff и mypy — dev-группа. FFmpeg/ffprobe с `libx264`
и AAC — внешнее требование.

## Границы

- Пакет не импортирует `content_factory`, `video_uniq` и Prefect.
- Content Factory подключается позже только через CLI/JSON-контракт.
- Новый эффект принимается только с unit-тестами и QC-проверкой целостности (time-map aware для временных эффектов).
- Допуск эффектов и диапазонов в профили — по скиллу `.opencode/skills/effect-admission/SKILL.md`.
- Данные семейств — `src/video_uniq_engine/render/profile_family_data.py`,
  gate/evidence/генератор — `src/video_uniq_engine/render/profile_families.py`.
  Production использует только `approved`-семейства; `candidate` доступны
  стенду через `allow_candidates=True`.
- Approval-запись релиза — `calibration/approvals/v0.1.0.json`, числовые
  отчёты — `calibration/reports/v0.1.0/summary.json` и `summary.md`.
  `calibration/reports/` упаковываются в wheel/образ как package data
  (`force-include` в `pyproject.toml`), поэтому evidence-проверка работает и
  в установленном пакете; smoke-тест образа резолвит `calib/color-12`.
  Медиа и персональные данные в репозиторий не коммитятся.

## Гейт

```bash
uv sync --all-groups
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest                          # coverage ≥ 90%
uv run pytest tests/unit -q --no-cov   # targeted-прогон
```

Корпус для `python -m video_uniq_engine.calibration` и live-тестов
(`pytest -m live tests/integration/calibration`) задаётся
`VIDEO_UNIQ_ENGINE_CORPUS_DIR`; без корпуса live-тесты пропускаются.
В CI дополнительно работают jobs `check`, `sweep`, `audit-gate` и
Docker-сборка на PR; релизный workflow `.github/workflows/release.yml`
создаёт тег `v<version>` и публикует semver-образ в GHCR. audit-gate:
движок agent-skills закреплён на `v0.7.0`, `--scope changed`, baseline
строится от merge-base с `origin/main` и не коммитится. Лимиты аудита:
300 строк на файл, 50 на функцию, `dunder_all = "allowed"`.
