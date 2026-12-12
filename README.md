# video-uniq-engine

Deterministic video processing engine with tested effects and quality control.

The project ships a Python library (`video_uniq_engine`) and a CLI
(`video-uniq-engine`). Video effects arrive in later releases; the bootstrap
release provides the versioned public entry point that Content Factory and
other callers will use through the CLI/JSON contract.

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)

## Installation

```bash
uv sync --all-groups
uv run video-uniq-engine --version
```

The command prints the package version (`0.1.0` in this release) and works
offline: it needs no video, FFmpeg, network, or database.

## Development

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
```

Targeted unit run without coverage:

```bash
uv run pytest tests/unit -q --no-cov
```

The CI workflow runs the same lint, format, type and test commands, plus an
audit gate that compares the branch with `main` and fails only on new findings
in changed files.

## Configuration

No configuration is required for the CLI skeleton. Effect settings will be
documented together with the first effect.

## Tests

- Unit tests live under `tests/unit/`.
- Coverage is branch-based for `src/video_uniq_engine` and must stay at or
  above 90%.
- The `integration`, `live` and `e2e` markers are reserved for later tiers;
  `live` and `e2e` tests are excluded from the default run.
