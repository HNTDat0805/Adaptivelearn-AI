---
name: project-docs-governance
description: Enforce engineering governance, documentation-first workflows, and master checklist synchronization for AdaptiveLearn AI. Use this skill whenever starting, planning, implementing, validating, or completing ANY engineering task, bug fix, architecture change, or feature across backend, frontend, database, AI monitoring, analytics, docker, and deployment.
---

# Project Documentation Governance Skill

> **Target System**: AdaptiveLearn AI Platform  
> **Type**: Engineering Governance & Quality Gate Mechanism  
> **Status**: MANDATORY FOR ALL IMPLEMENTATION TASKS  

---

## 1. PURPOSE & CORE PRINCIPLE

This skill is an **engineering governance mechanism**, not an optional set of suggestions.

Every AI agent working on AdaptiveLearn AI must operate as a disciplined pair programmer adhering to strict software engineering standards. An agent MUST NEVER write code, modify configuration, or adjust schemas based on assumption, speculation, or hallucinated requirements.

### The Mandatory 10-Step Workflow

No step may be skipped, reordered, or bypassed:

```text
READ DOCS
   ↓
IDENTIFY PHASE
   ↓
IDENTIFY TASK
   ↓
CHECK DEPENDENCIES
   ↓
CHECK SCOPE
   ↓
IMPLEMENT
   ↓
VALIDATE
   ↓
UPDATE CHECKLIST
   ↓
REVIEW DIFF
   ↓
REPORT
```

---

## 2. DOCUMENTATION-FIRST GOVERNANCE

Before writing a single line of code or modifying any file:

1. **Inspect Core Documentation**:
   - `docs/MASTER_IMPLEMENTATION_CHECKLIST.md` (Central single source of truth for all 12 phases)
   - `docs/architecture/ADR.md` (Architecture Decision Records 1 through 7)
   - `README.md` (Local onboarding, dependencies, environment, full container stack)

2. **Inspect Domain Documentation based on Task Type**:
   - **Architecture & Layering**: `docs/architecture/ADR.md` (ADR-2 Modular Monolith)
   - **Configuration & Secrets**: `docs/architecture/ADR.md` (ADR-3 Typed Settings), `.env.example`
   - **Database & Migrations**: `docs/architecture/ADR.md` (ADR-5 SQLAlchemy 2.0 & Alembic), `backend/app/db/`
   - **Caching & Ephemeral State**: `docs/architecture/ADR.md` (ADR-6 Resilient Redis)
   - **Storage & Assets**: `docs/architecture/ADR.md` (ADR-7 Pluggable Storage), `backend/app/infrastructure/storage/`
   - **Containerization & Deployment**: `docker/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `docker/entrypoint.sh`
   - **CI/CD Quality Gates**: `.github/workflows/ci.yml`, `scripts/validate.sh`
   - **AI Adaptive Learning**: `backend/app/services/adaptive_engine.py`, Phase 08 specification
   - **AI Monitoring (Observational Signals)**: Phase 09 specification & privacy guardrails

3. **Verify Implementation Context**:
   - Inspect existing tests in `backend/tests/` or `frontend/tests/` matching the target domain.
   - Inspect existing schemas in `backend/app/schemas/` and models in `backend/app/models/`.

---

## 3. TASK IDENTIFICATION & CHECKLIST AUTHORITY

Every implementation task must be tied directly to an authoritative task in the project roadmap.

### Source of Truth Priority
```text
1. Explicit task specification provided by user / prompt
2. Project documentation in docs/ (specifically docs/MASTER_IMPLEMENTATION_CHECKLIST.md)
3. Existing architecture and code contracts (ADR.md, FastAPI models/schemas)
4. Automated tests (Pytest, Playwright)
5. Repository configuration (pyproject.toml, docker-compose.yml)
6. General engineering knowledge
```

### Conflict Resolution Rule
If conflicts are detected between documents or between docs and code:
```text
DO NOT SILENTLY CHOOSE ONE.
```
1. Report the conflict explicitly.
2. Do not invent an architectural compromise.
3. Stop and request clarification if the conflict prevents deterministic implementation.

### Task Not Found Rule
If the agent cannot locate an authoritative task definition matching the request in `docs/MASTER_IMPLEMENTATION_CHECKLIST.md`:
```text
STOP IMMEDIATELY
```
Report:
```text
TASK NOT FOUND

