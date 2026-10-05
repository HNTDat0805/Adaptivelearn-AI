# AdaptiveLearn AI — Architecture & Core Infrastructure

An AI-powered Adaptive Online Learning Platform designed to deliver personalized education sequences, intelligent assessments, observational monitoring signals, and real-time educator analytics.

---

## 1. Architecture Overview

AdaptiveLearn AI is built as a high-performance **Modular Monolith** using **Python 3.12+** and **FastAPI**, backed by deterministic dependency management via **`uv`**.

```
Client (Web SPA / Mobile / External Consumers)
   │
   ▼
API / Routing Layer (/api/v1)
   │
   ├── Core Layer (Settings, Logging, Request Correlation, Centralized Error Handling)
   │
   ├── Database Layer (SQLAlchemy 2.0 Async, PostgreSQL 16, Connection Pooling, Alembic)
   │
   ├── Cache Layer (Async Redis 7, Connection Pooling, Graceful Degradation)
   │
   ├── Object Storage (StorageService Abstraction: Local Disk & S3-Compatible Storage)
   │
   ├── Domain Schemas (Pydantic Request & Response Contracts)
   │
   ├── Domain Services Boundary (Business Logic, Adaptive Algorithms, Signal Evaluation)
   │
   └── Data & Persistence Boundary (Declarative Models & Repositories)
```

The modular monolith structure ensures maximum development speed, strong typing, and unified testing while enabling seamless future extraction of specialized workloads (e.g., AI Adaptive Engine, Observational Video Processing, Real-time Teacher Dashboards) without rewriting core domain logic.

---

## 2. Repository Structure

```text
Adaptivelearn-AI/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                     # FastAPI app factory, lifespan & pool management
│   │   ├── core/                       # Cross-cutting infrastructure
│   │   │   ├── __init__.py
│   │   │   ├── config.py               # Typed configuration (Database, Redis, Storage)
│   │   │   ├── logging.py              # Structured logging with request correlation
│   │   │   ├── errors.py               # Custom exceptions & standardized error envelope
│   │   │   └── middleware.py           # Request ID correlation & execution timing
│   │   ├── db/                         # Database persistence foundation
│   │   │   ├── __init__.py
│   │   │   ├── base.py                 # DeclarativeBase, UUIDPrimaryKeyMixin, TimestampMixin
│   │   │   ├── session.py              # AsyncEngine, async_sessionmaker, health check
│   │   │   └── migrations/             # Alembic migration environment and versions
│   │   │       ├── env.py              # Async migration runner
│   │   │       ├── script.py.mako      # Migration revision template
│   │   │       └── versions/           # Migration history (0001_initial_baseline.py)
│   │   ├── infrastructure/             # External service abstractions
│   │   │   ├── __init__.py
│   │   │   ├── redis.py                # Redis connection pool & resilient RedisService
│   │   │   └── storage/                # Pluggable object storage abstraction
│   │   │       ├── __init__.py         # Storage factory (get_storage_service)
│   │   │       ├── base.py             # StorageService abstract interface
│   │   │       ├── local.py            # Local disk storage with traversal protection
│   │   │       └── s3.py               # S3-compatible storage (AWS S3, MinIO, R2)
│   │   ├── api/                        # HTTP transport layer
│   │   │   ├── __init__.py
│   │   │   └── v1/
│   │   │       ├── __init__.py
│   │   │       ├── router.py           # Central API v1 router
│   │   │       └── endpoints/
│   │   │           ├── __init__.py
│   │   │           ├── health.py       # /health (liveness) & /ready (readiness)
│   │   │           └── root.py         # /api/v1 metadata discovery
│   │   ├── models/                     # Persistence domain entities boundary
│   │   │   └── __init__.py
│   │   ├── schemas/                    # Pydantic data schemas & response envelopes
│   │   │   ├── __init__.py
│   │   │   ├── common.py               # Standard ErrorEnvelope & ErrorResponse
│   │   │   └── health.py               # HealthResponse, ReadyResponse, RootResponse
│   │   ├── services/                   # Business domain services boundary
│   │   │   └── __init__.py
│   │   └── repositories/               # Data access repository boundary
│   │       └── __init__.py
│   └── tests/                          # Automated test suite (Unit & Integration)
│       ├── __init__.py
│       ├── conftest.py                 # Pytest fixtures & async test client
│       ├── test_config.py              # Phase 1 configuration tests
│       ├── test_config_phase2.py       # Phase 2 Database, Redis, Storage settings tests
│       ├── test_database.py            # Database session lifecycle & mixin tests
│       ├── test_redis.py               # Redis CRUD & graceful degradation tests
│       ├── test_storage.py             # Local storage & S3 storage provider tests
│       ├── test_readiness_probe.py     # Concurrent /ready probe & subsystem degradation
│       ├── test_health.py              # Health & readiness probe endpoint tests
│       ├── test_root.py                # API v1 discovery tests
│       └── test_errors.py              # Error envelope & correlation ID tests
├── docker/
│   └── Dockerfile                      # Multi-stage production container build
├── docs/                               # Project documentation & architectural standards
│   ├── README.md                       # Central documentation entry point & index
│   ├── architecture/                   # ARCHITECTURE.md (Architecture, DB schemas, APIs, ADRs)
│   ├── engineering/                    # ENGINEERING.md (Developer contracts & CI/CD)
│   ├── product/                        # PRODUCT.md (Product specification & requirements)
│   ├── ai/                             # AI.md (Adaptive learning, monitoring & ethics)
│   ├── security/                       # SECURITY.md (Auth, RBAC, IDOR & privacy guardrails)
│   ├── deployment/                     # DEPLOYMENT.md (Docker Compose & deployment runbook)
│   └── operations/                     # OPERATIONS.md (Reliability, backups & observability)
├── scripts/
│   └── validate.sh                     # All-in-one local quality gate script
├── .github/
│   └── workflows/
│       └── ci.yml                      # GitHub Actions CI quality gate
├── alembic.ini                         # Alembic database migration configuration
├── .dockerignore                       # Container build context exclusions
├── .env.example                        # Environment variable configuration template
├── .gitignore                          # Git tracking hygiene rules
├── docker-compose.yml                  # Full-stack local multi-service composition
├── pyproject.toml                      # Project definition & tool configurations
├── uv.lock                             # Exact reproducible dependency lockfile
└── README.md                           # Documentation & onboarding guide
```

