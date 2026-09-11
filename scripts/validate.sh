#!/usr/bin/env bash
# ==============================================================================
# AdaptiveLearn AI - Phase 1 Local Validation Script
# ==============================================================================
# Executes all quality gates: lockfile validation, format check, lint, type check, tests.
# Returns exit code 0 if all checks pass, non-zero otherwise.

set -euo pipefail

# Ensure PATH includes standard uv binary locations
export PATH="$HOME/.cargo/bin:$HOME/.local/bin:$PATH"

echo "================================================================================"
echo "AdaptiveLearn AI: Executing Phase 1 Quality Gate"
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
echo "--> 5. Running automated test suite (pytest)..."
uv run pytest -v
echo "    [OK] All automated tests passed."

echo ""
echo "================================================================================"
echo "Phase 1 Validation: ALL QUALITY GATES PASSED SUCCESSFULLY!"
echo "================================================================================"
