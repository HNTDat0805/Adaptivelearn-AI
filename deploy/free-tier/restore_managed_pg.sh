#!/usr/bin/env bash
# ==============================================================================
# AdaptiveLearn AI — Encrypted Managed PostgreSQL Restore & Verify Script
# ==============================================================================
# Required env vars:
#   BACKUP_ENCRYPTION_PASSPHRASE  Passphrase used during encryption
#
# Optional / mode-specific env vars:
#   VERIFY_DATABASE_URL           Isolated temp/branch DB URL for --verify-only
#   RESTORE_DATABASE_URL          Target direct Postgres URL for --live-restore-confirmed
#
# Usage:
#   ./deploy/free-tier/restore_managed_pg.sh <file.dump.enc> --verify-only
#   ./deploy/free-tier/restore_managed_pg.sh <file.dump.enc> --live-restore-confirmed
# ==============================================================================
set -euo pipefail

if [ $# -lt 2 ]; then
    echo "Usage:" >&2
    echo "  $0 <DUMP_ENC_FILE> --verify-only" >&2
    echo "  $0 <DUMP_ENC_FILE> --live-restore-confirmed" >&2
    exit 1
fi

ENC_FILE="$1"
MODE="$2"

if [ ! -f "${ENC_FILE}" ]; then
    echo "Error: Encrypted backup file not found: ${ENC_FILE}" >&2
    exit 1
fi

: "${BACKUP_ENCRYPTION_PASSPHRASE:?BACKUP_ENCRYPTION_PASSPHRASE is required}"
command -v openssl >/dev/null 2>&1 || { echo "Error: openssl not found on PATH." >&2; exit 1; }
command -v pg_restore >/dev/null 2>&1 || { echo "Error: pg_restore not found on PATH." >&2; exit 1; }

TMP_DUMP="$(mktemp "${TMPDIR:-/tmp}/adaptivelearn_restore.XXXXXX.dump")"
cleanup() {
    rm -f "${TMP_DUMP}"
}
trap cleanup EXIT
umask 077

SHA_FILE="${ENC_FILE}.sha256"
if [ -f "${SHA_FILE}" ]; then
    echo "--> 0. Verifying SHA-256 checksum..."
    if command -v sha256sum >/dev/null 2>&1; then
        (cd "$(dirname "${ENC_FILE}")" && sha256sum -c "$(basename "${SHA_FILE}")")
    else
        (cd "$(dirname "${ENC_FILE}")" && shasum -a 256 -c "$(basename "${SHA_FILE}")")
    fi
fi

echo "--> 1. Decrypting backup archive..."
openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -salt \
    -in "${ENC_FILE}" \
    -out "${TMP_DUMP}" \
    -pass env:BACKUP_ENCRYPTION_PASSPHRASE

echo "--> 2. Inspecting pg_restore table of contents..."
pg_restore -l "${TMP_DUMP}" >/dev/null

if [ "${MODE}" = "--verify-only" ]; then
    if [ -n "${VERIFY_DATABASE_URL:-}" ]; then
        if [[ ! "${VERIFY_DATABASE_URL}" =~ ^postgres(ql)?:// ]]; then
            echo "Error: VERIFY_DATABASE_URL must use a postgres:// or postgresql:// scheme." >&2
            exit 1
        fi
        command -v psql >/dev/null 2>&1 || { echo "Error: psql not found on PATH." >&2; exit 1; }
        echo "--> 3. Restoring into isolated verification database..."
        pg_restore -d "${VERIFY_DATABASE_URL}" --no-owner --no-privileges --clean --if-exists --exit-on-error "${TMP_DUMP}"
        USER_COUNT="$(psql "${VERIFY_DATABASE_URL}" -t -A -c "SELECT count(*) FROM users;" | tr -d '[:space:]')"
        COURSE_COUNT="$(psql "${VERIFY_DATABASE_URL}" -t -A -c "SELECT count(*) FROM courses;" | tr -d '[:space:]')"
        ALEMBIC_REV="$(psql "${VERIFY_DATABASE_URL}" -t -A -c "SELECT version_num FROM alembic_version LIMIT 1;" | tr -d '[:space:]')"
        if [ -z "${ALEMBIC_REV}" ] || ! [[ "${USER_COUNT}" =~ ^[0-9]+$ ]] || ! [[ "${COURSE_COUNT}" =~ ^[0-9]+$ ]]; then
            echo "Error: Schema validation failed (users='${USER_COUNT}', courses='${COURSE_COUNT}', alembic='${ALEMBIC_REV}')." >&2
            exit 1
        fi
        echo "    [OK] Verified restore: users=${USER_COUNT}, courses=${COURSE_COUNT}, alembic=${ALEMBIC_REV}"
    else
        echo "--> 3. VERIFY_DATABASE_URL not set; TOC check passed (full DB restore test NOT RUN)."
    fi
    echo "RESTORE VERIFICATION COMPLETED."
elif [ "${MODE}" = "--live-restore-confirmed" ]; then
    : "${RESTORE_DATABASE_URL:?RESTORE_DATABASE_URL (direct non-pooler Postgres URL) is required}"
    if [[ ! "${RESTORE_DATABASE_URL}" =~ ^postgres(ql)?:// ]]; then
        echo "Error: RESTORE_DATABASE_URL must use a postgres:// or postgresql:// scheme." >&2
        exit 1
    fi
    if [[ "${RESTORE_DATABASE_URL}" == *"-pooler"* || "${RESTORE_DATABASE_URL}" == *"pooler."* || "${RESTORE_DATABASE_URL}" == *"pgbouncer=true"* || "${RESTORE_DATABASE_URL}" == *":6543/"* ]]; then
        echo "Error: RESTORE_DATABASE_URL appears to use a transaction pooler. Use the direct Postgres URL." >&2
        exit 1
    fi
    echo "CRITICAL: Restoring encrypted backup into target database..."
    pg_restore -d "${RESTORE_DATABASE_URL}" --no-owner --no-privileges --clean --if-exists --exit-on-error "${TMP_DUMP}"
    echo "LIVE RESTORE COMPLETED. Run /ready and smoke checks immediately."
else
    echo "Error: Mode must be --verify-only or --live-restore-confirmed." >&2
    exit 1
fi

