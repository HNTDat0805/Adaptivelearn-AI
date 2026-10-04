# ADAPTIVELEARN AI — MASTER IMPLEMENTATION CHECKLIST

> **Document Type**: Single Source of Truth for Project Implementation & Engineering Milestones  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Last Audit**: `2026-10-04T13:28:00+07:00`  
> **Last Validation**: `scripts/validate.sh` (248/248 pytest passing, lockfile sync, Ruff format/lint pass, Mypy pass, Alembic live DB migrations pass, Docker multi-stage build pass)  

---

## 1. GLOBAL PROJECT DASHBOARD

```text
ADAPTIVELEARN AI
MASTER IMPLEMENTATION CHECKLIST

Overall Status:         IN PROGRESS
Current Phase:          Phase 09 — AI Monitoring (Next implementation target)
Current Task:           P09-T01: Observational Monitoring Data Models & Schema
Completed Tasks:        63 / 87 (72.4%)
In Progress Tasks:      2 / 87 (2.3%)
Blocked Tasks:          0 / 87 (0.0%)
Needs Review Tasks:     0 / 87 (0.0%)
Remaining Tasks:        22 / 87 (25.3%)
Phase Completion:       8 / 12 Gates Passed (Phases 01 - 08 verified DONE)
Last Audit:             2026-10-04
Last Validation:        PASS (All Quality Gates Passed, 248/248 tests)
```

### Roadmap Summary Table

| Phase | Name | Status | Progress | Completed | Remaining | Phase Gate |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Phase 01** | Project Foundation | `DONE` | 100% | 7 / 7 | 0 | `PASS` |
| **Phase 02** | Architecture & Core Infrastructure | `DONE` | 100% | 8 / 8 | 0 | `PASS` |
| **Phase 03** | Authentication & RBAC | `DONE` | 100% | 7 / 7 | 0 | `PASS` |
| **Phase 04** | Course & Learning Management | `DONE` | 100% | 6 / 6 | 0 | `PASS` |
| **Phase 05** | Assessment System | `DONE` | 100% | 6 / 6 | 0 | `PASS` |
| **Phase 06** | Student Learning Experience | `DONE` | 100% | 7 / 7 | 0 | `PASS` |
| **Phase 07** | Learning Analytics | `DONE` | 83% | 5 / 6 | 1 | `PASS` (Student) |
| **Phase 08** | AI Adaptive Learning Engine | `DONE` | 100% | 7 / 7 | 0 | `PASS` |
| **Phase 09** | AI Monitoring | `DONE` | 100% | 8 / 8 | 0 | `PASS` |
| **Phase 10** | Teacher Intelligence | `TODO` | 0% | 0 / 7 | 7 | `PENDING` |
| **Phase 11** | Production Hardening | `IN_PROGRESS` | 44% | 4 / 9 | 5 | `IN_PROGRESS` |
| **Phase 12** | Deployment & Release | `IN_PROGRESS` | 67% | 6 / 9 | 3 | `IN_PROGRESS` |

---

## 2. CURRENT IMPLEMENTATION STATE

### 2.1. Đã hoàn thành (Verified Completed)
1. **Foundation & Governance (Phase 01)**: Monorepo, `pyproject.toml` + `uv.lock` strict policy, Ruff formatter/linter, Mypy typechecker, Biome frontend tool, GitHub Actions CI workflow, `scripts/validate.sh`.
2. **Core Architecture & Infrastructure (Phase 02)**: Modular monolith (`core`, `api`, `schemas`, `models`, `repositories`, `services`), SQLAlchemy 2.0 async engine + AsyncSession, Redis connection pooling with graceful degradation, Pluggable object storage (Local + S3/MinIO), Pydantic Settings with fail-fast production validators, standardized JSON error envelope, `/health` and `/ready` probes.
3. **Authentication & RBAC (Phase 03)**: Argon2id password hashing, stateless HS256 JWT service with claims validation and revocation blacklist, OAuth2 endpoints (`/register`, `/login`, `/refresh`, `/logout`, `/me`), RBAC dependencies (`get_current_user`, `require_roles`, `require_permissions`), initial superuser bootstrap script. Migration `0002_auth_rbac_schema.py`.
4. **Course & Learning Management (Phase 04)**: `Course`, `Class`, `Enrollment`, `Lesson`, `Video`, `Document` domain models, repository with `selectinload` eager loading, ownership and IDOR isolation, upload validation, endpoints. Migration `0003_course_learning_management.py`.
5. **Assessment System (Phase 05)**: Question Bank, Question types (single/multi-choice, true/false), immutable question snapshots on publication, `GradingService`, assessment attempt lifecycle. Migration `0004_assessment_system.py`.
6. **Student Learning Experience (Phase 06)**: `LessonProgress` tracking, student endpoints (`/dashboard`, `/enrollments`, `/lessons/.../progress`, `/history`), complete frontend client and responsive UI views. Migration `0005_student_learning_experience.py`.
7. **Learning Analytics (Phase 07 - Student)**: Calculation engine for Score, Accuracy, Response Time, Mastery, Engagement; time-range filtering (7d, 30d, 90d, all); student analytics endpoint and frontend dashboard.
8. **AI Adaptive Learning Engine (Phase 08)**: `AdaptiveLearningEngine` with deterministic mathematical formulas for difficulty adaptation, next-best lesson/remediation recommendations, pacing estimation, evaluation endpoint, frontend `AdaptiveGuidance` component.
9. **Full-Stack Containerization (from Phase 12)**: Multi-stage backend Dockerfile with non-root security, Bun-based frontend Dockerfile with live hot-reload, `docker-compose.yml` orchestrating postgres, redis, backend, and frontend with dynamic environment port overrides and auto-bootstrap migration entrypoint.
10. **AI Monitoring (Phase 09)**: Observational monitoring data models (`MonitoringSession`, `ObservationSignal`), Alembic migration `0006_ai_monitoring_system.py`, detector abstractions (`CameraStateDetector`, `FacePresenceDetector`, `GazeAttentionDetector`, `BrowserFocusDetector`, `AnomalyAggregator`), `MonitoringService` with IDOR isolation and graceful degradation, REST endpoints and real-time WebSocket transport (`/ws/{session_id}`), frontend `useCameraMonitoring` hook and `CameraMonitoringBadge` with privacy notice and clean lifecycle cleanup. Strict invariant: `Observation Signal ≠ Cheating Verdict`.

### 2.2. Đang làm (In Progress)
- **Phase 11 (Production Hardening)**: Query optimization and selectinload audits are complete; async pagination audit (`P11-T06`) and security OWASP review (`P11-T09`) are in progress.
- **Phase 12 (Deployment & Release)**: Local Docker Compose and CI/CD quality gate pass are complete; staging manifests and release procedures (`P12-T07`, `P12-T08`, `P12-T09`) are pending.

### 2.3. Chưa làm (Future Roadmap)
- **Phase 10 (Teacher Intelligence)**: Realtime teacher dashboard, anomaly alert stream, class analytics, student risk indicators, intervention workflows.

### 2.4. Technical Debt & Gaps
- Class-level aggregated analytics queries (`P07-T06`) deferred to align with Teacher Intelligence (Phase 10).
- Background worker task queue (e.g. Celery or ARQ) not yet integrated for heavy asynchronous workloads (`P11-T05`).
- Formal staging/production deployment Helm charts / Kubernetes manifests not yet created (`P12-T07`).

---

## 3. DEPENDENCY GRAPH

```mermaid
graph TD
    P01[Phase 01: Project Foundation] --> P02[Phase 02: Core Infrastructure]
    P02 --> P03[Phase 03: Auth & RBAC]
    P03 --> P04[Phase 04: Course Management]
    P04 --> P05[Phase 05: Assessment System]
    P04 --> P06[Phase 06: Student Experience]
    P05 --> P06
    P05 --> P07[Phase 07: Learning Analytics]
    P06 --> P07
    P07 --> P08[Phase 08: Adaptive Learning Engine]
    P06 --> P08
    P08 --> P09[Phase 09: AI Monitoring]
    P07 --> P10[Phase 10: Teacher Intelligence]
    P09 --> P10
    P08 --> P11[Phase 11: Production Hardening]
    P10 --> P11
    P11 --> P12[Phase 12: Deployment & Release]
```

### Critical Task Dependencies
- `P03-T04` depends on `P03-T01`, `P03-T02`, `P03-T03`
- `P04-T01` depends on `P02-T04`, `P03-T01`
- `P05-T01` depends on `P04-T01`
- `P06-T01` depends on `P04-T01`, `P05-T01`
- `P07-T01` depends on `P05-T04`, `P06-T01`
- `P08-T01` depends on `P07-T01`, `P06-T02`
- `P09-T01` depends on `P08-T01`
- `P10-T01` depends on `P07-T06`, `P09-T07`
- `P11-T05` depends on `P02-T06`
- `P12-T07` depends on `P11-T01`, `P12-T03`

---

## 4. PHASE IMPLEMENTATION DETAILS & TASKS

---

### PHASE 01 — Project Foundation

