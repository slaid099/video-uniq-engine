# video-uniq-engine

Deterministic video processing engine with tested effects and quality control.

The project ships a Python library (`video_uniq_engine`) and a CLI
(`video-uniq-engine`). The first vertical slice renders one input file with the
`segment_speed` effect, verifies the result with an independent QC pass and
writes a deterministic JSON manifest. Content Factory and other callers use the
versioned CLI/JSON contract.

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- FFmpeg with `ffprobe` on `PATH` (`libx264` and AAC encoders are required)

## Installation

```bash
uv sync --all-groups
uv run video-uniq-engine --version
```

## Docker image

The production image is published to `ghcr.io/slaid099/video-uniq-engine`.
Images built from pushes to `main` are tagged with the full commit SHA
(`sha-<commit>`); git tags `v*` additionally publish a `v<version>` tag after
verifying that the tag matches `video_uniq_engine.__version__`. Pull requests
build and smoke-test the image without pushing. The cleanup workflow keeps the
newest 10 package versions.

The image pins every part of the runtime:

- Python base: `python:3.12-slim-bookworm` by digest in
  `docker/prod/Dockerfile`.
- Python dependencies: installed with `uv sync --frozen --no-dev` from the
  committed `uv.lock`.
- FFmpeg/ffprobe: static build
  `ffmpeg-n8.0.1-66-g27b8d1a017-linux64-gpl-8.0` from
  [BtbN FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/tag/autobuild-2026-02-28-12-59)
  (includes `libx264`, AAC and `libvmaf`), pinned by URL and SHA-256
  `26d2ecd0cefba99f9d1ea92252a3a4f743a58df4c1c3cf9f8bbaaa40b1fca5b0`
  in `docker/prod/Dockerfile`.
- Runtime user: unprivileged `app` (UID/GID `10001`), working directory
  `/work`. Mounted input/output/result directories must be writable by UID
  `10001` so the engine can write its temporary files in the destination
  directory.
- Build arg `VIDEO_UNIQ_ENGINE_COMMIT` (default `unknown`) is exported as
  `VIDEO_UNIQ_ENGINE_COMMIT` in the container environment.

```bash
docker run --rm ghcr.io/slaid099/video-uniq-engine:sha-<commit> \
  video-uniq-engine --version

docker build \
  -f docker/prod/Dockerfile \
  --build-arg VIDEO_UNIQ_ENGINE_COMMIT="$(git rev-parse HEAD)" \
  -t video-uniq-engine:local .
```

The GHCR package must be public for anonymous pulls (the workflow logs a
warning when anonymous pull fails). If it is private, the repository owner
switches it once in GitHub under Packages -> `video-uniq-engine` -> Package
settings -> Change visibility -> Public, then verifies without credentials:

```bash
docker logout ghcr.io
docker pull ghcr.io/slaid099/video-uniq-engine:sha-<commit>
```

## Usage

Create a job document with absolute paths. The input must exist, the output and
result must not exist, and the output directory must already exist.

```json
{
  "schema_version": 1,
  "input": "/absolute/input.mp4",
  "output": "/absolute/output.mp4",
  "seed": 42,
  "recipe": {
    "effects": [
      {
        "name": "segment_speed",
        "params": {
          "intensity_min": 0.04,
          "intensity_max": 0.08,
          "factor_min": 0.96,
          "factor_max": 1.04,
          "distribution": "uniform"
        }
      }
    ]
  }
}
```

Render one job:

```bash
uv run video-uniq-engine render \
  --job /absolute/job.json \
  --result /absolute/result.json
```

The command runs a single FFmpeg process (`filter_complex` with `trim`/`setpts`,
`atrim`/`asetpts`/`atempo` and `concat`), writes the output atomically through a
temporary file in the destination directory, and then writes the result JSON
with version information, the job seed, SHA-256 digests, durations, segments,
parameters, QC checks and stage timings.

Exit code `0` means the output was published and QC passed. Any validation,
FFmpeg, write or QC failure returns a non-zero code and writes a `failed` result
with an `error.code` and a safe message. Existing output or result files are
never overwritten.

Segment lengths come from `duration * intensity_min/max`, speeds from
`factor_min/max`, every boundary is aligned to a frame, and a tail shorter than
`max(2 / fps, 0.05)` seconds is merged into the previous segment. The effect
derives its RNG seed from `SHA256("<seed>:segment_speed")`, so the same job and
seed always produce the same segments and filter graph. Every audio branch is
padded and trimmed to its scaled segment duration, so per-segment `atempo`
latency cannot accumulate into A/V drift.

QC derives the acceptable nominal frame-rate band from the planned segment
speeds, so the full `0.5..2.0` factor range passes while real resampling such as
30 -> 25 fps still fails.

FFmpeg 8 preserves frame-rate metadata in `setpts` by default, which quantizes
scaled timestamps to the source rate and drops frames under `-fps_mode vfr`.
The graph therefore adds `setpts=...:strip_fps=1` on FFmpeg 8 and newer; FFmpeg
7 keeps its existing finer-timebase behavior.

## Development

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
```

Targeted runs without coverage:

```bash
uv run pytest tests/unit -q --no-cov
uv run pytest tests/integration -q --no-cov
```

Integration tests generate their own synthetic video and audio with FFmpeg and
do not commit binary fixtures. The CI workflow installs FFmpeg before pytest
and runs the same lint, format, type and test commands, plus an audit gate that
compares the branch with `main` and fails only on new findings in changed files.

## Configuration

There is no global configuration file. Every render reads its job JSON, and
the CLI stays on `argparse`. Runtime dependencies are `pydantic>=2` for the job
and result schemas and `numpy>=2` for deterministic QC frame analysis.

## Tests

- Unit tests live under `tests/unit/` and cover schemas, seed/RNG order, segment
  boundaries, FFmpeg argument handling, QC classification and atomic failures.
- Integration tests live under `tests/integration/` and cover a real render,
  deterministic segments, video-only input, already-uniform scenes and rejected
  streams or frame sizes.
- Coverage is branch-based for `src/video_uniq_engine` and must stay at or
  above 90%.
- The `integration`, `live` and `e2e` markers are reserved for test tiers;
  `live` and `e2e` tests are excluded from the default run.
