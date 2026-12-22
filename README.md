# video-uniq-engine

Deterministic video processing engine with tested effects, calibrated profile
families and quality control.

The project ships a Python library (`video_uniq_engine`) and a CLI
(`video-uniq-engine`). Callers submit a versioned production request or a
legacy job, the engine plans effects deterministically, renders through FFmpeg,
verifies the result with an independent QC runtime guard and writes a JSON
result manifest. Content Factory and other callers use only the CLI/JSON
contract.

Current release: `0.1.0` (first public git tag `v0.1.0`).

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- FFmpeg with `ffprobe` on `PATH` (`libx264` and AAC are required)

Runtime Python dependencies are `pydantic>=2` for schemas, `numpy>=2` and
`opencv-python-headless>=4.10,<5` for deterministic QC frame analysis.
Dev tools (`pytest`, `pytest-cov`, `ruff`, `mypy`) live in the dev dependency
group.

## Installation

```bash
uv sync --all-groups
uv run video-uniq-engine --version
uv run video-uniq-engine profiles --json
```

## CLI

### Production request

The production contract accepts only paths, an engine-owned `profile` id, a
non-negative `copy_index`, a non-negative `attempt` and an optional 64-bit
unsigned `--seed`:

```bash
uv run video-uniq-engine render \
  --input /absolute/input.mp4 \
  --output /absolute/attempt/output.mp4 \
  --profile calib/color-12 \
  --copy-index 3 \
  --attempt 1 \
  --result /absolute/attempt/result.json
```

Add `--seed 42` to pin the concrete effect draws. Without `--seed` the engine
derives the seed from `SHA256(source_sha256, profile, recipe_version,
copy_index, attempt)`; the same request tuple always reproduces the same seed,
plan, filter graph and output bytes. Another attempt changes the derived seed.
The output and result files must not exist yet and their parent directories
must already exist.

An optional external overlay manifest supplies a deterministic overlay pool for
profiles that contain the `overlay` effect. The example below requires the id
of a registered profile that actually includes `overlay`; none of the approved
v0.1.0 profiles does, and passing a manifest with any of them fails closed with
`invalid_job` before rendering:

```bash
uv run video-uniq-engine render \
  --input /absolute/input.mp4 \
  --output /absolute/attempt/output.mp4 \
  --profile overlay-profile-id \
  --overlay-manifest /absolute/overlays.json \
  --copy-index 3 --attempt 1 \
  --result /absolute/attempt/result.json
```

The manifest is strict JSON: `{"schema_version": 1, "overlays": [{"id",
"path", "sha256"}]}`. It must be non-empty with unique ids and paths; each
`path` is relative POSIX inside `VIDEO_UNIQ_ENGINE_ASSET_ROOTS`, has a
supported overlay extension, resolves without symlink escape, is a regular
file whose `sha256` matches its bytes, and probes as media. Invalid manifests,
path escapes, hash mismatches or a profile without the `overlay` effect fail
closed before rendering. Entries are sorted by `id` and the choice/roll is
deterministic from `profile_id` and seed, independent of manifest entry order
and asset directory contents. The manifest digest, chosen overlay `id`/sha256,
roll and apply/skip decision are recorded in the result (`overlay`) and the
`--overlay-manifest` path is included in `repeat_command`. Without the flag,
existing profiles keep the `overlay_dir` behaviour.

`--dry-run` validates the request, resolves the profile, probes the source,
plans effects and prints the JSON plan to stdout without writing an output or
result file and without touching existing files:

```bash
uv run video-uniq-engine render ... --dry-run
```

A completed result is schema version 2 and carries the passport and replay
fields `engine_version`, `engine_commit`, `input_path`, `output_path`,
`repeat_command`, `profile`, `recipe_version`, `copy_index`, `attempt`,
`seed`, digests, durations, effects, QC checks and `timings_ms`. A failed
non-dry-run render is fail-closed: exit code `1` with a `failed` result
carrying `error.code`, `error.retryable`, `error.step` and `error.message`;
dry-run failures write the diagnostic to stderr and touch no files. Unknown
reserved profiles return `unknown_profile`; an id with no approved calibration
family returns the permanent `profile_not_calibrated` error before probing or
rendering.