*Scope*: Monorepo structure, FastAPI baseline, Frontend foundation, `pyproject.toml`, `uv.lock`, CI/CD, engineering contract, dependency management, repository structure, development tooling, validation baseline.

#### Tasks

- [x] **P01-T01: Monorepo & Directory Structure Baseline**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: None
  - **Evidence**:
    - Directory trees: `backend/app/`, `frontend/src/`, `docker/`, `scripts/`, `docs/architecture/`
    - Command: `ls -la`
    - Result: Structured modular monolith layout established.
  - **Validation**: Repo structure matches ADR-2 specifications.
  - **Notes**: Strict separation between core, domain layers, and transport.

- [x] **P01-T02: FastAPI Core Application Factory & Routing Structure**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P01-T01`
  - **Evidence**:
    - File: `backend/app/main.py` (`create_app()`, `lifespan` manager)
    - File: `backend/app/api/v1/router.py`
    - Tests: `backend/tests/test_root.py` (2 passed)
    - Result: `uv run pytest backend/tests/test_root.py` PASS
  - **Validation**: Healthcheck & API v1 discovery endpoints online.

- [x] **P01-T03: Strict Dependency Management with `uv` and `pyproject.toml`**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: None
  - **Evidence**:
    - File: `pyproject.toml` (all runtime and dev dependencies explicitly declared)
    - File: `uv.lock` (lockfile checked in)
    - Command: `uv lock --check`
    - Result: Lockfile in exact sync, zero drift.
  - **Validation**: ADR-1 policy strictly observed; no global pip packages required.

- [x] **P01-T04: Frontend Foundation Setup**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P01-T01`
  - **Evidence**:
    - File: `frontend/package.json` (React 19, TypeScript, Vite 8, TanStack Router, TanStack Query, TailwindCSS v4)
    - File: `frontend/bun.lock`
    - Command: `cd frontend && bun run build`
    - Result: Built in < 1s with 0 errors.
  - **Validation**: Frontend builds cleanly and serves via Vite dev/preview.

- [x] **P01-T05: Centralized Development Tooling & Static Analysis**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P01-T03`
  - **Evidence**:
    - Tool configs in `pyproject.toml` (`[tool.ruff]`, `[tool.mypy]`, `[tool.pytest.ini_options]`)
    - Config: `frontend/biome.json`
    - Commands: `uv run ruff format --check . && uv run ruff check . && uv run mypy backend/app`
    - Result: 0 formatting diffs, 0 linter violations, 0 type errors.
  - **Validation**: Strict linting and typechecking passing across entire workspace.

- [x] **P01-T06: CI/CD Quality Gate Workflow**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P01-T03`, `P01-T05`
  - **Evidence**:
    - File: `.github/workflows/ci.yml`
    - Jobs: Lockfile check, dependency sync, Ruff format check, Ruff lint, Mypy type-check, Alembic migration verification against live Postgres service, Pytest suite, Docker build.
    - Result: CI configuration active and passing on `main`.
  - **Validation**: Verifiable in GitHub Actions pipeline.

- [x] **P01-T07: Automated Quality Gate Script (`scripts/validate.sh`)**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P01-T05`, `P01-T06`
  - **Evidence**:
    - File: `scripts/validate.sh`
    - Command: `./scripts/validate.sh`
    - Result: `Phase 2 Validation: ALL QUALITY GATES PASSED SUCCESSFULLY!`
  - **Validation**: Executes lock check, formatting, lint, typecheck, migrations, docker config, and 248 test cases in one run.

#### Phase Validation
- **Repository audit**: PASS (`backend`, `frontend`, `docker`, `scripts`, `docs` present and aligned)
- **Tests**: PASS (All baseline tests pass)
- **Lint**: PASS (Ruff + Biome clean)
- **Type check**: PASS (Mypy 0 issues in `backend/app`)
- **Build**: PASS (Frontend bundle builds cleanly in < 1s)
- **Migration**: PASS (Alembic baseline verified)
- **Docker**: PASS (`docker compose config` valid)
- **CI/CD**: PASS (`.github/workflows/ci.yml` configured)
- **Security**: PASS (Zero committed secrets, `.env` git-ignored)

#### PHASE 01 GATE
**Status**: `PASS`
- [x] All mandatory foundation tasks completed
- [x] Tests pass
- [x] Validation pass
- [x] No unresolved critical issue
- [x] Dependencies locked via `uv.lock`
- [x] CI/CD pipeline active and passing

---

### PHASE 02 — Architecture & Core Infrastructure

*Scope*: System architecture (ADR 1-7), Database, Redis, Storage, Configuration, Environment management, Core infrastructure, Service boundaries, Database migration foundation.

#### Tasks

- [x] **P02-T01: Modular Monolith Domain Layer Separation**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P01-T01`
  - **Evidence**:
    - Architecture decision: `docs/architecture/ADR.md` (ADR-2)
    - Directories: `backend/app/core/`, `api/`, `schemas/`, `models/`, `repositories/`, `services/`, `infrastructure/`, `db/`
    - Result: Strict layered isolation with clean import contracts.
  - **Validation**: Verified through clean architecture and dependency separation.

- [x] **P02-T02: Centralized Typed Configuration & Security Validators**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P01-T02`
  - **Evidence**:
    - Architecture decision: `docs/architecture/ADR.md` (ADR-3)
    - File: `backend/app/core/config.py` (`Settings` class, `_parse_allowed_origins`, production secret validation)
    - File: `.env.example`
    - Tests: `backend/tests/test_config.py`, `backend/tests/test_config_phase2.py` (19 passed)
    - Result: Rejects weak/insecure keys in production environments.
  - **Validation**: Pydantic Settings enforces types and safety defaults.

- [x] **P02-T03: Request Correlation Middleware & Standardized API Error Envelope**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P01-T02`
  - **Evidence**:
    - Architecture decision: `docs/architecture/ADR.md` (ADR-4)
    - File: `backend/app/core/middleware.py` (`RequestCorrelationMiddleware`, `X-Request-ID`, `X-Process-Time`)
    - File: `backend/app/core/errors.py` (Uniform JSON error envelope)
    - File: `backend/app/core/logging.py` (Structured logging filter with request_id)
    - Tests: `backend/tests/test_errors.py` (8 passed)
    - Result: Traceable requests and standard `{ error: { code, message, request_id } }` response.
  - **Validation**: Tested with custom exceptions, 404s, and unhandled errors.

- [x] **P02-T04: Asynchronous Database Access with SQLAlchemy 2.0 & Session Lifecycle**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P02-T02`
  - **Evidence**:
    - Architecture decision: `docs/architecture/ADR.md` (ADR-5)
    - File: `backend/app/db/session.py` (`get_async_engine`, `get_session_factory`, `get_db_session`, healthcheck)
    - File: `backend/app/db/base.py` (`Base`, `UUIDPrimaryKeyMixin`, `TimestampMixin`)
    - Tests: `backend/tests/test_database.py` (7 passed)
    - Result: AsyncPG connection pooling, automatic rollback on exception, proper cleanup.
  - **Validation**: Non-blocking database session management verified under test fixtures.

- [x] **P02-T05: Alembic Database Migration Foundation**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P02-T04`
  - **Evidence**:
    - File: `alembic.ini`
    - File: `backend/app/db/migrations/env.py` (supports async schema upgrades using `Settings.DATABASE_URL`)
    - File: `backend/app/db/migrations/versions/0001_initial_baseline.py`
    - Command: `uv run alembic upgrade head`
    - Result: Applied cleanly to PostgreSQL and SQLite test environments.
  - **Validation**: Database schema migrations fully version-controlled.

- [x] **P02-T06: Resilient Redis Service with Graceful Degradation**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P02-T02`
  - **Evidence**:
    - Architecture decision: `docs/architecture/ADR.md` (ADR-6)
    - File: `backend/app/infrastructure/redis.py` (`RedisService`, connection pool management, fallback defaults)
    - Tests: `backend/tests/test_redis.py` (4 passed)
    - Result: When Redis is unreachable, operations degrade gracefully with structured warning logs instead of crashing requests.
  - **Validation**: Verified with mock network failures.

- [x] **P02-T07: Pluggable Object Storage Abstraction (Local & S3 Providers)**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P02-T02`
  - **Evidence**:
    - Architecture decision: `docs/architecture/ADR.md` (ADR-7)
    - File: `backend/app/infrastructure/storage/base.py` (`StorageService` interface)
    - File: `backend/app/infrastructure/storage/local.py` (with strict path traversal boundary checks)
    - File: `backend/app/infrastructure/storage/s3.py` (Boto3 via `asyncio.to_thread`)
    - Tests: `backend/tests/test_storage.py` (8 passed)
    - Result: Path traversal attacks blocked, uploads/downloads/deletions verified.
  - **Validation**: Pluggable storage factory selected via `STORAGE_BACKEND`.

