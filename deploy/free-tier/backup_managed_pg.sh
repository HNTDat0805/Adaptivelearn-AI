#!/usr/bin/env bash
# ==============================================================================
# AdaptiveLearn AI — Encrypted Managed PostgreSQL Backup Script (Free-Tier)
# ==============================================================================
# Creates a logical custom-format pg_dump from a managed PostgreSQL database
# (use Neon DIRECT non-pooler URL, NOT -pooler), encrypts it with AES-256-CBC
# (PBKDF2 + salt), emits SHA-256 + JSON metadata, and optionally uploads the
# encrypted artifact to a separate private Backblaze B2 bucket via AWS CLI.
#
# Required env vars:
#   BACKUP_DATABASE_URL           Direct PostgreSQL URL (non-pooler)
#   BACKUP_ENCRYPTION_PASSPHRASE  Strong passphrase stored outside git/provider DB
#
# Optional env vars (for off-provider upload to Backblaze B2):
#   B2_BACKUP_BUCKET              Separate private bucket name
#   B2_BACKUP_ENDPOINT_URL        e.g. https://s3.us-west-004.backblazeb2.com
#   B2_BACKUP_PREFIX              Object prefix (default: adaptivelearn-pg-backups)
#
# Usage:
#   ./deploy/free-tier/backup_managed_pg.sh [OUTPUT_DIR]
# ==============================================================================
set -euo pipefail

OUTPUT_DIR="${1:-./backups/managed_pg}"
TIMESTAMP="$(date -u +"%Y%m%d_%H%M%SZ")"
BASENAME="adaptivelearn_pg_${TIMESTAMP}"
TMP_DUMP="$(mktemp "${TMPDIR:-/tmp}/${BASENAME}.XXXXXX.dump")"
ENC_FILE="${OUTPUT_DIR}/${BASENAME}.dump.enc"
SHA_FILE="${ENC_FILE}.sha256"
META_FILE="${OUTPUT_DIR}/${BASENAME}_metadata.json"

cleanup() {
    rm -f "${TMP_DUMP}"
}
trap cleanup EXIT

: "${BACKUP_DATABASE_URL:?BACKUP_DATABASE_URL (direct non-pooler Postgres URL) is required}"
: "${BACKUP_ENCRYPTION_PASSPHRASE:?BACKUP_ENCRYPTION_PASSPHRASE is required}"

if [[ ! "${BACKUP_DATABASE_URL}" =~ ^postgres(ql)?:// ]]; then
    echo "Error: BACKUP_DATABASE_URL must use a postgres:// or postgresql:// scheme." >&2
    exit 1
fi

if [[ "${BACKUP_DATABASE_URL}" == *"-pooler"* || "${BACKUP_DATABASE_URL}" == *"pooler."* || "${BACKUP_DATABASE_URL}" == *"pgbouncer=true"* || "${BACKUP_DATABASE_URL}" == *":6543/"* ]]; then
    echo "Error: BACKUP_DATABASE_URL appears to use a transaction pooler. Use the direct Postgres URL for pg_dump." >&2
    exit 1
fi

command -v pg_dump >/dev/null 2>&1 || { echo "Error: pg_dump not found on PATH." >&2; exit 1; }
command -v openssl >/dev/null 2>&1 || { echo "Error: openssl not found on PATH." >&2; exit 1; }

mkdir -p "${OUTPUT_DIR}"
umask 077

echo "--> 1. Creating custom-format logical PostgreSQL dump..."
pg_dump "${BACKUP_DATABASE_URL}" -F c -b --no-owner --no-privileges -f "${TMP_DUMP}"
if [ ! -s "${TMP_DUMP}" ]; then
    echo "Error: pg_dump produced an empty archive." >&2
    exit 1
fi

echo "--> 2. Encrypting dump with AES-256-CBC (PBKDF2)..."
openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt \
    -in "${TMP_DUMP}" \
    -out "${ENC_FILE}" \
    -pass env:BACKUP_ENCRYPTION_PASSPHRASE

if command -v sha256sum >/dev/null 2>&1; then
    (cd "${OUTPUT_DIR}" && sha256sum "$(basename "${ENC_FILE}")" > "$(basename "${SHA_FILE}")")
else
    (cd "${OUTPUT_DIR}" && shasum -a 256 "$(basename "${ENC_FILE}")" > "$(basename "${SHA_FILE}")")
fi

ENC_BYTES="$(wc -c < "${ENC_FILE}" | tr -d '[:space:]')"
cat <<EOF > "${META_FILE}"
{
  "timestamp": "${TIMESTAMP}",
  "artifact": "$(basename "${ENC_FILE}")",
  "checksum_file": "$(basename "${SHA_FILE}")",
  "cipher": "aes-256-cbc-pbkdf2-iter200000",
  "encrypted_size_bytes": ${ENC_BYTES},
  "source_type": "managed_postgres_direct"
}
EOF

echo "--> 3. Encrypted backup written: ${ENC_FILE} (${ENC_BYTES} bytes)"

if [ -n "${B2_BACKUP_BUCKET:-}" ]; then
    : "${B2_BACKUP_ENDPOINT_URL:?B2_BACKUP_ENDPOINT_URL is required when B2_BACKUP_BUCKET is set}"
    command -v aws >/dev/null 2>&1 || { echo "Error: aws CLI is required for B2 upload." >&2; exit 1; }
    PREFIX="${B2_BACKUP_PREFIX:-adaptivelearn-pg-backups}"
    echo "--> 4. Uploading encrypted backup to s3://${B2_BACKUP_BUCKET}/${PREFIX}/..."
    aws s3 cp "${ENC_FILE}" "s3://${B2_BACKUP_BUCKET}/${PREFIX}/$(basename "${ENC_FILE}")" --endpoint-url "${B2_BACKUP_ENDPOINT_URL}"
    aws s3 cp "${SHA_FILE}" "s3://${B2_BACKUP_BUCKET}/${PREFIX}/$(basename "${SHA_FILE}")" --endpoint-url "${B2_BACKUP_ENDPOINT_URL}"
    aws s3 cp "${META_FILE}" "s3://${B2_BACKUP_BUCKET}/${PREFIX}/$(basename "${META_FILE}")" --endpoint-url "${B2_BACKUP_ENDPOINT_URL}"
    echo "    [OK] Off-provider encrypted upload completed."
else
    echo "--> 4. Skipped B2 upload (B2_BACKUP_BUCKET not set). Keep ${ENC_FILE} off the primary DB provider."
fi

echo "BACKUP COMPLETED SUCCESSFULLY: ${ENC_FILE}"