### Legacy v1 job

`render --job <job.json> --result <result.json>` still accepts a version 1 job
document with one `segment_speed` effect, absolute paths and an explicit
`seed`. It cannot be combined with production flags (`--input`, `--profile`,
`--seed`, `--dry-run`, ...) and resolves to the internal `legacy/job-v1`
profile.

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

### Profile manifest

`video-uniq-engine profiles --json` prints the explicit production profile
manifest sorted by id, with each `recipe_version`. External ids outside the
reserved `legacy/` and `uniq/` namespaces are generated on demand from the
approved profile families; they are not listed in the static manifest.

## Profile generator and admission

External profile ids must match `^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$` without
`..`, empty or `.` segments. Explicit production profiles and registered
profiles take priority; unknown `legacy/...` and `uniq/...` ids fail with
`unknown_profile`.

For a valid external id, `generate_profile` (and therefore
`resolve_profile`) hashes the id with SHA-256 and picks one family from the
approved families sorted by id, so selection does not depend on registry order.
Every `*_min`/`*_max` pair is sampled deterministically within the family
bounds; the derived or explicit render seed chooses concrete values inside
that sampled range. A profile and its `recipe_version` depend only on the
profile id and the approved family set.

`candidate` families are reachable only through the internal calibration stand
API with `allow_candidates=True`; production callers never use them.
Calibrated family data lives in
`src/video_uniq_engine/render/profile_family_data.py`; the admission gate,
evidence check and namespace rules live in
`src/video_uniq_engine/render/profile_families.py`. Approved families require
an existing relative evidence path under `calibration/reports/`.

