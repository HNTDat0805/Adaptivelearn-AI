# Gateway image: builds the SPA from source and serves it behind Caddy, which
# also reverse-proxies the API. Build context is the repository root:
#   docker build -f docker/gateway.Dockerfile -t adaptivelearn-gateway .
#
# Reproducibility: base images pinned by tag + digest; frontend dependencies are
# installed strictly from frontend/bun.lock (`--frozen-lockfile`, no fallback).

# Stage 1: build the single-page application
FROM oven/bun:1.3.14-alpine@sha256:5acc90a93e91ff07bf72aa90a7c9f0fa189765aec90b47bdbf2152d2196383c0 AS build

WORKDIR /src/frontend

COPY frontend/package.json frontend/bun.lock ./
RUN bun install --frozen-lockfile

COPY frontend/ ./

# The API is served from the same origin through the gateway, so the client uses
# relative URLs by default. Override only if the API lives on another origin.
ARG VITE_API_URL=""
ENV VITE_API_URL=${VITE_API_URL}

# vite.config.ts emits to ../backend/app/frontend => /src/backend/app/frontend
RUN bun run build


# Stage 2: Caddy runtime serving the bundle and proxying the API
FROM caddy:2.11-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 AS gateway

ARG APP_VERSION=dev
ARG VCS_REF=unknown
LABEL org.opencontainers.image.title="adaptivelearn-gateway" \
      org.opencontainers.image.source="https://github.com/HNTDat0805/Adaptivelearn-AI" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${VCS_REF}"

COPY --from=build /src/backend/app/frontend /srv
COPY deploy/gateway/Caddyfile /etc/caddy/Caddyfile

EXPOSE 80 443

# Liveness of the proxy process (admin API listens on loopback inside the
# container only). End-to-end API reachability is covered by deploy/smoke-test.sh.
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q --spider http://127.0.0.1:2019/config/ || exit 1
