# AdaptiveLearn AI — Engineering Contract

> **Document Type**: Mandatory Engineering Rules & Developer Contract  
> **Status**: ACTIVE & STRICTLY ENFORCED  
> **Target Audience**: All Software Engineers, Technical Contributors, AI Coding Agents  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  

---

## 1. PURPOSE & APPLICABILITY

This Engineering Contract defines the binding rules, operational invariants, and coding standards governing the **AdaptiveLearn AI** repository. It serves as an authoritative covenant between human engineers and AI coding assistants (such as Antigravity).

Any implementation, pull request, or commit that violates this contract is considered **defective by definition** and must not be merged.

---

## 2. DEPENDENCY MANAGEMENT POLICY

> [!CRITICAL]
> **Zero Tolerance for Untracked Dependencies**: The project uses Python 3.12 and manages all backend dependencies exclusively through `uv`, `pyproject.toml`, and `uv.lock` (ADR-1).

### 2.1. Backend Dependency Rules
1. **Source of Truth**:
   - `pyproject.toml` is the sole declarative source of project metadata and dependencies.
   - `uv.lock` is the exact, reproducible, deterministic lockfile.
2. **Strictly Prohibited Commands**:
   - **NEVER** run `pip install ...`
   - **NEVER** run `uv pip install ...`
   - **NEVER** install packages directly into the global system or developer environment without declaring them.
   - **NEVER** edit `uv.lock` manually with a text editor.
3. **Adding or Updating Dependencies**:
   - Every new library requires explicit architectural justification and approval.
   - Add packages using `uv add <package>` (or `uv add --dev <package>`), which automatically updates `pyproject.toml` and regenerates `uv.lock`.
   - Before committing, verify lockfile synchronization with:
     ```bash
     uv lock --check
     ```
   - In CI and Docker environments, always synchronize with:
     ```bash
     uv sync --frozen
     ```

### 2.2. Frontend Dependency Rules
- Frontend dependencies are managed via **Bun** using `frontend/package.json` and `frontend/bun.lock`.
- Never use npm or yarn if it causes lockfile divergence.
- Install packages using `bun add <package>` or `bun install`.

---

## 3. ZERO-HARDCODING INVARIANT

> [!WARNING]
> **No Secrets or Static Infrastructure Values in Source Code**: Every dynamic parameter, port, secret, credential, and environmental endpoint must be externalized.

### 3.1. Prohibited Items
- **Credentials & Keys**: Plaintext passwords, Argon2 hashes, JWT secret keys, API tokens, S3 access/secret keys.
- **Port Numbers**: Hardcoding host ports (e.g., `5432:5432` or `8000:8000`). Always use environment variables with fallback defaults (e.g., `"${POSTGRES_PORT:-5432}:5432"`).
- **Service Endpoints**: Hardcoding `http://localhost:8000` inside containers. Always use Docker network service names (e.g., `http://backend:8000`) or environment variables (`VITE_API_URL`).
- **Storage Roots**: Hardcoding local filesystem paths outside `/app/storage_data` or `./storage_data`.
- **Business Policies**: Hardcoding assessment passing scores or difficulty thresholds in controller logic instead of domain services or database configurations.

### 3.2. Configuration Mechanism
- All backend configuration must be defined in `backend/app/core/config.py` using `pydantic-settings`.
- Environment values are loaded from `.env` (which must be git-ignored) and templated in `.env.example`.
- In production (`APP_ENV=production`), validators must strictly reject weak, default, or placeholder secrets (`insecure`, `replace`, length < 32).

---

## 4. CI/CD QUALITY GATES & VALIDATION RULES

Every contribution must pass the full automated quality gate before being considered complete.

