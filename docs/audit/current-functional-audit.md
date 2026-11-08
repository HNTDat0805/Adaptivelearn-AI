# ADAPTIVELEARN AI — COMPREHENSIVE CODEBASE AUDIT REPORT

**Audit Date:** 2026-11-08  
**Target Repository:** `c:/Project/Adaptivelearn-AI` (`HNTDat0805/Adaptivelearn-AI`)  
**Audited Commit SHA:** `caf400a43e156ea792e942aeed24deb586d8e9c2` (`docs(audit): add comprehensive functional audit report and docker entrypoint fixes`)  
**Audit Mode:** Strictly Read-Only (Zero source, configuration, dependency, migration, or infrastructure modifications)

---

## A. Executive Summary

### 1. Current Implementation State & Overall Project Maturity
AdaptiveLearn AI is an asynchronous **Modular Monolith** built on **FastAPI (Python 3.12)**, **SQLAlchemy 2.0 (asyncpg / aiosqlite)**, **Alembic**, **Redis 7**, and a **React 19 + TypeScript + Vite + TanStack Router/Query** single-page application, packaged with **uv** (`pyproject.toml` + `uv.lock`) and **Bun** (`frontend/package.json` + `frontend/bun.lock`), and orchestrated via **Docker Compose** and **Caddy 2.10**.

**Maturity Assessment:** **Advanced Prototype / Late-Stage Alpha (~76% genuinely implemented, ~52% genuinely integrated end-to-end).**
- **Backend Maturity (~85%):** The backend is well-structured and implements 18 relational tables across 7 Alembic migrations (`0001_initial_baseline` through `0007_teacher_intelligence`), 12 API router modules, Argon2id password hashing (`pwdlib`), course/class/lesson/document CRUD, objective question bank & snapshot-based auto-grading, a deterministic rule-based adaptive recommendation engine (`adaptive-rules-v1`), an observational signal ingestion pipeline, and teacher alert/intervention services.
- **Frontend & End-to-End Integration Maturity (~52%):** Despite having 17 route files in `frontend/src/routes/`, end-to-end integration is severely impacted by a **critical TanStack Router parent/child route nesting defect** (`frontend/src/routeTree.gen.ts`), **missing Teacher authoring UIs** (for class management, lesson creation, material uploads, question attachment to assessments, and assessment publishing), and **unimplemented Admin backend APIs** masked by hardcoded mock arrays (`knownUsers`, `auditEvents`, `permissions`) and `<MissingEndpointNotice>` banners.

### 2. Major Completed Capabilities
1. **Core Backend Architecture & Persistence:** Async SQLAlchemy 2.0 session management (`backend/app/db/session.py`), 18 normalized tables across 7 Alembic migrations, pluggable storage (`LocalStorageService` with traversal protection and `S3StorageService`), structured log redaction (`SensitiveDataFilter`), and standardized JSON error envelopes (`backend/app/core/errors.py`).
2. **Authentication & Role Enforcement (Core):** User registration (`POST /api/v1/auth/register`), login (`POST /api/v1/auth/login`) with Argon2id hashing and constant-time dummy verification against user enumeration, `GET /api/v1/auth/me`, and role-based endpoint guards (`require_roles`).
3. **Backend Course, Class, Lesson & Assessment Domain Logic:** Full backend CRUD and ownership verification for courses, classes, invite-code enrollments, lessons, document uploads, objective questions (`SINGLE_CHOICE`, `MULTIPLE_CHOICE`, `TRUE_FALSE`), immutable assessment question snapshots (`options_snapshot`), attempt time-limit enforcement, and deterministic server-side grading (`GradingService`).
4. **Student Dashboard, Analytics & Rule-Based Adaptive Engine:** Backend calculation and frontend Student Dashboard display (`_layout/index.tsx` + `AdaptiveGuidance.tsx`) of Bayesian-shrunk topic mastery estimates, pacing recommendations (`SLOWER`/`NORMAL`/`FASTER`), weak-topic detection, and remediation plans.
5. **Observational Monitoring Backend Pipeline:** Non-punitive session lifecycle (`POST /api/v1/monitoring/sessions`), signal normalization (`CameraStateDetector`, `FacePresenceDetector`, `GazeAttentionDetector`, `BrowserFocusDetector`), batch anomaly aggregation, and WebSocket ingestion—strictly adhering to the ethical rule that observational signals never auto-penalize or accuse students of cheating.
6. **Release Container & Operational Scripts:** Digest-pinned multi-stage backend (`docker/Dockerfile`) and Caddy gateway (`docker/gateway.Dockerfile`) images, internal network isolation (`deploy/docker-compose.release.yml`), and shell scripts for deployment, rollback, backup, restore, and smoke testing (`deploy/*.sh`).

### 3. Major Missing Capabilities
1. **Broken Student Course Detail, Lesson Viewer, Exam Runner & Result Routes (Frontend P0 Blocker):** In TanStack Router (`frontend/src/routeTree.gen.ts`), `/_layout/courses` (`_layout/courses.tsx`) is the parent route of `/_layout/courses/$courseId` (`_layout/courses.$courseId.tsx`), which is the parent route of `/_layout/courses/$courseId/lessons/$lessonId`. Similarly, `/_layout/assessments/$assessmentId` (`_layout/assessments.$assessmentId.tsx`) is the parent route of `/attempt/$attemptId` and `/result/$attemptId`. Because none of these parent route components render `<Outlet />` (and were not named `.index.tsx`), navigating to `/courses/$courseId`, `/courses/$courseId/lessons/$lessonId`, `/assessments/$assessmentId/attempt/$attemptId`, or `/assessments/$assessmentId/result/$attemptId` renders only the parent component (`CoursesPage` or `AssessmentLaunchPage`) and **never mounts the child page**.
2. **Incomplete Teacher Authoring Workflows in UI:** The Teacher UI (`frontend/src/routes/_layout/teacher.tsx`) can create a `DRAFT` course, create a question, and create an empty `DRAFT` assessment, but has **no UI** to:
   - Create or publish a class cohort (`POST /api/v1/courses/{course_id}/classes`),
   - Create, edit, publish, or reorder lessons (`POST /api/v1/courses/{course_id}/lessons`),
   - Upload documents or attach videos to lessons,
   - Attach questions from the Question Bank to an assessment (`POST /api/v1/assessments/{assessment_id}/questions`), or
   - Publish a course or assessment from `DRAFT` to `PUBLISHED`.
3. **Entire Admin Backend API Suite Missing:** No `/api/v1/admin/*` endpoints exist in `backend/app/api/v1/`. The Admin UI (`frontend/src/routes/_layout/admin.tsx`) renders hardcoded mock users (`knownUsers`), hardcoded audit events (`auditEvents`), static RBAC documentation (`permissions`), static AI threshold cards, and `<MissingEndpointNotice>` alerts.
4. **Stateless No-Op Logout & Unimplemented Token Blacklist:** Despite `README.md` and `docs/security/SECURITY.md` claiming Redis-backed JWT `jti` blacklisting on logout, `POST /api/v1/auth/logout` (`backend/app/api/v1/endpoints/auth.py:240-248`) is an unauthenticated 3-line stub returning `"Successfully logged out"`, and `RedisService` is only ever called by `/ready`.
5. **No Client-Side Computer Vision:** Despite `.env.example` defining `VITE_MEDIAPIPE_ENABLED=true` and `VITE_MEDIAPIPE_MODEL_PATH=/models/face_landmarker.task`, zero ML/CV libraries exist in `frontend/package.json`. `useCameraMonitoring.ts` only checks `getUserMedia` camera state and browser DOM focus/blur/visibility events.
6. **No Rate Limiting, No Data Retention Purge Jobs, and Stubbed CD Deployment Steps:** No rate-limiting code exists in the backend; data retention settings (`DATA_RETENTION_*`, `MONITORING_RETENTION_DAYS`) are unused integers in `config.py`; and `.github/workflows/cd.yml` `deploy-staging` and `deploy-production` jobs only run `echo` statements.

### 4. Critical Technical Risks
- **Frontend Route Nesting Failure (`CRITICAL`):** Students cannot view course syllabi, lessons, or exam runners in the browser because parent routes omit `<Outlet />`.
- **PostgreSQL Datetime Crash in Teacher Class Analytics (`HIGH`):** `backend/app/repositories/teacher_repository.py:1021, 1027` strips `tzinfo` when `last_t.tzinfo is not None` (PostgreSQL `asyncpg`), raising `TypeError: can't compare offset-naive and offset-aware datetimes` (HTTP 500) whenever a student has lesson progress.
- **Session Revocation & Brute-Force Exposure (`HIGH`):** Access and refresh tokens cannot be revoked upon logout or compromise, and authentication endpoints lack rate limiting.
- **Broken Frontend E2E Test Suite & Missing CI Gates (`HIGH`):** 6 of 8 Playwright test files in `frontend/tests/` are leftover FastAPI template specs that fail compilation/execution (`PrivateService` import error in `frontend/tests/utils/privateApi.ts:3`), and `.github/workflows/ci.yml` does not execute any frontend unit/E2E tests or frontend linting.

### 5. Readiness Verdict
- **Ready for Demonstration?** **NO (Conditional/Partial Only).** While backend APIs, the Student Dashboard (`/`), Student Analytics (`/analytics`), Student History (`/history`), and parts of the Teacher Dashboard (`/teacher`) work, any live browser click into a course (`/courses/$courseId`), lesson (`/courses/$courseId/lessons/$lessonId`), or quiz attempt (`/assessments/$assessmentId/attempt/$attemptId`) fails to render the child route due to the missing `<Outlet />` / `.index.tsx` bug, and Teacher Class Analytics crashes with HTTP 500 on PostgreSQL.
- **Ready for Staging?** **NO.** Blocked by broken student child routes, missing teacher authoring UI workflows, broken Playwright E2E suite, `test_gemini_config_defaults` failure when `.env` is present, and `.github/workflows/cd.yml` staging deployment being an `echo` stub.
- **Ready for Production?** **NO.** Blocked by all of the above plus missing JWT revocation on logout, zero API rate limiting, hardcoded mock data in the Admin portal, and unimplemented data retention purge tasks.

---

## B. Phase Completion Matrix

> **Basis for Completion Percentages:** Estimated from the weighted ratio of (1) backend domain/persistence implementation, (2) frontend UI implementation without mock data, (3) working end-to-end integration across API and UI boundaries, and (4) passing automated test coverage against each phase's acceptance criteria.