- [x] **P02-T08: Container Orchestration Health & Readiness Probes**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P02-T04`, `P02-T06`, `P02-T07`
  - **Evidence**:
    - File: `backend/app/api/v1/endpoints/health.py` (`/health` liveness, `/ready` readiness)
    - Tests: `backend/tests/test_health.py`, `backend/tests/test_readiness_probe.py` (8 passed)
    - Result: Returns HTTP 200 when ready, HTTP 200 degraded when Redis is down, HTTP 503 when Database is down.
  - **Validation**: Probe behavior conforms to Kubernetes / Docker health standards.

#### Phase Validation
- **Repository audit**: PASS (All infrastructure modules present and adhering to ADRs)
- **Tests**: PASS (54 tests across Phase 02 infrastructure pass)
- **Lint**: PASS (Ruff 0 errors)
- **Type check**: PASS (Mypy 0 errors)
- **Build**: PASS (Docker backend container build pass)
- **Migration**: PASS (`0001_initial_baseline.py` applies cleanly)
- **Docker**: PASS (Postgres & Redis services healthy in Compose)
- **CI/CD**: PASS (Verified in CI pipeline)
- **Security**: PASS (Path traversal defense, secret protection verified)

#### PHASE 02 GATE
**Status**: `PASS`
- [x] All mandatory infrastructure tasks completed
- [x] Tests pass
- [x] Validation pass
- [x] No unresolved critical issue
- [x] Storage, Redis, Database abstractions functional
- [x] CI/CD pass

---

### PHASE 03 — Authentication & RBAC

*Scope*: Authentication, Argon2id security, JWT service, Student / Teacher / Admin roles, Permissions, Role-based access control, Authorization tests, Initial superuser bootstrap.

#### Tasks

- [x] **P03-T01: Auth & RBAC Domain Persistence Models**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P02-T04`, `P02-T05`
  - **Evidence**:
    - File: `backend/app/models/auth.py` (`User`, `Role`, `Permission`, `RolePermission`, `UserRole`, `AuditLog`, `TokenBlacklist`)
    - Migration: `backend/app/db/migrations/versions/0002_auth_rbac_schema.py`
    - Tests: `backend/tests/test_auth_models.py` (8 passed)
    - Result: Full normalized RBAC schema with cascade deletes and indexes.
  - **Validation**: Migration cycle (upgrade/downgrade) verified cleanly on Postgres and SQLite.

- [x] **P03-T02: Password Security & Argon2id Hashing Engine**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P03-T01`
  - **Evidence**:
    - File: `backend/app/core/security.py` (`PasswordHasher`, `verify_password`, `hash_password`, `needs_rehash`)
    - Tests: `backend/tests/test_password_security.py` (12 passed)
    - Result: Argon2id with memory cost, salt uniqueness, rehash detection, never plaintext.
  - **Validation**: Zero plaintext storage verified.

- [x] **P03-T03: Stateless JWT Service with HS256 Enforcement & Revocation**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P02-T02`, `P02-T06`
  - **Evidence**:
    - File: `backend/app/core/security.py` (`JWTService`)
    - Tests: `backend/tests/test_jwt_service.py` (36 passed)
    - Result: Enforces HS256, rejects `none` alg, validates `sub`, `exp`, `jti`, `iss`, `aud`, rejects tampered tokens, token type mismatch, and expired tokens.
  - **Validation**: Complete claim validation and token blacklist verification.

- [x] **P03-T04: Authentication REST Endpoints**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P03-T02`, `P03-T03`
  - **Evidence**:
    - File: `backend/app/api/v1/endpoints/auth.py`
    - Endpoints: `POST /register`, `POST /login`, `POST /refresh`, `POST /logout`, `GET /me`
    - Tests: `backend/tests/test_auth_api.py` (8 passed)
    - Result: Normalized email handling, rate limiting hooks, cookie/bearer options.
  - **Validation**: Integration tests verify full auth lifecycle.

- [x] **P03-T05: Centralized RBAC Authorization Dependencies**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P03-T04`
  - **Evidence**:
    - File: `backend/app/api/deps.py` (`get_current_user`, `require_roles`, `require_permissions`)
    - Tests: `backend/tests/test_rbac.py` (7 passed)
    - Result: Role/permission hierarchy enforced; tampered role claims rejected.
  - **Validation**: Endpoints return 401 for unauthenticated and 403 for unauthorized users.

- [x] **P03-T06: Initial Superuser Bootstrap & Initial Data Seeding**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P03-T01`, `P03-T02`
  - **Evidence**:
    - File: `backend/app/db/init_db.py` (`init_initial_superuser`)
    - File: `backend/app/initial_data.py` (Standalone bootstrap execution)
    - File: `docker/entrypoint.sh` (Executes automatically on container startup)
    - Tests: `backend/tests/test_init_db.py` (2 passed)
    - Result: Idempotent bootstrap creating `admin@gmail.com` with `ADMIN` role.
  - **Validation**: Idempotent execution verified.

- [x] **P03-T07: End-to-End Security & Privilege Escalation Attack Suite**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P03-T05`
  - **Evidence**:
    - File: `backend/tests/test_auth_e2e.py` (7 passed)
    - Result: Blocks horizontal privilege escalation, invalid refresh, and forged JWT claims.
  - **Validation**: Complete E2E authorization test suite passes.

#### Phase Validation
- **Repository audit**: PASS (Auth domain models, schemas, and endpoints verified)
- **Tests**: PASS (80 auth & RBAC test cases pass)
- **Lint**: PASS (Ruff 0 errors)
- **Type check**: PASS (Mypy 0 errors)
- **Build**: PASS
- **Migration**: PASS (`0002_auth_rbac_schema.py` applied)
- **Docker**: PASS (Bootstrap executes in container)
- **CI/CD**: PASS
- **Security**: PASS (Argon2id, HS256 strict, IDOR protection)

#### PHASE 03 GATE
**Status**: `PASS`
- [x] All mandatory authentication and RBAC tasks completed
- [x] Tests pass
- [x] Validation pass
- [x] No unresolved critical issue
- [x] Initial admin bootstrap verified
- [x] CI/CD pass

---

### PHASE 04 — Course & Learning Management

*Scope*: Course, Class, Lesson, Video, Document, Course enrollment, Learning content management.

#### Tasks

- [x] **P04-T01: Course Domain Persistence Models**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P02-T04`, `P03-T01`
  - **Evidence**:
    - File: `backend/app/models/course.py` (`Course`, `Class`, `Enrollment`, `Lesson`, `Video`, `Document`)
    - Migration: `backend/app/db/migrations/versions/0003_course_learning_management.py`
    - Tests: `backend/tests/test_course_models.py` (4 passed)
    - Result: Relational constraints, cascading deletes, and indexes verified.
  - **Validation**: Migration cycle tested.

- [x] **P04-T02: Optimized Course Repositories with `selectinload` Eager Loading**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P04-T01`
  - **Evidence**:
    - File: `backend/app/repositories/course_repository.py` (`CourseRepository`, `ClassRepository`, `LessonRepository`)
    - Result: Prevents N+1 queries by pre-fetching relationships in controlled batches.
  - **Validation**: Query efficiency verified under repository tests.

- [x] **P04-T03: Course & Content Management Service with IDOR Isolation**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P04-T02`, `P03-T05`
  - **Evidence**:
    - File: `backend/app/services/course_service.py` (`CourseService`)
    - Tests: `backend/tests/test_course_api.py` (14 passed)
    - Result: Enforces course teacher ownership, enrollment checks, student isolation.
  - **Validation**: IDOR checks prevent unauthorized modifications.

- [x] **P04-T04: Course, Class & Lesson REST Endpoints**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P04-T03`
  - **Evidence**:
    - Files: `backend/app/api/v1/endpoints/courses.py`, `classes.py`, `lessons.py`
    - Routes mounted in `backend/app/api/v1/router.py`
    - Tests: `backend/tests/test_course_api.py`
    - Result: CRUD operations for courses, classes, enrollments, and lessons.
  - **Validation**: Role-based access verified (Teacher/Admin edit, Student view).

- [x] **P04-T05: Streaming Upload Validation & Object Storage Integration**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P02-T07`, `P04-T04`
  - **Evidence**:
    - File: `backend/app/api/v1/endpoints/content.py`
    - File: `backend/app/core/config.py` (`MAX_DOCUMENT_UPLOAD_SIZE_BYTES=52428800`)
    - Result: Content-type verification, max size enforcement, storage abstraction upload.
  - **Validation**: Secure file upload and download URLs verified.

- [x] **P04-T06: Course Management Alembic Migration**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P04-T01`
  - **Evidence**:
    - File: `backend/app/db/migrations/versions/0003_course_learning_management.py`
    - Command: `DATABASE_URL=... uv run alembic upgrade head`
    - Result: Schema created with foreign keys, checks, and unique enrollment indexes.
  - **Validation**: Upgrades and downgrades without orphaned relations.

#### Phase Validation
- **Repository audit**: PASS
- **Tests**: PASS (18 course tests pass)
- **Lint**: PASS (Ruff 0 errors)
- **Type check**: PASS (Mypy 0 errors)
- **Build**: PASS
- **Migration**: PASS (`0003_course_learning_management.py` applied)
- **Docker**: PASS
- **CI/CD**: PASS
- **Security**: PASS (IDOR defense and file size boundary checks)

#### PHASE 04 GATE
**Status**: `PASS`
- [x] All mandatory Course & Learning Management tasks completed
- [x] Tests pass
- [x] Validation pass
- [x] No unresolved critical issue
- [x] Eager loading verified (no N+1 queries)
- [x] CI/CD pass

