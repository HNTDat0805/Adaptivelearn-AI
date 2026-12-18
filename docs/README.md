# AdaptiveLearn AI Documentation

> **Central Documentation Index & Single Source of Truth**  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Target Audience**: Software Engineers, Architects, QA, AI Researchers, Contributors  

---

## Overview

**AdaptiveLearn AI** is an AI-powered adaptive online learning platform built to deliver tailored education sequences for students, actionable real-time analytics for teachers, and enterprise-grade learning management for educational institutions.

The platform combines a modern modular monolith backend (Python 3.12, FastAPI, SQLAlchemy 2.0, Redis 7) with a responsive frontend (React 19, TypeScript, Vite) to provide continuous learning analytics, deterministic difficulty adaptation, and non-intrusive observational monitoring telemetry.

---

## Documentation Structure

The documentation is organized into focused, authoritative core documents without redundancy or generic tutorial content:

```text
docs/
├── README.md                      # Central documentation entry point & index (this file)
├── PROJECT_STATUS.md              # Project status, 12-phase roadmap progress, UX/UI redesign log, and verification matrix
│
├── architecture/
│   └── ARCHITECTURE.md            # System architecture, layering, schemas, APIs, and ADRs
│
├── engineering/
│   └── ENGINEERING.md             # Developer contracts, dependencies, CI/CD, and quality gates
│
├── product/
│   ├── PRODUCT.md                 # Product requirements, actors, scope, and decision matrix
│   └── INFORMATION_ARCHITECTURE.md # Navigation matrix, page specs, button inventory, route flows
│
├── ai/
│   ├── AI.md                      # AI attention monitoring specification, detectors, Gemini analyzer, and ethics
│   └── DATASET_SYNTHETIC_TELEMETRY.md # Dataset audit, signal mapping, and seeded synthetic telemetry scenarios
│
├── security/
│   └── SECURITY.md                # Authentication, RBAC, IDOR defense, and privacy guardrails
│
├── deployment/
│   └── DEPLOYMENT.md              # Local runbook, Docker Compose orchestration, and rollback
│
└── operations/
    └── OPERATIONS.md              # Observability, backups, failure recovery, and performance
```

---

## Core Documents

### Architecture
- **Location**: [ARCHITECTURE.md](architecture/ARCHITECTURE.md)
- **Scope**: Explains how the system is structured. Covers the async Modular Monolith paradigm, subsystem topology, inward layer dependency rules, request correlation, database persistence models and ERD, Alembic migration history, API conventions, and Architecture Decision Records (ADR-1 through ADR-7).

### Product
- **Location**: [PRODUCT.md](product/PRODUCT.md)
- **Scope**: Explains what the system does. Details the problem statement, product vision, separated `STUDENT` and `TEACHER` roles alongside untouched `ADMIN` governance, resource-scoped learning and teaching responsibilities, core LMS capabilities, assessment lifecycle, and the product boundary decision matrix.

### Engineering
- **Location**: [ENGINEERING.md](engineering/ENGINEERING.md)
- **Scope**: Mandates how software is developed in this repository. Defines deterministic dependency management via `uv` and `pyproject.toml`, zero-hardcoding rules, CI/CD quality gate enforcement, testing disciplines, and strict rules for AI coding assistants (Antigravity).

### AI
- **Location**: [AI.md](ai/AI.md) & [DATASET_SYNTHETIC_TELEMETRY.md](ai/DATASET_SYNTHETIC_TELEMETRY.md)
- **Scope**: Defines how the AI Attention Monitoring subsystem (and supporting descriptive LMS telemetry) operates. Details observational telemetry signal normalization, client-side MediaPipe FaceLandmarker processing, bounded interval aggregation, optional anonymized Gemini observational summaries, and the foundational ethical invariant: **Observation Signal $\neq$ Cheating Verdict**. AI does **not** perform adaptive learning, difficulty calibration, knowledge tracing, or lesson recommendations.

### Security
- **Location**: [SECURITY.md](security/SECURITY.md)
- **Scope**: Defines security and privacy standards. Covers Argon2id password security, HS256 JWT claims and revocation blacklisting, Role-Based Access Control (RBAC), Insecure Direct Object Reference (IDOR) prevention, secrets management, and student data protection (data minimization, zero permanent raw video storage).

