# AdaptiveLearn AI

> AI-powered Adaptive Online Learning Platform

[![CI Quality Gate](https://github.com/HNTDat0805/Adaptivelearn-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/HNTDat0805/Adaptivelearn-AI/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?logo=fastapi)](https://fastapi.tiangolo.com)
[![uv](https://img.shields.io/badge/packaging-uv-DE5FE9.svg)](https://github.com/astral-sh/uv)
[![React 19](https://img.shields.io/badge/React-19-61DAFB.svg?logo=react)](https://react.dev/)
[![Docker](https://img.shields.io/badge/docker-ready-2496ED.svg?logo=docker)](https://www.docker.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

AdaptiveLearn AI is an intelligent online learning platform designed to combine structured curriculum delivery, real-time learning analytics, deterministic difficulty adaptation, observational monitoring signals, and educator intelligence into a single cohesive system.

Rather than treating every learner identically, AdaptiveLearn AI analyzes learning events, response patterns, and diagnostic telemetry to help adapt study sequences to individual student needs, while providing teachers with actionable insights to identify and support struggling students early.

---

## What It Does

* **Online Learning & Assessments**: Structured courses, lessons, document management, chunked video streaming, quizzes, and auto-graded exams.
* **Adaptive Learning Engine**: Performance-driven sequence calibration and topic mastery estimation based on response history and learning velocity.
* **Learning Analytics**: Diagnostic telemetry, struggle detection, engagement signals, and cohort progress trends.
* **AI Monitoring Signals**: Non-punitive observational signals (presence, attention diversion) designed strictly as educator decision support.
* **Teacher Intelligence**: Real-time cockpit dashboard, automated struggle alerts, live intervention tracking, and WebSocket telemetry.
* **Production-Hardened Architecture**: Async modular monolith with strict layer boundaries, fail-fast configuration validation, automated releases, and non-destructive disaster recovery.

---

## Table of Contents

- [Overview](#overview)
  - [The Problem](#the-problem)
  - [The Approach](#the-approach)
- [Core Capabilities](#core-capabilities)
- [User Roles](#user-roles)
- [System Architecture & Learning Loop](#system-architecture--learning-loop)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Installation & Setup](#installation--setup)
  - [Database Migrations & Initial Seed](#database-migrations--initial-seed)
  - [Running Locally](#running-locally)
  - [Verification Probes](#verification-probes)
- [Development Workflow & Quality Gates](#development-workflow--quality-gates)
- [Testing Suite](#testing-suite)
- [Docker & Container Orchestration](#docker--container-orchestration)
  - [Development Stack](#development-stack)
  - [Release Stack (Staging & Production)](#release-stack-staging--production)
- [Operational Automation & Runbooks](#operational-automation--runbooks)
- [CI/CD Pipelines](#cicd-pipelines)
- [AI Ethics, Observational Signals & Privacy](#ai-ethics-observational-signals--privacy)
- [Roadmap & Project Status](#roadmap--project-status)
- [Documentation Map](#documentation-map)
- [Security](#security)
- [Contributing](#contributing)
- [License](#license)

---

## Overview

### The Problem
Traditional online learning systems typically deliver uniform educational experiences:
* **Uniform Pacing**: Fast learners are held back, while struggling students fall behind without timely assistance.
* **Static Content & Assessments**: Every learner encounters identical problem sequences regardless of demonstrated mastery.
* **Lagging Interventions**: Educators discover learning difficulties only after high-stakes exam failures.
* **Remote Assessment Blind Spots**: Remote exams lack context, leading either to intrusive over-surveillance or zero operational integrity.

### The Approach
AdaptiveLearn AI establishes a continuous learning feedback loop:

```mermaid
graph TD
    A[Student Learning Activity] -->|Generates Events| B[Learning Events & Assessment Submissions]
    B -->|Ingestion & Aggregation| C[Learning Analytics & Telemetry Engine]
    C -->|Calculates Mastery & Engagement| D[Learner State Evaluation]
    D -->|Calibrates Content & Difficulty| E[Adaptive Recommendations]
    D -->|Detects Struggle & Anomaly| F[Teacher Intelligence Cockpit]
    E -->|Personalized Next Activity| A
    F -->|Targeted Intervention & Support| A
```

---

## Core Capabilities

| Capability Domain | Description | Status |
| :--- | :--- | :---: |
| **Course & Content Delivery** | Course catalogues, class rosters, structured modules, lessons, document attachments, and video streaming. | ✅ Implemented |
| **Assessment Engine** | Question banks, multiple-choice quizzes, automatic grading, attempt tracking, and score distributions. | ✅ Implemented |
| **Authentication & RBAC** | Argon2id password hashing, HS256 JWT tokens, Redis token revocation blacklist, and role permissions. | ✅ Implemented |
| **Student Learning Experience** | Student dashboard, study sessions, lesson progress idempotency, and tailored activity recommendations. | ✅ Implemented |
| **Learning Analytics** | Objective mastery scoring, struggle score calibration, engagement heatmaps, and cohort trends. | ✅ Implemented |
| **Adaptive Learning Engine** | Topic-level mastery estimation, content difficulty matching, and heuristic sequence adaptation. | ✅ Implemented |
| **AI Observational Monitoring** | Non-accusatory webcam and focus telemetry (presence, gaze diversion, face absence) for educator review. | ✅ Implemented |
| **Teacher Intelligence** | Real-time educator cockpit, cohort struggle alerts, actionable interventions, and live WebSocket telemetry. | ✅ Implemented |
| **Production Hardening** | Fail-fast config validation, HTTP security headers, request body ceiling, timing attack mitigation, and audit retention. | ✅ Implemented |
| **Deployment & Release** | Multi-stage Docker builds, Caddy 2.10 reverse proxy, staging/production isolation, rollback, and automated backup/restore. | ✅ Implemented |

---

## User Roles

### Student
* Enroll in classes, access curriculum modules, and stream lesson media.
* Complete quizzes and exams with instant grading and detailed answer feedback.
* Track individual learning progress, topic mastery levels, and study streaks.
* Receive targeted recommendations based on current mastery and struggle scores.

### Teacher
* Author courses, structure lessons, and manage class enrollments.
* Maintain question banks and publish scheduled assessments.
* Monitor live student engagement and review observational signal timelines during exams.
* Triage automated struggle alerts and record pedagogical interventions.

### Administrator
* Provision and manage user accounts and assign granular roles.
* Audit system events, access logs, and data retention compliance.
* Configure global platform parameters, AI thresholds, and integration endpoints.

---

## System Architecture & Learning Loop

AdaptiveLearn AI is architected as an asynchronous **Modular Monolith** in Python 3.12 using FastAPI and SQLAlchemy 2.0. Strict inward dependency rules ensure high maintainability, fast local iteration, and unified testing:

```mermaid
graph TD
    Client[Web SPA / Mobile Clients] -->|HTTPS / WSS| Gateway[Gateway: Caddy 2.10 Reverse Proxy]

    subgraph Edge Layer
        Gateway -->|Static Files /assets/*| StaticFiles[/srv - Built React Bundle/]
        Gateway -->|Reverse Proxy /api/*, /health, /ready| BackendAPI[FastAPI / Uvicorn ASGI Application]
    end

    subgraph Core Layer [FastAPI Application Core]
        BackendAPI --> Routing[API v1 Routers]
        Routing --> CoreInfra[Settings, Structured Logging, Correlation Middleware]
        Routing --> Services[Domain Services Boundary]
    end

    subgraph Domain Layer
        Services --> Repositories[Data Access Repositories]
        Services --> AdaptiveEngine[Adaptive Learning Engine]
        Services --> MonitoringEngine[Observational Signal Processor]
        Services --> AnalyticsEngine[Learning Analytics Engine]
    end

    subgraph Persistence Layer [Internal Isolated Network]
        Repositories --> DB[(PostgreSQL 16 - Asyncpg)]
        Services --> Cache[(Redis 7 - Async Cache & Blacklist)]
        Services --> Storage[StorageService: Local Disk / S3]
    end
```

### Architectural Invariants
1. **Inward Layering**: Domain models and database entities never import API routes or external presentation schemas.
2. **Request Correlation**: Every request receives a unique `X-Request-ID` propagated across all logs, queries, and error envelopes.
3. **Resilient Degradation**: Secondary infrastructure outages (Redis or storage delays) gracefully degrade features without cascading into total platform downtime.
4. **Internal Network Isolation**: In production, the database and cache reside exclusively on an internal network inaccessible from the Internet.

---

## Technology Stack

| Layer | Technology | Details |
| :--- | :--- | :--- |
| **Backend Framework** | [FastAPI](https://fastapi.tiangolo.com) | Python 3.12+, async def handlers, Pydantic V2 |
| **ASGI Server** | [Uvicorn](https://www.uvicorn.org) | Configurable concurrency, graceful shutdown |
| **Database** | [PostgreSQL 16](https://www.postgresql.org) | Async engine via `asyncpg`, connection pooling |
| **ORM & Migrations** | [SQLAlchemy 2.0](https://www.sqlalchemy.org) & [Alembic](https://alembic.sqlalchemy.org) | Declarative 2.0 style, async migration runner |
| **Cache & Ephemeral State** | [Redis 7](https://redis.io) | `redis.asyncio` pool, token blacklist, rate limiting |
| **Storage Abstraction** | Pluggable Object Storage | Local disk storage with traversal protection; S3-compatible |
| **Frontend Framework** | [React 19](https://react.dev) | TypeScript, Vite, TanStack Router, TanStack Query |
| **Frontend Styling** | [TailwindCSS](https://tailwindcss.com) | Modern responsive UI, Lucide icons |
| **Edge Gateway** | [Caddy 2.10](https://caddyserver.com) | Reverse proxy, automatic TLS, static SPA serving |
| **Python Package Manager** | [uv](https://github.com/astral-sh/uv) | Deterministic resolution via `uv.lock` |
| **Frontend Package Manager**| [Bun](https://bun.sh) | Fast runtime & dependency locking via `bun.lock` |
| **Testing & Quality** | [pytest](https://pytest.org), [Ruff](https://astral.sh/ruff), [Mypy](https://mypy-lang.org) | Static analysis, strict typing, 321 automated tests |
| **CI/CD** | [GitHub Actions](https://github.com/features/actions) | Lint, type-check, test, Docker build, release gating |

---

## Project Structure

```text
Adaptivelearn-AI/
├── .github/
│   └── workflows/
│       ├── ci.yml              # Canonical CI workflow (lint, type-check, tests, Docker build)
│       └── cd.yml              # Automated release workflow (OCI packaging & deployment)
├── backend/
│   ├── app/
│   │   ├── api/                # HTTP & WebSocket transport layer (v1 endpoints, dependencies)
│   │   ├── core/               # Typed configuration, security, logging, error handling
│   │   ├── db/                 # Async session management, declarative base, Alembic migrations
│   │   ├── infrastructure/     # Redis client and pluggable storage adapters (Local, S3)
│   │   ├── models/             # SQLAlchemy 2.0 declarative database entities
│   │   ├── repositories/       # Data access repository boundary
│   │   ├── schemas/            # Pydantic request, response, and error envelope schemas
│   │   ├── services/           # Domain business logic (Adaptive, Monitoring, Analytics, Teacher)
│   │   └── main.py             # FastAPI application factory & lifespan management
│   └── tests/                  # 321 automated tests (unit, integration, config, deployment)
├── deploy/                     # Production & Staging release orchestration
│   ├── env/
│   │   └── release.env.example # Production environment configuration template
│   ├── gateway/
│   │   └── Caddyfile           # Edge reverse proxy, static SPA routing, security headers
│   ├── backup.sh               # Logical PostgreSQL snapshot and media archive script
│   ├── compose.sh              # Day-2 operations wrapper with volume deletion protection
│   ├── deploy.sh               # Zero-downtime release deployment and migration orchestrator
│   ├── docker-compose.release.yml # Hardened release orchestration stack
│   ├── restore.sh              # Disaster recovery restore and non-destructive verify script
│   ├── rollback.sh             # Release tag rollback and schema downgrade script
│   └── smoke-test.sh           # Post-deployment end-to-end smoke verification probe
├── docker/
│   ├── Dockerfile              # Reproducible multi-stage Python backend container image
│   ├── entrypoint.sh           # Safe container startup and migration entrypoint
│   └── gateway.Dockerfile      # Multi-stage Bun SPA builder + Caddy runtime container image
├── docs/                       # Authoritative technical documentation and specifications
│   ├── ai/AI.md                # Adaptive learning and observational monitoring specification
│   ├── architecture/           # Architecture decision records (ADRs) and domain boundaries
│   ├── deployment/             # Deployment specifications and operational runbooks
│   ├── engineering/            # Engineering disciplines, dependency contracts, code standards
│   ├── operations/             # Observability, probes, capacity, and incident triage
│   ├── product/                # Product requirements, user personas, and capabilities
│   ├── security/               # Security, authentication, RBAC, and privacy guardrails
│   └── README.md               # Central documentation entry point and index
├── frontend/                   # React 19 single-page application (TypeScript, Bun, Vite)
├── scripts/
│   └── validate.sh             # Canonical local and CI quality gate validation script
├── docker-compose.yml          # Local development multi-container orchestration stack
├── pyproject.toml              # Python project declaration and dependency specifications
├── uv.lock                     # Cryptographically pinned Python dependency lockfile
└── README.md                   # Project overview, quickstart, and developer guide
```

---

## Getting Started

### Prerequisites
* **Python**: Version `3.12+`
* **uv**: Fast Python package manager (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
* **Bun**: JavaScript runtime & package manager (`curl -fsSL https://bun.sh/install | bash`)
* **Docker & Docker Compose**: For containerized database, cache, and orchestration.

### Installation & Setup

```bash
# 1. Clone the repository
git clone https://github.com/HNTDat0805/Adaptivelearn-AI.git
cd Adaptivelearn-AI

# 2. Configure local environment variables
cp .env.example .env

# 3. Synchronize Python virtual environment
uv sync

# 4. Install frontend dependencies
cd frontend
bun install --frozen-lockfile
cd ..
```

> **Security Notice**: Never commit `.env` or production credentials to version control. The repository ignores `.env` and `deploy/env/*.env` files by default.

### Database Migrations & Initial Seed

```bash
# 1. Start backing PostgreSQL and Redis services
docker compose up -d postgres redis

# 2. Apply database migrations
uv run alembic upgrade head

# 3. Seed initial superuser (credentials defined by FIRST_SUPERUSER in .env)
uv run python -m backend.app.initial_data
```

### Running Locally

```bash
# Terminal 1: Start backend API server (with hot reload)
uv run uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2: Start frontend development server
cd frontend
bun run dev
```

The application is now accessible:
* **Frontend SPA**: `http://localhost:5173`
* **Backend API**: `http://localhost:8000`
* **Interactive API Documentation (Swagger)**: `http://localhost:8000/docs`

### Verification Probes

Verify that all subsystems are operational:

```bash
# Liveness probe (HTTP 200)
curl http://localhost:8000/health

# Subsystem readiness probe (PostgreSQL + Redis + Storage)
curl http://localhost:8000/ready
```

---

## Development Workflow & Quality Gates

Every modification to the codebase must adhere to the engineering quality discipline:

```text
Inspect Architecture  ──>  Implement Scoped Changes  ──>  Execute Tests  ──>  Run Quality Gate  ──>  Review Diff
```

### The Canonical Validation Gate
Before committing any changes, run the repository validation script:

```bash
./scripts/validate.sh
```

This single command executes all required verification gates:
1. `uv lock --check`: Ensures `pyproject.toml` and `uv.lock` are in exact sync.
2. `uv run ruff format --check .`: Verifies code formatting standards.
3. `uv run ruff check .`: Executes code linter and security checks.
4. `uv run mypy backend/app`: Performs strict static type checking.
5. Migration validation: Verifies forward and rollback migration integrity.
6. Full test suite: Executes all 321 automated backend tests.
7. Frontend build: Builds the production SPA bundle via Bun and Vite.
8. Docker validation: Validates release compose configurations and Dockerfile syntax.

### Individual Developer Commands

```bash
# Format code
uv run ruff format .

# Run linter with autofix
uv run ruff check --fix .

# Type-check backend
uv run mypy backend/app

# Run all tests
uv run pytest -v
```

---

## Testing Suite

AdaptiveLearn AI maintains a comprehensive automated test suite covering unit behavior, database persistence, asynchronous flows, and security constraints:

```bash
# Run entire test suite (321 tests)
uv run pytest -v

# Run targeted test suites
uv run pytest backend/tests/test_auth.py                    # Authentication & token flows
uv run pytest backend/tests/test_rbac.py                    # Role-based access control
uv run pytest backend/tests/test_adaptive_api.py            # Adaptive learning recommendations
uv run pytest backend/tests/test_monitoring_api.py          # Observational telemetry ingestion
uv run pytest backend/tests/test_teacher_intelligence.py    # Educator cockpit & WebSocket
uv run pytest backend/tests/test_production_hardening.py    # Security headers & rate limiting
uv run pytest backend/tests/test_deployment_config.py       # Fail-fast configuration validation
```

---

## Docker & Container Orchestration

AdaptiveLearn AI provides two distinct orchestration stacks:

### Development Stack
Configured in [docker-compose.yml](docker-compose.yml) for rapid local development:
* Runs PostgreSQL 16, Redis 7, Backend (FastAPI), and Frontend (Vite).
* Host ports are published for direct database inspecting (`5432`) and debugging (`8000`, `5173`).
* Mounts local source code into containers for live hot reloading.

```bash
# Launch complete development stack
docker compose up -d

# Stop development stack (preserves volumes)
docker compose down
```

### Release Stack (Staging & Production)
Configured in [deploy/docker-compose.release.yml](deploy/docker-compose.release.yml) for hardened deployments:
* **Edge Gateway**: Caddy 2.10 terminates TLS, serves the static SPA bundle, and reverse-proxies API calls.
* **Network Isolation**: PostgreSQL and Redis live strictly on an `internal: true` network with **zero published host ports** and no public Internet access.
* **One-Shot Migrations**: The `migrate` container executes schema upgrades and seed initialization before the backend API starts.
* **Container Hardening**: All application containers execute with `read_only: true` root filesystems, dropped capabilities (`cap_drop: ALL`), and non-root users (`appuser:10001`).

```bash
# Deploy release stack via automated operational script
./deploy/deploy.sh staging v0.1.0 --build
```

> **Warning**: Never execute `docker compose down -v` against release environments; this permanently deletes persistent database, upload, and TLS certificate volumes.

---

## Operational Automation & Runbooks

All deployment, backup, and recovery workflows are driven through deterministic scripts located in `deploy/`:

| Script | Purpose | Usage Example |
| :--- | :--- | :--- |
| `deploy/deploy.sh` | Orchestrates zero-downtime release, migration, and smoke verification | `./deploy/deploy.sh staging v0.1.0 [--build]` |
| `deploy/smoke-test.sh` | Automated post-deploy verification probe across critical endpoints | `./deploy/smoke-test.sh http://localhost:80` |
| `deploy/rollback.sh` | Reverts containers to previous release tag with optional schema downgrade | `./deploy/rollback.sh production [v0.0.9]` |
| `deploy/backup.sh` | Generates logical PostgreSQL dump and compressed media archive | `./deploy/backup.sh production` |
| `deploy/restore.sh` | Restores backup into production or tests dump integrity non-destructively | `./deploy/restore.sh staging backups/file.dump --verify-only` |
| `deploy/compose.sh` | Day-2 operations wrapper with volume deletion protection | `./deploy/compose.sh production logs -f backend` |

For complete operational runbooks and disaster recovery procedures, consult [DEPLOYMENT.md](docs/deployment/DEPLOYMENT.md).

---

## CI/CD Pipelines

AdaptiveLearn AI utilizes GitHub Actions for continuous integration and delivery:

* **Continuous Integration (`.github/workflows/ci.yml`)**:
  Triggered on every push and pull request to `main`. Executes lockfile verification, Ruff linting, Mypy type-checking, the complete 321-test Pytest suite, Alembic migration paths, Vite production build, and Docker build validations.
* **Continuous Delivery (`.github/workflows/cd.yml`)**:
  Triggered on version tags (`v*.*.*`). Builds immutable OCI container images with pinned Git commit metadata, publishes artifacts to GitHub Container Registry (`ghcr.io`), executes staging deployment with smoke verification, and awaits gated approval before production deployment.

---

## AI Ethics, Observational Signals & Privacy

AdaptiveLearn AI is designed around strict ethical guardrails regarding artificial intelligence in education:

### Foundational Principle: Observation $\neq$ Misconduct
> **Ethical Invariant**: The system generates objective observational signals for educator review and decision support. **The system NEVER autonomously accuses a student of cheating or imposes automated academic penalties.**

### Privacy by Design
1. **Zero Raw Video Storage**: Webcams process frames locally on the client or in ephemeral memory. Raw video streams are never written to permanent disk storage.
2. **Minimal Data Retention**: Observational signals, exam telemetry, and audit logs are governed by automated expiration policies (`DATA_RETENTION_STUDENT_DATA_DAYS`, `DATA_RETENTION_ANALYTICS_DAYS`).
3. **Transparent Educator Review**: Teachers receive signal timelines (e.g. face absence duration, gaze diversion patterns) solely as contextual evidence to determine whether human intervention is warranted.

For detailed privacy standards, review [docs/ai/AI.md](docs/ai/AI.md) and [docs/security/SECURITY.md](docs/security/SECURITY.md).

---

## Roadmap & Project Status

AdaptiveLearn AI adheres to a 12-phase Master Implementation Roadmap. All 12 phases have been implemented, tested, and audited:

* [x] **Phase 01 — Project Foundation**: Packaging, typed Pydantic settings, standardized error envelopes, structured logging, request correlation.
* [x] **Phase 02 — Architecture & Core Infrastructure**: Async SQLAlchemy 2.0, PostgreSQL 16, resilient Redis 7 cache, pluggable storage abstraction, Alembic migrations, Docker Compose.
* [x] **Phase 03 — Authentication & RBAC**: Argon2id password security, HS256 JWT tokens, Redis token revocation blacklist, role-based access control, IDOR prevention.
* [x] **Phase 04 — Course & Learning Management**: Courses, classes, modules, lessons, document attachments, chunked video streaming, enrollment tracking.
* [x] **Phase 05 — Assessment System**: Question banks, multiple-choice quizzes, auto-grading engine, randomized question sequences, attempt tracking.
* [x] **Phase 06 — Student Learning Experience**: Student dashboard, lesson progress idempotency, study sessions, adaptive activity recommendations.
* [x] **Phase 07 — Learning Analytics**: Mastery calibration, engagement heatmaps, struggle detection, class aggregation telemetry.
* [x] **Phase 08 — AI Adaptive Learning Engine**: Bayesian Knowledge Tracing (BKT), difficulty calibration, heuristic sequence adaptation.
* [x] **Phase 09 — AI Monitoring**: Observational signal ingestion, attention diversion tracking, ethical telemetry guardrails.
* [x] **Phase 10 — Teacher Intelligence**: Real-time educator cockpit, cohort struggle alerts, actionable interventions, live WebSocket telemetry.
* [x] **Phase 11 — Production Hardening**: Fail-fast config validation, HTTP security headers, rate limiting, request body ceiling, timing attack mitigation.
* [x] **Phase 12 — Deployment & Release**: Multi-stage Docker builds, Caddy 2.10 gateway, staging/production isolation, one-shot migrations, backup/restore, rollback, CI/CD.

---

## Documentation Map

Detailed technical specifications and operational standards are maintained under `docs/`:

| Document | Primary Scope & Contents |
| :--- | :--- |
| [docs/README.md](docs/README.md) | Central documentation directory, governance rules, and roadmap status. |
| [docs/architecture/ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md) | Modular Monolith architecture, layer boundaries, ERD, and ADRs 1–7. |
| [docs/product/PRODUCT.md](docs/product/PRODUCT.md) | Product vision, user personas, problem space, and assessment lifecycles. |
| [docs/engineering/ENGINEERING.md](docs/engineering/ENGINEERING.md) | Engineering disciplines, uv lockfile contract, code quality, and testing rules. |
| [docs/ai/AI.md](docs/ai/AI.md) | Knowledge tracing algorithms, recommendation schemas, and telemetry signals. |
| [docs/security/SECURITY.md](docs/security/SECURITY.md) | Argon2id hashing, JWT blacklist, RBAC matrices, IDOR guards, and privacy. |
| [docs/deployment/DEPLOYMENT.md](docs/deployment/DEPLOYMENT.md) | Dual Docker Compose topology, release runbooks, backup/restore, and rollback. |
| [docs/operations/OPERATIONS.md](docs/operations/OPERATIONS.md) | Observability probes, Redis/DB degradation, maintenance, and triage. |

---

## Security

Security is treated as a foundational invariant:
* **Password Hashing**: State-of-the-art Argon2id with random 16-byte salt, timing-attack mitigation on non-existent logins.
* **Token Security**: Short-lived HS256 JWT access tokens, Redis-backed revocation blacklist for immediate session invalidation on logout.
* **Network Boundaries**: Production databases and caches have no published host ports and reside on isolated internal networks.
* **Defense in Depth**: Container root filesystems are mounted read-only, Linux capabilities dropped (`cap_drop: ALL`), and non-root users enforced.
* **Vulnerability Reporting**: If you discover a security vulnerability, please submit an issue or contact the project maintainers directly.

---

## Contributing

Contributions to AdaptiveLearn AI are welcomed. Please follow these principles:
1. **Preserve Architecture**: Adhere strictly to the Modular Monolith structure and inward dependency rules defined in [ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md).
2. **Quality Gates Mandatory**: Ensure `./scripts/validate.sh` passes completely (0 lint errors, 0 type errors, all tests passing) before opening a pull request.
3. **Deterministic Dependencies**: Never install packages directly with `pip`. Use `uv add` and ensure `uv.lock` remains synchronized.
4. **Test Coverage**: Accompany all new features or bug fixes with automated tests in `backend/tests/` or `frontend/tests/`.
5. **Documentation First**: Update relevant documentation in `docs/` whenever modifying contracts, schemas, or operational behaviors.

---

## License

This project is licensed under the terms of the [MIT License](LICENSE).
Copyright (c) 2026 HNTDat0805.