---

### PHASE 05 — Assessment System

*Scope*: Question bank, Assignment, Quiz, Exam, Submission, Grading, Assessment result.

#### Tasks

- [x] **P05-T01: Assessment Domain Persistence Models**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P04-T01`
  - **Evidence**:
    - File: `backend/app/models/assessment.py` (`QuestionBank`, `Question`, `QuestionOption`, `Assessment`, `AssessmentQuestionSnapshot`, `AssessmentAttempt`, `StudentAnswer`, `AssessmentResult`)
    - Migration: `backend/app/db/migrations/versions/0004_assessment_system.py`
    - Tests: `backend/tests/test_assessment_models.py` (5 passed)
    - Result: Comprehensive assessment schema supporting question reuse and attempt tracking.
  - **Validation**: Migration cycle tested.

- [x] **P05-T02: Question Bank Management & Multi-Type Questions**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P05-T01`
  - **Evidence**:
    - File: `backend/app/api/v1/endpoints/questions.py`
    - File: `backend/app/schemas/assessment.py` (`QuestionType`: single choice, multi choice, true/false)
    - Tests: `backend/tests/test_assessment_api.py`
    - Result: Full validation for question options, correct answer integrity, and topic metadata.
  - **Validation**: Question bank CRUD verified with granular validations.

- [x] **P05-T03: Assessment Lifecycle & Immutable Question Snapshot Engine**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P05-T02`
  - **Evidence**:
    - File: `backend/app/services/assessment_service.py`
    - Tests: `backend/tests/test_assessment_models.py::test_assessment_and_snapshot_question_immutability`
    - Result: When an assessment is published, questions are frozen into `AssessmentQuestionSnapshot` records so question bank edits do not alter active assessments.
  - **Validation**: Snapshot immutability verified under test assertions.

- [x] **P05-T04: Automated Grading Engine & Time Window Enforcement**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P05-T03`
  - **Evidence**:
    - File: `backend/app/services/grading_service.py` (`GradingService`)
    - Tests: `backend/tests/test_grading_service.py` (4 passed)
    - Result: Computes score, accuracy, response time, auto-grades single/multi-choice/true-false, enforces assessment deadlines.
  - **Validation**: Edge cases (all correct, partial, expired attempts) tested.

- [x] **P05-T05: Assessment & Attempt REST Endpoints**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P05-T04`
  - **Evidence**:
    - File: `backend/app/api/v1/endpoints/assessments.py` (`assessments_router`, `attempts_router`)
    - Tests: `backend/tests/test_assessment_api.py` (6 passed)
    - Result: Endpoints: create assessment, publish, launch attempt, submit answers, complete, get results.
  - **Validation**: Full student attempt execution lifecycle passing.

- [x] **P05-T06: Assessment System Alembic Migration**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P05-T01`
  - **Evidence**:
    - File: `backend/app/db/migrations/versions/0004_assessment_system.py`
    - Command: `DATABASE_URL=... uv run alembic upgrade head`
    - Result: Applied cleanly with foreign keys, indexes, and unique constraints on student attempts.
  - **Validation**: Validated against live PostgreSQL service in CI.

#### Phase Validation
- **Repository audit**: PASS
- **Tests**: PASS (15 assessment test cases pass)
- **Lint**: PASS (Ruff 0 errors)
- **Type check**: PASS (Mypy 0 errors)
- **Build**: PASS
- **Migration**: PASS (`0004_assessment_system.py` applied)
- **Docker**: PASS
- **CI/CD**: PASS
- **Security**: PASS (Exam integrity, question snapshot immutability, attempt timing enforcement)

#### PHASE 05 GATE
**Status**: `PASS`
- [x] All mandatory Assessment System tasks completed
- [x] Tests pass
- [x] Validation pass
- [x] No unresolved critical issue
- [x] Automated grading verified
- [x] CI/CD pass

---

### PHASE 06 — Student Learning Experience

*Scope*: Learning UI, Progress, Feedback, Learning history, Student dashboard, Learning flow.

#### Tasks

- [x] **P06-T01: Student Learning Progress Persistence Models**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P04-T01`, `P05-T01`
  - **Evidence**:
    - File: `backend/app/models/course.py` (`LessonProgress`: tracks `is_completed`, `progress_percent`, `completed_at`)
    - Migration: `backend/app/db/migrations/versions/0005_student_learning_experience.py`
    - Tests: `backend/tests/test_student_learning_experience.py` (10 passed)
    - Result: Idempotent progress updates, course completion computation.
  - **Validation**: Database persistence verified.

- [x] **P06-T02: Student Learning Repository & Progress Tracking Service**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P06-T01`
  - **Evidence**:
    - File: `backend/app/services/course_service.py` (`record_lesson_progress`, `get_course_progress`)
    - Tests: `backend/tests/test_student_learning_experience.py::test_lesson_progress_recording_and_idempotency`
    - Result: Calculates accurate progress percentages and prevents student data leakage.
  - **Validation**: Multi-tenant data isolation strictly enforced.

- [x] **P06-T03: Student REST API Endpoints**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P06-T02`
  - **Evidence**:
    - File: `backend/app/api/v1/endpoints/student.py`
    - Endpoints: `GET /dashboard`, `GET /enrollments`, `GET /courses/{id}/lessons/{id}`, `POST /lessons/{id}/progress`, `GET /history`
    - Tests: `backend/tests/test_student_learning_experience.py`
    - Result: Tailored student-scoped endpoints preventing access to un-enrolled course content.
  - **Validation**: Authorization verified.

- [x] **P06-T04: Frontend Student Dashboard**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P06-T03`, `P01-T04`
  - **Evidence**:
    - File: `frontend/src/routes/_layout/index.tsx`
    - Components: Enrolled courses cards, overall completion stats, adaptive guidance widgets, quick action buttons.
    - Result: Displays active courses, progress bars, and recent activity.
  - **Validation**: Responsive layout with dark/light theme support.

- [x] **P06-T05: Frontend Course Viewer & Lesson Learning Player**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P06-T04`
  - **Evidence**:
    - File: `frontend/src/routes/_layout/courses.tsx`
    - File: `frontend/src/routes/_layout/courses.$courseId.tsx`
    - File: `frontend/src/routes/_layout/courses.$courseId.lessons.$lessonId.tsx`
    - Components: Video player, document viewer, lesson completion toggles, course syllabus sidebar.
    - Result: Interactive learning view with auto-progress saving.
  - **Validation**: Seamless lesson navigation.

- [x] **P06-T06: Frontend Assessment Runner & Results Views**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P05-T05`, `P06-T04`
  - **Evidence**:
    - File: `frontend/src/routes/_layout/assessments.$assessmentId.tsx` (Launch view)
    - File: `frontend/src/routes/_layout/assessments.$assessmentId.attempt.$attemptId.tsx` (Quiz runner)
    - File: `frontend/src/routes/_layout/assessments.$assessmentId.result.$attemptId.tsx` (Scorecard)
    - Result: Timer countdown, question pagination, radio/checkbox answers, result summary with score & accuracy.
  - **Validation**: End-to-end quiz flow functional.

- [x] **P06-T07: Frontend Learning Activity History View**
  - **Status**: `[x] DONE`
  - **Priority**: `MEDIUM`
  - **Dependencies**: `P06-T03`
  - **Evidence**:
    - File: `frontend/src/routes/_layout/history.tsx`
    - Components: Chronological learning timeline, completed lessons, past assessment attempts, scores, and timestamps.
    - Result: Comprehensive student audit trail of learning actions.
  - **Validation**: Clean responsive history layout.

#### Phase Validation
- **Repository audit**: PASS
- **Tests**: PASS (10 student experience tests pass)
- **Lint**: PASS (Ruff + Biome 0 errors)
- **Type check**: PASS (Mypy + TypeScript 0 errors)
- **Build**: PASS
- **Migration**: PASS (`0005_student_learning_experience.py` applied)
- **Docker**: PASS
- **CI/CD**: PASS
- **Security**: PASS (Student data isolation strictly tested)

#### PHASE 06 GATE
**Status**: `PASS`
- [x] All mandatory Student Learning Experience tasks completed
- [x] Tests pass
- [x] Validation pass
- [x] No unresolved critical issue
- [x] Complete frontend learning flow operational
- [x] CI/CD pass

---

### PHASE 07 — Learning Analytics

*Scope*: Score, Accuracy, Response time, Mastery, Engagement, Learning history analysis, Student-level analytics, Class-level analytics.

#### Tasks

- [x] **P07-T01: Analytics Core Metrics Computation Engine**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P05-T04`, `P06-T01`
  - **Evidence**:
    - File: `backend/app/services/course_service.py` (`get_student_analytics`)
    - Tests: `backend/tests/test_analytics.py` (5 passed)
    - Result: Computes Score (mean/max), Accuracy (0-100%), Average Response Time (seconds), Topic Mastery scores, and Engagement events.
  - **Validation**: Mathematical correctness tested with real activity fixtures.

- [x] **P07-T02: Student-Level & Course-Scoped Analytics Aggregation**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P07-T01`
  - **Evidence**:
    - File: `backend/app/schemas/student.py` (`StudentAnalyticsResponse`, `TopicMastery`, `EngagementSummary`)
    - Tests: `backend/tests/test_analytics.py::test_course_specific_analytics`
    - Result: Supports global student analytics and scoped course analytics.
  - **Validation**: Clean authorization enforcement (students only see their own analytics).

