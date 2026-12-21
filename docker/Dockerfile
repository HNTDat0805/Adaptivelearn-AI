# Multi-stage production Dockerfile for AdaptiveLearn AI Backend
#
# Reproducibility: every base image is pinned by tag AND digest, and Python
# dependencies are installed strictly from pyproject.toml + uv.lock (`--frozen`).
# To bump a base image, resolve the new digest with:
#   docker buildx imagetools inspect <image>:<tag>

# Stage 1: Build & Dependency Resolution
FROM python:3.12-slim-bookworm@sha256:54c85f3c47607a77f32adec749d3c81d1348bf25833671f512b26a9b6d778cb3 AS builder

# uv binary, pinned (matches the version used by CI and local development)
COPY --from=ghcr.io/astral-sh/uv:0.12.22@sha256:f513a91fc62fe7c17567eee97230dd198e43edb8a9fbecca843714a4358fe1bc /uv /uvx /bin/

WORKDIR /app

# Enable bytecode compilation and frozen sync
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# Copy dependency specifications
COPY pyproject.toml uv.lock ./

# Install production dependencies only into .venv
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

# Copy source code, migrations, and build project package
COPY backend ./backend
COPY README.md ./
COPY alembic.ini ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev


# Stage 2: Minimal Runtime Environment
FROM python:3.12-slim-bookworm@sha256:54c85f3c47607a77f32adec749d3c81d1348bf25833671f512b26a9b6d778cb3 AS runner

# Release traceability: release -> exact commit -> exact image
ARG APP_VERSION=dev
ARG VCS_REF=unknown
LABEL org.opencontainers.image.title="adaptivelearn-backend" \
      org.opencontainers.image.source="https://github.com/HNTDat0805/Adaptivelearn-AI" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${VCS_REF}"

WORKDIR /app

# Create non-root system group and user
RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /bin/sh -d /app appuser && \
    mkdir -p /app/storage_data && \
    chown -R appuser:appgroup /app/storage_data

# Copy virtual environment and project from builder
COPY --from=builder --chown=appuser:appgroup /app/.venv /app/.venv
COPY --from=builder --chown=appuser:appgroup /app/backend /app/backend
COPY --from=builder --chown=appuser:appgroup /app/pyproject.toml /app/pyproject.toml
COPY --from=builder --chown=appuser:appgroup /app/alembic.ini /app/alembic.ini
COPY --chown=appuser:appgroup docker/entrypoint.sh /app/entrypoint.sh
RUN sed -i 's/\r$//' /app/entrypoint.sh && chmod 755 /app/entrypoint.sh && chown appuser:appgroup /app/entrypoint.sh

# Put virtual environment in PATH.
# WEB_CONCURRENCY is read by uvicorn as the default worker count; override per
# environment through the environment, not by editing the image.
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    APP_ENV=production \
    APP_VERSION=${APP_VERSION} \
    WEB_CONCURRENCY=2

USER appuser

EXPOSE 8000

# Readiness probe: verifies the API can serve traffic (database reachable).
# Redis/storage outages are reported as "degraded" (HTTP 200) by design (ADR-6).
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=4).read()" || exit 1

ENTRYPOINT ["/app/entrypoint.sh"]

# Production server entrypoint. Worker count comes from $WEB_CONCURRENCY and the
# trusted proxy list from $FORWARDED_ALLOW_IPS (both uvicorn-native settings).
# SIGTERM triggers a bounded graceful shutdown.
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--proxy-headers", "--ws-ping-interval", "25", "--ws-ping-timeout", "20", "--timeout-graceful-shutdown", "20"]