### Deployment
- **Location**: [DEPLOYMENT.md](deployment/DEPLOYMENT.md)
- **Scope**: Explains how to build and deploy the system. Contains the host-native local development runbook, multi-container Docker Compose topology (PostgreSQL, Redis, Backend, Frontend), volume persistence, zero-collision host port overrides, and automated migration entrypoint scripts.

### Operations
- **Location**: [OPERATIONS.md](operations/OPERATIONS.md)
- **Scope**: Explains operational maintenance, reliability, and incident triage. Covers liveness (`/health`) and readiness (`/ready`) probes, structured logging, graceful degradation under Redis/AI outages, backup and verified restore procedures (**Replication $\neq$ Backup**), realistic capacity planning (cohorts of 200–1,000 active students), and performance disciplines (N+1 query prevention, indexing, pagination).

---

## Development Principles

1. **Deterministic Dependencies**: Python dependencies are managed exclusively through `pyproject.toml` and `uv.lock`. Running `pip install` or untracked package installations is strictly prohibited. Frontend dependencies are locked via Bun.
2. **Zero Hardcoding**: Credentials, ports, endpoints, and timeouts must always be externalized into environment variables and loaded via typed Pydantic `Settings`.
3. **Quality Gates Mandatory**: Code must pass `scripts/validate.sh` (formatting, linting, type checks, migrations, automated tests) before being accepted.
4. **Resilience & Graceful Degradation**: Secondary failures (Redis or external AI delays) must never cascade into platform downtime for core database and learning operations.
5. **Observational Separation**: AI monitoring telemetry serves solely as objective evidence for authorized teacher review. Automated accusations or penalties are technically forbidden.

---

## Documentation Rules

1. **One Authoritative Home**: Every concept, contract, or architecture decision has exactly one authoritative document.
2. **No Duplication or Generic Tutorials**: Generic educational guides (e.g. basic Docker or SQL tutorials) are excluded. Documentation describes only how AdaptiveLearn AI designs, uses, and configures technologies.
3. **No Speculation**: Features are documented as `Implemented`, `In Progress`, or `Planned / Candidate`. Unverified assumptions or hallucinated features are prohibited.
4. **Single Documentation Entry Point**: `docs/README.md` is the sole entry point. Individual subdirectories do not contain separate README files.

---

## Source of Truth

When modifying documentation or resolving architectural questions, refer to the authoritative files:

| Area of Concern | Authoritative Source of Truth |
| :--- | :--- |
| **System Architecture & Layers** | [ARCHITECTURE.md](architecture/ARCHITECTURE.md) |
| **Architecture Decision Records** | [ARCHITECTURE.md](architecture/ARCHITECTURE.md) (Section 7) |
| **Database Schema & Migrations** | [ARCHITECTURE.md](architecture/ARCHITECTURE.md) & `backend/app/db/` |
| **API Endpoint Contracts** | [ARCHITECTURE.md](architecture/ARCHITECTURE.md) (Section 6) |
| **Product Scope & Features** | [PRODUCT.md](product/PRODUCT.md) |
| **Developer Rules & CI/CD** | [ENGINEERING.md](engineering/ENGINEERING.md) |
| **AI Algorithms & Telemetry** | [AI.md](ai/AI.md) |
| **Security, RBAC & Privacy** | [SECURITY.md](security/SECURITY.md) |
| **Docker & Deployment** | [DEPLOYMENT.md](deployment/DEPLOYMENT.md) |
| **Operations, Backups & Observability** | [OPERATIONS.md](operations/OPERATIONS.md) |
| **Project Status & Verification** | [PROJECT_STATUS.md](PROJECT_STATUS.md) |

---

## Current Status

The authoritative project status ledger, 12-phase roadmap verification (`Phase 01`–`Phase 12`, with Phase 08 retired/removed), 3-role UX/UI redesign log (`STUDENT`, `TEACHER`, `ADMIN`), test execution matrix, and remaining open items are maintained in [PROJECT_STATUS.md](PROJECT_STATUS.md).

- **Core Platform (Phases 01–07, 10)**: `VERIFIED`
- **AI Attention Monitoring (Phase 09)** & **Hardening / Release (Phases 11–12)**: `PARTIALLY VERIFIED` / remote SSH deployment `BLOCKED`
- **Historical Phase 08 (Adaptive Learning Engine)**: `RETIRED / REMOVED`
