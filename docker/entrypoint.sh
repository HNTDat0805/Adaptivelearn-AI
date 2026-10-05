#!/bin/sh
# ==============================================================================
# AdaptiveLearn AI - Backend container entrypoint
# ==============================================================================
# Behaviour is controlled by environment variables:
#   RUN_MIGRATIONS    (default: true)  Run `alembic upgrade head` before start.
#   RUN_INITIAL_DATA  (default: true)  Run the idempotent superuser/baseline seed.
#
# Local development (docker-compose.yml) keeps both enabled for convenience.
# Release stacks (deploy/docker-compose.release.yml) disable both on the API
# containers and run them exactly once in the dedicated `migrate` service, so
# that replicas never race on schema changes.
#
# A failing migration or seed is FATAL: the container exits non-zero and the
# release is reported as failed instead of starting against an unknown schema.
# ==============================================================================
set -eu

log() {
    echo "[entrypoint] $*"
}

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    log "Applying database migrations (alembic upgrade head)..."
    alembic upgrade head
    log "Database migrations applied."
else
    log "Skipping database migrations (RUN_MIGRATIONS=${RUN_MIGRATIONS:-})."
fi

if [ "${RUN_INITIAL_DATA:-true}" = "true" ]; then
    log "Initializing database baseline data..."
    python3 -m backend.app.initial_data
else
    log "Skipping baseline data initialization (RUN_INITIAL_DATA=${RUN_INITIAL_DATA:-})."
fi

# exec so the server becomes PID 1's direct child and receives SIGTERM for
# graceful shutdown.
exec "$@"