| Phase | Name | Status | Completion Evidence | Remaining Work | Critical Issues |
|---|---|---|---|---|---|
| **Phase 01** | **Project Foundation** | **PARTIAL (85%)** | Monorepo structure, FastAPI factory ([main.py](file:///c:/Project/Adaptivelearn-AI/backend/app/main.py)), React 19 + Vite setup ([package.json](file:///c:/Project/Adaptivelearn-AI/frontend/package.json)), [pyproject.toml](file:///c:/Project/Adaptivelearn-AI/pyproject.toml), [uv.lock](file:///c:/Project/Adaptivelearn-AI/uv.lock), typed [config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py), [logging.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/logging.py), [errors.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/errors.py), and [.github/workflows/ci.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/ci.yml) implemented. `mypy backend/app` and `ruff check backend` pass (0 errors). | Exclude `.agents/` in `pyproject.toml` so `ruff check .` passes when workspace skills are present; add frontend lint (`biome`) and Playwright tests to `ci.yml` and `scripts/validate.sh`. | `ruff check .` fails locally with 906 errors on untracked `.agents/skills/*/scripts/*.py` because `.agents` is not in `[tool.ruff] exclude` ([pyproject.toml](file:///c:/Project/Adaptivelearn-AI/pyproject.toml#L44-L51)). |
| **Phase 02** | **Architecture & Core Infrastructure** | **COMPLETE (95%)** | SQLAlchemy 2.0 async engine & session dependency ([session.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/session.py)), 18 tables across 7 Alembic migrations (`0001`–`0007`), resilient [redis.py](file:///c:/Project/Adaptivelearn-AI/backend/app/infrastructure/redis.py), pluggable local/S3 storage ([local.py](file:///c:/Project/Adaptivelearn-AI/backend/app/infrastructure/storage/local.py), [s3.py](file:///c:/Project/Adaptivelearn-AI/backend/app/infrastructure/storage/s3.py)), `/health` & `/ready` probes ([health.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/health.py)). | Wire `RedisService` into actual application services (auth blacklist, rate limiting, caching) rather than only `/ready`; fix `test_gemini_config_defaults` `_env_file=None` isolation. | `RedisService` ([redis.py](file:///c:/Project/Adaptivelearn-AI/backend/app/infrastructure/redis.py#L77-L198)) is unused outside `/ready` and unit tests. |
| **Phase 03** | **Authentication & RBAC** | **PARTIAL (70%)** | Argon2id hashing & dummy verification ([security.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/security.py#L45-L150)), JWT creation/verification, `/register`, `/login`, `/refresh`, `/me` ([auth.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/auth.py)), `require_roles` & `require_permissions` ([deps.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/deps.py#L133-L193)), frontend `useAuth` ([useAuth.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useAuth.ts)) and role helpers ([roles.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/utils/roles.ts)). | Implement Redis JWT revocation on `/auth/logout` and check blacklist in `get_current_user`; store & rotate refresh tokens in frontend `useAuth.ts`; fix `403` auto-logout in `main.tsx`; implement or remove password reset/change UI stubs; implement `/api/v1/admin/users`. | `POST /api/v1/auth/logout` ([auth.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/auth.py#L240-L248)) is a stateless no-op; `main.tsx:33` logs user out on HTTP `403`; frontend never stores or uses `refresh_token`. |
| **Phase 04** | **Course & Learning Management** | **PARTIAL (65%)** | Complete backend CRUD, ownership checks, invite-code enrollment, lesson reordering, video metadata, and validated document upload ([course_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/course_service.py), [courses.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/courses.py), [classes.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/classes.py), [lessons.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/lessons.py), [content.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/content.py)). | Fix TanStack Router parent/child nesting for `/courses/$courseId` and `/lessons/$lessonId`; build Teacher UI for class creation, lesson CRUD, document upload, video attachment, and course publishing; implement actual video binary upload/streaming and document file download endpoint. | Child routes `/courses/$courseId` and `/courses/$courseId/lessons/$lessonId` are swallowed by `CoursesPage` ([courses.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.tsx)); Teacher UI lacks class/lesson/upload management ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx#L1319-L1384)). |
| **Phase 05** | **Assessment System** | **PARTIAL (68%)** | Complete backend question bank (`SINGLE_CHOICE`, `MULTIPLE_CHOICE`, `TRUE_FALSE`), assessment CRUD, immutable `options_snapshot`, attempt lifecycle, server-side time-limit & `max_attempts` enforcement, and automated grading ([assessment_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/assessment_service.py), [grading_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/grading_service.py)). | Fix TanStack Router nesting on `/assessments/$assessmentId` so `/attempt/$attemptId` and `/result/$attemptId` render; add Teacher UI to link questions to assessments and publish assessments; fix Teacher MCQ creation modal to support multiple correct options; add countdown timer in exam runner UI. | `/assessments/$assessmentId/attempt/$attemptId` and `/result/$attemptId` are swallowed by `AssessmentLaunchPage` ([assessments.$assessmentId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/assessments.$assessmentId.tsx)); Teacher UI creates empty `DRAFT` assessments with no way to add questions or publish ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx#L346-L372)). |
| **Phase 06** | **Student Learning Experience** | **PARTIAL (60%)** | Backend student dashboard, enrolled courses, lesson progress idempotency, and learning history ([student.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/student.py), [course_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/course_service.py#L1030-L1217)). Frontend Student Dashboard ([index.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/index.tsx)) and History page ([history.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/history.tsx)) work end-to-end. | Fix TanStack Router `<Outlet />` / `.index.tsx` bug blocking course, lesson, attempt, and result pages; return completed lesson UUIDs in `CourseProgressResponse` instead of slicing first `N` lessons; fix document download URL & video player; fix `completed_assessments_count` cap at 5. | Student cannot navigate to course overview, lesson viewer, or assessment attempt/result pages in the SPA ([routeTree.gen.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/routeTree.gen.ts#L95-L123)); syllabus fakes completed lesson IDs via `lessons.slice(0, progress.completed_lessons)` ([courses.$courseId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.$courseId.tsx#L213-L218)). |
| **Phase 07** | **Learning Analytics** | **PARTIAL (80%)** | Real database-driven student analytics ([analytics_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/analytics_service.py), [analytics_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/analytics_repository.py)) and frontend Student Analytics dashboard ([analytics.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/analytics.tsx)) covering score trends, accuracy, response times, engagement, and course-level mastery. | Fix PostgreSQL timezone crash in `TeacherRepository.get_class_analytics`; fix `active_learning_days_avg` formula; unify topic mastery definition across Phases 7, 8, and 10. | Teacher class analytics (`GET /api/v1/teacher/classes/{id}/analytics`) crashes with HTTP 500 on PostgreSQL ([teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py#L1021-L1028)). |
| **Phase 08** | **AI Adaptive Learning Engine** | **PARTIAL (80%)** | Deterministic rule-based engine (`adaptive-rules-v1` in [adaptive_engine.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/adaptive_engine.py)) computing Bayesian-shrunk lesson mastery, difficulty tier adaptation, pacing, weak/strong topics, sequential prerequisites, and remediation steps; integrated on Student Dashboard via [AdaptiveGuidance.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Adaptive/AdaptiveGuidance.tsx). | Integrate adaptive engine into actual assessment question selection (`AssessmentService`) and course/lesson delivery; invalidate adaptive query cache after quiz submission; wire teacher student-detail adaptive recommendations (`teacher_repository.py:780`). | Engine is advisory-only (does not dynamically alter assessment questions or lesson unlocking); Gemini LLM config fields in [config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py#L115-L127) have zero implementation in code. |
| **Phase 09** | **AI Monitoring** | **PARTIAL (72%)** | Backend monitoring session lifecycle, 4 signal detectors, batch anomaly rules, WebSocket & REST ingestion, and observational privacy guardrails ([monitoring/service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/service.py), [detectors.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/detectors.py)). Frontend hook [useCameraMonitoring.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts) captures camera state and DOM focus/tab events. | Implement client-side face/gaze detection (e.g. MediaPipe) or remove misleading CV claims in UI/env; evaluate `ANOMALY_SUSTAINED_ABSENCE` across session signal history instead of only single-request batches; enforce `MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS`. | Zero computer vision exists in the browser ([useCameraMonitoring.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts#L69-L70)); `AnomalyAggregator.evaluate_batch` ([detectors.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/detectors.py#L185-L217)) fails to detect sustained absence when signals arrive 1 per batch. |
| **Phase 10** | **Teacher Intelligence** | **PARTIAL (68%)** | Backend teacher dashboard, class roster, at-risk detection, alert evaluation/deduplication/coalescing, intervention logging, and WebSocket broadcast ([teacher_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/teacher_service.py), [teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py), [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx)). | Fix `get_class_analytics` timezone `TypeError`; fix `s.signals[-1]` ordering bug and cross-course session leak in `get_live_monitoring_sessions`; populate `adaptive_recommendations` and `average_response_time_seconds` in `get_student_detail_for_teacher`; fix broken `+ Record Intervention` button in `teacher.tsx` and dead-end when teacher has 0 classes. | HTTP 500 crash in `get_class_analytics` ([teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py#L1021)); `+ Record Intervention` dialog has no student selector and always fails ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx#L1252-L1260)); `s.signals[-1]` returns oldest signal ([teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py#L1426)). |
| **Phase 11** | **Production Hardening** | **PARTIAL (60%)** | Security headers (`CSP`, `HSTS`, `X-Frame-Options`), `Content-Length` limit, request correlation & slow-request logging ([middleware.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/middleware.py)), sensitive log redaction ([logging.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/logging.py)), fail-fast prod config validation ([config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py#L194-L355)), 341 backend unit/integration tests. | Implement HTTP/Redis rate limiting; implement data retention purge tasks (`DATA_RETENTION_*`, `MONITORING_RETENTION_DAYS`); fix 2 N+1 query loops in `CourseService` / `CourseRepository`; repair 6 broken Playwright E2E test files; implement load test suite. | Zero rate limiting anywhere in backend; zero data retention cleanup jobs; 6 of 8 Playwright E2E test files are broken legacy template specs ([privateApi.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/utils/privateApi.ts#L3)); zero load-testing scripts. |
| **Phase 12** | **Deployment & Release** | **PARTIAL (82%)** | Multi-stage digest-pinned [docker/Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/Dockerfile) and [docker/gateway.Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/gateway.Dockerfile), hardened [deploy/docker-compose.release.yml](file:///c:/Project/Adaptivelearn-AI/deploy/docker-compose.release.yml), [Caddyfile](file:///c:/Project/Adaptivelearn-AI/deploy/gateway/Caddyfile), operational scripts (`deploy.sh`, `rollback.sh`, `backup.sh`, `restore.sh`, `smoke-test.sh`, `compose.sh`), and CI image build checks ([ci.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/ci.yml)). | Replace stubbed `echo` commands in `.github/workflows/cd.yml` (`deploy-staging` and `deploy-production`) with real deployment execution; fix `cd.yml` `deploy_target == 'production'` job dependency skip bug; fix `restore.sh` `|| true` masking `pg_restore` errors. | `.github/workflows/cd.yml` `deploy-staging` ([cd.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/cd.yml#L95-L101)) and `deploy-production` ([cd.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/cd.yml#L115-L120)) are non-functional `echo` stubs. |

---

## C. Feature Implementation Matrix

| Feature | Backend | Frontend | Integration | Tests | Status |
|---|---|---|---|---|---|
| **User Registration & Login** | Implemented ([auth.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/auth.py#L43-L180)) | Implemented ([login.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/login.tsx), [signup.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/signup.tsx)) | Working E2E | Backend: Pass ([test_auth.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_auth.py))<br>Frontend E2E: Broken ([login.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/login.spec.ts#L49)) | **COMPLETE (Core) / E2E Test Broken** |
| **JWT Refresh Token Lifecycle** | Stateless JWT verify ([auth.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/auth.py#L183-L237)); no rotation | SDK method exists ([sdk.gen.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/client/sdk.gen.ts#L141)); **never called** | Backend Only (`refresh_token` discarded in [useAuth.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useAuth.ts#L72)) | Backend: Pass ([test_auth.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_auth.py)) | **PARTIAL** |
| **Logout & Token Revocation** | Stateless no-op stub ([auth.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/auth.py#L240-L248)) | Clears `localStorage` & calls `/logout` ([useAuth.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useAuth.ts#L84-L92)) | Token remains valid after logout | Backend test only asserts HTTP 200 | **PARTIAL (Insecure)** |
| **Password Recovery / Change** | Not implemented (0 endpoints) | Static "Not available" alerts ([recover-password.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/recover-password.tsx), [ChangePassword.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/UserSettings/ChangePassword.tsx)) | Not Implemented | Playwright spec fails ([reset-password.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/reset-password.spec.ts)) | **NOT IMPLEMENTED** |
| **Role & Permission Access Control** | `require_roles` active; `require_permissions` unused on routes ([deps.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/deps.py#L133-L193)) | Component-level checks ([roles.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/utils/roles.ts)); `main.tsx:33` logs out on `403` | Partially Integrated | Backend: Pass ([test_rbac.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_rbac.py))<br>Frontend Unit: 20 Pass ([rbac-roles.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/rbac-roles.spec.ts)) | **PARTIAL** |
| **Course Management (CRUD & Publish)** | Full CRUD + publish ([courses.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/courses.py)) | List & Create `DRAFT` course only ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx#L275-L294)); no edit/publish UI | Partially Integrated | Backend: Pass ([test_course_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_course_api.py)) | **PARTIAL** |
| **Class Cohort Management** | Full CRUD + invite codes ([classes.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/classes.py)) | Read-only class selector in Teacher UI; no create/edit/publish class UI | Backend Only (for authoring) | Backend: Pass ([test_course_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_course_api.py)) | **PARTIAL** |
| **Student Class Enrollment** | Self-join by invite code (`POST /classes/join`) & direct enroll (`POST /classes/{id}/enrollments`) | Enrolls in `availableClasses[0]` ([courses.$courseId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.$courseId.tsx#L298)), blocked by route nesting bug | Broken in UI (Route swallowed by [courses.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.tsx)) | Backend: Pass ([test_course_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_course_api.py)) | **PARTIAL (Blocked in UI)** |
| **Lesson Authoring & Reordering** | Full CRUD + reorder ([lessons.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/lessons.py)) | No lesson create/edit/delete/reorder UI in Teacher portal | Backend Only (for authoring) | Backend: Pass ([test_course_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_course_api.py)) | **PARTIAL** |
| **Video & Document Management** | Video metadata CRUD; chunked document upload ([lessons.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/lessons.py#L118-L182)); no file download route | No upload UI; broken download link `/api/v1/content/documents/${id}/download` ([courses.$courseId.lessons.$lessonId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.$courseId.lessons.$lessonId.tsx#L299)) | Broken E2E | Backend: Pass ([test_course_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_course_api.py)) | **PARTIAL** |
| **Question Bank** | Full CRUD for `SINGLE_CHOICE`, `MULTIPLE_CHOICE`, `TRUE_FALSE` ([questions.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/questions.py)) | List & Create in [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx#L296-L344) (MCQ bug allows only 1 correct option) | Partially Integrated | Backend: Pass ([test_assessment_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_assessment_api.py)) | **PARTIAL** |
| **Assessment Authoring & Publishing** | Full CRUD + question snapshot linking + publish ([assessments.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/assessments.py)) | Creates empty `DRAFT` assessment only ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx#L346-L372)); no UI to add questions or publish | Partially Integrated | Backend: Pass ([test_assessment_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_assessment_api.py)) | **PARTIAL** |
| **Assessment Attempts & Auto-Grading** | Full attempt lifecycle, expiry check, auto-grading ([assessment_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/assessment_service.py#L597-L820), [grading_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/grading_service.py)) | UI code exists ([assessments.$assessmentId.attempt.$attemptId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/assessments.$assessmentId.attempt.$attemptId.tsx)), no timer, swallowed by parent route | Broken in UI (Swallowed by [assessments.$assessmentId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/assessments.$assessmentId.tsx)) | Backend: Pass ([test_assessment_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_assessment_api.py)) | **PARTIAL (Blocked in UI)** |
| **Manual Grading** | Not implemented (`GradingService` is auto-only) | Not implemented | Not Implemented | None | **NOT IMPLEMENTED** |
| **Student Dashboard & History** | Implemented ([student.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/student.py#L34-L108)); `completed_assessments_count` capped at 5 | Implemented ([index.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/index.tsx), [history.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/history.tsx)) | Working E2E | Backend: Pass ([test_student_learning_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_student_learning_api.py)) | **COMPLETE (Minor Bug)** |
| **Student Learning Analytics** | Implemented ([analytics_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/analytics_service.py)) | Implemented ([analytics.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/analytics.tsx)) | Working E2E | Backend: Pass ([test_analytics_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_analytics_api.py)) | **COMPLETE** |
| **AI Adaptive Learning Engine** | Rule-based engine (`adaptive-rules-v1`) implemented ([adaptive_engine.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/adaptive_engine.py)); Gemini LLM not implemented | Dashboard widget implemented ([AdaptiveGuidance.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Adaptive/AdaptiveGuidance.tsx)); not integrated into quiz/lesson delivery | Partially Integrated (Advisory on Dashboard only) | Backend: Pass ([test_adaptive_engine.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_adaptive_engine.py), [test_adaptive_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_adaptive_api.py)) | **PARTIAL** |
| **AI Observational Monitoring** | Session, 4 detectors, batch anomalies, WS/REST ([monitoring/service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/service.py)) | Captures camera state & DOM focus/blur only ([useCameraMonitoring.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts)); no browser CV | Partially Integrated (Blocked by attempt route nesting + no CV) | Backend: Pass ([test_monitoring_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_monitoring_api.py)) | **PARTIAL** |
| **Teacher Intelligence & Alerts** | Dashboard, roster, alerts, interventions, WS ([teacher_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/teacher_service.py)); class analytics crashes on PG | Implemented in [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx); `+ Record Intervention` button broken | Partially Integrated (`get_class_analytics` HTTP 500 on PG) | Backend: Pass on SQLite ([test_teacher_intelligence.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_teacher_intelligence.py)); fails on PG | **PARTIAL** |
| **Admin Portal (Users, Roles, AI Config, Audit Logs)** | **Not Implemented** (0 `/api/v1/admin/*` routes in [router.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/router.py)) | Hardcoded mocks (`knownUsers`, `auditEvents`, `permissions`) & `MissingEndpointNotice` ([admin.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/admin.tsx)) | Frontend Only (Mocks) for Users/Roles/AI/Audit; Health & Courses tabs work | E2E spec broken ([admin.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/admin.spec.ts)) | **NOT IMPLEMENTED (Backend) / MOCK UI** |

---

## D. Backend Findings

### BF-001 — Timezone `TypeError` Crash in Teacher Class Analytics on PostgreSQL
- **File Path:** [backend/app/repositories/teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py#L1020-L1030)
- **Symbol / Endpoint:** `TeacherRepository.get_class_analytics` (`GET /api/v1/teacher/classes/{class_id}/analytics`)
- **Lines:** `1020–1030`
- **Actual Observed Behavior:**
  ```python
  if (
      last_t
      and last_t.replace(tzinfo=UTC if last_t.tzinfo is None else None)
      >= cutoff_today
  ):
  ```
  When running against PostgreSQL (`asyncpg`), `LessonProgress.last_accessed_at` (`DateTime(timezone=True)`) is returned as an offset-aware `datetime` (`last_t.tzinfo is not None`). The ternary expression `UTC if last_t.tzinfo is None else None` evaluates to `None`, so `last_t.replace(tzinfo=None)` **strips the timezone** from `last_t` and compares a naive datetime against offset-aware `cutoff_today` (`datetime.now(UTC)`), raising `TypeError: can't compare offset-naive and offset-aware datetimes` (HTTP 500). Because unit tests run against SQLite (which returns naive datetimes where `last_t.tzinfo is None`), SQLite tests pass while PostgreSQL crashes in production.
- **Expected Behavior:** Normalize `last_t` to UTC-aware (`last_t if last_t.tzinfo is not None else last_t.replace(tzinfo=UTC)`), matching line 535 of the same file.
- **Gap / Defect:** Runtime HTTP 500 crash on PostgreSQL whenever any enrolled student has accessed a lesson.
- **Severity:** **HIGH**

### BF-002 — Stateless No-Op Logout & Unimplemented Redis Token Blacklist
- **File Path:** [backend/app/api/v1/endpoints/auth.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/auth.py#L240-L248) and [backend/app/api/deps.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/deps.py#L72-L130)
- **Symbol / Endpoint:** `logout_user` (`POST /api/v1/auth/logout`) and `get_current_user`
- **Lines:** `auth.py:240-248`, `deps.py:72-130`
- **Actual Observed Behavior:** `logout_user()` takes no arguments (`async def logout_user() -> MessageResponse:`), does not require authentication, does not inspect the JWT `jti`, and never writes to Redis. `get_current_user()` in `deps.py` never queries Redis. Similarly, `POST /api/v1/auth/refresh` (`auth.py:183-237`) returns the exact same stateless `refresh_token` (`line 233`) without rotation or revocation.
- **Expected Behavior:** Extract `jti` and remaining TTL on logout/refresh, store `jti` in Redis blacklist via `RedisService`, and reject blacklisted tokens in `get_current_user` and `refresh_access_token` (as claimed in `README.md:92, 475`, `docs/security/SECURITY.md:26`, and `docs/architecture/ARCHITECTURE.md:177, 372`).
- **Gap / Defect:** Logged-out access tokens (30m) and refresh tokens (7d) remain valid until cryptographic expiration.
- **Severity:** **HIGH**

### BF-003 — Missing Entire Admin Backend API (`/api/v1/admin/*`)
- **File Path:** [backend/app/api/v1/router.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/router.py#L1-L53)
- **Symbol / Endpoint:** `api_v1_router` (missing `/api/v1/admin/users`, `/api/v1/admin/ai/config`, `/api/v1/admin/audit-logs`)
- **Lines:** `1–53`
- **Actual Observed Behavior:** No admin router or endpoints exist in `backend/app/api/v1/endpoints/`, and no audit log table exists in `backend/app/models/`.
- **Expected Behavior:** Admin endpoints for listing/creating/updating users and roles, managing AI policy thresholds, and querying audit logs.
- **Gap / Defect:** Administrator user management, role assignment, AI policy configuration, and audit log viewing are completely unimplemented in the backend.
- **Severity:** **HIGH**

### BF-004 — Missing HTTP / Redis Rate Limiting Across All Endpoints
- **File Path:** [backend/app/main.py](file:///c:/Project/Adaptivelearn-AI/backend/app/main.py#L69-L90) and [backend/app/core/config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py#L147)
- **Symbol / Endpoint:** Application middleware stack and `POST /api/v1/auth/login`, `POST /api/v1/auth/register`, `POST /api/v1/monitoring/sessions/{id}/signals`
- **Lines:** `main.py:69-90`, `config.py:147`
- **Actual Observed Behavior:** Despite `README.md:173, 370` claiming rate limiting is implemented and tested, zero rate-limiting middleware or Redis rate-limiter classes exist in `backend/app/`. Even `MONITORING_TELEMETRY_THROTTLE_SECONDS: float = 2.0` (`config.py:147`) is never referenced in code.
- **Expected Behavior:** Enforce per-IP / per-user rate limits on authentication, registration, and high-frequency telemetry ingestion endpoints.
- **Gap / Defect:** Authentication and API endpoints are vulnerable to brute-force credential stuffing and request flooding.
- **Severity:** **HIGH**

### BF-005 — Student Dashboard `completed_assessments_count` Truncated at 5
- **File Path:** [backend/app/api/v1/endpoints/student.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/student.py#L50-L59)
- **Symbol / Endpoint:** `get_student_dashboard` (`GET /api/v1/student/dashboard`)
- **Lines:** `50–59`
- **Actual Observed Behavior:**
  ```python
  recent_assessments, _ = await assessment_service.get_student_assessment_history(
      current_user, page=1, page_size=5
  )
  ...
  completed_count = sum(1 for a in recent_assessments if a.status == "GRADED")
  ```
  `completed_count` is summed over `recent_assessments` (which is paginated with `page_size=5`) instead of querying the student's total graded attempts.
- **Expected Behavior:** `completed_assessments_count` should reflect all graded assessments completed by the student across all pages.
- **Gap / Defect:** A student who completes 6 or more assessments will never see `completed_assessments_count > 5` on their dashboard.
- **Severity:** **MEDIUM**

### BF-006 — Hardcoded Stubs & Miscalculations in `TeacherRepository`
- **File Path:** [backend/app/repositories/teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py#L774-L780) and [backend/app/repositories/teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py#L1080-L1124)
- **Symbol / Endpoint:** `TeacherRepository.get_student_detail_for_teacher` & `TeacherRepository.get_class_analytics`
- **Lines:** `774, 780, 1080, 1094, 1119–1123`
- **Actual Observed Behavior:**
  1. In `get_student_detail_for_teacher`: `"average_response_time_seconds": None` (`line 774`) and `"adaptive_recommendations": []` (`line 780`) are hardcoded literals; `AdaptiveService` is never called.
  2. In `get_class_analytics`: `"average_response_time_seconds": None` (`line 1123`) and `"accuracy_percent": None` (`lines 1080, 1094`) are hardcoded `None`.
  3. In `get_class_analytics` (`lines 1119-1121`): `active_learning_days_avg = round(sum(1 for _ in student_last_acts.values()) / total_enrolled, 1)` counts how many students have a `student_last_acts` entry (`0` or `1` per student) divided by `total_enrolled`, yielding a fraction in `[0.0, 1.0]` (participation ratio) rather than average active learning days.
- **Expected Behavior:** Populate real response time metrics, invoke `AdaptiveService` for student detail recommendations, and count distinct active dates per student for `active_learning_days_avg`.
- **Gap / Defect:** Incomplete teacher analytics and student detail drill-down payloads.
- **Severity:** **MEDIUM**

### BF-007 — Inverted Signal Ordering & Cross-Course Leak in `get_live_monitoring_sessions`
- **File Path:** [backend/app/repositories/teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py#L1387-L1427)
- **Symbol / Endpoint:** `TeacherRepository.get_live_monitoring_sessions` (`GET /api/v1/teacher/classes/{class_id}/live`)
- **Lines:** `1387–1427`
- **Actual Observed Behavior:**
  1. Line `1426`: `latest_sig = s.signals[-1].signal_type if s.signals else None`. Because `MonitoringSession.signals` is ordered by `ObservationSignal.detected_at.desc()` ([backend/app/models/monitoring.py:113](file:///c:/Project/Adaptivelearn-AI/backend/app/models/monitoring.py#L113)), `s.signals[0]` is the newest signal and `s.signals[-1]` is the **oldest** signal.
  2. Lines `1388–1399`: Joins `Enrollment` on `Enrollment.student_id == MonitoringSession.student_id` and `Enrollment.class_id == class_id` without filtering `Assessment.course_id == target_class.course_id`.
- **Expected Behavior:** Read `s.signals[0].signal_type` for the latest signal and filter active `MonitoringSession`s by the course associated with `class_id`.
- **Gap / Defect:** Teacher live proctoring displays the first (oldest) signal instead of the latest signal and leaks monitoring sessions from other courses if a student is enrolled in multiple courses.
- **Severity:** **MEDIUM**

### BF-008 — Single-Batch Anomaly Evaluation Misses Streamed Sustained Face Absence
- **File Path:** [backend/app/services/monitoring/detectors.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/detectors.py#L185-L217) and [backend/app/services/monitoring/service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/service.py#L224)
- **Symbol / Endpoint:** `AnomalyAggregator.evaluate_batch` (`POST /api/v1/monitoring/sessions/{session_id}/signals` & WS)
- **Lines:** `detectors.py:185-217`, `service.py:224`
- **Actual Observed Behavior:** `AnomalyAggregator.evaluate_batch` only checks consecutive `FACE_ABSENT` timestamps within the `normalized_signals` list of the **current HTTP/WebSocket batch**. If a client sends 1 signal every 2 seconds per batch, `absence_start` and `last_absent_ts` are identical (`duration = 0.0s`), so `ANOMALY_SUSTAINED_ABSENCE` (`>= 10.0s`) is never triggered. Furthermore, `MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS` (`15.0s` in `config.py:146`) is never implemented in `AnomalyAggregator`.
- **Expected Behavior:** Evaluate sustained face absence and attention diversion against recent persisted session signals in `observation_signals` (or maintain session state), not solely within a single batch request.
- **Gap / Defect:** Real-time incremental signal streaming fails to trigger sustained absence or attention diversion anomalies.
- **Severity:** **MEDIUM**

### BF-009 — Missing Document Binary Download Endpoint
- **File Path:** [backend/app/api/v1/endpoints/content.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/content.py#L78-L132) and [backend/app/services/course_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/course_service.py#L949-L975)
- **Symbol / Endpoint:** `get_document` (`GET /api/v1/documents/{document_id}`)
- **Lines:** `content.py:78-132`, `course_service.py:949-975`
- **Actual Observed Behavior:** `GET /api/v1/documents/{document_id}` returns JSON metadata (`DocumentResponse`), where `access_url` is set via `storage.get_public_url(doc.storage_path)` to `file:///.../storage_data/courses/...` when `STORAGE_BACKEND=local` ([local.py:163-177](file:///c:/Project/Adaptivelearn-AI/backend/app/infrastructure/storage/local.py#L163-L177)). No HTTP endpoint streams or serves the stored file bytes from `LocalStorageService`.
- **Expected Behavior:** Provide an authenticated `FileResponse` / `StreamingResponse` download endpoint for locally stored documents.
- **Gap / Defect:** Uploaded lesson documents stored on local disk cannot be downloaded over HTTP by students in a browser.
- **Severity:** **MEDIUM**

### BF-010 — N+1 Database Queries in Student Dashboard Courses & Lesson Reordering
- **File Path:** [backend/app/services/course_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/course_service.py#L1171-L1196) and [backend/app/repositories/course_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/course_repository.py#L409-L417)
- **Symbol / Endpoint:** `CourseService.get_student_dashboard_courses` and `CourseRepository.reorder_lessons`
- **Lines:** `course_service.py:1171-1196`, `course_repository.py:409-417`
- **Actual Observed Behavior:** `get_student_dashboard_courses` loops over each active enrollment and runs `get_course_progress` (2 SQL queries) and `list_lessons_by_course` (1 SQL query) per course (`3N + 1` queries). `reorder_lessons` runs a `SELECT` per lesson inside a `for` loop.
- **Expected Behavior:** Batch-fetch lesson counts, progress counts, and lessons across all enrolled `course_id`s in constant queries (as done in `AdaptiveRepository`).
- **Gap / Defect:** Violates the repository N+1 query governance rule and degrades student dashboard latency as enrollments grow.
- **Severity:** **MEDIUM**

### BF-011 — Unimplemented Data Retention Cleanup & Unused Permission Dependency
- **File Path:** [backend/app/core/config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py#L149-L175) and [backend/app/api/deps.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/deps.py#L162-L193)
- **Symbol / Endpoint:** `MONITORING_RETENTION_DAYS`, `DATA_RETENTION_*`, and `require_permissions`
- **Lines:** `config.py:149, 173-175`, `deps.py:162-193`
- **Actual Observed Behavior:** Data retention settings (`MONITORING_RETENTION_DAYS=90`, `DATA_RETENTION_STUDENT_DATA_DAYS=365`, `DATA_RETENTION_ANALYTICS_DAYS=180`, `DATA_RETENTION_AUDIT_LOGS_DAYS=90`) are never referenced outside `config.py` and tests. Similarly, `require_permissions` and the 20 seeded `SystemPermission` records in `role_permissions` are never applied to any production endpoint.
- **Expected Behavior:** Implement scheduled retention purge routines and enforce granular permissions where documented.
- **Gap / Defect:** Dead configuration fields and unused fine-grained permission model.
- **Severity:** **LOW**

---

## E. Frontend Findings

### FF-001 — Critical TanStack Router Parent/Child Route Nesting Bug Swallows Student Course, Lesson, Attempt, and Result Pages
- **File Path:** [frontend/src/routeTree.gen.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/routeTree.gen.ts#L95-L123), [frontend/src/routes/_layout/courses.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.tsx#L34-L307), [frontend/src/routes/_layout/courses.$courseId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.$courseId.tsx#L38-L527), and [frontend/src/routes/_layout/assessments.$assessmentId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/assessments.$assessmentId.tsx#L32-L345)
- **Symbol / Component:** `CoursesPage` (`/_layout/courses`), `CourseOverviewPage` (`/_layout/courses/$courseId`), `AssessmentLaunchPage` (`/_layout/assessments/$assessmentId`)
- **Lines:** `routeTree.gen.ts:95-123, 384-426`, `courses.tsx:34-43`, `courses.$courseId.tsx:38-47`, `assessments.$assessmentId.tsx:32-41`
- **Actual Observed Behavior:** Because the route files are named `courses.tsx`, `courses.$courseId.tsx`, and `assessments.$assessmentId.tsx` instead of `courses.index.tsx`, `courses.$courseId.index.tsx`, and `assessments.$assessmentId.index.tsx`, TanStack Router generates a parent-child hierarchy:
  - `LayoutCoursesRoute` (`/courses`) is the parent of `LayoutCoursesCourseIdRoute` (`/$courseId`), which is the parent of `LayoutCoursesCourseIdLessonsLessonIdRoute` (`/lessons/$lessonId`).
  - `LayoutAssessmentsAssessmentIdRoute` (`/assessments/$assessmentId`) is the parent of `LayoutAssessmentsAssessmentIdAttemptAttemptIdRoute` (`/attempt/$attemptId`) and `LayoutAssessmentsAssessmentIdResultAttemptIdRoute` (`/result/$attemptId`).
  None of `CoursesPage`, `CourseOverviewPage`, or `AssessmentLaunchPage` renders `<Outlet />` from `@tanstack/react-router`. Consequently, navigating to `/courses/$courseId`, `/courses/$courseId/lessons/$lessonId`, `/assessments/$assessmentId/attempt/$attemptId`, or `/assessments/$assessmentId/result/$attemptId` renders only the top-level parent component (`CoursesPage` or `AssessmentLaunchPage`) and **completely blocks the child route components from rendering**.
- **Expected Behavior:** Either rename parent leaf routes to `.index.tsx` (`courses.index.tsx`, `courses.$courseId.index.tsx`, `assessments.$assessmentId.index.tsx`) or render `<Outlet />` when a child route is active.
- **Gap / Defect:** Students cannot view course details, read lessons, take assessments, or view assessment results in the web UI.
- **Severity:** **CRITICAL**

### FF-002 — Hardcoded Mock Data & `<MissingEndpointNotice>` Across Admin Portal (`admin.tsx`)
- **File Path:** [frontend/src/routes/_layout/admin.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/admin.tsx#L397-L1324)
- **Symbol / Component:** `SystemHealthTab`, `UserManagementTab`, `RoleMatrixTab`, `AiConfigTab`, `AuditLogsTab`
- **Lines:** `397–493, 521–572, 705–713, 784–860, 1089–1203, 1212–1321`
- **Actual Observed Behavior:**
  1. **Users Tab (`lines 521-572, 705-713`):** Renders a hardcoded 5-user mock array `knownUsers` (`usr-admin-01`, `usr-teach-01`, `usr-stud-01`, `usr-stud-02`, `usr-teach-02`) and `<MissingEndpointNotice endpoint="POST /api/v1/admin/users" />`.
  2. **Audit Logs Tab (`lines 1212-1249, 1313-1321`):** Renders a hardcoded 4-event mock array `auditEvents` (`evt-1092` through `evt-1089`) and `<MissingEndpointNotice endpoint="GET /api/v1/admin/audit-logs" />`.
  3. **AI Policies Tab (`lines 1089-1203`):** Renders hardcoded static text (`80%`, `50%`, `30 Days`) and `<MissingEndpointNotice endpoint="PUT /api/v1/admin/ai/config" />`.
  4. **Role Matrix Tab (`lines 784-860`):** Renders a static 8-row array `permissions` with zero API calls.
  5. **System Health Tab (`lines 397-493`):** Reads `readyData?.components?.postgres?.latency_ms ?? "< 2.5"` (`line 417`) and `readyData?.components?.redis?.latency_ms ?? "< 1.2"` (`line 441`). Because `/ready` returns key `database` (not `postgres`) and does not return `latency_ms`, the UI always displays fake hardcoded latencies `"< 2.5 ms"` and `"< 1.2 ms"`, plus hardcoded `"Mounted"` / `"Operational"` badges for Storage and AI Engine.
- **Expected Behavior:** All Admin tabs must be driven by real backend APIs without hardcoded users, fake latencies, or mock audit events (Rule 3 — No hardcoding).
- **Gap / Defect:** 4 of 6 Admin tabs are 100% static/mock UI, and System Health displays hardcoded fallback latency numbers.
- **Severity:** **HIGH**

### FF-003 — Missing Teacher UI for Class Creation, Lesson Authoring, Material Upload, Question Linking & Publishing
- **File Path:** [frontend/src/routes/_layout/teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx#L275-L372) and [frontend/src/routes/_layout/teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx#L568-L583)
- **Symbol / Component:** `TeacherIntelligencePage` (`/_layout/teacher`)
- **Lines:** `275–372, 568–583, 1319–1544, 2068–2160`
- **Actual Observed Behavior:**
  1. **Dead-End on Zero Classes (`lines 568-583`):** If a teacher has `classes.length === 0`, the component returns an early `"No Classes Assigned"` screen before rendering the navigation tabs—preventing a newly created teacher from even opening the Courses tab.
  2. **No Class, Lesson, or Content Authoring (`lines 1319-1384`):** Teacher can create a `DRAFT` course (`createCourseMutation`), but clicking `"Manage Syllabus"` (`line 1368`) navigates to `/courses/$courseId` (the student view). There are no forms or mutations in `teacher.tsx` to publish a course, create/publish a class, create/edit/publish lessons, upload documents, or add videos.
  3. **Unpublishable Empty Assessments (`lines 346-372`):** `createAssessmentMutation` creates an assessment in `DRAFT` status with 0 questions while displaying a misleading toast `"Assessment published to class cohort"` (`line 364`). Neither `addQuestionToAssessmentApiV1AssessmentsAssessmentIdQuestionsPost` nor `updateAssessmentApiV1AssessmentsAssessmentIdPatch` is called anywhere in `frontend/src/`.
  4. **MCQ Option Bug (`lines 146, 307-326`):** `correctOpt` state is a single integer (`useState(1)`), so even when `MULTIPLE_CHOICE` is selected, only 1 option can be marked correct.
- **Expected Behavior:** Complete educator workflows for authoring and publishing courses, classes, lessons, uploads, and populated assessments.
- **Gap / Defect:** Teachers cannot author a playable course or assessment through the frontend UI without direct API calls.
- **Severity:** **HIGH**

### FF-004 — Broken "+ Record Intervention" Button in Teacher Portal
- **File Path:** [frontend/src/routes/_layout/teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx#L1252-L1260) and [frontend/src/routes/_layout/teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx#L1867-L1960)
- **Symbol / Component:** `TeacherIntelligencePage` — Interventions Tab & Record Intervention Dialog
- **Lines:** `1252–1260, 1867–1960`
- **Actual Observed Behavior:** Clicking `+ Record Intervention` (`line 1252`) sets `setInterventionStudentId("")` (`line 1254`) and opens the dialog (`line 1256`). However, the dialog (`lines 1867-1960`) has no `<Select>` or `<Input>` to choose a student. Clicking `"Save Intervention"` (`lines 1936-1940`) checks `if (!interventionStudentId)` and always aborts with `toast.error("Student ID required")`.
- **Expected Behavior:** Provide a student selector dropdown populated from the class roster when opening the dialog from the Interventions tab.
- **Gap / Defect:** The primary `+ Record Intervention` button in the Interventions tab is non-functional.
- **Severity:** **MEDIUM**

### FF-005 — Fake Completed-Lesson Mapping, Broken Document Download & Non-Functional Local Video Player
- **File Path:** [frontend/src/routes/_layout/courses.$courseId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.$courseId.tsx#L213-L218) and [frontend/src/routes/_layout/courses.$courseId.lessons.$lessonId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.$courseId.lessons.$lessonId.tsx#L214-L307)
- **Symbol / Component:** `CourseOverviewPage` and `LessonViewerPage`
- **Lines:** `courses.$courseId.tsx:213-218`, `courses.$courseId.lessons.$lessonId.tsx:214-232, 298-307`
- **Actual Observed Behavior:**
  1. **Fake Completed Lesson IDs (`courses.$courseId.tsx:213-218`):** Uses `lessons.slice(0, progress.completed_lessons)` to guess which lessons are completed, falsely marking the first `N` lessons complete regardless of which lesson the student actually completed.
  2. **Broken Document Download (`courses.$courseId.lessons.$lessonId.tsx:299`):** Links to `<a href={\`/api/v1/content/documents/${doc.id}/download\`}>`, a route that does not exist on the backend (HTTP 404), ignores `VITE_API_URL`, and omits the JWT `Authorization` header.
  3. **Non-Functional Video Player (`courses.$courseId.lessons.$lessonId.tsx:214-232`):** Renders an `<iframe>` if `storage_path` contains `"http"`, or a static non-playable div `"Video content player ({vid.storage_path})"` for storage keys.
- **Expected Behavior:** Track actual completed lesson UUIDs, download documents via authenticated API requests, and render an HTML5 `<video>` player backed by a valid media URL.
- **Gap / Defect:** Inaccurate syllabus completion ticks and broken lesson media/document delivery.
- **Severity:** **MEDIUM**

### FF-006 — Global Error Handler Forces Logout on HTTP `403 Forbidden` & Discards Refresh Token
- **File Path:** [frontend/src/main.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/main.tsx#L31-L39) and [frontend/src/hooks/useAuth.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useAuth.ts#L60-L73)
- **Symbol / Component:** `handleApiError` (`main.tsx`) and `login` (`useAuth.ts`)
- **Lines:** `main.tsx:31-39`, `useAuth.ts:60-73`
- **Actual Observed Behavior:** `handleApiError` checks `if (error instanceof AxiosError && [401, 403].includes(error.response?.status ?? 0))` and immediately deletes `access_token` from `localStorage` and redirects to `/login`. Furthermore, `useAuth.ts:72` only stores `response.data.access_token` and discards `response.data.refresh_token`.
- **Expected Behavior:** Only clear credentials or trigger token refresh on `401 Unauthorized`; surface a permission error toast on `403 Forbidden` without destroying the user's session.
- **Gap / Defect:** Any `403 Forbidden` API response forcibly logs the user out, and sessions expire hard after 30 minutes without automatic refresh.
- **Severity:** **MEDIUM**

### FF-007 — Missing Countdown Timer & Unpersisted Selection State in Exam Runner
- **File Path:** [frontend/src/routes/_layout/assessments.$assessmentId.attempt.$attemptId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/assessments.$assessmentId.attempt.$attemptId.tsx#L49-L51)
- **Symbol / Component:** `AssessmentRunnerPage`
- **Lines:** `49–51, 200–355`
- **Actual Observed Behavior:** No countdown timer or `expires_at` indicator is rendered during an exam attempt, and `selectedAnswers` is held only in local `useState` (never calling `PUT /api/v1/assessments/attempts/{attempt_id}/answers` to autosave intermediate progress).
- **Expected Behavior:** Display a live countdown timer against `attempt.expires_at` and autosave answers so page refreshes do not wipe student work.
- **Gap / Defect:** Students have no visibility into remaining exam time and lose all unsaved answers on browser reload.
- **Severity:** **MEDIUM**

---

## F. Integration Findings (12 Mandatory End-to-End Workflows)

| # | End-to-End Workflow | Classification | Evidence & Trace |
|---|---|---|---|
| **1** | **User registration → login → authenticated API access** | **WORKING END-TO-END** | `signup.tsx` → `POST /api/v1/auth/register` (`auth.py:43`) → `login.tsx` → `POST /api/v1/auth/login` (`auth.py:107`) → stores `access_token` in `localStorage` (`useAuth.ts:72`) → `GET /api/v1/auth/me` (`auth.py:251`) and `GET /api/v1/student/dashboard` (`student.py:34`). *(Caveat: `/auth/logout` does not revoke the token on the backend, and `refresh_token` is not wired in the frontend.)* |
| **2** | **Teacher creates course → creates class → enrolls students** | **PARTIALLY INTEGRATED** | Backend supports all steps (`POST /api/v1/courses`, `POST /api/v1/courses/{id}/classes`, `POST /api/v1/classes/{id}/enrollments`). In the Frontend (`teacher.tsx:275-294`), a teacher can only create a `DRAFT` course (and only if they already have `>= 1` class assigned, `teacher.tsx:568`). There is **no UI** in `teacher.tsx` to publish the course, create a class, or enroll students. |
| **3** | **Teacher creates lesson → publishes content** | **BACKEND ONLY** | Backend implements `POST /api/v1/courses/{course_id}/lessons`, `PATCH /api/v1/lessons/{lesson_id}`, `POST /api/v1/lessons/{lesson_id}/videos`, and `POST /api/v1/lessons/{lesson_id}/documents/upload` (`lessons.py:29-182`). None of these authoring/upload endpoints are called anywhere in `frontend/src/`. |
| **4** | **Teacher creates questions → creates assessment → publishes assessment** | **PARTIALLY INTEGRATED** | Teacher UI (`teacher.tsx:296-372`) calls `POST /api/v1/questions` and `POST /api/v1/assessments`. However, the created assessment is in `DRAFT` status with 0 questions attached, and `teacher.tsx` has **no UI** to attach questions (`POST /api/v1/assessments/{id}/questions`) or publish the assessment (`PATCH /api/v1/assessments/{id}`). |
| **5** | **Student joins class → accesses lessons → completes lessons** | **PARTIALLY INTEGRATED** | Backend endpoints (`POST /api/v1/classes/join`, `POST /api/v1/classes/{id}/enrollments`, `GET /api/v1/lessons/{id}`, `POST /api/v1/lessons/{id}/progress`) work and pass backend tests. In the frontend, `courses.$courseId.tsx` and `courses.$courseId.lessons.$lessonId.tsx` contain the API calls, but **cannot be reached in the browser** because parent route `_layout/courses.tsx` omits `<Outlet />` (`FF-001`). |
| **6** | **Student takes assessment → submits answers → receives results** | **PARTIALLY INTEGRATED** | Backend endpoints (`POST /api/v1/assessments/{id}/attempts`, `POST /api/v1/assessments/attempts/{id}/submit`, `GET /api/v1/assessments/attempts/{id}/results`) work and auto-grade accurately. In the frontend, `_layout/assessments.$assessmentId.attempt.$attemptId.tsx` and `result.$attemptId.tsx` **cannot render in the browser** because parent route `_layout/assessments.$assessmentId.tsx` omits `<Outlet />` (`FF-001`). |
| **7** | **Learning data → analytics calculation** | **WORKING END-TO-END** | Graded attempts (`assessment_results`) and lesson completions (`lesson_progress`) are queried by `AnalyticsRepository` (`analytics_repository.py:21-159`), aggregated by `AnalyticsService` (`analytics_service.py:66-713`), exposed via `GET /api/v1/student/analytics`, and rendered live on `/analytics` (`_layout/analytics.tsx:104-113`). |
| **8** | **Analytics → adaptive learning engine** | **WORKING END-TO-END** | `AdaptiveRepository` (`adaptive_repository.py:86-291`) loads enrollments, lessons, `lesson_progress`, assessments, and graded `AttemptAnswer`s in 4 batch queries and feeds them into `AdaptiveEngine.decide` (`adaptive_engine.py:725-817`) to compute Bayesian-shrunk topic mastery, difficulty tiers, pacing, and remediation plans. |
| **9** | **Adaptive engine → student learning recommendations** | **WORKING END-TO-END** | `AdaptiveGuidance.tsx` (`lines 47-80`), mounted on the Student Dashboard (`_layout/index.tsx:254`), calls `GET /api/v1/adaptive/me/state` and `POST /api/v1/adaptive/me/evaluate` and renders prioritized next-step recommendation cards, pacing indicators, weak-topic badges, and remediation steps. *(Note: Clicking a recommendation link to `/courses/$courseId/lessons/$lessonId` hits `FF-001` until `<Outlet />` is fixed, and the engine does not dynamically alter quiz question selection.)* |
| **10** | **Monitoring frontend → backend signals → teacher dashboard** | **PARTIALLY INTEGRATED** | `useCameraMonitoring.ts` (`lines 163-238`) sends `CAMERA_STATE_CHANGED`, `TAB_SWITCH`, `WINDOW_BLUR`, and `WINDOW_FOCUS` signals to `POST /api/v1/monitoring/sessions/{id}/signals`, and `teacher.tsx` queries `GET /api/v1/teacher/classes/{id}/live`. However: (1) the exam runner page hosting `useCameraMonitoring` is blocked by `FF-001`, (2) zero computer vision (`FACE_ABSENT`, `MULTIPLE_FACES`, `ATTENTION_DIVERTED`) runs in the browser, and (3) `teacher_repository.py:1426` reads `s.signals[-1]` (oldest signal) instead of `s.signals[0]`. |
| **11** | **Student learning events → teacher intelligence dashboard** | **PARTIALLY INTEGRATED** | Teacher Overview, Roster, Alerts (`POST /api/v1/teacher/classes/{id}/alerts/evaluate`), and Alert Acknowledge/Resolve work end-to-end in `teacher.tsx`. However, **Teacher Class Analytics (`GET /api/v1/teacher/classes/{id}/analytics`) crashes with HTTP 500 on PostgreSQL** (`BF-001`), and the `+ Record Intervention` button in the Interventions tab fails validation (`FF-004`). |
| **12** | **Admin operations → actual backend administration APIs** | **FRONTEND ONLY** | Only the System Health (`/health`, `/ready` with hardcoded latency fallbacks) and Course list (`GET /api/v1/courses`) tabs call backend endpoints. Admin User Management, Role Matrix, AI Policy Configuration, and Audit Logs in `_layout/admin.tsx` are **100% frontend hardcoded mock arrays and `<MissingEndpointNotice>` placeholders** with zero backend `/api/v1/admin/*` endpoints (`BF-003`, `FF-002`). |

---

## G. AI Adaptive Learning Assessment

### 1. Classification Verdict
- **Is it merely a rule-based prototype?** **No — it is a well-engineered, deterministic, mathematical/heuristic rule engine (`adaptive-rules-v1`), NOT a hardcoded stub, though it uses zero machine-learning model weights or LLM calls.**
- **Is it a functioning adaptive learning engine?** **Yes, at the diagnostic and recommendation calculation layer (`backend/app/services/adaptive_engine.py:1-913`).**
- **Is it integrated with the student learning experience?** **Partially (Advisory Dashboard Integration Only).** It renders recommendations, mastery bands, pacing, and remediation plans on the Student Dashboard (`AdaptiveGuidance.tsx`), but **does NOT dynamically alter the course syllabus, lock/unlock lessons, or dynamically select questions during an assessment attempt**.
- **Is it supported by measurable learning outcomes?** **Partially.** It tracks accuracy trends (`IMPROVING`, `STABLE`, `DECLINING`, `INSUFFICIENT_DATA`) by comparing recent vs. earlier answer windows (`adaptive_engine.py:243-290`), but adaptive state snapshots are not persisted over time in a database table to measure longitudinal pre/post-remediation gains.

### 2. Technical Evidence
1. **Mathematical Mastery Model ([backend/app/services/adaptive_engine.py:118-192](file:///c:/Project/Adaptivelearn-AI/backend/app/services/adaptive_engine.py#L118-L192)):**
   - Treats each published `Lesson` as a `TopicInfo` (`lines 820-848`).
   - Weights each graded `AttemptAnswer` by question difficulty (`EASY=1.0`, `MEDIUM=1.5`, `HARD=2.0` in [adaptive_policy.py:34-38](file:///c:/Project/Adaptivelearn-AI/backend/app/services/adaptive_policy.py#L34-L38)) and exponential recency decay (`0.5 ** (age_days / 30.0)`, `lines 118-133`).
   - Applies Bayesian shrinkage toward a neutral prior (`prior_mastery=0.5`, `prior_weight=3.0`): `shrunk = (earned_weight + 1.5) / (total_weight + 3.0)` (`lines 154-157`).
   - Requires `min_evidence_answers = 3` (`line 177`) before classifying a topic into `STRUGGLING` (`< 0.40`), `DEVELOPING` (`< 0.65`), `PROFICIENT` (`< 0.85`), or `MASTERED` (`>= 0.85`).
2. **Difficulty, Pacing & Remediation Logic ([backend/app/services/adaptive_engine.py:195-526](file:///c:/Project/Adaptivelearn-AI/backend/app/services/adaptive_engine.py#L195-L526)):**
   - Steps difficulty down one tier when `repeated_incorrect_streak >= 3` or `accuracy_trend == DECLINING` (`delta <= -0.15`), and steps up one tier when `accuracy_trend == IMPROVING` (`delta >= +0.15`) with `recent_accuracy >= 0.80` (`lines 195-240`).
   - Infers sequential prerequisites from lesson ordering within a course (`prereqs = [ordered[idx - 1].id] if idx > 0 else []`, `line 841`) and generates structured `RemediationPlan` steps (`REVIEW_PREREQUISITE` → `REVIEW_LESSON` → `PRACTICE_ASSESSMENT`, `lines 321-391`).
3. **Why It Is Advisory-Only (Not Closed-Loop Adaptive Delivery):**
   - `AssessmentService.start_attempt` ([assessment_service.py:597-686](file:///c:/Project/Adaptivelearn-AI/backend/app/services/assessment_service.py#L597-L686)) always delivers the static set of `AssessmentQuestion` rows attached by the teacher; it never queries `AdaptiveEngine` to select questions matching the student's `recommended_difficulty`.
   - Assessments without a `lesson_id` (course-level quizzes/exams) are ignored by topic mastery calculation (`adaptive_engine.py:862`).
   - `GEMINI_ENABLED`, `GEMINI_API_KEY`, and `GEMINI_MODEL` ([config.py:115-127](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py#L115-L127)) are completely unreferenced in `backend/app/services/`.

---

## H. AI Monitoring Assessment

### 1. Computer Vision vs. Browser Telemetry (Evidence-Based Separation)
- **Actual Computer Vision Capabilities in the Codebase:** **NONE (0%).**
  - Despite `.env.example:172-173` defining `VITE_MEDIAPIPE_ENABLED=true` and `VITE_MEDIAPIPE_MODEL_PATH=/models/face_landmarker.task`, and despite UI text in `teacher.tsx:1584-1585` and `admin.tsx:1172-1174` claiming client-side optical analysis, **no MediaPipe, TensorFlow.js, FaceDetector, or canvas frame inspection code exists anywhere in `frontend/` or `backend/`**, and no `/models/face_landmarker.task` file exists in the repository.
  - [frontend/src/hooks/useCameraMonitoring.ts:69-70](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts#L69-L70) explicitly states:
    ```ts
    // Observational signals are event-driven (e.g. camera state changes, tab switches, window blur).
    // Note: No optical face inference is synthesized from camera stream activity.
    ```
- **What Is Genuinely Collected by the Frontend ([useCameraMonitoring.ts:105-238](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts#L105-L238)):**
  1. `CAMERA_STATE_CHANGED`: Triggered when `navigator.mediaDevices.getUserMedia` succeeds (`camera_active`), is denied (`camera_permission_denied`), or stops (`camera_stopped`).
  2. `TAB_SWITCH`: Triggered by `document.addEventListener("visibilitychange")` when `document.hidden === true`.
  3. `WINDOW_BLUR`: Triggered by `window.addEventListener("blur")`.
  4. `WINDOW_FOCUS`: Triggered by `window.addEventListener("focus")` or when `document.hidden === false`.
- **What the Backend Can Process & Store ([detectors.py:24-254](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/detectors.py#L24-L254), [models/monitoring.py:1-223](file:///c:/Project/Adaptivelearn-AI/backend/app/models/monitoring.py#L1-L223)):**
  - The backend `MonitoringService` implements 4 signal normalizers (`CameraStateDetector`, `FacePresenceDetector`, `GazeAttentionDetector`, `BrowserFocusDetector`) that validate confidence scores (`[0.0, 1.0]`), downgrade signals with `confidence < 0.5` to `FACE_DETECTION_UNCERTAIN` or `ATTENTION_UNCERTAIN`, run `AnomalyAggregator.evaluate_batch`, and persist records to `monitoring_sessions` and `observation_signals`.
  - However, because the frontend never emits `FACE_PRESENT`, `FACE_ABSENT`, `MULTIPLE_FACES`, `GAZE_FORWARD`, or `ATTENTION_DIVERTED`, `FacePresenceDetector` and `GazeAttentionDetector` are **never exercised by real browser sessions** (only by API unit tests).
- **Observational Ethics Compliance:**
  - Verified compliant: Neither `MonitoringService` nor `TeacherService` automatically fails, locks, or accuses a student of cheating based on monitoring signals. Raw video frames are never transmitted or stored.

---

## I. CI/CD Assessment

### 1. Workflow Configuration Audit (`.github/workflows/ci.yml` & `.github/workflows/cd.yml`)

| Quality Gate / Check | Configured in `ci.yml` / `cd.yml`? | Local Validation Execution Status | Evidence & Notes |
|---|---|---|---|
| **Dependency Lockfile Validation (`uv lock --check`)** | **Configured** (`ci.yml:47-48`) | **NOT VERIFIED (Binary not on host PATH)** | `pyproject.toml` and `uv.lock` dependencies match on inspection (`uv.lock:10-67`). |
| **Python Formatting (`ruff format --check .`)** | **Configured** (`ci.yml:53-54`) | **PASSED on `backend/`** (119 files)<br>**FAILED on `.`** (33 files in `.agents/`) | `.venv\Scripts\ruff.exe format --check backend` exited `0`. Running on `.` fails locally because untracked `.agents/skills/*/scripts/*.py` are not excluded in `pyproject.toml:44-51`. |
| **Python Linting (`ruff check .`)** | **Configured** (`ci.yml:56-57`) | **PASSED on `backend/`** (0 errors)<br>**FAILED on `.`** (906 errors in `.agents/`) | `.venv\Scripts\ruff.exe check backend` exited `0`. |
| **Python Type Checking (`mypy backend/app`)** | **Configured** (`ci.yml:59-60`) | **PASSED** (`0 issues in 82 files`) | `.venv\Scripts\mypy.exe backend/app` exited `0`. |
| **Database Migration Validation (`alembic`)** | **Configured** (`ci.yml:62-68`) | **PASSED ( via Pytest SQLite fixtures)** / **NOT VERIFIED on live PG** | Local Docker daemon is offline (`127.0.0.1:5432` unreachable). All 7 migrations verified in `backend/app/db/migrations/versions/`. |
| **Backend Unit & Integration Tests (`pytest`)** | **Configured** (`ci.yml:70-71`) | **EXECUTED — FAILED (`340 passed, 1 failed`)** | `.venv\Scripts\pytest.exe -q --tb=short` ran **341 tests** in 241.65s: **340 passed, 1 failed** (`test_gemini_config_defaults`). |
| **Frontend Lint (`biome check`)** | **NOT CONFIGURED** | **NOT CONFIGURED IN CI** | `frontend/package.json:9` defines `"lint": "biome check ..."`, but neither `ci.yml` nor `scripts/validate.sh` runs it. |
| **Frontend Type Checking (`tsc -p tsconfig.build.json`)** | **Indirect Only** (inside `docker/gateway.Dockerfile:24`) | **PASSED** (`TSC_EXIT=0`) | `npx tsc -p tsconfig.build.json --noEmit` passed with 0 errors (note: `tsconfig.build.json` excludes `tests/**/*.ts`). |
| **Frontend Production Build (`vite build`)** | **Indirect Only** (inside `docker/gateway.Dockerfile:24`) | **PASSED** (Previously compiled into `backend/app/frontend`) | Built via `docker/gateway.Dockerfile` in CI (`ci.yml:76-77`). |
| **Frontend Unit Tests (Playwright `--project=unit`)** | **NOT CONFIGURED** | **EXECUTED — PASSED (`20 passed, 0 failed`)** | `npx playwright test tests/rbac-roles.spec.ts --project=unit` passed all 20 tests in 10.4s. |
| **Frontend E2E Tests (Playwright `--project=chromium`)** | **NOT CONFIGURED** | **EXECUTED — FAILED (`SyntaxError` on load)** | `npx playwright test tests/admin.spec.ts --list` failed with `SyntaxError: The requested module '../../src/client' does not provide an export named 'PrivateService'`. |
| **Docker Image Builds & Compose Config** | **Configured** (`ci.yml:73-88`) | **NOT VERIFIED LOCALLY** (Docker daemon stopped) | Docker Desktop Linux Engine pipe (`//./pipe/dockerDesktopLinuxEngine`) is not running on host. |
| **Security Scanning (SAST / SCA / Container)** | **NOT CONFIGURED** | **NOT CONFIGURED** | No `pip-audit`, `bandit`, `trivy`, `gitleaks`, or `codeql` in `.github/workflows/`. |
| **Automated Staging & Production Deployment (`cd.yml`)** | **Stubbed Only** (`cd.yml:95-120`) | **NOT IMPLEMENTED (Echo Stubs)** | Both `deploy-staging` and `deploy-production` in `.github/workflows/cd.yml` only run `echo "Deploying release..."` with `# deploy.sh ...` commented out. |

### 2. GitHub Actions Run History Inspection
- **Latest Commit SHA:** `caf400a43e156ea792e942aeed24deb586d8e9c2`
- **GitHub Actions Remote Run Status:** **NOT VERIFIED** — The `gh` CLI is not installed on the local audit host and external network queries to GitHub Actions APIs are unavailable in this local session.
- **Local Test Execution Summary:**
  - **Backend Pytest (`.\.venv\Scripts\pytest.exe -q --tb=short`):** **341 total** — **340 passed**, **1 failed**, **0 skipped**, **31 warnings** (`241.65s`).
    - **Failure Details:** `FAILED backend/tests/test_security_sanitization.py::test_gemini_config_defaults` at [backend/tests/test_security_sanitization.py:217](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_security_sanitization.py#L217) (`AssertionError: assert SecretStr('**********') is None`). Root cause: `Settings(APP_ENV="local")` on line 215 does not pass `_env_file=None` (unlike line 227), so Pydantic reads `GEMINI_API_KEY=your-gemini-api-key-here` from the local `.env` file.
  - **Frontend Playwright Unit (`npx playwright test tests/rbac-roles.spec.ts --project=unit`):** **20 total** — **20 passed**, **0 failed**, **0 skipped** (`10.4s`).
  - **Frontend Playwright E2E (`frontend/tests/*.spec.ts`):** **6 spec files broken / not executed** due to missing `PrivateService` export in [frontend/tests/utils/privateApi.ts:3](file:///c:/Project/Adaptivelearn-AI/frontend/tests/utils/privateApi.ts#L3) and obsolete FastAPI template selectors (`admin.spec.ts`, `items.spec.ts`, `login.spec.ts`, `reset-password.spec.ts`, `sign-up.spec.ts`, `user-settings.spec.ts`).

---

## J. Security and Reliability Findings

### CRITICAL Severity
*None identified (SQL injection is mitigated via parameterized SQLAlchemy 2.0 ORM queries; passwords use Argon2id; production secret placeholders fail fast at startup; containers isolate internal networks in release compose).*

### HIGH Severity

1. **`SEC-HIGH-01` — No JWT Access or Refresh Token Revocation on Logout (`BF-002`)**
   - **File:** [backend/app/api/v1/endpoints/auth.py:240-248](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/auth.py#L240-L248), [backend/app/api/deps.py:72-130](file:///c:/Project/Adaptivelearn-AI/backend/app/api/deps.py#L72-L130)
   - **Evidence:** `POST /api/v1/auth/logout` returns `{"message": "Successfully logged out"}` without inspecting or revoking the token's `jti` in Redis. `POST /api/v1/auth/refresh` (`auth.py:183-237`) reuses stateless refresh tokens for 7 days without rotation or revocation.
2. **`SEC-HIGH-02` — Missing Rate Limiting on Authentication & API Endpoints (`BF-004`)**
   - **File:** [backend/app/main.py:69-90](file:///c:/Project/Adaptivelearn-AI/backend/app/main.py#L69-L90), [backend/app/api/v1/endpoints/auth.py:43-180](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/auth.py#L43-L180)
   - **Evidence:** No rate-limiting middleware or Redis rate limiter exists in `backend/app/`, leaving `/api/v1/auth/login`, `/api/v1/auth/register`, and `/api/v1/auth/refresh` exposed to automated brute-force attacks.
3. **`REL-HIGH-03` — Unhandled Timezone `TypeError` Crashes Teacher Class Analytics on PostgreSQL (`BF-001`)**
   - **File:** [backend/app/repositories/teacher_repository.py:1021-1028](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py#L1021-L1028)
   - **Evidence:** `last_t.replace(tzinfo=UTC if last_t.tzinfo is None else None)` strips `tzinfo` from timezone-aware PostgreSQL timestamps and raises `TypeError` (HTTP 500).

### MEDIUM Severity

4. **`SEC-MED-01` — Cross-Course Live Monitoring Session Leakage (`BF-007`)**
   - **File:** [backend/app/repositories/teacher_repository.py:1387-1406](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py#L1387-L1406)
   - **Evidence:** `get_live_monitoring_sessions` joins `Enrollment` by `student_id` and `class_id` without verifying that `MonitoringSession.attempt_id` belongs to an `Assessment` in `target_class.course_id`. A teacher of Course A can view a student's live monitoring session while the student takes an exam in Course B.
5. **`SEC-MED-02` — Chunked Transfer-Encoding Bypass of `RequestSizeLimitMiddleware`**
   - **File:** [backend/app/core/middleware.py:143-166](file:///c:/Project/Adaptivelearn-AI/backend/app/core/middleware.py#L143-L166)
   - **Evidence:** `RequestSizeLimitMiddleware` only inspects the `Content-Length` HTTP header (`line 143`). Requests sent with `Transfer-Encoding: chunked` and no `Content-Length` header bypass the 10 MB limit.
6. **`SEC-MED-03` — Document Upload MIME Check Relies on Client Header Instead of Magic Bytes**
   - **File:** [backend/app/services/course_service.py:832-840](file:///c:/Project/Adaptivelearn-AI/backend/app/services/course_service.py#L832-L840)
   - **Evidence:** `_validate_uploaded_file` checks `content_type` from the multipart header and file extension, without inspecting file magic bytes (`%PDF-`, PK zip header, etc.).
7. **`SEC-MED-04` — Unimplemented Data Retention Purge Tasks (`BF-011`)**
   - **File:** [backend/app/core/config.py:149, 173-175](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py#L149)
   - **Evidence:** `MONITORING_RETENTION_DAYS` (90) and `DATA_RETENTION_*` settings have no background task or CLI command to purge expired student telemetry or analytics records.
8. **`SEC-MED-05` — Local Development Docker Compose & Frontend Dockerfile Defaults**
   - **File:** [docker-compose.yml:15-94](file:///c:/Project/Adaptivelearn-AI/docker-compose.yml#L15-L94), [frontend/Dockerfile:1-17](file:///c:/Project/Adaptivelearn-AI/frontend/Dockerfile#L1-L17)
   - **Evidence:** `frontend/Dockerfile` uses unpinned `oven/bun:1-alpine`, runs as `root` with no `HEALTHCHECK`, and falls back to unlocked `bun install` (`bun install --frozen-lockfile || bun install` at line 9). `docker-compose.yml` runs Redis without a password and publishes PostgreSQL (`5432`) and Redis (`6379`) on `0.0.0.0`.
9. **`REL-MED-06` — `deploy/restore.sh` Suppresses `pg_restore` Errors in `--verify-only` Mode**
   - **File:** [deploy/restore.sh:63](file:///c:/Project/Adaptivelearn-AI/deploy/restore.sh#L63)
   - **Evidence:** Line 63 executes `pg_restore -U "${POSTGRES_USER}" -d "${TEST_DB}" --no-owner --no-privileges "${DUMP_FILE}" >/dev/null 2>&1 || true`, which masks corrupted dump files if the base schema was partially created.

### LOW Severity

10. **`SEC-LOW-01` — Access Token Stored in `localStorage` & Sent in WebSocket Query String**
    - **File:** [frontend/src/hooks/useAuth.ts:72](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useAuth.ts#L72), [frontend/src/client/teacherService.ts:224](file:///c:/Project/Adaptivelearn-AI/frontend/src/client/teacherService.ts#L224), [backend/app/api/v1/endpoints/monitoring.py:176](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/monitoring.py#L176)
    - **Evidence:** JWTs are stored in `localStorage` and passed via `?token=` on WebSocket URLs (mitigated at the edge by Caddy redacting `query>token` in [deploy/gateway/Caddyfile:55-57](file:///c:/Project/Adaptivelearn-AI/deploy/gateway/Caddyfile#L55-L57) and backend `CSP` headers).
11. **`SEC-LOW-02` — Gateway Container Runs as `root` Without `read_only: true`**
    - **File:** [docker/gateway.Dockerfile:28-45](file:///c:/Project/Adaptivelearn-AI/docker/gateway.Dockerfile#L28-L45), [deploy/docker-compose.release.yml:173-207](file:///c:/Project/Adaptivelearn-AI/deploy/docker-compose.release.yml#L173-L207)
    - **Evidence:** While `cap_drop: [ALL]`, `cap_add: [NET_BIND_SERVICE]`, and `no-new-privileges:true` are set on `gateway`, Caddy runs as `root` without `read_only: true` (contradicting `README.md:399` and `docs/deployment/DEPLOYMENT.md:44`).

---

## K. Deployment Readiness

### 1. Local Development Readiness — **PARTIAL (Buildable, with Test/Lint Caveats)**
- **Strengths:** `.env.example` is comprehensive (243 lines) and matches `backend/app/core/config.py`. Python virtual environment (`.venv`) and `frontend/node_modules` build and type-check cleanly (`mypy` 0 errors, `tsc` 0 errors).
- **Issues:**
  - Running `uv run pytest` when `.env` exists fails `test_gemini_config_defaults` ([backend/tests/test_security_sanitization.py:215](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_security_sanitization.py#L215)).
  - Running `ruff check .` fails when `.agents/` exists in the workspace because `.agents` is not in `[tool.ruff] exclude` ([pyproject.toml:44-51](file:///c:/Project/Adaptivelearn-AI/pyproject.toml#L44-L51)).
  - `frontend/vite.config.ts` has no `server.proxy` fallback if `VITE_API_URL` is unset.
  - Critical frontend routing bug (`FF-001`) prevents navigating into courses, lessons, and assessments.

### 2. Docker Deployment Readiness — **GOOD (Infrastructure Layer) / NOT VERIFIED LIVE (Daemon Offline)**
- **Strengths:**
  - [docker/Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/Dockerfile) and [docker/gateway.Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/gateway.Dockerfile) use digest-pinned base images (`@sha256:...`), `--frozen` lockfile installs, and OCI revision labels.
  - [deploy/docker-compose.release.yml](file:///c:/Project/Adaptivelearn-AI/deploy/docker-compose.release.yml) enforces an `internal: true` network for PostgreSQL and Redis (zero host ports exposed), runs one-shot migrations via `migrate` service before starting `backend`, mounts `backend` with `read_only: true`, `cap_drop: ALL`, `no-new-privileges:true`, and non-root `appuser:10001`, and persists `postgres_data`, `redis_data` (`--appendonly yes`), `storage_data`, and `caddy_data`.
- **Issues:**
  - Live container startup could not be executed during this audit session because the host Docker Desktop daemon is not running (`NOT VERIFIED` at runtime in this session).

### 3. Staging Readiness — **NOT READY**
- **Blockers:**
  1. `.github/workflows/cd.yml` `deploy-staging` job ([cd.yml:95-101](file:///c:/Project/Adaptivelearn-AI/.github/workflows/cd.yml#L95-L101)) is a commented-out `echo` stub.
  2. Student child routes (`/courses/$courseId`, `/lessons/$lessonId`, `/attempt/$attemptId`, `/result/$attemptId`) fail to render (`FF-001`).
  3. Teacher Class Analytics crashes on PostgreSQL (`BF-001`).
  4. Teacher UI cannot publish courses, create classes/lessons, or attach questions to assessments (`FF-003`).
  5. Playwright E2E test suite fails to compile (`PrivateService` import error in `frontend/tests/utils/privateApi.ts:3`).

### 4. Production Readiness — **NOT READY**
- **Blockers:** All Staging blockers above, plus:
  1. `.github/workflows/cd.yml` `deploy-production` job ([cd.yml:115-120](file:///c:/Project/Adaptivelearn-AI/.github/workflows/cd.yml#L115-L120)) is an `echo` stub, and triggering `workflow_dispatch` with `deploy_target=production` causes `deploy-production` to be skipped because `deploy-staging` is skipped.
  2. No JWT token revocation on `/auth/logout` (`BF-002`) and no HTTP rate limiting (`BF-004`).
  3. Admin Portal serves hardcoded mock data for Users, Roles, AI Policies, and Audit Logs (`BF-003`, `FF-002`).
  4. No automated data retention cleanup jobs (`BF-011`) and zero load-testing verification.

---

## L. Performance and Scalability

### 1. Load-Test Evidence
- **Actual Evidence:** **NONE (`0` load tests exist).**
- Despite `docs/operations/OPERATIONS.md:108-116` and `docs/architecture/ARCHITECTURE.md:481` claiming the platform is *"Designed & tested for cohorts of 200–1,000 active students"* with latency targets (`p95 < 150ms` read, `< 400ms` assessment submit, `< 50ms` telemetry ingest), there are **no Locust, k6, JMeter, Artillery, or benchmark scripts** anywhere in the repository. Capacity claims are unverified assumptions.

### 2. Database Bottlenecks & Query Optimization
- **Strengths:** Composite indexes exist on hot lookup paths (`ix_obs_signals_session_timestamp`, `ix_obs_signals_attempt_type`, `ix_teacher_alerts_class_status`, `ix_teacher_alerts_dedup`, `ix_teacher_interventions_class_created`), and `AdaptiveRepository` uses a constant 4-query batch design.
- **Confirmed Bottlenecks:**
  1. **N+1 Queries in `CourseService.get_student_dashboard_courses` ([course_service.py:1171-1196](file:///c:/Project/Adaptivelearn-AI/backend/app/services/course_service.py#L1171-L1196)):** Executes `3N + 1` SQL queries for `N` enrolled courses on every Student Dashboard load.
  2. **N+1 Queries in `CourseRepository.reorder_lessons` ([course_repository.py:409-417](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/course_repository.py#L409-L417)):** Runs 1 `SELECT` per lesson inside a loop.
  3. **In-Memory Aggregation in `AnalyticsService` ([analytics_service.py:140-260](file:///c:/Project/Adaptivelearn-AI/backend/app/services/analytics_service.py#L140-L260)) & `TeacherRepository.get_class_analytics` ([teacher_repository.py:860-1140](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py#L860-L1140)):** Loads all student attempts and lesson progress records into Python memory to compute daily groupings and averages instead of using SQL `GROUP BY` / aggregate functions.
  4. **Zero Caching:** `RedisService` is never used to cache course catalogs, student analytics, or adaptive state evaluations.

### 3. Multi-Worker Architectural Risk (WebSocket Broadcasts)
- [docker/Dockerfile:71](file:///c:/Project/Adaptivelearn-AI/docker/Dockerfile#L71) and [deploy/env/release.env.example:76](file:///c:/Project/Adaptivelearn-AI/deploy/env/release.env.example#L76) configure `WEB_CONCURRENCY=2` (2 Uvicorn worker processes).
- However, `TeacherRealtimeManager` ([backend/app/services/teacher_realtime.py:24](file:///c:/Project/Adaptivelearn-AI/backend/app/services/teacher_realtime.py#L24)) stores active WebSocket connections in a process-local Python dictionary (`_class_connections: dict[uuid.UUID, set[WebSocket]]`) without Redis Pub/Sub!
- **Impact:** When running with `WEB_CONCURRENCY=2`, if a student request or teacher action hits Worker 1 while the teacher's WebSocket is connected to Worker 2, real-time WebSocket broadcasts silently fail to reach the teacher.

---

## M. Technical Debt

1. **Three Conflicting Topic Mastery Implementations Across Phases 7, 8, and 10:**
   - **Phase 7 (`AnalyticsService`, [analytics_service.py:295-305](file:///c:/Project/Adaptivelearn-AI/backend/app/services/analytics_service.py#L295-L305)):** Defines a "Topic" as a **Course** (`topic_id = course_id`) with mastery = `0.5 * lesson_completion_rate + 0.5 * assessment_pass_rate`.
   - **Phase 8 (`AdaptiveEngine`, [adaptive_engine.py:136-166](file:///c:/Project/Adaptivelearn-AI/backend/app/services/adaptive_engine.py#L136-L166)):** Defines a "Topic" as a **Lesson** (`topic_id = lesson_id`) with mastery = Bayesian-shrunk difficulty- and recency-weighted answer accuracy.
   - **Phase 10 (`TeacherRepository`, [teacher_repository.py:678-705, 926-965](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py#L678-L705)):** Defines topic mastery for student details as `100%` (completed lesson), `50%` (accessed lesson), or `0%` (unopened), and class topic mastery from raw `AttemptAnswer` correctness per lesson.
2. **Legacy FastAPI Template Artifacts in `frontend/`:**
   - Obsolete route [frontend/src/routes/_layout/items.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/items.tsx), orphaned components [PendingItems.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Pending/PendingItems.tsx) and [PendingUsers.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Pending/PendingUsers.tsx), broken helper [privateApi.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/utils/privateApi.ts), and 6 obsolete Playwright test specs (`admin.spec.ts`, `items.spec.ts`, `login.spec.ts`, `reset-password.spec.ts`, `sign-up.spec.ts`, `user-settings.spec.ts`).
3. **Out-of-Sync OpenAPI Client SDK (`frontend/src/client/sdk.gen.ts`):**
   - `MonitoringService` and `TeacherService` are missing from the generated `sdk.gen.ts`; `teacherService.ts` was written manually, and `useCameraMonitoring.ts` makes raw `client.instance.post` calls.
4. **Extensive Documentation-to-Code Drift (`docs/`):**
   - `docs/architecture/ARCHITECTURE.md` marks Phase 10 Teacher endpoints as `Planned`, omits `0007_teacher_intelligence.py`, and uses wrong table/route names (`enrollments` vs `class_students` vs `enrollments`, `/api/v1/classes/{id}/enroll` vs `/enrollments`).
   - `README.md` and `docs/security/SECURITY.md` claim Redis token blacklisting, rate limiting, audit logging, and automated data retention purging are implemented when they are either stubs or config-only fields.
5. **Per-Method Repository Commits Instead of Unit-of-Work Transactions:**
   - Repositories call `await self._session.commit()` inside individual CRUD methods, requiring manual `flush()` workarounds when coordinating multi-entity writes.

---

## N. Prioritized Outstanding Work

### P0 — Critical Blockers (Must Fix for Basic End-to-End Operation)
1. **[Phase 04 / Phase 05 / Phase 06] Fix TanStack Router Parent/Child Route Nesting (`FF-001`):**
   - Convert `frontend/src/routes/_layout/courses.tsx`, `courses.$courseId.tsx`, and `assessments.$assessmentId.tsx` to index routes (`courses.index.tsx`, `courses.$courseId.index.tsx`, `assessments.$assessmentId.index.tsx`) or render `<Outlet />` when child routes are active so `/courses/$courseId`, `/courses/$courseId/lessons/$lessonId`, `/assessments/$assessmentId/attempt/$attemptId`, and `/assessments/$assessmentId/result/$attemptId` actually mount.
2. **[Phase 10 / Phase 07] Fix PostgreSQL Timezone `TypeError` in `TeacherRepository.get_class_analytics` (`BF-001`):**
   - Fix lines 1021 and 1027 in [backend/app/repositories/teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py#L1021-L1028) so offset-aware timestamps from PostgreSQL are not stripped of `tzinfo`.
3. **[Phase 04 / Phase 05 / Phase 10] Build Missing Teacher Authoring UI Workflows (`FF-003`):**
   - In [frontend/src/routes/_layout/teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), allow teachers with 0 classes to access the Courses tab, and add UI controls to publish courses, create/publish classes, create/edit/publish lessons, upload documents, attach questions from the Question Bank to assessments, and publish assessments.

### P1 — High Priority (Security, Admin Backend, CI/CD & Test Pipeline)
4. **[Phase 03 / Phase 11] Implement Redis JWT Revocation on Logout & Refresh Token Rotation (`BF-002`, `FF-006`):**
   - Wire `POST /api/v1/auth/logout` and `get_current_user` (`deps.py`) to `RedisService` token blacklist, rotate refresh tokens on `POST /api/v1/auth/refresh`, store/use `refresh_token` in `frontend/src/hooks/useAuth.ts`, and stop `frontend/src/main.tsx:33` from logging out on HTTP `403`.
5. **[Phase 11] Implement Backend API Rate Limiting (`BF-004`):**
   - Implement Redis-backed rate limiting middleware/dependencies for `/api/v1/auth/*` and `/api/v1/monitoring/*`.
6. **[Phase 03 / Phase 11] Implement Backend Admin APIs & Remove Frontend Mock Data (`BF-003`, `FF-002`):**
   - Implement `/api/v1/admin/users`, `/api/v1/admin/ai/config`, and `/api/v1/admin/audit-logs`, wire them to [frontend/src/routes/_layout/admin.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/admin.tsx), and remove hardcoded `knownUsers`, `auditEvents`, and fake `< 2.5 ms` health latencies.
7. **[Phase 01 / Phase 11] Fix Failing Pytest Test, Ruff `.agents` Exclusion & Playwright E2E Suite (`BUG-002`, `BUG-003`):**
   - Pass `_env_file=None` in `test_gemini_config_defaults` ([backend/tests/test_security_sanitization.py:215](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_security_sanitization.py#L215)).
   - Add `.agents` to `[tool.ruff] exclude` in [pyproject.toml](file:///c:/Project/Adaptivelearn-AI/pyproject.toml#L44-L51).
   - Remove or rewrite the 6 legacy FastAPI template specs in `frontend/tests/` and add Playwright tests + Biome lint to `.github/workflows/ci.yml` and `scripts/validate.sh`.
8. **[Phase 12] Replace Stubbed `echo` Commands in `.github/workflows/cd.yml`:**
   - Implement real deployment execution in `deploy-staging` and `deploy-production` ([.github/workflows/cd.yml:95-120](file:///c:/Project/Adaptivelearn-AI/.github/workflows/cd.yml#L95-L120)) and fix the `needs: [publish-images, deploy-staging]` skip condition when `deploy_target == 'production'`.

### P2 — Medium Priority (Domain Completeness, Monitoring & Scalability)
9. **[Phase 06 / Phase 04] Fix Syllabus Completed-Lesson IDs, Document Download Route & Video Playback (`BF-009`, `FF-005`):**
   - Return `completed_lesson_ids: list[UUID]` in `CourseProgressResponse`, add an authenticated document download streaming endpoint, and replace the static video placeholder with an HTML5 `<video>` element.
10. **[Phase 05 / Phase 06] Add Exam Countdown Timer & Answer Autosave in `AssessmentRunnerPage` (`FF-007`) and Fix Dashboard Assessment Count (`BF-005`).**
11. **[Phase 10] Fix Teacher Interventions Dialog, Live Monitoring Signal Order & Cross-Course Filter (`BF-006`, `BF-007`, `FF-004`):**
    - Add a student selector to the `+ Record Intervention` dialog in `teacher.tsx`, fix `s.signals[-1]` → `s.signals[0]` and course filtering in `get_live_monitoring_sessions`, and populate `adaptive_recommendations` and `average_response_time_seconds` in `TeacherRepository`.
12. **[Phase 09] Fix Cross-Batch Sustained Absence Detection & Client CV Alignment (`BF-008`):**
    - Evaluate `ANOMALY_SUSTAINED_ABSENCE` and `MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS` across session signal history rather than only within a single batch, and either integrate client-side MediaPipe face/gaze inference or remove misleading CV claims from UI copy and `.env.example`.
13. **[Phase 08] Close the Adaptive Learning Loop:**
    - Use `AdaptiveEngine` difficulty recommendations to select questions in adaptive assessments and invalidate adaptive query caches upon assessment submission.
14. **[Phase 10 / Phase 11] Add Redis Pub/Sub to `TeacherRealtimeManager` & Fix N+1 Queries (`BF-010`):**
    - Support multi-worker (`WEB_CONCURRENCY=2`) WebSocket broadcasting via Redis Pub/Sub and batch queries in `CourseService.get_student_dashboard_courses`.

### P3 — Low Priority (Cleanup, Retention & Documentation Sync)
15. **[Phase 11] Implement Scheduled Data Retention Purge Jobs & Load Testing Scripts (`BF-011`).**
16. **[Phase 01 / Phase 12] Synchronize `docs/` with Actual Implementation:**
    - Update `docs/architecture/ARCHITECTURE.md`, `docs/security/SECURITY.md`, `docs/operations/OPERATIONS.md`, and `docs/deployment/DEPLOYMENT.md` to match actual table names, route paths, and feature statuses.

---

## O. Final Project Assessment (Direct Answers)

### 1. Which of the 12 phases are truly complete?
- **Phase 02 (Architecture & Core Infrastructure)** is the only phase that meets end-to-end completion criteria (**95% COMPLETE**), with async SQLAlchemy 2.0, 18 relational tables across 7 Alembic migrations, Redis client wrapper, local/S3 storage adapters, structured logging, error envelopes, and health/readiness probes all implemented and verified.

### 2. Which phases are partially complete?
- **11 of the 12 phases are PARTIAL:**
  - **Phase 01 (Project Foundation — 85%):** Missing `.agents` exclusion in `pyproject.toml` Ruff config and missing frontend lint/test steps in `ci.yml`.
  - **Phase 03 (Authentication & RBAC — 70%):** Missing Redis token revocation on logout, missing frontend refresh token rotation, `403` auto-logout bug, and missing admin user management APIs.
  - **Phase 04 (Course & Learning Management — 65%):** Backend complete; frontend blocked by TanStack Router parent/child nesting bug (`FF-001`), missing teacher authoring UI for classes/lessons/uploads, and missing document download endpoint.
  - **Phase 05 (Assessment System — 68%):** Backend auto-grading complete; frontend exam runner and results blocked by TanStack Router nesting bug (`FF-001`), missing teacher UI to attach questions or publish assessments, and missing exam timer.
  - **Phase 06 (Student Learning Experience — 60%):** Student Dashboard and History work; course overview, lesson viewer, and assessment attempt/result views are swallowed by parent routes (`FF-001`), syllabus completion ticks are faked via `slice()`, and `completed_assessments_count` is capped at 5.
  - **Phase 07 (Learning Analytics — 80%):** Student analytics work end-to-end; teacher class analytics crashes with HTTP 500 on PostgreSQL (`BF-001`).
  - **Phase 08 (AI Adaptive Learning Engine — 80%):** Deterministic rule engine (`adaptive-rules-v1`) and Student Dashboard widget work; does not dynamically adapt assessment questions or lesson delivery, and Gemini LLM config is unimplemented.
  - **Phase 09 (AI Monitoring — 72%):** Backend pipeline and DOM focus/camera-state telemetry work; zero computer vision exists in the browser and single-batch anomaly evaluation misses streamed sustained absence.
  - **Phase 10 (Teacher Intelligence — 68%):** Overview, roster, and alerts work; class analytics crashes on PostgreSQL (`BF-001`), `+ Record Intervention` button fails validation (`FF-004`), and `get_live_monitoring_sessions` reads the oldest signal (`s.signals[-1]`).
  - **Phase 11 (Production Hardening — 60%):** Headers, body size limit, log redaction, and fail-fast config validation work; missing rate limiting, missing admin backend APIs, missing data retention purge jobs, 6 broken Playwright E2E test files, and zero load tests.
  - **Phase 12 (Deployment & Release — 82%):** Dockerfiles, release Compose, Caddyfile, and `deploy/*.sh` scripts are implemented; `.github/workflows/cd.yml` staging and production deployment jobs are `echo` stubs.

### 3. Which phases have not started?
- **None (0 phases are NOT STARTED).** Every phase from Phase 01 through Phase 12 has substantial backend and/or infrastructure implementation in the repository.

### 4. What percentage of the overall project is genuinely implemented?
- **Approximately 76%** of the overall codebase (combining backend ~85%, infrastructure/DevOps ~85%, and frontend ~60%) is genuinely implemented with real business logic and database persistence.

### 5. What percentage is genuinely integrated?
- **Approximately 52%** of the platform's end-to-end user workflows are genuinely integrated and functional through the UI without hitting routing blockers (`FF-001`), missing Teacher authoring screens (`FF-003`), PostgreSQL timezone crashes (`BF-001`), or hardcoded Admin mocks (`FF-002`).

### 6. What percentage has adequate test coverage?
- **Approximately 65% overall** (**~90% backend unit/integration coverage** across 341 Pytest tests with 340 passing, but **<15% frontend automated test coverage**, where 20 RBAC unit tests pass and 6 of 8 Playwright E2E browser test files are broken legacy template specs not run in CI).

### 7. What are the five most serious problems?
1. **Critical Frontend Route Nesting Defect (`FF-001`):** `_layout/courses.tsx`, `_layout/courses.$courseId.tsx`, and `_layout/assessments.$assessmentId.tsx` act as parent routes in `routeTree.gen.ts` without rendering `<Outlet />`, preventing `/courses/$courseId`, `/courses/$courseId/lessons/$lessonId`, `/assessments/$assessmentId/attempt/$attemptId`, and `/assessments/$assessmentId/result/$attemptId` from rendering in the browser.
2. **PostgreSQL Datetime Crash in Teacher Class Analytics (`BF-001`):** `backend/app/repositories/teacher_repository.py:1021, 1027` strips `tzinfo` from offset-aware PostgreSQL timestamps, causing `GET /api/v1/teacher/classes/{class_id}/analytics` to crash with HTTP 500 whenever student progress exists.
3. **Incomplete Teacher Authoring UI (`FF-003`):** Teachers cannot publish courses, create/publish classes, create/edit/publish lessons, upload lesson documents, attach questions to assessments, or publish assessments from the Teacher UI (`_layout/teacher.tsx`).
4. **Missing Admin Backend APIs & Hardcoded Mock Portal (`BF-003`, `FF-002`):** No `/api/v1/admin/*` endpoints exist in the backend; the Admin UI (`_layout/admin.tsx`) displays hardcoded mock users (`knownUsers`), mock audit events (`auditEvents`), static RBAC/AI tables, and `<MissingEndpointNotice>` alerts.
5. **Unimplemented JWT Logout Revocation & Missing Rate Limiting (`BF-002`, `BF-004`):** `POST /api/v1/auth/logout` is a stateless no-op that never blacklists tokens in Redis, and no HTTP rate limiting exists on authentication or telemetry endpoints.

### 8. What is preventing the project from reaching production?
- The combination of:
  1. Broken student navigation into courses, lessons, and assessments (`FF-001`),
  2. Incomplete teacher content/assessment authoring workflows in the UI (`FF-003`),
  3. The PostgreSQL HTTP 500 crash in teacher class analytics (`BF-001`),
  4. Missing `/api/v1/admin/*` backend APIs and hardcoded Admin UI mocks (`BF-003`, `FF-002`),
  5. Stateless no-op logout (`BF-002`) and absence of API rate limiting (`BF-004`),
  6. Broken Playwright E2E test suite (`BUG-003`) and missing frontend CI gates, and
  7. Stubbed `echo` deployment steps in `.github/workflows/cd.yml`.

### 9. What can currently be demonstrated reliably?
- **Via Backend REST API / Swagger (`/docs`):** Nearly all backend workflows—registration, login, RBAC enforcement, course/class/lesson CRUD, invite-code enrollment, question bank creation, assessment snapshot linking, attempt submission, automated grading, student analytics, rule-based adaptive mastery/recommendation calculation, monitoring signal ingestion, and teacher alert evaluation.
- **Via Frontend Browser UI:**
  - User Signup (`/signup`) and Login (`/login`),
  - Student Dashboard (`/`) including live KPI cards and the **AI Adaptive Guidance** panel (`AdaptiveGuidance.tsx` with mastery summary, pacing, weak topics, and remediation steps),
  - Course Catalog listing (`/courses`),
  - Student Analytics dashboard (`/analytics`),
  - Student Learning History timeline (`/history`),
  - Teacher Overview, Student Roster inspection, Alert evaluation/acknowledgment/resolution, and Draft Course / Question creation (`/teacher`, avoiding the Class Analytics tab on PostgreSQL and the `+ Record Intervention` button),
  - Admin System Health (`/admin` Health tab) and Course Oversight table (`/admin` Courses tab).

### 10. What must be fixed before the next release?
1. Fix the TanStack Router parent/child route nesting (`FF-001`) so `/courses/$courseId`, `/courses/$courseId/lessons/$lessonId`, `/assessments/$assessmentId/attempt/$attemptId`, and `/assessments/$assessmentId/result/$attemptId` render properly.
2. Fix the timezone comparison bug at `backend/app/repositories/teacher_repository.py:1021, 1027` (`BF-001`).
3. Add the missing Teacher UI authoring controls (class creation, lesson CRUD, question linking to assessments, and course/assessment publishing) and fix the `+ Record Intervention` student selector (`FF-003`, `FF-004`).
4. Implement Redis JWT blacklisting on `/auth/logout` (`BF-002`), fix `main.tsx` `403` auto-logout (`FF-006`), and add authentication rate limiting (`BF-004`).
5. Implement `/api/v1/admin/users`, `/api/v1/admin/ai/config`, and `/api/v1/admin/audit-logs` and remove hardcoded mock arrays from `_layout/admin.tsx` (`BF-003`, `FF-002`).
6. Fix `test_gemini_config_defaults` (`_env_file=None`), exclude `.agents` in `pyproject.toml`, repair the Playwright E2E suite, and wire real deployment commands into `.github/workflows/cd.yml`.