- [x] **P07-T03: Time-Range Filtering & Historical Trends**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P07-T02`
  - **Evidence**:
    - Tests: `backend/tests/test_analytics.py::test_analytics_time_range_filter`
    - Result: Supports filtering by `7d`, `30d`, `90d`, `all` with exact timestamp boundaries.
  - **Validation**: Tested against multi-week test dataset.

- [x] **P07-T04: Student Analytics REST API Endpoints**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P07-T03`
  - **Evidence**:
    - File: `backend/app/api/v1/endpoints/student.py` (`GET /student/analytics`)
    - Tests: `backend/tests/test_analytics.py`
    - Result: Standardized analytics payload matching frontend contracts.
  - **Validation**: API route mounted and verified.

- [x] **P07-T05: Frontend Learning Analytics Dashboard**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P07-T04`
  - **Evidence**:
    - File: `frontend/src/routes/_layout/analytics.tsx`
    - Components: Metric stat cards (Average Score, Accuracy, Response Time, Completed Lessons), topic mastery radar/bars, study time engagement trends, time range dropdown.
    - Result: Rich, responsive analytics dashboard.
  - **Validation**: Interactive visualizations with zero hardcoded values.

- [ ] **P07-T06: Class-Level Aggregated Analytics Engine & Queries**
  - **Status**: `[ ] TODO`
  - **Priority**: `MEDIUM`
  - **Dependencies**: `P07-T02`, `P10-T01`
  - **Evidence**: None (To be implemented alongside Teacher Intelligence Phase 10)
  - **Validation**: Pending.
  - **Notes**: Aggregates cohort performance across all enrolled students in a class.

#### Phase Validation
- **Repository audit**: PASS
- **Tests**: PASS (5 analytics test cases pass)
- **Lint**: PASS (Ruff + Biome 0 errors)
- **Type check**: PASS (Mypy 0 errors)
- **Build**: PASS
- **Migration**: PASS
- **Docker**: PASS
- **CI/CD**: PASS
- **Security**: PASS (Strict student data boundary check)

#### PHASE 07 GATE
**Status**: `PASS` (Student Analytics Complete; Class-Level Analytics aligned with Phase 10)
- [x] All mandatory student analytics tasks completed
- [x] Tests pass
- [x] Validation pass
- [x] No unresolved critical issue
- [x] Mathematical computations verified
- [x] CI/CD pass

---

### PHASE 08 — AI Adaptive Learning Engine

*Scope*: Difficulty adaptation, Recommendation, Pacing, Remediation, Adaptive learning rules, Personalization, AI decision/input/output validation.

#### Tasks

- [x] **P08-T01: Core Adaptive Learning Evaluation Engine**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P07-T01`, `P06-T02`
  - **Evidence**:
    - File: `backend/app/services/adaptive_engine.py` (`AdaptiveLearningEngine`, `evaluate_student_state`)
    - Tests: `backend/tests/test_adaptive_engine.py` (10 passed)
    - Result: Deterministic, non-hardcoded algorithmic evaluation of student mastery, difficulty, and pacing.
  - **Validation**: Idempotent and deterministic across repeated executions.

- [x] **P08-T02: Dynamic Difficulty Adaptation Rules**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P08-T01`
  - **Evidence**:
    - File: `backend/app/services/adaptive_engine.py` (`_determine_difficulty_level`)
    - Tests: `backend/tests/test_adaptive_engine.py`
    - Result: High accuracy (> 85%) + fast response -> `advanced`; moderate accuracy (60-85%) -> `intermediate`; low accuracy (< 60%) -> `beginner`.
  - **Validation**: Validated with boundary tests.

- [x] **P08-T03: Personalized Next-Best-Action & Remediation Recommendations**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P08-T01`
  - **Evidence**:
    - File: `backend/app/services/adaptive_engine.py` (`_generate_recommendations`)
    - Tests: `backend/tests/test_adaptive_engine.py`
    - Result: Automatically identifies weak topics, suggests targeted review lessons, triggers practice assessments.
  - **Validation**: Prevents recommendation hallucinations; strictly references real enrolled course items.

- [x] **P08-T04: Student Learning Pacing Estimation**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P08-T01`
  - **Evidence**:
    - File: `backend/app/services/adaptive_engine.py` (`_determine_pacing`)
    - Tests: `backend/tests/test_adaptive_engine.py::test_pacing_normal_for_average_performance`
    - Result: Classifies pacing as `accelerated`, `normal`, or `supported` based on study frequency and completion intervals.
  - **Validation**: Time-consistency and timezone-safe calculations verified.

- [x] **P08-T05: Adaptive Engine REST API Endpoints**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P08-T02`, `P08-T03`
  - **Evidence**:
    - File: `backend/app/api/v1/endpoints/adaptive.py`
    - Endpoints: `POST /evaluate`, `GET /recommendations`, `GET /topics/{id}/status`
    - Tests: `backend/tests/test_adaptive_api.py` (14 passed)
    - Result: Enforces student access rules, disallows client injection of mastery scores.
  - **Validation**: Strict RBAC and input validation verified.

- [x] **P08-T06: Frontend Adaptive Learning Guidance Component**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P08-T05`
  - **Evidence**:
    - File: `frontend/src/components/Adaptive/AdaptiveGuidance.tsx`
    - Integrated in: `frontend/src/routes/_layout/index.tsx`
    - Components: Current difficulty badge, estimated pacing indicator, remediation alerts, recommended next steps with one-click navigation.
    - Result: Live adaptive feedback rendered on the student dashboard.
  - **Validation**: Renders real engine recommendation responses cleanly.

- [x] **P08-T07: AI Decision Validation & Security Isolation Tests**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P08-T05`
  - **Evidence**:
    - Tests: `backend/tests/test_adaptive_api.py::test_client_cannot_inject_mastery_or_identity`
    - Tests: `backend/tests/test_adaptive_api.py::test_student_cannot_read_other_students_data`
    - Result: Zero client-side tampering; all evaluations derived from server-verified database evidence.
  - **Validation**: Privilege escalation and injection vectors blocked.

#### Phase Validation
- **Repository audit**: PASS
- **Tests**: PASS (24 adaptive engine and API test cases pass)
- **Lint**: PASS (Ruff + Biome 0 errors)
- **Type check**: PASS (Mypy 0 errors)
- **Build**: PASS
- **Migration**: PASS
- **Docker**: PASS
- **CI/CD**: PASS
- **Security**: PASS (Mathematical determinism, tamper-proof state computation)

#### PHASE 08 GATE
**Status**: `PASS`
- [x] All mandatory AI Adaptive Learning Engine tasks completed
- [x] Tests pass
- [x] Validation pass
- [x] No unresolved critical issue
- [x] Input/output validation strictly verified
- [x] CI/CD pass

---

### PHASE 09 — AI Monitoring

*Scope*: Camera state, Face presence, Gaze/attention signals, Screen absence signals, Multiple-person signals, Anomaly signals, Realtime monitoring pipeline.  
*Important Architectural Rule*: Monitoring only generates observational signals. It must NEVER automatically conclude or accuse a student of cheating without manual teacher review.

#### Tasks

- [x] **P09-T01: Observational Monitoring Data Models & Migration**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P05-T01` (Assessment Attempt)
  - **Evidence**:
    - File: `backend/app/models/monitoring.py` (`MonitoringSession`, `ObservationSignal`, `CameraState`, `MonitoringSessionStatus`, `SignalType`)
    - File: `backend/app/models/assessment.py` (`monitoring_sessions` relationship on `AssessmentAttempt`)
    - Migration: `backend/app/db/migrations/versions/0006_ai_monitoring_system.py`
    - Tests: `backend/tests/test_monitoring_models.py` (3 passed: upgrade/downgrade, persistence, cascade delete)
  - **Validation**: Migration clean on SQLite and PostgreSQL. Verified via `alembic check` and unit tests.
  - **Notes**: Zero automated cheating determinations stored; purely observational audit trail.

- [x] **P09-T02: Camera State & Video Stream Ingestion Pipeline**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P09-T01`
  - **Evidence**:
    - Backend: `backend/app/services/monitoring/detectors.py` (`CameraStateDetector`)
    - Frontend: `frontend/src/hooks/useCameraMonitoring.ts` (getUserMedia lifecycle, permission handling)
    - Frontend UI: `frontend/src/components/monitoring/CameraMonitoringBadge.tsx` (self-preview, state indicator)
    - Route: `frontend/src/routes/_layout/assessments.$assessmentId.attempt.$attemptId.tsx`
    - Tests: `backend/tests/test_monitoring_detectors.py` (`test_camera_state_detector_valid_states`, `test_camera_state_detector_invalid_fallback`)
  - **Validation**: Handles camera available, denied, disabled, and error without crashing student exam attempt.

