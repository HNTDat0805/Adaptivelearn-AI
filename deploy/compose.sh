#!/usr/bin/env bash
# ==============================================================================
# AdaptiveLearn AI — Day-2 Operations Wrapper for Release Stack
# ==============================================================================
# Usage:
#   ./deploy/compose.sh <staging|production> [docker compose command...]
#
# Examples:
#   ./deploy/compose.sh staging ps
#   ./deploy/compose.sh production logs -f backend
#   ./deploy/compose.sh staging exec backend alembic current
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

if [ $# -lt 1 ]; then
    echo "Usage: $0 <staging|production> [compose command...]"
    exit 1
fi

DEPLOY_ENV="$1"
shift

if [[ "${DEPLOY_ENV}" != "staging" && "${DEPLOY_ENV}" != "production" ]]; then
    echo "Error: DEPLOY_ENV must be 'staging' or 'production', got '${DEPLOY_ENV}'."
    exit 1
fi

ENV_FILE="${SCRIPT_DIR}/env/${DEPLOY_ENV}.env"
if [ ! -f "${ENV_FILE}" ]; then
    echo "Error: Environment file not found: ${ENV_FILE}"
    echo "Create it from template: cp ${SCRIPT_DIR}/env/release.env.example ${ENV_FILE}"
    exit 1
fi

# Detect active release tag if not provided in environment
if [ -z "${RELEASE_TAG:-}" ]; then
    STATE_FILE="${SCRIPT_DIR}/state/${DEPLOY_ENV}_current_release.txt"
    if [ -f "${STATE_FILE}" ]; then
        RELEASE_TAG="$(cat "${STATE_FILE}" | tr -d '[:space:]')"
    else
        RELEASE_TAG="v0.1.0"
    fi
fi

# Check for dangerous command: down -v removes persistent volumes!
IS_DOWN=false
for arg in "$@"; do
    if [[ "${arg}" == "down" ]]; then
        IS_DOWN=true
    fi
done

if [ "${IS_DOWN}" = true ]; then
    for arg in "$@"; do
        if [[ "${arg}" == "-v" || "${arg}" == "--volumes" ]]; then
            if [ "${FORCE_DELETE_VOLUMES:-false}" != "true" ]; then
                echo "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
                echo "WARNING: -v/--volumes deletes persistent volumes (database, media, TLS certs)!"
                echo "This is prohibited on release environments."
                echo "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
                read -p "Are you ABSOLUTELY sure you want to delete persistent data? (type 'DELETE_VOLUMES'): " confirm
                if [[ "${confirm}" != "DELETE_VOLUMES" ]]; then
                    echo "Aborted."
                    exit 1
                fi
            fi
        fi
    done
fi

export DEPLOY_ENV
export RELEASE_TAG
export COMPOSE_PROJECT_NAME="adaptivelearn-${DEPLOY_ENV}"

exec docker compose \
    --project-directory "${REPO_ROOT}" \
    -f "${SCRIPT_DIR}/docker-compose.release.yml" \
    --env-file "${ENV_FILE}" \
    "$@"
