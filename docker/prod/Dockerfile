# Production image for video-uniq-engine.
# Python base image is pinned by multi-arch digest (python:3.12-slim-bookworm).
ARG PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:77ef0923e54ba27cd858ab39addb22d0e6cddb22165b8618429c9065dbf3fe68

# Static FFmpeg/ffprobe from BtbN FFmpeg-Builds, pinned by release URL and SHA-256.
# Build: n8.0.1-66-g27b8d1a017 (2026-02-28), GPL 8.0; includes libx264, AAC and libvmaf.
ARG FFMPEG_URL=https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-02-28-12-59/ffmpeg-n8.0.1-66-g27b8d1a017-linux64-gpl-8.0.tar.xz
ARG FFMPEG_SHA256=26d2ecd0cefba99f9d1ea92252a3a4f743a58df4c1c3cf9f8bbaaa40b1fca5b0

FROM ${PYTHON_IMAGE} AS ffmpeg

ARG FFMPEG_URL
ARG FFMPEG_SHA256

RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates; \
    rm -rf /var/lib/apt/lists/*; \
    for attempt in 1 2 3; do \
        if python3 -c 'import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])' "${FFMPEG_URL}" /tmp/ffmpeg.tar.xz; then \
            break; \
        fi; \
        if [ "${attempt}" = "3" ]; then exit 1; fi; \
        sleep 5; \
    done; \
    echo "${FFMPEG_SHA256}  /tmp/ffmpeg.tar.xz" | sha256sum -c -; \
    mkdir -p /tmp/ffmpeg; \
    python3 -c 'import sys, tarfile; tarfile.open(sys.argv[1]).extractall(sys.argv[2], filter="data")' /tmp/ffmpeg.tar.xz /tmp/ffmpeg; \
    install -m 0755 /tmp/ffmpeg/ffmpeg-*/bin/ffmpeg /usr/local/bin/ffmpeg; \
    install -m 0755 /tmp/ffmpeg/ffmpeg-*/bin/ffprobe /usr/local/bin/ffprobe; \
    rm -rf /tmp/ffmpeg /tmp/ffmpeg.tar.xz; \
    ffmpeg -version; \
    ffprobe -version; \
    ffmpeg -hide_banner -encoders | grep -q ' libx264 '; \
    ffmpeg -hide_banner -encoders | grep -q ' aac '; \
    ffmpeg -hide_banner -filters | grep -q ' libvmaf '; \
    ffmpeg -hide_banner -filters | grep -q ' tile '

FROM ${PYTHON_IMAGE} AS builder

ARG UV_VERSION=0.13.13

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1

RUN python3 -m pip install --no-cache-dir "uv==${UV_VERSION}"

WORKDIR /build
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY calibration/reports ./calibration/reports

RUN uv sync --frozen --no-dev --no-editable

FROM ${PYTHON_IMAGE} AS runtime

ARG VIDEO_UNIQ_ENGINE_COMMIT=unknown

ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIDEO_UNIQ_ENGINE_COMMIT="${VIDEO_UNIQ_ENGINE_COMMIT}"

RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --create-home --shell /usr/sbin/nologin app \
    && install -d -o app -g app /work

COPY --from=ffmpeg /usr/local/bin/ffmpeg /usr/local/bin/ffprobe /usr/local/bin/
COPY --from=builder /opt/venv /opt/venv

RUN video-uniq-engine --version \
    && ffmpeg -version >/dev/null \
    && ffprobe -version >/dev/null

USER app
WORKDIR /work

CMD ["video-uniq-engine"]