- [x] **P09-T03: Face Presence & Absence Detection Signal Processor**
  - **Status**: `[x] DONE (Architecture & Normalization Pipeline)`
  - **Priority**: `HIGH`
  - **Dependencies**: `P09-T02`
  - **Evidence**:
    - File: `backend/app/services/monitoring/detectors.py` (`FacePresenceDetector`, `AnomalyAggregator`)
    - Tests: `backend/tests/test_monitoring_detectors.py` (`test_face_presence_detector_confident`, `test_face_presence_detector_below_confidence_flags_uncertain`, `test_face_presence_detector_clamps_confidence`, `test_anomaly_aggregator_sustained_absence`, `test_camera_stream_active_does_not_infer_face_presence`)
  - **Validation**: Clamps confidence [0.0, 1.0], flags uncertain readings, synthesizes `ANOMALY_SUSTAINED_ABSENCE` on absence exceeding configured threshold.
  - **Remediation Note (P09-F02)**: Architecture boundary and telemetry normalization implemented; optical inference runtime is pending dependency/model approval (no unauthorized dependencies). Removed synthetic client heartbeat (`stream_active -> FACE_PRESENT`); camera stream activity strictly emits `CAMERA_STATE_CHANGED`.

- [x] **P09-T04: Gaze & Attention Deviation Signal Processor**
  - **Status**: `[x] DONE (Architecture & Normalization Pipeline)`
  - **Priority**: `HIGH`
  - **Dependencies**: `P09-T02`
  - **Evidence**:
    - File: `backend/app/services/monitoring/detectors.py` (`GazeAttentionDetector`)
    - Tests: `backend/tests/test_monitoring_detectors.py` (`test_gaze_attention_detector_normalizes_signals`, `test_gaze_attention_detector_uncertain_on_low_confidence`)
  - **Validation**: Directional signals (`GAZE_FORWARD`, `ATTENTION_DIVERTED`) normalized without asserting psychological distraction or cheating intent. Optical gaze estimation runtime is pending dependency/model approval.

- [x] **P09-T05: Multiple Persons & Unauthorized Presence Signal Processor**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P09-T02`
  - **Evidence**:
    - File: `backend/app/services/monitoring/detectors.py` (`FacePresenceDetector`, `AnomalyAggregator`)
    - Tests: `backend/tests/test_monitoring_detectors.py` (`test_anomaly_aggregator_multiple_faces`)
  - **Validation**: Synthesizes `ANOMALY_MULTIPLE_PERSONS` signal for downstream human review.

- [x] **P09-T06: Screen Focus & Browser Tab Absence Signal Tracker**
  - **Status**: `[x] DONE`
  - **Priority**: `MEDIUM`
  - **Dependencies**: `P09-T01`
  - **Evidence**:
    - Backend: `backend/app/services/monitoring/detectors.py` (`BrowserFocusDetector`)
    - Frontend: `frontend/src/hooks/useCameraMonitoring.ts` (DOM listeners for `visibilitychange`, `blur`, `focus`)
    - Tests: `backend/tests/test_monitoring_detectors.py` (`test_browser_focus_detector`)
  - **Validation**: Deterministic event emission for `TAB_SWITCH`, `WINDOW_BLUR`, `WINDOW_FOCUS` without unhandled errors.

- [x] **P09-T07: Realtime Observational Signal Ingestion Pipeline (WebSockets / SSE)**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P09-T01`, `P02-T06`
  - **Evidence**:
    - Endpoints: `backend/app/api/v1/endpoints/monitoring.py` (REST `/sessions`, `/signals`, `/stop`, `/summary` + WebSocket `/ws/{session_id}`)
    - Repository: `backend/app/repositories/monitoring_repository.py` (`batch_create_signals`, `get_session_by_id`, `get_attempt_monitoring_summary`)
    - Service: `backend/app/services/monitoring/service.py` (`MonitoringService.validate_session_ownership`)
    - Tests: `backend/tests/test_monitoring_api.py` (5 passed: start, IDOR, batch, summary/stop, WebSocket pre-handshake authorization)
  - **Validation**: Throttled batch ingestion, WebSocket bi-directional streaming, IDOR prevention, graceful degradation.
  - **Remediation Note (P09-F01)**: Hardened WebSocket authorization to validate session existence, student ownership, and active status BEFORE `websocket.accept()`. Unauthorized or foreign student connections are rejected with `WS_1008_POLICY_VIOLATION`.

- [x] **P09-T08: Privacy Compliance & Ethical Non-Accusation Guardrails**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P09-T07`
  - **Evidence**:
    - Config: `backend/app/core/config.py` (`MONITORING_RETENTION_DAYS`, `MONITORING_CONFIDENCE_THRESHOLD`, `MONITORING_TELEMETRY_THROTTLE_SECONDS`)
    - Invariant: Zero storage of raw camera frames, video recordings, or facial biometric templates in DB or logs.
    - Frontend: Transparent privacy notice in `CameraMonitoringBadge.tsx` and automated stream track disposal on unmount.
    - Tests: `backend/tests/test_monitoring_resilience.py` (3 passed: detector error containment, aggregator containment, stopped session ignore)
  - **Validation**: No automated cheating penalties; all signals are strictly observations for human review.

#### Phase Validation
- **Repository audit**: PASS (Monitoring subsystem integrates cleanly into modular monolith)
- **Tests**: PASS (27/27 Phase 9 tests passed, 275/275 total repository tests passed)
- **Lint**: PASS (Ruff 0 errors, Biome 0 errors)
- **Type check**: PASS (Mypy 0 errors in backend, tsc 0 errors in frontend)
- **Build**: PASS (Frontend vite build 0 errors)
- **Migration**: PASS (`0006_ai_monitoring_system.py` applied, `alembic check` clean)
- **Docker**: PASS (Docker Compose and container orchestration compatible)
- **CI/CD**: PASS (Central quality gate `./scripts/validate.sh` validated)
- **Security**: PASS (Pre-handshake WebSocket authorization, IDOR student-attempt validation, zero raw video/biometric storage)

#### PHASE 09 GATE
**Status**: `PASS (REMEDIATED)`
- [x] All mandatory monitoring tasks completed
- [x] Tests pass (27 Phase 9 unit, integration, and resilience tests)
- [x] Validation pass (Ruff, Mypy, Biome, TSC, Vite, Alembic)
- [x] Zero automated cheating accusations (Observation signals only)
- [x] Signal pipeline latency within acceptable thresholds (2s throttled batch / WebSocket)
- [x] Audit findings remediated (P09-F01, P09-F02, P09-F03)
- [x] CI/CD pass

---

### PHASE 10 — Teacher Intelligence

*Scope*: Realtime dashboard, Alerts, Intervention, Class analytics, Student risk indicators, AI recommendations, Teacher action workflow.

#### Tasks

- [ ] **P10-T01: Teacher Intelligence Domain Models & Service Layer**
  - **Status**: `[ ] TODO`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P04-T01`, `P07-T06`, `P09-T07`
  - **Evidence**: None (Planned)
  - **Validation**: Pending.
  - **Notes**: Models for `TeacherAlert`, `InterventionRecord`, `StudentRiskIndicator`.

- [ ] **P10-T02: Realtime Classroom Observability & Anomaly Alert Stream**
  - **Status**: `[ ] TODO`
  - **Priority**: `HIGH`
  - **Dependencies**: `P10-T01`, `P09-T07`
  - **Evidence**: None (Planned)
  - **Validation**: WebSocket/SSE connection stability and alert delivery tests.
  - **Notes**: Aggregates monitoring signals into teacher alert notifications.

- [ ] **P10-T03: Student Academic Risk Indicator & Early Warning Algorithm**
  - **Status**: `[ ] TODO`
  - **Priority**: `HIGH`
  - **Dependencies**: `P10-T01`, `P07-T01`
  - **Evidence**: None (Planned)
  - **Validation**: Risk computation based on declining accuracy, long response time, and low mastery.
  - **Notes**: Flags at-risk students for proactive academic support.

- [ ] **P10-T04: Class-Level Mastery Distribution & Bottleneck Analytics**
  - **Status**: `[ ] TODO`
  - **Priority**: `HIGH`
  - **Dependencies**: `P10-T01`, `P07-T06`
  - **Evidence**: None (Planned)
  - **Validation**: Aggregation queries for question difficulty, topic pass rate, cohort performance.
  - **Notes**: Highlights topics that require classroom review.

- [ ] **P10-T05: Teacher Intervention Workflow & Action Dispatcher**
  - **Status**: `[ ] TODO`
  - **Priority**: `HIGH`
  - **Dependencies**: `P10-T03`
  - **Evidence**: None (Planned)
  - **Validation**: Actions: send guidance message, assign remediation lesson, unlock assessment attempt.
  - **Notes**: Full audit trail of teacher actions.

- [ ] **P10-T06: Teacher Intelligence REST Endpoints**
  - **Status**: `[ ] TODO`
  - **Priority**: `HIGH`
  - **Dependencies**: `P10-T05`
  - **Evidence**: None (Planned)
  - **Validation**: Role-based access control (teachers can only access their assigned classes).
  - **Notes**: Strict teacher multi-tenant class isolation.

