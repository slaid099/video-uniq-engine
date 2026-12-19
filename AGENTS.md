# AGENTS.md

Проект: `video-uniq-engine` — публичная библиотека и CLI для
детерминированной обработки видео. Профиль: library + cli.

## Стек и layout

Python 3.12, hatchling, `src/`-layout, пакет `video_uniq_engine`. Публичный
вход — `video_uniq_engine.cli:main`, console script `video-uniq-engine`.
Runtime-зависимостей нет; pytest, pytest-cov, ruff и mypy — dev-группа.

## Границы

- Пакет не импортирует `content_factory`, `video_uniq` и Prefect.
- Content Factory подключается позже только через CLI/JSON-контракт.
- Новый эффект принимается только с unit-тестами и QC-проверкой.
- Допуск эффектов и диапазонов в профили — по скиллу `.opencode/skills/effect-admission/SKILL.md`.

## Гейт

```bash
uv sync --all-groups
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest                          # coverage ≥ 90%
uv run pytest tests/unit -q --no-cov   # targeted-прогон
```

В CI дополнительно работает audit-gate: движок agent-skills закреплён на
`v0.7.0`, `--scope changed`, baseline строится от merge-base с `origin/main`
и не коммитится. Лимиты аудита: 300 строк на файл, 50 на функцию,
`dunder_all = "allowed"`.
