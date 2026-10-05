#!/usr/bin/env bash
# ==============================================================================
# AdaptiveLearn AI — Rollback Execution Script
# ==============================================================================
# Usage:
#   ./deploy/rollback.sh <staging|production> [TARGET_RELEASE_TAG] [--downgrade REVISION]
#
# Examples:
#   ./deploy/rollback.sh staging
#   ./deploy/rollback.sh production v0.1.0
#   ./deploy/rollback.sh production v0.1.0 --downgrade 0006_ai_monitoring_system
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

if [ $# -lt 1 ]; then
    echo "Usage: $0 <staging|production> [TARGET_RELEASE_TAG] [--downgrade REVISION]"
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
    echo "Error: Configuration file not found: ${ENV_FILE}"
    exit 1
fi

CURRENT_STATE_FILE="${SCRIPT_DIR}/state/${DEPLOY_ENV}_current_release.txt"
PREV_STATE_FILE="${SCRIPT_DIR}/state/${DEPLOY_ENV}_previous_release.txt"

TARGET_TAG=""
DOWNGRADE_REV=""

while [ $# -gt 0 ]; do
    case "$1" in
        --downgrade)
            DOWNGRADE_REV="$2"
            shift 2
            ;;
        *)
            if [ -z "${TARGET_TAG}" ]; then
                TARGET_TAG="$1"
            fi
            shift
            ;;
    esac
done

if [ -z "${TARGET_TAG}" ]; then
    if [ -f "${PREV_STATE_FILE}" ]; then
        TARGET_TAG="$(cat "${PREV_STATE_FILE}" | tr -d '[:space:]')"
    else
        echo "Error: No target release tag specified and no previous release recorded in ${PREV_STATE_FILE}."
        exit 1
    fi
fi

CURRENT_TAG="$(cat "${CURRENT_STATE_FILE}" 2>/dev/null | tr -d '[:space:]' || echo "unknown")"

echo "================================================================================"
echo "AdaptiveLearn AI: Executing Rollback"
echo "Environment:      ${DEPLOY_ENV}"
echo "Current Release:  ${CURRENT_TAG}"
echo "Rollback Target:  ${TARGET_TAG}"
if [ -n "${DOWNGRADE_REV}" ]; then
echo "Migration Target: ${DOWNGRADE_REV}"
fi
echo "Timestamp:        $(date -u +"%Y-%m-%d %H:%M:%SZ")"
echo "================================================================================"

# Source env
set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

# 1. Downgrade schema if explicitly requested
if [ -n "${DOWNGRADE_REV}" ]; then
    echo ""
    echo "--> 1. Downgrading database schema to revision '${DOWNGRADE_REV}'..."
    RELEASE_TAG="${CURRENT_TAG}" "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" exec -T backend alembic downgrade "${DOWNGRADE_REV}"
    echo "    [OK] Database schema downgraded."
fi

# 2. Re-deploy target release tag
echo ""
echo "--> 2. Redeploying containers with target release tag '${TARGET_TAG}'..."
RELEASE_TAG="${TARGET_TAG}" "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" up -d --remove-orphans backend gateway

echo "    Waiting for services to become healthy..."
RETRIES=30
until RELEASE_TAG="${TARGET_TAG}" "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" ps --format '{{.Service}} {{.Health}}' | grep -q "backend healthy" && \
      RELEASE_TAG="${TARGET_TAG}" "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" ps --format '{{.Service}} {{.Health}}' | grep -q "gateway healthy"; do
    RETRIES=$((RETRIES - 1))
    if [ ${RETRIES} -le 0 ]; then
        echo "Error: Services failed to become healthy during rollback."
        RELEASE_TAG="${TARGET_TAG}" "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" logs backend gateway
        exit 1
    fi
    sleep 2
done
echo "    [OK] Services healthy."

# 3. Smoke verification
echo ""
echo "--> 3. Running smoke verification on rolled-back services..."
SMOKE_TARGET_URL="${SMOKE_BASE_URL:-http://localhost:${GATEWAY_HTTP_PORT:-80}}"
SMOKE_ARGS=("${SMOKE_TARGET_URL}")
if [ -n "${FIRST_SUPERUSER:-}" ] && [ -n "${FIRST_SUPERUSER_PASSWORD:-}" ]; then
    SMOKE_ARGS+=("${FIRST_SUPERUSER}" "${FIRST_SUPERUSER_PASSWORD}")
fi
if [ "${SMOKE_INSECURE:-false}" = "true" ]; then
    SMOKE_ARGS+=("--insecure")
fi

"${SCRIPT_DIR}/smoke-test.sh" "${SMOKE_ARGS[@]}"

# 4. Update state
echo "${TARGET_TAG}" > "${CURRENT_STATE_FILE}"
echo ""
echo "================================================================================"
echo "ROLLBACK COMPLETED SUCCESSFULLY!"
echo "Active Release: ${TARGET_TAG}"
echo "================================================================================"
