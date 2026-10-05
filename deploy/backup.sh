#!/usr/bin/env bash
# ==============================================================================
# AdaptiveLearn AI — Database & Storage Backup Script
# ==============================================================================
# Usage:
#   ./deploy/backup.sh <staging|production> [OUTPUT_DIR]
#
# Examples:
#   ./deploy/backup.sh staging
#   ./deploy/backup.sh production ./backups
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

if [ $# -lt 1 ]; then
    echo "Usage: $0 <staging|production> [OUTPUT_DIR]"
    exit 1
fi

DEPLOY_ENV="$1"
OUTPUT_DIR="${2:-${REPO_ROOT}/backups}"

if [[ "${DEPLOY_ENV}" != "staging" && "${DEPLOY_ENV}" != "production" ]]; then
    echo "Error: DEPLOY_ENV must be 'staging' or 'production', got '${DEPLOY_ENV}'."
    exit 1
fi

ENV_FILE="${SCRIPT_DIR}/env/${DEPLOY_ENV}.env"
if [ ! -f "${ENV_FILE}" ]; then
    echo "Error: Configuration file not found: ${ENV_FILE}"
    exit 1
fi

mkdir -p "${OUTPUT_DIR}"

set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

TIMESTAMP="$(date -u +"%Y%m%d_%H%M%SZ")"
BACKUP_BASENAME="${DEPLOY_ENV}_backup_${TIMESTAMP}"
DB_DUMP_FILE="${OUTPUT_DIR}/${BACKUP_BASENAME}.dump"
MEDIA_TAR_FILE="${OUTPUT_DIR}/${BACKUP_BASENAME}_media.tar.gz"
META_FILE="${OUTPUT_DIR}/${BACKUP_BASENAME}_metadata.json"

echo "================================================================================"
echo "AdaptiveLearn AI: Executing Backup"
echo "Environment: ${DEPLOY_ENV}"
echo "Database:    ${POSTGRES_DB}"
echo "Target Dir:  ${OUTPUT_DIR}"
echo "Timestamp:   ${TIMESTAMP}"
echo "================================================================================"

# 1. Logical PostgreSQL Dump (Custom Compressed Format)
echo ""
echo "--> 1. Creating logical PostgreSQL snapshot..."
"${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" exec -T postgres \
    pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -F c -b -v > "${DB_DUMP_FILE}"

if [ ! -s "${DB_DUMP_FILE}" ]; then
    echo "Error: Database backup file was created but is empty: ${DB_DUMP_FILE}"
    rm -f "${DB_DUMP_FILE}"
    exit 1
fi

DB_SIZE="$(du -h "${DB_DUMP_FILE}" | cut -f1)"
echo "    [OK] Database snapshot created: ${DB_DUMP_FILE} (${DB_SIZE})"

# 2. Archive local uploads volume if using local storage
echo ""
echo "--> 2. Archiving uploaded learning materials..."
"${SCRIPT_DIR}/compose.sh" "${DEPLOY_ENV}" exec -T backend \
    tar -czf - -C /app/storage_data . > "${MEDIA_TAR_FILE}" 2>/dev/null || true

if [ -f "${MEDIA_TAR_FILE}" ]; then
    MEDIA_SIZE="$(du -h "${MEDIA_TAR_FILE}" | cut -f1)"
    echo "    [OK] Media archive created: ${MEDIA_TAR_FILE} (${MEDIA_SIZE})"
fi

# 3. Write metadata manifest
RELEASE_TAG="$(cat "${SCRIPT_DIR}/state/${DEPLOY_ENV}_current_release.txt" 2>/dev/null || echo "unknown")"
cat <<EOF > "${META_FILE}"
{
  "environment": "${DEPLOY_ENV}",
  "release_tag": "${RELEASE_TAG}",
  "timestamp": "${TIMESTAMP}",
  "database": "${POSTGRES_DB}",
  "database_dump": "$(basename "${DB_DUMP_FILE}")",
  "media_archive": "$(basename "${MEDIA_TAR_FILE}")"
}
EOF

echo ""
echo "================================================================================"
echo "BACKUP COMPLETED SUCCESSFULLY!"
echo "Database Dump: ${DB_DUMP_FILE}"
echo "Metadata:      ${META_FILE}"
echo "================================================================================"