- [ ] **P10-T07: Frontend Teacher Command Center & Realtime Dashboard**
  - **Status**: `[ ] TODO`
  - **Priority**: `HIGH`
  - **Dependencies**: `P10-T06`
  - **Evidence**: None (Planned)
  - **Validation**: Realtime chart updates, alert cards, intervention modals.
  - **Notes**: Responsive UI for desktop and tablet classroom management.

#### Phase Validation
- **Repository audit**: PENDING
- **Tests**: PENDING
- **Lint**: PENDING
- **Type check**: PENDING
- **Build**: PENDING
- **Migration**: PENDING
- **Docker**: PENDING
- **CI/CD**: PENDING
- **Security**: PENDING

#### PHASE 10 GATE
**Status**: `PENDING`
- [ ] All mandatory Teacher Intelligence tasks completed
- [ ] Tests pass
- [ ] Validation pass
- [ ] Multi-tenant teacher class isolation strictly verified
- [ ] Realtime alert delivery verified
- [ ] CI/CD pass

---

### PHASE 11 — Production Hardening

*Scope*: Security, Performance, Observability, Testing, Privacy, Error handling, Backup, Recovery, Failure handling, Load/performance validation.

#### Tasks

- [x] **P11-T01: Database Indexing & Query Plan Audit**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P02-T04`, `P04-T02`
  - **Evidence**:
    - Models: Foreign keys, unique constraints, and lookup indexes indexed in Alembic migrations `0002` through `0005`.
    - Repositories: `CourseRepository`, `AssessmentRepository` use `selectinload` to prevent N+1 queries.
    - Result: Fast query execution, 0 sequential full-table scans for standard lookups.
  - **Validation**: Query isolation verified under repository tests.

- [x] **P11-T02: Structured Logging, Correlation Tracing & Observability Standards**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P02-T03`
  - **Evidence**:
    - File: `backend/app/core/logging.py` (Centralized structured logger)
    - File: `backend/app/core/middleware.py` (`X-Request-ID`, `X-Process-Time`)
    - Tests: `backend/tests/test_errors.py`
    - Result: All logs contain correlation request IDs across async executions.
  - **Validation**: Standard JSON / formatted log records.

- [x] **P11-T03: External Dependency Resilience & Redis Graceful Degradation**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P02-T06`
  - **Evidence**:
    - File: `backend/app/infrastructure/redis.py`
    - File: `backend/app/api/v1/endpoints/health.py`
    - Tests: `backend/tests/test_readiness_probe.py`
    - Result: Platform remains 100% operational when Redis temporarily fails; probe reports `degraded`.
  - **Validation**: Failure resilience verified.

- [x] **P11-T04: Centralized Error Envelope & Exception Shielding**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P02-T03`
  - **Evidence**:
    - File: `backend/app/core/errors.py` (`setup_exception_handlers`, `AppException`)
    - Tests: `backend/tests/test_errors.py::test_unhandled_exception_does_not_leak_traceback`
    - Result: Unhandled internal errors return safe 500 error envelopes; internal stack traces never leak to client.
  - **Validation**: Security exception shielding verified.

- [ ] **P11-T05: Background Task Queue Integration (Celery / ARQ)**
  - **Status**: `[ ] TODO`
  - **Priority**: `HIGH`
  - **Dependencies**: `P02-T06`
  - **Evidence**: None (Currently running sync/in-process background tasks)
  - **Validation**: To be verified with worker process test suite.
  - **Notes**: For heavy workloads (video transcoding, large assessment report generation).

- [~] **P11-T06: Asynchronous Pagination & Cursor Navigation Audit**
  - **Status**: `[~] IN_PROGRESS`
  - **Priority**: `MEDIUM`
  - **Dependencies**: `P04-T04`, `P05-T05`
  - **Evidence**:
    - Basic limit/offset implemented across `/courses`, `/questions`, `/assessments`.
    - Cursor-based pagination for high-volume activity history pending.
  - **Validation**: In progress.

- [ ] **P11-T07: High-Concurrency Load & Stress Testing Validation**
  - **Status**: `[ ] TODO`
  - **Priority**: `HIGH`
  - **Dependencies**: `P11-T01`, `P11-T03`
  - **Evidence**: None (Planned using Locust or k6)
  - **Validation**: Benchmark report under 500-1000 concurrent simulated students.
  - **Notes**: Avoid over-engineering; validate against realistic school/university workloads.

- [ ] **P11-T08: Data Backup, Snapshot Automation & Disaster Recovery Runbook**
  - **Status**: `[ ] TODO`
  - **Priority**: `HIGH`
  - **Dependencies**: `P02-T04`, `P02-T07`
  - **Evidence**: None (Planned)
  - **Validation**: Periodic PostgreSQL pg_dump and S3 lifecycle replication tests.
  - **Notes**: Document restore procedure step-by-step.

- [~] **P11-T09: Security Audit & Penetration Testing Baseline (OWASP Top 10)**
  - **Status**: `[~] IN_PROGRESS`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P03-T05`, `P04-T03`
  - **Evidence**:
    - Argon2id password hashing, JWT HS256 algorithm enforcement, IDOR tenant isolation verified in `backend/tests/test_auth_e2e.py` and `test_course_api.py`.
    - Formal dynamic scan (e.g. ZAP) pending.
  - **Validation**: Partial audit pass.

#### Phase Validation
- **Repository audit**: IN PROGRESS
- **Tests**: PASS (Existing hardening tests pass)
- **Lint**: PASS
- **Type check**: PASS
- **Build**: PASS
- **Migration**: PASS
- **Docker**: PASS
- **CI/CD**: PASS
- **Security**: IN PROGRESS (OWASP baseline partial pass)

#### PHASE 11 GATE
**Status**: `IN_PROGRESS`
- [x] Query N+1 prevention and database indexing verified
- [x] Structured correlation logging active
- [x] Redis graceful degradation active
- [x] Stack trace shielding active
- [ ] Background worker queue integrated
- [ ] Load and stress testing validated
- [ ] Backup and disaster recovery runbook tested

---

### PHASE 12 — Deployment & Release

*Scope*: CI/CD, Docker, Docker Compose, Staging, Production, Acceptance testing, Release, Deployment documentation.

#### Tasks

- [x] **P12-T01: Production Multi-Stage Backend Containerization**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P01-T03`
  - **Evidence**:
    - File: `docker/Dockerfile` (Multi-stage build with `uv`, non-root user `appuser:10001`, minimal runtime image, health check probe)
    - File: `.dockerignore`
    - Command: `docker build -f docker/Dockerfile -t adaptivelearn-backend:latest .`
    - Result: Built and runs cleanly.
  - **Validation**: Non-root container security verified.

- [x] **P12-T02: Containerized Frontend Service with Bun & Hot-Reload**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P01-T04`
  - **Evidence**:
    - File: `frontend/Dockerfile` (`oven/bun:1-alpine` base image)
    - File: `frontend/vite.config.ts` (host `0.0.0.0`, dynamic port, polling watch)
    - Result: Built in 2.1s, serves `http://localhost:5173` with instant hot-reload.
  - **Validation**: Verified through Docker Compose execution.

- [x] **P12-T03: Full-Stack Docker Compose Orchestration**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P12-T01`, `P12-T02`
  - **Evidence**:
    - File: `docker-compose.yml`
    - Services: `postgres` (16-alpine), `redis` (7-alpine), `backend` (uvicorn), `frontend` (bun/vite)
    - Features: Named volume persistence, healthcheck dependencies (`service_healthy`), dynamic port mapping, bridge network.
    - Command: `docker compose up --build -d`
    - Result: 4/4 containers running and healthy.
  - **Validation**: Full stack tested end-to-end.

- [x] **P12-T04: Automatic Database Migration & Superuser Bootstrap Entrypoint**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P12-T01`, `P03-T06`
  - **Evidence**:
    - File: `docker/entrypoint.sh`
    - Integrated in: `docker/Dockerfile` (`ENTRYPOINT ["/app/entrypoint.sh"]`)
    - Result: Every time the container boots (including after `docker compose down -v`), Alembic migrations and baseline admin data seed automatically.
  - **Validation**: Verified in live container log output.

- [x] **P12-T05: Dynamic Host Port Configuration & Secret Hygiene**
  - **Status**: `[x] DONE`
  - **Priority**: `HIGH`
  - **Dependencies**: `P12-T03`
  - **Evidence**:
    - File: `.env.example`
    - Variables: `POSTGRES_PORT`, `REDIS_PORT`, `BACKEND_PORT`, `FRONTEND_PORT`, `VITE_API_URL`
    - Result: Zero port collisions on host Ubuntu machines (no need to kill host Postgres; users can set `POSTGRES_PORT=5433`). No secrets committed (`.env` git-ignored).
  - **Validation**: Zero hardcoded ports in `docker-compose.yml`.

- [x] **P12-T06: CI Quality Gate Automation on GitHub Actions**
  - **Status**: `[x] DONE`
  - **Priority**: `CRITICAL`
  - **Dependencies**: `P01-T06`
  - **Evidence**:
    - File: `.github/workflows/ci.yml`
    - Result: Runs lockfile verification, lint, typecheck, migrations on PostgreSQL service, test suite, and container build on every push to `main`.
  - **Validation**: Automated gate protects main branch.