The v0.1.0 release activates all eight calibrated families from the 12-video
corpus: `family/color` (hue shift 5..15 degrees, narrowed by PR #41),
`family/grain`, `family/microgeometry`, `family/audio`, `family/encoding`,
`family/color-grain`, `family/microgeometry-encoding`,
`family/color-grain-audio`. The ten calibrated profiles from
`calibration/reports/v0.1.0/summary.json` resolve through the production path.
The wheel and image package `calibration/reports/` as package data so the
evidence check resolves in installed packages too; the container smoke test
resolves `calib/color-12`. The user approval record and report hashes are in
`calibration/approvals/v0.1.0.json`.

Effect and range admission follows
`.opencode/skills/effect-admission/SKILL.md`: a new effect or changed range
needs a corpus stand run, evidence under `calibration/reports/`, explicit user
confirmation and an approval record before a family becomes `approved`.

## Calibration stand and corpus

The real 12-video corpus (5 voice, 7 music) is external and is never committed.
`calibration/corpus/manifest.json` lists the relative paths, metadata and
SHA-256 digests. Point the stand or live tests at a corpus root containing those
paths:

```bash
export VIDEO_UNIQ_ENGINE_CORPUS_DIR=/path/to/corpus
uv run python -m video_uniq_engine.calibration verify \
  --manifest calibration/corpus/manifest.json \
  --corpus-dir "${VIDEO_UNIQ_ENGINE_CORPUS_DIR}"

uv run python -m video_uniq_engine.calibration sweep \
  --manifest calibration/corpus/manifest.json \
  --corpus-dir "${VIDEO_UNIQ_ENGINE_CORPUS_DIR}" \
  --cases calibration/cases/smoke.json \
  --output-dir /tmp/calibration-sweep
```

`sweep` renders every case, video and attempt through the production renderer,
writes `report.json`, `report.md`, contact sheets and per-failure evidence with
rerun specs under a new or empty output directory; `--category voice|music`
filters the corpus. Full calibration reports and the numeric summary are in
`calibration/reports/v0.1.0/summary.json` and `summary.md`. Live calibration
tests use the same corpus variable and skip when it is absent:

```bash
uv run pytest -m live tests/integration/calibration -q --no-cov
```

## Runtime integrity guard

Every render runs a fail-closed integrity-only QC pass from
`src/video_uniq_engine/qc/` before publishing. Base checks cover streams,
geometry, timing, frame rate, frame count, decode, color contract, hashes and
crop; source-aware checks cover unexpected black frames, freeze, flicker,
audio level and uniform-color frames. Integrity checks are time-map aware:
trim offsets, segment maps, frame timelines, frame repeats and declared
inserted solid windows are mapped back to source time, so planned retiming does
not create false failures and unmapped gaps are not classified as new black
defects. Similarity and visual-quality scoring are intentionally outside QC;
uniqueness belongs to the local content-id judge and visual quality is left to
user review. Effects declare their integrity expectations through the profile
`qc_profile`; a completed result requires a passing QC report.

## Docker image and GHCR

The production image is published to `ghcr.io/slaid099/video-uniq-engine`.
The `Release` workflow (`.github/workflows/release.yml`) runs on pushes to
`main` and on `workflow_dispatch` with an explicit `tag` input (only from
`main`; other refs skip the job). It verifies that
the tag matches `video_uniq_engine.__version__`, creates the git tag if it is
absent, and builds, smoke-tests and publishes the image with both
`sha-<commit>` and the semver tag (`v0.1.0` for this release). Because a tag
pushed with `GITHUB_TOKEN` does not trigger other workflows, the semver image
is published by the same workflow; an existing tag is never moved and its
semver image is not overwritten. Pull requests build and smoke-test the image
without pushing, and manual `v*` tag pushes are handled by
`.github/workflows/docker-image.yml`. The cleanup workflow keeps the newest 10
package versions.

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
docker run --rm ghcr.io/slaid099/video-uniq-engine:v0.1.0 \
  video-uniq-engine --version

docker build \
  -f docker/prod/Dockerfile \
  --build-arg VIDEO_UNIQ_ENGINE_COMMIT="$(git rev-parse HEAD)" \
  -t video-uniq-engine:local .
```

The GHCR package must be public for anonymous pulls (the release workflow logs
a warning when anonymous pull fails). If it is private, the repository owner
switches it once in GitHub under Packages -> `video-uniq-engine` -> Package
settings -> Change visibility -> Public, then verifies without credentials:

```bash
docker logout ghcr.io
docker pull ghcr.io/slaid099/video-uniq-engine:v0.1.0
```

## Development and CI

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
uv run pytest tests/unit/render tests/unit/cli -q --no-cov
```

The default pytest run excludes `live` and `e2e` markers; integration tests
generate synthetic media with FFmpeg and do not commit binary fixtures.
Coverage is branch-based for `src/video_uniq_engine` and must stay at or above
90%. The CI workflow `.github/workflows/ci.yml` runs `check` (lint, format,
mypy and pytest excluding the slow sweep), `sweep` (the full objective effect
sweep in `tests/integration/sweep`) and the `audit-gate` against the
merge-base with `main`. The Docker image workflow builds and smoke-tests pull
requests without pushing, and the release workflow publishes main and semver
images. The audit limits are 300 lines per file, 50 per function and
`dunder_all = "allowed"`.

## Release 0.1.0

`v0.1.0` is the first public release; the repository had no earlier tags or
releases. It includes the production v2 CLI contract with seed derivation,
`--dry-run`, passport/repeat command and stable error steps, the calibrated
effect set with the encoding effect, deterministic profile generation with the
admission gate, the runtime integrity guard, the
calibration stand with the 12-video corpus report, the approved eight profile
families and ten calibration profiles, the Docker image with pinned FFmpeg and
the GHCR publishing/release workflow.
