#!/usr/bin/env bash
# ==============================================================================
# AdaptiveLearn AI — Database Backup Restoration & Verification Script
# ==============================================================================
# Usage:
#   # 1. Non-destructive Verification (Restores into temporary test DB):
#   ./deploy/restore.sh <staging|production> <path_to_dump_file> --verify-only
#
#   # 2. Disaster Recovery Live Restore:
#   ./deploy/restore.sh <staging|production> <path_to_dump_file> --live-restore-confirmed
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

if [ $# -lt 2 ]; then
    echo "Usage:"
    echo "  $0 <staging|production> <DUMP_FILE> --verify-only"
    echo "  $0 <staging|production> <DUMP_FILE> --live-restore-confirmed"
    exit 1
fi

DEPLOY_ENV="$1"
DUMP_FILE="$2"
MODE="${3:-}"

if [[ "${DEPLOY_ENV}" != "staging" && "${DEPLOY_ENV}" != "production" ]]; then
    echo "Error: DEPLOY_ENV must be 'staging' or 'production', got '${DEPLOY_ENV}'."
    exit 1
fi

if [ ! -f "${DUMP_FILE}" ]; then
    echo "Error: Dump file not found: ${DUMP_FILE}"
    exit 1
fi

ENV_FILE="${SCRIPT_DIR}/env/${DEPLOY_ENV}.env"
if [ ! -f "${ENV_FILE}" ]; then
    echo "Error: Configuration file not found: ${ENV_FILE}"
    exit 1
fi

set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

if [ "${MODE}" = "--verify-only" ]; then
    TEST_DB="adaptivelearn_test_restore_$$"
    cleanup_test_db() {
        "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" exec -T postgres dropdb --if-exists -U "${POSTGRES_USER}" "${TEST_DB}" >/dev/null 2>&1 || true
    }
    trap cleanup_test_db EXIT

    echo "================================================================================"
    echo "AdaptiveLearn AI: Verifying Backup Integrity"
    echo "Dump File:       ${DUMP_FILE}"
    echo "Target Test DB:  ${TEST_DB}"
    echo "Timestamp:       $(date -u +"%Y-%m-%d %H:%M:%SZ")"
    echo "================================================================================"

    echo ""
    echo "--> 0. Checking dump archive table of contents..."
    "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" exec -T postgres pg_restore -l < "${DUMP_FILE}" >/dev/null

    echo "--> 1. Creating isolated test database '${TEST_DB}'..."
    "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" exec -T postgres createdb -U "${POSTGRES_USER}" "${TEST_DB}"

    echo "--> 2. Restoring dump into '${TEST_DB}'..."
    "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" exec -T postgres pg_restore -U "${POSTGRES_USER}" -d "${TEST_DB}" --no-owner --no-privileges --clean --if-exists --exit-on-error < "${DUMP_FILE}"

    echo "--> 3. Validating table schema and row counts..."
    USER_COUNT=$("${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" exec -T postgres psql -U "${POSTGRES_USER}" -d "${TEST_DB}" -t -A -c "SELECT count(*) FROM users;" | tr -d '[:space:]')
    COURSE_COUNT=$("${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" exec -T postgres psql -U "${POSTGRES_USER}" -d "${TEST_DB}" -t -A -c "SELECT count(*) FROM courses;" | tr -d '[:space:]')
    ALEMBIC_REV=$("${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" exec -T postgres psql -U "${POSTGRES_USER}" -d "${TEST_DB}" -t -A -c "SELECT version_num FROM alembic_version LIMIT 1;" | tr -d '[:space:]')

    if [ -z "${ALEMBIC_REV}" ] || ! [[ "${USER_COUNT}" =~ ^[0-9]+$ ]] || ! [[ "${COURSE_COUNT}" =~ ^[0-9]+$ ]]; then
        echo "Error: Backup schema validation failed (users='${USER_COUNT}', courses='${COURSE_COUNT}', alembic='${ALEMBIC_REV}')."
        exit 1
    fi

    echo "    Users count:       ${USER_COUNT}"
    echo "    Courses count:     ${COURSE_COUNT}"
    echo "    Alembic Revision:  ${ALEMBIC_REV}"

    echo "--> 4. Dropping temporary test database '${TEST_DB}'..."
    cleanup_test_db
    trap - EXIT

    echo ""
    echo "================================================================================"
    echo "BACKUP RESTORE VERIFICATION PASSED! Dump is valid and restorable."
    echo "================================================================================"

elif [ "${MODE}" = "--live-restore-confirmed" ]; then
    echo "--> 0. Pre-flight backup integrity verification before touching live database..."
    "${BASH_SOURCE[0]}" "${DEPLOY_ENV}" "${DUMP_FILE}" --verify-only

    echo "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
    echo "CRITICAL: Restoring dump into LIVE database '${POSTGRES_DB}' on ${DEPLOY_ENV}!"
    echo "All current data will be overwritten."
    echo "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"

    echo "--> 1. Stopping backend to prevent concurrent writes..."
    "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" stop backend

    echo "--> 2. Restoring database snapshot..."
    if ! "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" exec -T postgres pg_restore -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" --no-owner --no-privileges --clean --if-exists --exit-on-error < "${DUMP_FILE}"; then
        echo "CRITICAL ERROR: Live pg_restore failed. Restarting backend and aborting."
        "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" start backend || true
        exit 1
    fi

    echo "--> 3. Restarting backend and running migrations/checks..."
    "${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" start backend
    
    echo "--> 4. Executing smoke test..."
    "${SCRIPT_DIR}/smoke-test.sh" "${SMOKE_BASE_URL:-http://localhost:${GATEWAY_HTTP_PORT:-80}}" "${FIRST_SUPERUSER}" "${FIRST_SUPERUSER_PASSWORD}"
    
    echo "================================================================================"
    echo "LIVE RESTORE COMPLETED AND VERIFIED!"
    echo "================================================================================"
else
    echo "Error: Must specify either --verify-only or --live-restore-confirmed"
    exit 1
fi