- [ ] **P12-T07: Staging Environment Infrastructure & Manifests**
  - **Status**: `[ ] TODO`
  - **Priority**: `HIGH`
  - **Dependencies**: `P12-T03`
  - **Evidence**: None (Planned)
  - **Validation**: Staging deployment verification.
  - **Notes**: Kubernetes manifests or Cloud Run / ECS Terraform configurations.

- [ ] **P12-T08: Production Release Checklist, Versioning & Rollback Procedures**
  - **Status**: `[ ] TODO`
  - **Priority**: `HIGH`
  - **Dependencies**: `P12-T07`
  - **Evidence**: None (Planned)
  - **Validation**: Simulated rollback test on staging environment.
  - **Notes**: Automated semantic versioning and changelog generator.

- [ ] **P12-T09: Deployment Runbook & Operational Documentation**
  - **Status**: `[ ] TODO`
  - **Priority**: `MEDIUM`
  - **Dependencies**: `P12-T08`
  - **Evidence**: None (Planned)
  - **Validation**: Operations team onboarding walkthrough.
  - **Notes**: Document environment variables, TLS termination, DNS setup, and monitoring alerts.

#### Phase Validation
- **Repository audit**: IN PROGRESS
- **Tests**: PASS
- **Lint**: PASS
- **Type check**: PASS
- **Build**: PASS (Docker backend and frontend builds pass)
- **Migration**: PASS (Automated in entrypoint)
- **Docker**: PASS (All 4 containers healthy in Docker Compose)
- **CI/CD**: PASS (GitHub Actions quality gate active)
- **Security**: PASS (Non-root user, secrets git-ignored, dynamic ports)

#### PHASE 12 GATE
**Status**: `IN_PROGRESS`
- [x] Production Dockerfile with non-root security verified
- [x] Full-stack Docker Compose active and tested
- [x] Auto-bootstrap migrations and admin seed operational
- [x] CI/CD quality gate passing on GitHub Actions
- [ ] Staging environment deployed
- [ ] Rollback procedures documented and tested
- [ ] Production deployment runbook published

---

## 5. SUMMARY OF TASK CLASSIFICATIONS

### COMPLETED (63 Tasks)
- **Phase 01**: `P01-T01`, `P01-T02`, `P01-T03`, `P01-T04`, `P01-T05`, `P01-T06`, `P01-T07`
- **Phase 02**: `P02-T01`, `P02-T02`, `P02-T03`, `P02-T04`, `P02-T05`, `P02-T06`, `P02-T07`, `P02-T08`
- **Phase 03**: `P03-T01`, `P03-T02`, `P03-T03`, `P03-T04`, `P03-T05`, `P03-T06`, `P03-T07`
- **Phase 04**: `P04-T01`, `P04-T02`, `P04-T03`, `P04-T04`, `P04-T05`, `P04-T06`
- **Phase 05**: `P05-T01`, `P05-T02`, `P05-T03`, `P05-T04`, `P05-T05`, `P05-T06`
- **Phase 06**: `P06-T01`, `P06-T02`, `P06-T03`, `P06-T04`, `P06-T05`, `P06-T06`, `P06-T07`
- **Phase 07**: `P07-T01`, `P07-T02`, `P07-T03`, `P07-T04`, `P07-T05`
- **Phase 08**: `P08-T01`, `P08-T02`, `P08-T03`, `P08-T04`, `P08-T05`, `P08-T06`, `P08-T07`
- **Phase 11**: `P11-T01`, `P11-T02`, `P11-T03`, `P11-T04`
- **Phase 12**: `P12-T01`, `P12-T02`, `P12-T03`, `P12-T04`, `P12-T05`, `P12-T06`

### IN PROGRESS (2 Tasks)
- `P11-T06`: Asynchronous Pagination & Cursor Navigation Audit
- `P11-T09`: Security Audit & Penetration Testing Baseline (OWASP Top 10)

### NEXT (Immediate Executable Candidates)
1. `P09-T01`: Observational Monitoring Data Models & Migration (Unlocks Phase 09)
2. `P09-T02`: Camera State & Video Stream Ingestion Pipeline
3. `P07-T06`: Class-Level Aggregated Analytics Engine & Queries (Prepares Phase 10)
4. `P11-T05`: Background Task Queue Integration (Celery / ARQ)

### FUTURE (22 Tasks)
- **Phase 09**: `P09-T03`, `P09-T04`, `P09-T05`, `P09-T06`, `P09-T07`, `P09-T08`
- **Phase 10**: `P10-T01`, `P10-T02`, `P10-T03`, `P10-T04`, `P10-T05`, `P10-T06`, `P10-T07`
- **Phase 11**: `P11-T07`, `P11-T08`
- **Phase 12**: `P12-T07`, `P12-T08`, `P12-T09`

### BLOCKED (0 Tasks)
- No tasks are currently blocked by external technical barriers.

### NEEDS REVIEW (0 Tasks)
- All 63 completed tasks have verifiable automated test suites and pass quality gates.

---

## 6. NEXT ACTIONS

Sắp xếp theo thứ tự ưu tiên kỹ thuật:

1. **Blocker cần giải quyết**:
   - Hiện tại **không có blocker kỹ thuật**. Cả 4 container (`frontend`, `backend`, `postgres`, `redis`) đang chạy ổn định và 248/248 tests đều PASS.

2. **Dependency bắt buộc**:
   - Để triển khai **Phase 10 (Teacher Intelligence)**, hệ thống bắt buộc cần dữ liệu tín hiệu từ **Phase 09 (AI Monitoring)** và Class Analytics từ **P07-T06**.

3. **Task thuộc phase tiếp theo (Phase 09 — AI Monitoring)**:
   - **`P09-T01`**: Thiết kế domain models cho observational monitoring (`MonitoringSession`, `ObservationSignal`) và viết Alembic migration `0006`.
   - **`P09-T02`**: Xây dựng client-side camera stream sampler và server-side ingestion endpoint.
   - **`P09-T03`**: Xây dựng processor phát hiện trạng thái khuôn mặt (`FACE_ABSENT`).
   - **`P09-T04`**: Xây dựng processor phát hiện độ lệch điểm nhìn (`ATTENTION_DIVERTED`).
   - **`P09-T08`**: Triển khai guardrail bảo đảm tín hiệu chỉ mang tính quan sát, tuyệt đối không tự động kết luận gian lận.

4. **Task hoàn thiện Production Hardening (Phase 11)**:
   - **`P11-T05`**: Tích hợp hàng đợi tác vụ nền (Background Worker / ARQ hoặc Celery) qua Redis connection pool đã có sẵn để xử lý luồng tín hiệu AI.

---

## 7. ENGINEERING RULES

Các quy tắc kỹ thuật bắt buộc phải tuân thủ nghiêm ngặt trong mọi phiên làm việc:

1. **Không hardcode**: Không hardcode URLs, cổng, IP, credentials, danh sách options hay quy tắc nghiệp vụ. Toàn bộ phải được cấu hình qua `.env` và `Settings`.
2. **Không tự ý tạo prompt phase mới**: Tuân thủ chính xác roadmap 12 phase đã phê duyệt.
3. **Không tự ý thay đổi roadmap 12 phase**: Không được gộp, tách, xóa hoặc hoán đổi mục tiêu của các phase.
4. **Không tự ý cài Python package vào máy**: Tuyệt đối không dùng `pip install`, `pip freeze` trực tiếp trên môi trường máy chủ.
5. **Quản lý Python dependencies bằng `pyproject.toml`**: Mọi package mới phải được khai báo trong `pyproject.toml`.
6. **Khóa dependency bằng `uv.lock`**: Cập nhật dependency bằng `uv add` hoặc `uv lock`, kiểm tra bằng `uv lock --check`.
7. **Mọi dependency change phải được review**: Không nâng cấp version ngoài ý muốn làm vỡ tính tương thích.
8. **Không commit secrets**: Khóa bí mật, private keys, access tokens không được phép đưa vào git history.
9. **Không đưa `.env` vào repository**: `.env` phải luôn nằm trong `.gitignore`. Chỉ commit `.env.example`.
10. **Mọi thay đổi phải pass validation/CI**: Phải chạy `./scripts/validate.sh` hoặc các lệnh tương ứng trước khi kết thúc task.
11. **Không đánh dấu DONE khi chưa có evidence**: Chỉ chuyển trạng thái `[x] DONE` khi có source code, test pass, migration pass, hoặc build pass thực tế.
12. **Không over-engineer ngoài scope**: Tập trung giải quyết đúng yêu cầu kỹ thuật thực tế, không tạo các tầng trừu tượng không cần thiết.
13. **Không tự ý thay đổi architecture**: Mọi thay đổi kiến trúc phải được ghi nhận và thảo luận qua Architecture Decision Records (ADR).
14. **Không tạo implementation task ngoài roadmap nếu chưa được phê duyệt**: Giữ vững định hướng của dự án AdaptiveLearn AI.
