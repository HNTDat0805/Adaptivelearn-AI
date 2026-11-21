#!/usr/bin/env bash
# ==============================================================================
# AdaptiveLearn AI - Phase 2 Quality Gate & Validation Script
# ==============================================================================
# Executes all quality gates: lockfile validation, format check, lint, type check,
# automated tests, database migration verification, and Docker Compose validation.
# Returns exit code 0 if all checks pass, non-zero otherwise.

set -euo pipefail

# Ensure PATH includes standard uv binary locations
export PATH="$HOME/.cargo/bin:$HOME/.local/bin:$PATH"

echo "================================================================================"
echo "AdaptiveLearn AI: Executing Phase 2 Quality Gate"
echo "================================================================================"

echo ""
echo "--> 1. Validating lockfile consistency (uv lock --check)..."
uv lock --check
echo "    [OK] Lockfile is in sync."

echo ""
echo "--> 2. Checking code formatting (ruff format --check)..."
uv run ruff format --check .
echo "    [OK] Formatting verified."

echo ""
echo "--> 3. Running linter (ruff check)..."
uv run ruff check .
echo "    [OK] Lint checks passed."

echo ""
echo "--> 4. Running static type checker (mypy)..."
uv run mypy backend/app
echo "    [OK] Type checking passed with 0 issues."

echo ""
echo "--> 5. Validating database migrations (Alembic)..."
DATABASE_URL="sqlite+aiosqlite:///./test_validation_migration.db" uv run alembic upgrade head
rm -f ./test_validation_migration.db
echo "    [OK] Alembic SQLite database migrations applied cleanly."

# Check if PostgreSQL instance is reachable
PG_PORT=5433
if pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
    PG_PORT=5432
fi
PG_URL="${DATABASE_URL:-postgresql+asyncpg://postgres:postgres@localhost:${PG_PORT}/adaptivelearn}"
if pg_isready -h localhost -p "$PG_PORT" > /dev/null 2>&1; then
    echo "    --> Validating against live PostgreSQL instance ($PG_URL)..."
    DATABASE_URL="$PG_URL" uv run alembic upgrade head
    DATABASE_URL="$PG_URL" uv run alembic current
    DATABASE_URL="$PG_URL" uv run alembic check
    echo "    [OK] Alembic PostgreSQL database migrations verified cleanly."
fi

echo ""
echo "--> 6. Validating Docker configuration and build..."
docker compose -f docker-compose.yml config > /dev/null
DEPLOY_ENV=staging \
RELEASE_TAG=val-test \
IMAGE_REGISTRY=ghcr.io/val \
SECRET_KEY=validation-secret-key-at-least-32-chars-long \
POSTGRES_PASSWORD=val-password \
REDIS_PASSWORD=val-password \
docker compose -f deploy/docker-compose.release.yml config > /dev/null
echo "    [OK] Docker Compose configurations (dev and release) are valid."

if command -v docker &> /dev/null; then
    docker build -f docker/Dockerfile -t adaptivelearn-backend:validate . > /dev/null
    echo "    [OK] Backend Docker image build verified successfully."
    docker build -f docker/gateway.Dockerfile -t adaptivelearn-gateway:validate . > /dev/null
    echo "    [OK] Gateway Docker image build verified successfully."
fi

echo ""
echo "--> 7. Running automated test suite (pytest)..."
uv run pytest -v
echo "    [OK] All automated backend tests passed."

if command -v bun &> /dev/null; then
    echo ""
    echo "--> 8. Running Frontend quality gates (Bun, MediaPipe sync, Biome, TypeScript, Unit tests, Build)..."
    (
        cd frontend
        bun install --frozen-lockfile
        bun run sync:mediapipe
        bunx biome check ./
        bunx tsc -p tsconfig.build.json --noEmit
        bunx playwright test tests/rbac-roles.spec.ts tests/monitoring-unit.spec.ts --project=unit
        bun run build
    )
    echo "    [OK] All Frontend quality gates passed."
fi

echo ""
echo "================================================================================"
echo "Phase 2 Validation: ALL QUALITY GATES PASSED SUCCESSFULLY!"
echo "================================================================================"