### 4.1. Mandatory Quality Gate Stages
The baseline validation script (`scripts/validate.sh`) and GitHub Actions workflow (`.github/workflows/ci.yml`) enforce:
1. **Lockfile Consistency**: `uv lock --check` (Zero dependency drift).
2. **Code Formatting**: `uv run ruff format --check .` (PEP 8 compliance).
3. **Static Linting**: `uv run ruff check .` (Zero warnings/errors).
4. **Static Type Checking**: `uv run mypy backend/app` (Strict type safety).
5. **Database Migration Verification**: `uv run alembic upgrade head && alembic check` (Migrations apply cleanly on both SQLite and PostgreSQL).
6. **Automated Test Suite**: `uv run pytest -v` (100% passing tests).
7. **Container Build Verification**: `docker build -f docker/Dockerfile` and `docker compose config` (Valid container images).

### 4.2. Invariants
- **No CI Bypass**: Never skip or disable quality gate steps.
- **No Code Workarounds**: Never modify code solely to "dodge" a linter or test without fixing the underlying flaw.
- **Zero Broken Migrations**: Never modify an existing, committed migration file that has been applied in production. Create a new revision instead.

---

## 5. TESTING DISCIPLINE & QUALITY METRICS

Tests are first-class engineering deliverables. Code without tests is technically incomplete.

### 5.1. Testing Rules
1. **Meaningful Assertions**: Every test must assert concrete domain outcomes, response payloads, database states, and error envelopes. Tests with `assert True` or empty assertions are strictly rejected.
2. **No Over-Mocking**: Do not mock internal business logic to the point that the test executes only mock definitions. Integration tests must exercise real service methods, real database transactions, and real FastAPI routes.
3. **Transaction Isolation**: Database tests must use isolated sessions (e.g. `sqlite+aiosqlite` in-memory test databases or transactional rollbacks) to ensure deterministic outcomes regardless of test execution order.
4. **Security Testing**: All endpoints must have corresponding authorization tests verifying:
   - Unauthenticated requests return `401 Unauthorized`.
   - Unauthorized roles return `403 Forbidden`.
   - IDOR attempts to access or mutate other users' resources return `403 Forbidden` or `404 Not Found`.

---

## 6. CODE QUALITY & ARCHITECTURAL DISCIPLINE

1. **Type Annotations**: All Python functions, methods, parameters, and return types must include explicit type hints.
2. **Boundary Hygiene**:
   - Controllers handle HTTP and Pydantic validation.
   - Services handle business algorithms and policies.
   - Repositories handle database persistence queries.
3. **Eager Loading Enforcement**: All relational queries involving related entities (e.g., Course with Lessons, Assessment with Questions) must utilize SQLAlchemy 2.0 `selectinload` to prevent N+1 query performance degradation.
4. **Structured Logging**: Log messages must use structured parameters with correlation context (`req:<request_id>`). Never print raw text to stdout using `print()`.
5. **Exception Shielding**: Internal stack traces must never leak to API clients. All unhandled exceptions must be caught by centralized exception handlers and converted into standardized JSON error envelopes.

---

## 7. ANTIGRAVITY EXECUTION RULES

AI coding agents (Antigravity) operating in this repository must obey the following boundaries:

```text
[RULES FOR AI CODING ASSISTANTS]
1. Inspect before modifying: Read relevant existing code, schemas, and tests first.
2. DO NOT create new phases outside the authorized 12-phase roadmap.
3. DO NOT invent arbitrary architectural layers or switch to microservices.
4. DO NOT install Python packages via pip, pipenv, or untracked installers.
5. DO NOT modify pyproject.toml or uv.lock without explicit user approval.
6. DO NOT alter the core database engine (PostgreSQL + SQLAlchemy 2.0).
7. DO NOT commit secrets, private keys, or .env files.
8. DO NOT mark a task as DONE without verifying reproducible test/build evidence.
9. DO NOT alter business requirements or disable tests to make failing tests pass.
10. DO NOT create automated cheating conviction logic in monitoring tasks.
11. IF a prompt or instruction conflicts with this contract:
    STOP IMMEDIATELY, REPORT THE CONFLICT, AND AWAIT CLARIFICATION.
```
