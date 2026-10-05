#!/usr/bin/env bash
# ==============================================================================
# AdaptiveLearn AI — Automated Release Deployment Script
# ==============================================================================
# Usage:
#   ./deploy/deploy.sh <staging|production> <RELEASE_TAG> [--build]
#
# Examples:
#   ./deploy/deploy.sh staging v0.1.0 --build
#   ./deploy/deploy.sh production v0.1.0
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

if [ $# -lt 2 ]; then
    echo "Usage: $0 <staging|production> <RELEASE_TAG> [--build]"
    exit 1
fi

DEPLOY_ENV="$1"
RELEASE_TAG="$2"
export DEPLOY_ENV
export RELEASE_TAG
BUILD_LOCAL=false

for arg in "$@"; do
    if [[ "${arg}" == "--build" ]]; then
        BUILD_LOCAL=true
    fi
done

if [[ "${DEPLOY_ENV}" != "staging" && "${DEPLOY_ENV}" != "production" ]]; then
    echo "Error: DEPLOY_ENV must be 'staging' or 'production', got '${DEPLOY_ENV}'."
    exit 1
fi

ENV_FILE="${SCRIPT_DIR}/env/${DEPLOY_ENV}.env"
if [ ! -f "${ENV_FILE}" ]; then
    echo "Error: Configuration file not found: ${ENV_FILE}"
    echo "Create it from template: cp ${SCRIPT_DIR}/env/release.env.example ${ENV_FILE}"
    exit 1
fi

# Guard: Ensure no CHANGE_ME placeholders remain in the env file
if grep -q "CHANGE_ME" "${ENV_FILE}"; then
    echo "Error: ${ENV_FILE} contains unconfigured 'CHANGE_ME' placeholders."
    echo "Configure all real credentials before deploying to ${DEPLOY_ENV}."
    grep -n "CHANGE_ME" "${ENV_FILE}" | head -5
    exit 1
fi

mkdir -p "${SCRIPT_DIR}/state"

# Source environment settings safely for deployment script use
set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

# Save current release as previous for rollback reference
CURRENT_STATE_FILE="${SCRIPT_DIR}/state/${DEPLOY_ENV}_current_release.txt"
PREV_STATE_FILE="${SCRIPT_DIR}/state/${DEPLOY_ENV}_previous_release.txt"

if [ -f "${CURRENT_STATE_FILE}" ]; then
    PREV_TAG="$(cat "${CURRENT_STATE_FILE}" | tr -d '[:space:]')"
    echo "${PREV_TAG}" > "${PREV_STATE_FILE}"
    echo "--> Recorded previous release tag: ${PREV_TAG}"
fi

VCS_REF="$(git -C "${REPO_ROOT}" rev-parse --short HEAD 2>/dev/null || echo "unknown")"

echo "================================================================================"
echo "AdaptiveLearn AI: Deploying Release"
echo "Environment: ${DEPLOY_ENV}"
echo "Release Tag: ${RELEASE_TAG}"
echo "Git Commit:  ${VCS_REF}"
echo "Timestamp:   $(date -u +"%Y-%m-%d %H:%M:%SZ")"
echo "================================================================================"

# ------------------------------------------------------------------------------
# 1. Build or Pull Container Images
# ------------------------------------------------------------------------------
if [ "${BUILD_LOCAL}" = true ]; then
    echo ""
    echo "--> 1. Building container images locally with tag '${RELEASE_TAG}'..."
    
    docker build \
        -f "${REPO_ROOT}/docker/Dockerfile" \
        -t "${IMAGE_REGISTRY}/adaptivelearn-backend:${RELEASE_TAG}" \
        --build-arg APP_VERSION="${RELEASE_TAG}" \
        --build-arg VCS_REF="${VCS_REF}" \
        "${REPO_ROOT}"
        
    docker build \
        -f "${REPO_ROOT}/docker/gateway.Dockerfile" \
        -t "${IMAGE_REGISTRY}/adaptivelearn-gateway:${RELEASE_TAG}" \
        --build-arg APP_VERSION="${RELEASE_TAG}" \
        --build-arg VCS_REF="${VCS_REF}" \
        "${REPO_ROOT}"
else
    echo ""
    echo "--> 1. Pulling release images from registry (${IMAGE_REGISTRY})..."
    docker pull "${IMAGE_REGISTRY}/adaptivelearn-backend:${RELEASE_TAG}"
    docker pull "${IMAGE_REGISTRY}/adaptivelearn-gateway:${RELEASE_TAG}"
fi

# ------------------------------------------------------------------------------
# 2. Start Data Infrastructure (PostgreSQL & Redis)
# ------------------------------------------------------------------------------
echo ""
echo "--> 2. Ensuring backing infrastructure (PostgreSQL & Redis) is online..."
"${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" up -d postgres redis

echo "    Waiting for PostgreSQL and Redis to be healthy..."
RETRIES=30
until "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" ps --format '{{.Service}} {{.Health}}' | grep -q "postgres healthy" && \
      "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" ps --format '{{.Service}} {{.Health}}' | grep -q "redis healthy"; do
    RETRIES=$((RETRIES - 1))
    if [ ${RETRIES} -le 0 ]; then
        echo "Error: PostgreSQL or Redis failed to reach healthy state."
        "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" logs postgres redis
        exit 1
    fi
    sleep 2
done
echo "    [OK] PostgreSQL and Redis are healthy."

# ------------------------------------------------------------------------------
# 3. Execute Database Migrations (One-Shot Migrate Service)
# ------------------------------------------------------------------------------
echo ""
echo "--> 3. Running database migrations & baseline initialization..."
# Run the dedicated migrate service. A non-zero exit aborts the release before touching API.
if ! "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" run --rm migrate; then
    echo "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
    echo "FATAL: Database migration failed. Aborting deployment without starting API."
    echo "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
    exit 1
fi
echo "    [OK] Database migrations and initialization applied successfully."

# ------------------------------------------------------------------------------
# 4. Deploy Backend & Gateway Services
# ------------------------------------------------------------------------------
echo ""
echo "--> 4. Launching application services (backend & gateway)..."
"${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" up -d --remove-orphans backend gateway

echo "    Waiting for backend and gateway to reach healthy status..."
RETRIES=30
until "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" ps --format '{{.Service}} {{.Health}}' | grep -q "backend healthy" && \
      "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" ps --format '{{.Service}} {{.Health}}' | grep -q "gateway healthy"; do
    RETRIES=$((RETRIES - 1))
    if [ ${RETRIES} -le 0 ]; then
        echo "Error: Backend or Gateway service failed to reach healthy status."
        "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" logs backend gateway
        exit 1
    fi
    sleep 2
done
echo "    [OK] All containers are running and healthy."

# ------------------------------------------------------------------------------
# 5. Run Post-Deployment Smoke Verification
# ------------------------------------------------------------------------------
echo ""
echo "--> 5. Executing post-deployment smoke verification..."

SMOKE_TARGET_URL="${SMOKE_BASE_URL:-http://localhost:${GATEWAY_HTTP_PORT:-80}}"
SMOKE_ARGS=("${SMOKE_TARGET_URL}")

if [ -n "${FIRST_SUPERUSER:-}" ] && [ -n "${FIRST_SUPERUSER_PASSWORD:-}" ]; then
    SMOKE_ARGS+=("${FIRST_SUPERUSER}" "${FIRST_SUPERUSER_PASSWORD}")
fi

if [ "${SMOKE_INSECURE:-false}" = "true" ]; then
    SMOKE_ARGS+=("--insecure")
fi

if ! "${SCRIPT_DIR}/smoke-test.sh" "${SMOKE_ARGS[@]}"; then
    echo "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
    echo "FATAL: Post-deployment smoke test failed!"
    echo "To rollback to previous release, execute:"
    echo "  ./deploy/rollback.sh ${DEPLOY_ENV}"
    echo "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
    exit 1
fi

# ------------------------------------------------------------------------------
# 6. Finalize Release State
# ------------------------------------------------------------------------------
echo "${RELEASE_TAG}" > "${CURRENT_STATE_FILE}"
echo ""
echo "================================================================================"
echo "DEPLOYMENT SUCCESSFUL!"
echo "Environment:      ${DEPLOY_ENV}"
echo "Active Release:   ${RELEASE_TAG}"
echo "Current State:    ${CURRENT_STATE_FILE}"
echo "================================================================================"