---

## 3. Dependency Management Policy

> [!IMPORTANT]
> **Python dependencies are managed exclusively through `pyproject.toml` and `uv.lock`.**
> **Do NOT use `pip install` or untracked package installations.**

* All runtime and development dependencies must be explicitly declared in `pyproject.toml`.
* Lockfiles must be maintained and verified using `uv lock --check`.

---

## 4. Prerequisites

Ensure you have the following installed:

* **Python**: `3.12` or higher
* **uv**: Fast Python package installer and resolver (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
* **Docker & Docker Compose**: For local containerized infrastructure (PostgreSQL & Redis)

---

## 5. Local Setup & Quickstart

### 1. Clone the repository
```bash
git clone https://github.com/HNTDat0805/Adaptivelearn-AI.git
cd Adaptivelearn-AI
```

### 2. Configure Environment Variables
Copy the example environment template:
```bash
cp .env.example .env
```

### 3. Synchronize Dependencies
Install all project dependencies into the local virtual environment using `uv`:
```bash
uv sync
```

### 4. Start Infrastructure with Docker Compose
Start PostgreSQL 16 and Redis 7 in the background:
```bash
docker compose up -d postgres redis
```

### 5. Run Database Migrations
Apply the baseline schema migration using Alembic:
```bash
uv run alembic upgrade head
```

### 6. Start the API Server
```bash
uv run uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

The application is now accessible at:
* **Interactive API Documentation (Swagger)**: [http://localhost:8000/docs](http://localhost:8000/docs)
* **Alternative API Documentation (ReDoc)**: [http://localhost:8000/redoc](http://localhost:8000/redoc)
* **Liveness Probe**: [http://localhost:8000/health](http://localhost:8000/health)
* **Readiness Probe**: [http://localhost:8000/ready](http://localhost:8000/ready)
* **API v1 Root**: [http://localhost:8000/api/v1](http://localhost:8000/api/v1)

---

## 6. Full Containerized Stack

You can also run the complete stack (Backend + PostgreSQL + Redis) using Docker Compose:

```bash
docker compose up --build -d
```

Check service status and logs:
```bash
docker compose ps
docker compose logs -f backend
```

Teardown:
```bash
docker compose down
```

---

## 7. Running Quality Checks & Tests

### Comprehensive Quality Gate
```bash
./scripts/validate.sh
```

### Individual Quality Tools
* **Verify lockfile consistency**:
  ```bash
  uv lock --check
  ```
* **Format code**:
  ```bash
  uv run ruff format .
  ```
* **Check formatting**:
  ```bash
  uv run ruff format --check .
  ```
* **Run linter**:
  ```bash
  uv run ruff check .
  ```
* **Run static type checker**:
  ```bash
  uv run mypy backend/app
  ```
* **Validate database migrations**:
  ```bash
  DATABASE_URL="sqlite+aiosqlite:///./test_check.db" uv run alembic upgrade head && rm -f ./test_check.db
  ```
* **Run automated test suite**:
  ```bash
  uv run pytest -v
  ```

---

## 8. Database Migrations (Alembic)

* **Apply all pending migrations**:
  ```bash
  uv run alembic upgrade head
  ```
* **Generate a new migration revision**:
  ```bash
  uv run alembic revision --autogenerate -m "describe_migration_changes"
  ```
* **Revert the last migration**:
  ```bash
  uv run alembic downgrade -1
  ```

---

## 9. Observability & Health Probes

### Liveness Probe (`/health`)
Confirms the application process is running and able to handle HTTP transport.
* **HTTP 200**: Process healthy.

### Readiness Probe (`/ready`)
Concurrently executes diagnostic probes against all required subsystems:
* **Database**: Executes `SELECT 1` with a 3.0s timeout. Failure returns **HTTP 503** (`status="not_ready"`).
* **Redis**: Executes `PING` with a 3.0s timeout. Failure reports `unavailable` with overall status `degraded` (**HTTP 200**).
* **Storage**: Verifies filesystem/bucket write accessibility. Failure reports `unavailable` with overall status `degraded` (**HTTP 200**).

Response Schema:
```json
{
  "status": "ready",
  "version": "0.1.0",
  "environment": "local",
  "components": {
    "application": { "status": "ready", "latency_ms": null, "message": "Application core initialized" },
    "database": { "status": "ready", "latency_ms": 1.25, "message": null },
    "redis": { "status": "ready", "latency_ms": 0.82, "message": null },
    "storage": { "status": "ready", "latency_ms": 0.45, "message": null }
  }
}
```

---

## 10. Production & Staging Release Orchestration (`deploy/`)

AdaptiveLearn AI includes an immutable, production-hardened release stack (`deploy/docker-compose.release.yml`) driven by automated operational scripts:

* **Deploy Release to Staging or Production**:
  ```bash
  # Staging
  ./deploy/deploy.sh staging v0.1.0 [--build]

  # Production
  ./deploy/deploy.sh production v0.1.0
  ```
* **Post-Deployment Smoke Verification**:
  ```bash
  ./deploy/smoke-test.sh http://localhost:80
  ```
* **Disaster Recovery Backup**:
  ```bash
  ./deploy/backup.sh production
  ```
* **Non-Destructive Backup Restore Verification**:
  ```bash
  ./deploy/restore.sh staging backups/production_backup_<TIMESTAMP>.dump --verify-only
  ```
* **Automated Rollback to Previous Release**:
  ```bash
  ./deploy/rollback.sh production
  ```
* **Day-2 Operations (with persistent volume safeguards)**:
  ```bash
  ./deploy/compose.sh production ps
  ./deploy/compose.sh production logs -f backend
  ```

For detailed specifications, network boundaries, and runbooks, refer to [DEPLOYMENT.md](docs/deployment/DEPLOYMENT.md).

---

## 11. Roadmap & Phase Status

* [x] **Phase 1 — Project Foundation** (Packaging, Settings, Error Envelopes, Logging, CI)
* [x] **Phase 2 — Architecture & Core Infrastructure** (SQLAlchemy 2.0, PostgreSQL, Redis, Storage Abstraction, Alembic, Docker Compose)
* [x] **Phase 3 — Authentication & RBAC** (Argon2id, HS256 JWT, Token Blacklist, Role Permissions)
* [x] **Phase 4 — Course & Learning Management** (Courses, Classes, Modules, Lessons, Documents, Video Streaming)
* [x] **Phase 5 — Assessment System** (Quizzes, Question Banks, Auto-Grading, Attempt Tracking)
* [x] **Phase 6 — Student Learning Experience** (Adaptive Recommendations, Learning Progress, Study Sessions)
* [x] **Phase 7 — Learning Analytics** (Mastery Calibration, Engagement Heatmaps, Trend Telemetry)
* [x] **Phase 8 — AI Adaptive Learning Engine** (BKT/IRT Knowledge Estimation, Sequencing, Content Difficulty)
* [x] **Phase 9 — AI Monitoring** (Observational Signals, Focus Tracking, Ethical Integrity Evidence)
* [x] **Phase 10 — Teacher Intelligence** (Real-Time Educator Dashboard, Actionable Interventions, Cohort Telemetry)
* [x] **Phase 11 — Production Hardening** (Fail-Safe Configuration, Security Headers, Rate Limiting, Audit Retention)
* [x] **Phase 12 — Deployment & Release** (Dual-Stack Docker Compose, Gateway Caddy, Staging/Production Isolation, Zero-Hardcoding, Backup/Restore, Rollback, Automated Smoke Probes, CI/CD)