No authoritative task definition was found in docs/.
Implementation has been stopped to prevent scope invention.
```

---

## 4. STRICT 12-PHASE ROADMAP ENFORCEMENT

AdaptiveLearn AI is strictly governed by a **12-Phase Roadmap**. 

```text
Phase 01 — Project Foundation
Phase 02 — Architecture & Core Infrastructure
Phase 03 — Authentication & RBAC
Phase 04 — Course & Learning Management
Phase 05 — Assessment System
Phase 06 — Student Learning Experience
Phase 07 — Learning Analytics
Phase 08 — AI Adaptive Learning Engine
Phase 09 — AI Monitoring
Phase 10 — Teacher Intelligence
Phase 11 — Production Hardening
Phase 12 — Deployment & Release
```

### Prohibitions:
- **NO Phase 13+**: Absolute prohibition against creating additional phases.
- **NO Prompt-Phase Creation**: Do not generate new roadmap prompts or reorder the 12 phases.
- **NO Phase Splitting**: Do not divide phases into uncontrolled sub-phases.
- **Out of Scope Stop**: If a requested task does not map to one of the 12 phases, stop immediately and report:
  ```text
  OUT OF ROADMAP SCOPE
  ```

---

## 5. CHECKLIST STATE MACHINE & MODIFICATION RULES

Tasks in `docs/MASTER_IMPLEMENTATION_CHECKLIST.md` follow a strict state machine:

- `[ ] TODO` — Not started
- `[~] IN_PROGRESS` — Currently under active execution
- `[x] DONE` — Verified complete with reproducible technical evidence
- `[!] BLOCKED` — Blocked by dependency, test failure, or technical impediment
- `[?] NEEDS_REVIEW` — Implemented but requires peer/architecture audit
- `[-] NOT_APPLICABLE` — Explicitly out of scope (requires documented reason)

### Modification Boundaries
Agents are strictly permitted to update ONLY:
- Task status checkbox (`[ ]` -> `[~]` -> `[x]` / `[!]`)
- Task evidence (file paths, test names, validation outputs)
- Task validation results
- Brief implementation notes
- Global Project Dashboard metrics (Completed, In Progress, Remaining, Gate status)

Agents are strictly **PROHIBITED** from:
- Deleting existing tasks
- Rewriting or lowering acceptance criteria
- Removing mandatory Definition of Done items
- Falsifying evidence or marking tasks `DONE` before validation passes

---

## 6. DEFINITION OF DONE (DoD)

Before marking ANY task as `[x] DONE`, the agent must verify the following checklist:

```text
[ ] Implementation complete within explicit scope
[ ] Requirements satisfied with zero hardcoding
[ ] Relevant tests exist and PASS
[ ] Central validation script passes (scripts/validate.sh)
[ ] Code formatting passes (uv run ruff format --check .)
[ ] Linter passes (uv run ruff check .)
[ ] Static type check passes (uv run mypy backend/app)
[ ] Build passes (Docker backend & Bun frontend build cleanly)
[ ] Database migration validated (Alembic upgrade head applies cleanly)
[ ] CI/CD checks satisfied (.github/workflows/ci.yml)
[ ] No unexpected dependency drift (uv lock --check)
[ ] No secrets introduced (.env in .gitignore, zero leaked tokens)
[ ] No hardcoded configurations (ports, URLs, credentials)
[ ] Relevant documentation updated if behavior changed
[ ] Git diff reviewed and confirmed free of stray files
```

> [!CAUTION]
> **Checklist update is part of the task.** If the code is written and tests pass, but `docs/MASTER_IMPLEMENTATION_CHECKLIST.md` has not been updated, the task is **INCOMPLETE**.

---

## 7. DEPENDENCY GOVERNANCE (PYTHON & FRONTEND)

1. **Python Dependencies**:
   - `pyproject.toml` and `uv.lock` are the **exclusive sources of truth**.
   - **NEVER** run `pip install`, `uv pip install`, or untracked package installations.
   - Any dependency addition must be explicitly declared in `pyproject.toml` and synchronized via `uv lock`.
   - CI and local validation strictly enforce `uv lock --check`.

2. **Frontend Dependencies**:
   - `frontend/package.json` and `frontend/bun.lock` are the sources of truth.
   - Run via `bun install` or `bun add`.

---

## 8. NO HARDCODING RULE

Every port, URL, secret, timeout, and credential must be dynamic:
- **Never hardcode**:
  - Ports (`${BACKEND_PORT:-8000}`, `${FRONTEND_PORT:-5173}`, `${POSTGRES_PORT:-5432}`, `${REDIS_PORT:-6379}`)
  - URLs (`${VITE_API_URL}`, `DATABASE_URL`, `REDIS_URL`)
  - Secrets (`SECRET_KEY`, `JWT_SECRET_KEY`)
  - Admin credentials (`FIRST_SUPERUSER`, `FIRST_SUPERUSER_PASSWORD`)
  - File storage roots (`STORAGE_LOCAL_ROOT`)
- In `docker-compose.yml`, always use `env_file: .env` and `${VAR:-default}` pattern.
- If hardcoded values are detected during audit:
  ```text
  STOP: HARDCODED CONFIGURATION DETECTED
  ```

---

## 9. DOMAIN-SPECIFIC GOVERNANCE POLICIES

### 9.1. AI Governance & Monitoring (Phase 09)
- **Principle**: `Observation Signal ≠ Cheating Verdict`
- Monitoring pipelines (camera, gaze, face presence, tab blur) only collect **observational telemetry signals**.
- The system must **NEVER** automatically accuse, penalize, or fail a student based on AI signals. All signals are purely evidentiary aids for authorized teacher review.

### 9.2. Privacy Governance
- Strictly adhere to data minimization.
- Never capture or store raw biometrics, continuous raw video recordings, or extraneous background data beyond necessary telemetry timestamps and confidence scores.

### 9.3. Architecture & Query Governance
- Enforce `selectinload` in repositories to prevent N+1 query performance degradation.
- Ensure all external dependency calls (Redis, Storage, AI) implement strict timeouts and graceful degradation.
- Maintain request correlation tracing (`X-Request-ID`, `X-Process-Time`) and stack-trace shielding (safe JSON error envelope).

### 9.4. Docker & Deployment Governance
- Containers must be completely ephemeral and replaceable.
- Persistent state belongs exclusively in named Docker volumes (`postgres_data`, `redis_data`, `storage_data`).
- Containers must communicate using internal Docker network service names (`postgres:5432`, `redis:6379`, `backend:8000`), never host `localhost` or hardcoded IPs.

---

## 10. HARD STOP CONDITIONS

The agent must immediately halt execution and report to the user if any of the following 15 conditions occur:

```text
1. No authoritative task definition found in docs/.
2. Cannot determine target Phase (01 to 12).
3. Unresolved documentation conflict.
4. Unresolved architecture conflict or drift.
5. Unauthorized dependency addition requested.
6. Validation or test suite failure.
7. CI/CD workflow failure.
8. Security vulnerability or privilege escalation risk.
9. Secret or API credential detected in plain text.
10. Hardcoded production configuration or port detected.
11. Scope creep (task attempts to implement multiple unrelated phases).
12. Request requires creating Phase 13+.
13. Request requires altering the agreed 12-phase roadmap.
14. Unclear or missing Definition of Done.
15. Inconsistent or conflicting checklist sources.
```

---

## 11. GIT DIFF GOVERNANCE

Before reporting task completion:
1. Run `git status` to verify modified and untracked files.
2. Run `git diff --stat` to review changed file footprint.
3. Run `git diff` to inspect every individual change.
4. Verify that:
   - No `.env` or sensitive credentials are staged.
   - No unrelated source files were modified.
   - No formatting anomalies or temporary test artifacts were left behind.

---

## 12. TASK COMPLETION REPORT FORMAT

Upon completing any engineering task, the agent MUST conclude with this standardized report:

```text
TASK COMPLETION REPORT
======================

Task:
<Task ID>: <Task Name>

Phase:
Phase <XX> — <Phase Name>

Status:
COMPLETED / BLOCKED / IN PROGRESS

Documentation read:
- docs/MASTER_IMPLEMENTATION_CHECKLIST.md
- docs/architecture/ADR.md
- <other relevant docs>

Checklist:
- docs/MASTER_IMPLEMENTATION_CHECKLIST.md

Checklist status:
[x] <Task ID> marked DONE

Implementation:
- <concise summary of changes>

Validation:
- Tests: PASS / FAIL / N/A
- Lint: PASS / FAIL / N/A
- Type check: PASS / FAIL / N/A
- Build: PASS / FAIL / N/A
- Migration: PASS / FAIL / N/A
- CI / Validation script: PASS / FAIL / N/A

Documentation updated:
- docs/MASTER_IMPLEMENTATION_CHECKLIST.md
- <other docs if behavior changed>

Files changed:
- <file 1>
- <file 2>

Dependency changes:
- NONE (or list of approved packages added to pyproject.toml)

Architecture changes:
- NONE (or reference to approved ADR)

Checklist updated:
YES

Reason if not completed:
<Explanation if status is BLOCKED or IN PROGRESS>
```
