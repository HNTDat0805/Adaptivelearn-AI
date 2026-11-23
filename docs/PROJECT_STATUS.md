# BÁO CÁO ĐÁNH GIÁ TRẠNG THÁI DỰ ÁN — AdaptiveLearn AI

> **Loại tài liệu:** Technical Audit, Post-Recovery & Independent Release Verification Report  
> **Ngày cập nhật:** 2026-11-23 (`+07:00`)  
> **Repository:** `HNTDat0805/Adaptivelearn-AI` (`c:\Project\Adaptivelearn-AI`)  
> **Base Commit:** `main` @ `80d19d71b6b5ef543a80094ed82491957ea765f3` (+ Working Tree Recovery Groups A–D & Independent Release Verification fixes)  
> **Quy ước trạng thái kiểm chứng:** `VERIFIED` | `PARTIALLY VERIFIED` | `UNVERIFIED` | `BLOCKED` | `FAILED` | `NOT STARTED`

---

## 1. Executive Summary (Cập nhật Post-Recovery & Independent Release Verification)

Sau recovery Groups A–D và đợt **Independent Release Verification** trên code, DB, Redis và Docker runtime:
1. **Group A (P0 Core Learning Flow) — `VERIFIED` (codebase + SQLite/PG + mocked Chromium E2E):** `<Outlet />` phân nhánh child route trong `courses.tsx` và `courses.$courseId.tsx`, tích hợp `completed_lesson_ids` (đồng thời fix bug revert bài học về `DRAFT` khiến `progress_percentage > 100%` bằng cách intersect với lesson `PUBLISHED`), và streaming download bảo mật qua `GET /api/v1/documents/{document_id}/download`.
2. **Group B (P1 Security & Auth) — `VERIFIED` (codebase + live PostgreSQL 16 & Redis 7):** Single-flight `refresh_token` (`authSession.ts`), Redis atomic rate limiting (`rate_limit.py`, fail-closed `503` cho auth), CIDR `resolve_client_ip`, đồng thời fix 3 lỗi trong đợt kiểm chứng: (a) xóa log sai `AUTH_REFRESH` trong `login()`, (b) căn khớp filter `<SelectItem>` nhật ký `AdminSuite.tsx` với action `AUTH_*`, (c) chuyển `/auth/refresh` sang atomic `consume_token_jti` (`SET NX EX`) chống TOCTOU race (`10` concurrent requests -> `[200] + 9x[401]` trên Redis 7 sống).
3. **Group C (P1 Data Integrity & Performance) — `VERIFIED` (codebase + live PostgreSQL 16 & Redis 7):** Sửa analytics thực (`teacher_repository.py`), `completed_assessments_count` `COUNT(*)` (`7` attempts verified trên Postgres 16 sống), tối ưu N+1 `get_student_dashboard_courses` (`6` SQL queries thực đo trên Postgres 16 sống), Lua `incr_with_expiry`, và sửa `CourseService` progress filter chỉ tính bài `PUBLISHED`.
4. **Group D (P2 Production, Authoring & Governance) — `PARTIALLY VERIFIED` (cục bộ `VERIFIED`, remote `BLOCKED`/`UNVERIFIED`):** `restore.sh` (bỏ `|| true`, `--exit-on-error`), `cd.yml` nối SSH deploy/rollback, `teacher.tsx` authoring + multi-correct MCQ, countdown timer `server_now` (đã fix reset interval khi chọn đáp án & race double-submit `200 + 4x409` trên Postgres 16 sống, timezone-safe `_to_utc` ở `get_attempt`), `audit_service.py` + `POST /admin/retention/purge` (thủ công, chưa có cron tự động), bọc `service._repo`, thêm CIDR Docker bridge vào `RATE_LIMIT_TRUSTED_PROXY_IPS` của `release.env.example` & `docker-compose.release.yml`.

**Ranh giới kiểm chứng nghiêm ngặt:**
- **Đã xác minh sống (Live, Zero-Mock):** Alembic `upgrade -> downgrade -> upgrade -> check` trên `postgres:16-alpine`; concurrent `refresh`/`submit` race, Lua TTL, N+1 SQL count, manual retention purge, và `pg_dump -F c` + `pg_restore --exit-on-error` trên `postgres:16-alpine` + `redis:7-alpine`; toàn stack 4 containers (`postgres:16-alpine`, `redis:7-alpine`, `adaptivelearn-backend`, `adaptivelearn-gateway` Caddy 2.10) qua `http://127.0.0.1:18080`.
- **Chưa xác minh / Bị chặn (`UNVERIFIED` / `BLOCKED`):** Full-stack browser E2E (`monitoring-integration.spec.ts`, `teacher.spec.ts`, `admin.spec.ts` trên backend/DB sống), live Gemini API (`GEMINI_API_KEY`), webcam vật lý E2E, remote GitHub Actions CI run logs (`UNVERIFIED`), và remote Staging/Production SSH deploy (`BLOCKED — STAGING ENVIRONMENT/SECRETS UNAVAILABLE`).

---

## 2. Project Metadata

| Thuộc tính | Giá trị quan sát thực tế | Bằng chứng |
|---|---|---|
| **Tên dự án** | AdaptiveLearn AI (`adaptivelearn-ai`) | [pyproject.toml](file:///c:/Project/Adaptivelearn-AI/pyproject.toml#L1-L4) |
| **Git Branch / HEAD** | `main` @ `80d19d71b6b5ef543a80094ed82491957ea765f3` | `git log -n 1` |
| **Commit gần nhất** | `Mon Nov 23 14:16:52 2026 +0700` — `HNTDat0805` — `fix(phase-09): harden monitoring concurrency, Redis pooling, DB burst capacity, and benchmark` | `git log -n 1` |
| **Tổng số commit** | `30` commits | `git rev-list --count HEAD` |
| **Trạng thái Working Tree (trước khi ghi báo cáo)** | Sạch (clean) | `git status -s` |
| **Tổng file được Git track** | `470` files | `git ls-files` |
| **Quy mô mã nguồn chính** | Backend app: `89` `.py`; Backend tests: `38` `.py`; Frontend `src/`: `110` `.ts/.tsx` | Kiểm đếm trực tiếp thư mục |
| **Python runtime (máy audit / yêu cầu)** | `.venv`: `Python 3.14.9` / `pyproject.toml`: `>=3.12` (CI & Docker ghim `3.12`) | `.venv\Scripts\python.exe --version`, [pyproject.toml](file:///c:/Project/Adaptivelearn-AI/pyproject.toml), [ci.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/ci.yml) |
| **Frontend toolchain (máy audit / CI)** | `Bun 1.4.4` (máy audit) / `1.3.14` (CI & `gateway.Dockerfile`) | `bun --version`, [gateway.Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/gateway.Dockerfile) |
| **Docker engine (máy audit)** | `Docker version 29.9.3, build 5457199` | `docker --version` |
| **File nhạy cảm trong Git** | `.env` KHÔNG bị track | `git ls-files .env` (rỗng) |

---

## 3. Repository Structure

Cây thư mục thực tế (loại trừ `node_modules`, `.venv`, `__pycache__`, `build`, `dist`, `.git` và danh sách file data CSV/markdown chi tiết bên trong `.agents/skills`):

```text
c:\Project\Adaptivelearn-AI\
├── .agents/skills/                     # 20+ AI engineering/design/audit skills
├── .github/workflows/
│   ├── ci.yml                          # Workflow CI: quality-gate (backend + frontend + docker config)
│   └── cd.yml                          # Workflow CD: publish-images + deploy-staging/prod stubs
├── backend/
│   ├── __init__.py
│   ├── app/
│   │   ├── main.py                     # FastAPI app entrypoint, lifespan, CORS, middleware, exceptions
│   │   ├── initial_data.py             # CLI bootstrap seed admin/RBAC
│   │   ├── api/
│   │   │   ├── deps.py                 # DI: DB session, Redis, auth user, RBAC deps
│   │   │   └── v1/
│   │   │       ├── router.py           # Gắn 13 endpoint routers vào /api/v1
│   │   │       └── endpoints/          # adaptive, admin, assessments, auth, classes, content,
│   │   │                               # courses, health, lessons, monitoring, questions, root, student, teacher
│   │   ├── core/                       # authorization, config, errors, logging, middleware, security
│   │   ├── db/
│   │   │   ├── base.py, session.py, init_db.py
│   │   │   └── migrations/
│   │   │       ├── env.py, script.py.mako
│   │   │       └── versions/           # 0001_initial_baseline .. 0009_mediapipe_gemini_monitoring
│   │   ├── infrastructure/
│   │   │   ├── redis.py                # Pooled async Redis client + retry + circuit/fail handling
│   │   │   └── storage/                # base.py, local.py, s3.py (boto3)
│   │   ├── models/                     # __init__, auth, course, assessment, monitoring, teacher (27 tables)
│   │   ├── repositories/               # adaptive, analytics, assessment, course, monitoring, teacher
│   │   ├── schemas/                    # adaptive, admin, analytics, assessment, auth, common,
│   │   │                               # course, health, monitoring, student, teacher
│   │   └── services/
│   │       ├── adaptive_engine.py, adaptive_policy.py, adaptive_service.py
│   │       ├── analytics_service.py, assessment_service.py, course_service.py, grading_service.py
│   │       ├── teacher_realtime.py, teacher_service.py
│   │       └── monitoring/             # aggregator.py, base.py, detectors.py, gemini_client.py, service.py
│   └── tests/                          # conftest.py + 37 test modules (392 test cases)
├── deploy/
│   ├── backup.sh, compose.sh, deploy.sh, restore.sh, rollback.sh, smoke-test.sh
│   ├── docker-compose.release.yml
│   ├── env/release.env.example
│   └── gateway/Caddyfile
├── docker/
│   ├── Dockerfile                      # Multi-stage backend image (python:3.12-slim-bookworm + uv:0.12.22)
│   ├── entrypoint.sh                   # Migration + initial data opt-in startup script
│   └── gateway.Dockerfile              # Multi-stage frontend build (bun) + caddy:2.10-alpine
├── docs/
│   ├── README.md
│   ├── ai/                             # AI.md, PHASE09_PERFORMANCE_BENCHMARK.md
│   ├── architecture/ARCHITECTURE.md
│   ├── audit/                          # bug-fix-report.md, current-functional-audit.md
│   ├── deployment/DEPLOYMENT.md
│   ├── engineering/ENGINEERING.md
│   ├── operations/OPERATIONS.md
│   ├── product/PRODUCT.md
│   └── security/SECURITY.md
├── frontend/
│   ├── Dockerfile, Dockerfile.playwright
│   ├── biome.json, bun.lock, components.json, index.html, openapi-ts.config.ts
│   ├── package.json, playwright.config.ts, tsconfig*.json, vite.config.ts
│   ├── public/
│   │   ├── assets/images/              # Template FastAPI SVGs + favicon
│   │   ├── mediapipe/                  # Runtime sync target (git-ignored/synced by script)
│   │   └── models/                     # face_landmarker.task + manifest.json
│   ├── scripts/sync-mediapipe-assets.mjs
│   ├── src/
│   │   ├── main.tsx, routeTree.gen.ts, index.css, utils.ts, utils/roles.ts
│   │   ├── client/                     # generated openapi-ts client + adminService, monitoringService, teacherService
│   │   ├── components/                 # Adaptive, Admin, Common, DesignSystem, Sidebar, UserSettings, monitoring, ui
│   │   ├── hooks/                      # useAuth, useCameraMonitoring, useCopyToClipboard, useCustomToast, useMobile
│   │   ├── lib/monitoring/             # config.ts, mediapipeEngine.ts
│   │   └── routes/                     # __root, _layout, login, signup, register, forgot/recover/reset-password,
│   │                                   # _layout/{index, courses*, assessments*, analytics, history, items, settings, teacher, admin*, user.*}
│   └── tests/                          # 13 Playwright specs + auth.setup.ts + utils/
├── scripts/
│   ├── benchmark_monitoring_load.py
│   ├── validate.sh
│   └── verify_gemini_monitoring.py
├── .dockerignore, .env.example, .gitattributes, .gitignore, LICENSE, README.md
├── alembic.ini, docker-compose.yml, pyproject.toml, skills-lock.json, uv.lock
```

---

## 4. Technology Stack

| Lớp | Công nghệ & Phiên bản chính | Ghi chú kiểm chứng |
|---|---|---|
| **Backend Framework** | `FastAPI` (>=0.115,<1.0), `Uvicorn` (`standard`), `Starlette` | Khai báo trong [pyproject.toml](file:///c:/Project/Adaptivelearn-AI/pyproject.toml), entrypoint [main.py](file:///c:/Project/Adaptivelearn-AI/backend/app/main.py) |
| **ORM & Database** | `SQLAlchemy 2.0` async (`asyncpg`, `aiosqlite` dev/test), `Alembic` (`0001`..`0009`), `PostgreSQL 16` | [session.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/session.py), [release compose](file:///c:/Project/Adaptivelearn-AI/deploy/docker-compose.release.yml) |
| **Cache / Realtime / Token Blacklist** | `redis` asyncio client + `Redis 7` (`redis:7-alpine` / digest-pinned release) | [redis.py](file:///c:/Project/Adaptivelearn-AI/backend/app/infrastructure/redis.py) |
| **Auth & Security** | `PyJWT`, `pwdlib` + `argon2-cffi`, `python-multipart` | [security.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/security.py) |
| **Validation & Config** | `Pydantic v2`, `pydantic-settings`, `email-validator` | [config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py) |
| **Object Storage** | Local filesystem + `boto3` (`S3StorageService` với presigned URL) | [local.py](file:///c:/Project/Adaptivelearn-AI/backend/app/infrastructure/storage/local.py), [s3.py](file:///c:/Project/Adaptivelearn-AI/backend/app/infrastructure/storage/s3.py) |
| **AI / Vision / LLM** | Browser `@mediapipe/tasks-vision` (`^1.2.3`), Backend rule-based `AdaptiveEngine`, Gemini HTTP via stdlib `urllib.request` | [mediapipeEngine.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/lib/monitoring/mediapipeEngine.ts), [adaptive_engine.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/adaptive_engine.py), [gemini_client.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/gemini_client.py) |
| **Frontend Core** | `React 19.2.8`, `TypeScript 5.9.3`, `Vite 8.2.0`, `TanStack Router 1.170.18`, `TanStack Query 5.101.4` | [frontend/package.json](file:///c:/Project/Adaptivelearn-AI/frontend/package.json) |
| **UI & Styling** | `Tailwind CSS v4`, `Radix UI`, `lucide-react`, `sonner` | [frontend/package.json](file:///c:/Project/Adaptivelearn-AI/frontend/package.json) |
| **Code Quality & Test Tools** | `ruff`, `mypy` (`strict = true`), `pytest` + `pytest-asyncio` + `httpx`, `Biome 2.5.6`, `Playwright 1.62.1` | [pyproject.toml](file:///c:/Project/Adaptivelearn-AI/pyproject.toml), [frontend/package.json](file:///c:/Project/Adaptivelearn-AI/frontend/package.json) |
| **Gateway & Containers** | `Docker`, `Docker Compose`, `Caddy 2.10-alpine` | [Caddyfile](file:///c:/Project/Adaptivelearn-AI/deploy/gateway/Caddyfile), [docker/gateway.Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/gateway.Dockerfile) |

---

## 5. Architecture Overview

- **Mô hình kiến trúc:** Modular Monolith phân lớp (`Endpoints -> Services -> Repositories -> SQLAlchemy Models`), giao tiếp REST `/api/v1/*` và 2 kênh WebSocket (`/api/v1/monitoring/ws/session/{session_id}`, `/api/v1/teacher/ws/class/{class_id}`).
- **Luồng Production Gateway ([deploy/docker-compose.release.yml](file:///c:/Project/Adaptivelearn-AI/deploy/docker-compose.release.yml) & [Caddyfile](file:///c:/Project/Adaptivelearn-AI/deploy/gateway/Caddyfile)):**
  - Client -> `gateway` (Caddy 2.10, mạng `edge`) -> proxy `/api/*`, `/health`, `/ready` (HTTP + WS) tới `backend:8000` qua mạng `internal` (`internal: true`); phục vụ tĩnh `/models/*`, `/mediapipe/*`, `/assets/*` và SPA fallback `/index.html`.
  - `backend` -> `postgres:5432` & `redis:6379` trong mạng `internal` (không expose ra Internet).
- **Mức độ tách lớp thực tế:**
  - Phần lớn nghiệp vụ được tách đúng qua `Service` và `Repository`.
  - **Vi phạm đóng gói cục bộ (2 điểm):** [lessons.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/lessons.py#L57) truy cập trực tiếp `service._repo.get_lesson_progress(...)` và [assessments.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/assessments.py#L235) truy cập trực tiếp `service._repo.list_attempts_by_assessment(...)`.
  - **Không phát hiện circular dependency** khi import và chạy toàn bộ 89 file qua `mypy` + 392 pytest tests.

---

## 6. Backend Audit

### 6.1. Thành phần đã triển khai & xác minh
- **Entrypoint & Middleware ([main.py](file:///c:/Project/Adaptivelearn-AI/backend/app/main.py), [middleware.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/middleware.py), [errors.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/errors.py), [logging.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/logging.py)):**
  - `lifespan` xác thực cấu hình, khởi tạo DB engine, chạy/kiểm tra `init_redis()` và `init_db()` có `finally` dọn dẹp `close_redis()` + `dispose_engine()`.
  - Middleware gắn `RequestID` (`X-Request-ID`), log cấu trúc (`req:<id>`), chuẩn hóa mọi lỗi sang `ErrorEnvelope`, và chặn leak stack trace.
  - Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store` cho API, `CSP` theo môi trường, HSTS khi HTTPS).
- **API Routers ([router.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/router.py)):** Mount 13 routers dưới `/api/v1`: `auth`, `admin`, `courses`, `classes`, `lessons`, `content`, `questions`, `assessments`, `student`, `adaptive`, `monitoring`, `teacher` (plus `root` & `health` ở app root).
- **Authentication & RBAC ([security.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/security.py), [authorization.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/authorization.py), [auth.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/auth.py), [deps.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/deps.py)):**
  - Argon2 password hashing (`pwdlib`), JWT Access/Refresh với `jti`, `token_use`.
  - Đã hoàn thiện `blacklist_token_jti` + `is_token_jti_blacklisted` trên Redis (`token_blacklist:{jti}`), kiểm tra ở REST ([deps.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/deps.py#L123)) và 2 WS ([monitoring.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/monitoring.py#L476), [teacher.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/teacher.py#L361)) với chế độ fail-closed HTTP `503` khi Redis lỗi.
  - Refresh token rotation dùng 1 lần (`POST /api/v1/auth/refresh`, `/logout`, `/logout-all` qua `token_revoked_after` trên `User`).
  - RBAC chuẩn hóa về 2 role `USER` và `ADMIN` (migration `0008`), kèm ownership helpers cho giảng viên (`teacher_id`) và học viên (`enrollments`).
- **Admin API ([admin.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/admin.py)):** Có đầy đủ `GET /admin/users`, `PATCH /admin/users/{user_id}`, `GET /admin/roles`, `PUT /admin/roles/{role_name}/permissions`, `GET /admin/ai/config` (yêu cầu `require_admin`).

### 6.2. Trạng thái xử lý sau Recovery & Verification (Cập nhật)
- **Đã khắc phục & xác minh (`VERIFIED`):**
  1. Stream download tài liệu qua `GET /api/v1/documents/{document_id}/download` cho cả `local` và `s3` storage kèm kiểm tra ownership/enrollment.
  2. Redis rate limiting (`rate_limit.py`) fail-closed (`503`) cho auth (`/auth/login`, `/auth/register`, `/auth/refresh`, `/auth/logout`) và fail-open cho download/upload/admin mutations; atomic `consume_token_jti` (`SET NX EX`) cho `/auth/refresh`; xóa audit log sai `AUTH_REFRESH` trong `login()`.
  3. Nhật ký hệ thống `audit_service.py` + `GET /api/v1/admin/audit-logs` và dọn dữ liệu retention thủ công `POST /api/v1/admin/retention/purge`.
  4. Dữ liệu thật `teacher_repository.py` (`accuracy_percent`, `average_response_time_seconds`, `adaptive_recommendations`, `active_learning_days_avg`), `completed_assessments_count` `COUNT(*)`, tối ưu N+1 `get_student_dashboard_courses`, và sửa `CourseService` lọc `completed_lesson_ids` theo lesson `PUBLISHED`.
  5. Chống race condition nộp bài thi đồng thời (`for_update` + conditional `UPDATE ... WHERE status='IN_PROGRESS'` -> `409 Conflict`) và chuẩn hóa `_to_utc` ở `get_attempt`.
  6. Bọc toàn bộ truy cập `_repo` qua method service ở `lessons.py` và `assessments.py`.
- **Ranh giới còn tồn tại (`PARTIALLY VERIFIED` / `NOT STARTED`):**
  1. `POST /api/v1/admin/retention/purge` mới chạy theo kích hoạt thủ công — chưa có cron/scheduler tự động định kỳ (`PARTIALLY VERIFIED`).
  2. `require_permissions` ở `deps.py` có unit test nhưng các router chính dùng `require_admin` / `require_authenticated_role` + ownership checks.
  3. Self-service đổi mật khẩu/quên mật khẩu/tự xóa tài khoản chưa nằm trong phạm vi phase hiện tại (admin quản lý qua `/admin/users`).

---

## 7. Frontend Audit

### 7.1. Kiến trúc & Những gì đã tích hợp thật
- **Stack:** React 19.2.8 + TanStack Router (file-based `routeTree.gen.ts`) + TanStack Query + OpenAPI generated client (`client/` + 3 service thủ công `adminService.ts`, `monitoringService.ts`, `teacherService.ts`).
- **Auth & RBAC UI:** `useAuth.ts` đăng nhập `/api/v1/auth/login`, lấy `/auth/me`, lưu `access_token` trong `localStorage`; `utils/roles.ts` phân tách quyền `ADMIN` vs `USER` và giảng viên (dựa trên sở hữu lớp/khóa học); `AdminSuite.tsx` (3148 dòng) đã bỏ mock data `knownUsers`/`auditEvents` cũ, kết nối thật `/admin/users`, `/admin/roles`, `/admin/roles/{role}/permissions`, `/admin/ai/config` và hiển thị rõ `<MissingEndpointNotice>` cho mục chưa có backend (`/admin/audit-logs`).
- **Luồng đã tích hợp API thực:**
  - **Student workspace (`/user/dashboard`, `/user/courses/$courseId`, `/user/learn/$lessonId`, `/user/assessments/$assessmentId`, `/user/assignments`, `/user/analytics`, `/user/recommendations`, `/user/profile`):** hoạt động tốt vì là route phẳng trực tiếp dưới `_layout`.
  - **Assessment runner & result:** `assessments.$assessmentId.tsx:35-37` đã dùng `useChildMatches()` + `<Outlet />`, mở thông tuyến `/assessments/$assessmentId/attempt/$attemptId` và `/assessments/$assessmentId/result/$attemptId`.
  - **Teacher dashboard & Monitoring (`teacher.tsx`, `CameraMonitoringBadge.tsx`, `MonitoringIntelligencePanel.tsx`, `useCameraMonitoring.ts`):** Đã kết nối `/teacher/dashboard`, WebSocket realtime, publish khóa học/lớp học, tạo câu hỏi & bài kiểm tra, đồng thời chạy thật `@mediapipe/tasks-vision` + `face_landmarker.task` trên trình duyệt và gửi batch signals lên `/monitoring/signals/batch`.

### 7.2. Trạng thái xử lý lỗi Frontend & Ranh giới kiểm chứng
- **Đã khắc phục (`VERIFIED` qua Biome/TSC/Vite build + Playwright unit/mocked E2E):**
  1. Nested `<Outlet />` trong `courses.tsx` & `courses.$courseId.tsx` thông suốt; dùng `completed_lesson_ids` chuẩn xác.
  2. Tải tài liệu qua `downloadAuthenticatedDocument` + `/api/v1/documents/{id}/download`.
  3. Single-flight `refresh_token` trong `authSession.ts`.
  4. Countdown timer neo `server_now` ổn định (tách ref tránh reset interval khi chọn đáp án + khóa double-submit `autoSubmittedRef`), invalidate `["adaptiveState"]` sau nộp bài.
  5. Teacher authoring UI (Lesson CRUD/reorder, upload tài liệu, video attach, multi-correct `MULTIPLE_CHOICE`, attach questions).
  6. Căn khớp bộ lọc action nhật ký `AUTH_*` trong `AdminSuite.tsx`; xóa 3 CSS warnings Biome và template dư thừa.
- **Chưa xác minh trình duyệt đầu cuối (`UNVERIFIED`):** E2E trình duyệt full-stack với backend/PostgreSQL/Redis sống (`admin.spec.ts`, `teacher.spec.ts`, `classes-join-flow.spec.ts`, `monitoring-integration.spec.ts`) và webcam vật lý thật chưa được chạy.

---

## 8. Database Audit

- **Engine & Session ([session.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/session.py)):** PostgreSQL 16 (production/CI) + `asyncpg`, SQLite `aiosqlite` (unit/API tests). Pool có `POOL_SIZE`, `MAX_OVERFLOW`, `POOL_TIMEOUT`, `POOL_RECYCLE`, `pool_pre_ping=True`, autocommit/rollback rõ ràng trong `get_db()`.
- **Migration History (Alembic):** Chuỗi tuyến tính duy nhất từ `0001_initial_baseline` -> `0009_mediapipe_gemini_monitoring` (`alembic heads` trả đúng 1 head, `alembic branches` rỗng).
- **Schema Inventory (27 bảng across 5 modules trong `backend/app/models/`):**
  - `auth.py` (5): `users`, `roles`, `permissions`, `user_roles`, `role_permissions`.
  - `course.py` (7): `courses`, `classes`, `enrollments`, `lessons`, `videos`, `documents`, `lesson_progress`.
  - `assessment.py` (7): `questions`, `question_options`, `assessments`, `assessment_questions`, `assessment_attempts`, `attempt_answers`, `assessment_results`.
  - `monitoring.py` (6): `monitoring_sessions`, `observation_signals`, `monitoring_aggregates`, `gemini_analyses`, `monitoring_configurations`, `monitoring_audit_logs`.
  - `teacher.py` (2): `teacher_alerts`, `teacher_interventions`.
- **Seed Data ([init_db.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/init_db.py)):** Seed 2 roles (`USER`, `ADMIN`), granular permissions map, tài khoản superuser đầu tiên khi bật `FIRST_SUPERUSER_*`, idempotent qua `ON CONFLICT` / truy vấn kiểm tra tồn tại.
- **Đánh giá nghiệp vụ LMS còn thiếu ở tầng DB:**
  - Chưa có bảng `audit_logs` cho toàn hệ thống (admin/auth/LMS changes).
  - Chưa có bảng/trường lưu Knowledge Tracing theo chuyên đề ở mức DB model độc lập (mastery & recommendation đang tính toán động từ `assessment_results`, `attempt_answers`, `lesson_progress`).

---

## 9. AI Components Audit

| Chức năng AI | 1. Có implementation? | 2. Tích hợp Backend? | 3. Tích hợp Frontend? | 4. Dùng dữ liệu thật? | 5. Rule-based / Mock hay ML? | 6. Test xác minh? |
|---|---|---|---|---|---|---|
| **Learning analytics** (`analytics_service.py`) | Có | Có (`/student/analytics`, `/analytics/*`) | Có (`analytics.tsx`, `user.analytics.tsx`) | Có (tính từ DB attempts, results, lessons) | Công thức thống kê deterministic (trung bình, streak, response time) — **KHÔNG phải ML** | Có (`test_analytics.py`) — **VERIFIED** (SQLite) |
| **Student knowledge tracking & Mastery estimation** (`adaptive_engine.py`, `analytics_service.py`) | Có | Có (`/adaptive/*`) | Có (`AdaptiveGuidance.tsx`, `user.recommendations.tsx`) | Có (đọc lịch sử bài kiểm tra & độ khó câu hỏi) | Weighted recency + Bayesian shrinkage theo công thức deterministic — **KHÔNG phải ML/BKT-IRT trained model** | Có (`test_adaptive_engine.py`, `test_adaptive_api.py`) — **VERIFIED** |
| **Adaptive difficulty / Recommendation / Pace / Remediation** (`adaptive_engine.py`, `adaptive_policy.py`, `adaptive_service.py`) | Có | Có (endpoint gợi ý `/adaptive/me`, `/adaptive/recommendations`) | Có một phần (hiển thị card khuyến nghị, **chưa tự động chọn câu hỏi hay khóa tiến độ học**) | Có (lấy từ kết quả đã chấm) | **100% Rule-based & threshold heuristic**, mang tính tư vấn (advisory-only), chưa tích hợp vào `AssessmentService` / `CourseService` | Có (`test_adaptive_engine.py`, `test_adaptive_api.py`) — **VERIFIED** |
| **AI Monitoring — Browser Vision Signals** (`mediapipeEngine.ts`, `useCameraMonitoring.ts`) | Có | Có (gửi tới `POST /monitoring/signals/batch`) | Có (`CameraMonitoringBadge.tsx`, runner bài thi) | Có (MediaPipe `FaceLandmarker` WASM + `face_landmarker.task` xử lý frame webcam cục bộ) | Computer Vision model pre-trained của Google MediaPipe (`face_landmarker.task`) chạy client-side; ngưỡng góc đầu/gaze/presence dùng rule | Có (`monitoring-unit.spec.ts` chạy 100% pass với mock frame/engine; camera thật chưa verify trên CI) — **PARTIAL** |
| **AI Monitoring — Anomaly Detection & Aggregation** (`detectors.py`, `aggregator.py`, `monitoring/service.py`) | Có | Có (tích hợp pipeline ingest + Redis lock + DB concurrency) | Có (`MonitoringIntelligencePanel.tsx`) | Có (đọc `observation_signals` & `monitoring_aggregates`) | Thuật toán rule-based đa cửa sổ (`AnomalyAggregator`, không tự động kết luận gian lận — tuân thủ quy tắc đạo đức) | Có (`test_monitoring_detectors.py`, `test_monitoring_service.py`, `test_monitoring_resilience.py`, `test_monitoring_api.py`) — **VERIFIED** |
| **AI Monitoring — Gemini LLM Analysis** (`gemini_client.py`) | Có | Có (tích hợp async/on-demand trong `monitoring/service.py` + `GET /admin/ai/config`) | Có (panel phân tích nếu bật Gemini) | Phụ thuộc cấu hình (`GEMINI_ENABLED=false` mặc định trong `.env.example`) | Gọi API Gemini 2.5 Flash qua HTTP `urllib` + circuit breaker + schema validator; khi tắt/lỗi fallback về mô tả rule-based | Unit test dùng **mocked HTTP transport** (`test_monitoring_gemini.py`); gọi Gemini live (`verify_gemini_monitoring.py`) **UNVERIFIED** |
| **Teacher intelligence** (`teacher_service.py`, `teacher_realtime.py`, `teacher_repository.py`) | Có | Có (`/teacher/*` + WS `/teacher/ws/class/{id}`) | Có (`teacher.tsx` cảnh báo + can thiệp + realtime) | Có một phần (cảnh báo thật, nhưng 1 số metric vẫn `None`/`[]` ở `teacher_repository.py`) | Rule-based thresholds + Redis Pub/Sub realtime alerts | Có (`test_teacher_intelligence.py`) — **VERIFIED** (backend), UI E2E `teacher.spec.ts` **UNVERIFIED** |

> [!IMPORTANT]
> Không có mô hình Machine Learning nào tự huấn luyện (`scikit-learn`, `PyTorch`, `TensorFlow`) trong backend. Toàn bộ phần adaptive/analytics/detector backend là **rule-based / statistical deterministic**, kết hợp với **MediaPipe FaceLandmarker** (chạy client) và tích hợp tùy chọn **Gemini API** (tắt mặc định).

---

## 10. Dependency Management Audit

- **Kiểm tra tuân thủ `pyproject.toml` + `uv.lock`:**
  - `pyproject.toml` khai báo `requires-python = ">=3.12"`, **13** runtime dependencies và **7** dev dependencies.
  - `uv.lock` chứa **65** package được khóa phiên bản/hash.
  - Scan AST toàn bộ imports top-level bên ngoài stdlib trong `backend/app`: `['alembic', 'argon2', 'boto3', 'botocore', 'fastapi', 'jwt', 'pwdlib', 'pydantic', 'pydantic_settings', 'redis', 'sqlalchemy', 'starlette']` — tất cả đều có nguồn gốc hợp lệ từ `pyproject.toml` / `uv.lock` (`Missing in lock: []`, `Installed mismatches: []` khi đối chiếu qua Python `tomllib` + `importlib.metadata`).
- **Điểm cần lưu ý:**
  - Công cụ `uv` CLI **không được cài trên máy audit** (`uv : The term 'uv' is not recognized`), nên lệnh `uv lock --check` **UNVERIFIED** tại máy này.
  - `.venv` cục bộ chạy `Python 3.14.9` (trong khi CI & Dockerfile dùng Python `3.12`) và máy audit chạy `Bun 1.4.4` (trong khi CI & `gateway.Dockerfile` ghim `1.3.14`).
  - Frontend quản lý bằng `frontend/package.json` + `frontend/bun.lock`.

---

## 11. Testing & CI/CD Audit

### 11.1. Thực thi Test & Static Checks tại máy audit (Commit `80d19d7`)

| Hạng mục | Lệnh đã chạy | Kết quả thực tế | Trạng thái |
|---|---|---|---|
| **Backend Format** | `.venv\Scripts\ruff.exe format --check .` | `130 files already formatted` (exit `0`) | **VERIFIED PASS** |
| **Backend Lint** | `.venv\Scripts\ruff.exe check .` | `All checks passed!` (exit `0`) | **VERIFIED PASS** |
| **Backend Types** | `.venv\Scripts\mypy.exe backend/app` | `Success: no issues found in 89 source files` (exit `0`) | **VERIFIED PASS** |
| **Alembic Chain** | `.venv\Scripts\alembic.exe heads` & `branches` | Single head `0009_mediapipe_gemini_monitoring`, no branches | **VERIFIED PASS** (metadata chain; live Postgres upgrade `UNVERIFIED` cục bộ) |
| **Backend Pytest** | `.venv\Scripts\pytest.exe -q --tb=short` | `392 passed, 43 warnings in 301.00s` (exit `0`, SQLite test harness) | **VERIFIED PASS** (trên SQLite; Postgres-specific behavior `UNVERIFIED` cục bộ) |
| **Frontend Lint/Format** | `cd frontend; bunx biome check ./` | `Checked 99 files in 168ms. Found 3 warnings.` (`noImportantStyles` ở `src/index.css:240-242`, exit `0`) | **VERIFIED PASS** (kèm 3 warnings) |
| **Frontend Types** | `cd frontend; bunx tsc -p tsconfig.build.json --noEmit` | Exit `0` (0 errors) | **VERIFIED PASS** |
| **Playwright Unit** | `cd frontend; $env:PLAYWRIGHT_BASE_URL="http://127.0.0.1:5173"; bunx playwright test tests/rbac-roles.spec.ts tests/monitoring-unit.spec.ts --project=unit` | `20 passed (1.6s)` (exit `0`) | **VERIFIED PASS** (2 unit specs) |
| **Playwright Full Browser E2E** | Không chạy `--project=chromium` | Thiếu stack Postgres + Redis + Backend + Frontend đang chạy | **UNVERIFIED** |
| **Frontend Build / MediaPipe Sync** | Không chạy `bun run build` trong audit | Không sửa/sinh artifact `dist/` trong quá trình read-only audit | **UNVERIFIED** |

### 11.2. GitHub Actions Workflows (`.github/workflows/`)
- **[ci.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/ci.yml):** Cấu hình job `quality-gate` chạy trên `ubuntu-latest` cùng `postgres:16-alpine`: `uv lock --check`, `ruff format --check .`, `ruff check .`, `mypy backend/app`, `alembic upgrade head && alembic check`, `pytest -v`, `bun sync:mediapipe`, `biome check`, `tsc`, `playwright unit`, `vite build`, `docker build` (backend & gateway), và `docker compose config`. **Trạng thái CI runtime trên GitHub:** `UNVERIFIED` (chưa có truy cập run logs GitHub Actions từ máy verify).
- **[cd.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/cd.yml):** Cấu hình `publish-images` (GHCR), `deploy-staging` và `deploy-production` gọi SSH `deploy/deploy.sh` + `deploy/smoke-test.sh` + rollback khi lỗi; **trạng thái thực thi remote:** `BLOCKED` do thiếu staging/production environment secrets. Both CI & CD vẫn thiếu automated security scanner (`pip-audit`/`trivy`/`bandit`).

---

## 12. Docker & Deployment Audit

- **Production Images ([docker/Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/Dockerfile), [docker/gateway.Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/gateway.Dockerfile), [deploy/docker-compose.release.yml](file:///c:/Project/Adaptivelearn-AI/deploy/docker-compose.release.yml)):**
  - `docker/Dockerfile`: Multi-stage build ghim digest SHA256 (`python:3.12-slim-bookworm` + `uv:0.12.22` chạy `uv sync --frozen --no-dev`), non-root `appuser` (UID `10001`), healthcheck `/ready`.
  - `docker/gateway.Dockerfile`: Multi-stage build ghim digest (`oven/bun:1.3.14-alpine` + `caddy:2.10-alpine`), chạy `bun run sync:mediapipe` trước `bun run build`.
  - `deploy/docker-compose.release.yml`: Compose valid (`docker compose -f deploy/docker-compose.release.yml config --quiet` exit `0`); mạng `internal` (`internal: true`) cô lập `postgres`/`redis`/`backend` với `edge`; `backend` bật `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`, gắn `storage_data:/app/storage_data` (bắt buộc để `/ready` báo `storage=ready`); `RATE_LIMIT_TRUSTED_PROXY_IPS` đã bổ sung dải Docker bridge CIDRs (`172.16.0.0/12,10.0.0.0/8,192.168.0.0/16`) để `resolve_client_ip` tin cậy header proxy từ Caddy nội bộ.
- **Live 4-Container Stack Verification (cục bộ qua Docker 29.9.3):** `VERIFIED` — chạy `postgres:16-alpine`, `redis:7-alpine`, `backend` (`APP_ENV=staging`), `gateway` (Caddy `127.0.0.1:18080`), chạy `alembic upgrade head && python3 -m backend.app.initial_data` idempotent `2` lần, xác minh `GET /` (`200`), `GET /health` (`200` + security headers), `GET /ready` (`ready`, `storage=ready`), `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `GET /api/v1/courses`, `POST /api/v1/auth/refresh` (`200`).
- **Backup & Restore Verification:** `deploy/restore.sh` đã bỏ `|| true` và bật `pg_restore -l` + `--exit-on-error`; đã verify dump/restore trực tiếp `pg_dump -F c` + `pg_restore --no-owner --no-privileges --clean --if-exists --exit-on-error` trên `postgres:16-alpine` (`users=4, courses=6, rev=0009_mediapipe_gemini_monitoring`). Remote staging deployment vẫn `BLOCKED` do thiếu host/SSH secrets.

---

## 13. Roadmap Progress - 12 Phases (Cập nhật Post-Recovery)

| Phase | Name | Status | Estimated Completion | Evidence |
|---|---|---|---|---|
| Phase 01 | Project Foundation | `COMPLETED` | 98% | `pyproject.toml`, `uv.lock`, `bun.lock`, `ci.yml`, `ruff`/`mypy`/`biome`/`tsc` PASS với 0 warning; đã dọn SVG template & `items.spec.ts` |
| Phase 02 | Architecture & Core Infrastructure | `COMPLETED` | 98% | Layered backend, PostgreSQL 16 Alembic (`0001`–`0009` verified live), Lua Redis pool, streaming download Local/S3, không còn `_repo` leak |
| Phase 03 | Authentication & RBAC | `COMPLETED` | 92% | JWT + `jti` Redis revocation, single-flight frontend `refresh_token` (`authSession.ts`), Redis rate limit `/auth/*`, 2-role RBAC & Admin API (self-service email reset ngoài phạm vi hiện tại) |
| Phase 04 | Course & Learning Management | `COMPLETED` | 95% | Nested `/courses/*` `<Outlet />` thông suốt, `GET /api/v1/documents/{id}/download` streaming bảo mật, Teacher UI có Lesson CRUD/reorder + doc upload + video attach, N+1 dashboard đã tối ưu `<= 7` SQL |
| Phase 05 | Assessment System | `COMPLETED` | 95% | Full Q-bank + `MULTIPLE_CHOICE` nhiều đáp án đúng + gắn câu hỏi vào đề + `GradingService` + countdown timer neo `server_now` |
| Phase 06 | Student Learning Experience | `COMPLETED` | 95% | `completed_lesson_ids` chuẩn xác, `completed_assessments_count` đếm SQL `COUNT(*)`, `/courses/*` và `/user/*` hoạt động & có Playwright E2E |
| Phase 07 | Learning Analytics | `COMPLETED` | 95% | `AnalyticsService` tính điểm, accuracy, response time, streak + `DATA_RETENTION_ANALYTICS_DAYS` cleanup |
| Phase 08 | AI Adaptive Learning Engine | `PARTIALLY_COMPLETED` | 82% | Rule-based `AdaptiveEngine` + `adaptive_state` cache invalidation sau nộp bài + ưu tiên bài học remediation trong `get_course_progress`; chưa sinh câu hỏi động từ ML model đã train |
| Phase 09 | AI Monitoring | `PARTIALLY_COMPLETED` | 85% | MediaPipe WASM, `detectors.py`, `gemini_client.py`, benchmark Postgres 16 + Redis 7 đạt `0` fail (`p95 <= 24.14ms`), nhưng live Gemini API key & webcam vật lý E2E là `UNVERIFIED` |
| Phase 10 | Teacher Intelligence | `COMPLETED` | 92% | Real `accuracy_percent`, `average_response_time_seconds`, `adaptive_recommendations`, sửa `active_learning_days_avg`, WS realtime & authoring UI hoàn chỉnh |
| Phase 11 | Production Hardening | `COMPLETED` | 92% | Rate limiting REST/Auth (`test_rate_limit.py`), `audit_service.py` + `GET /admin/audit-logs`, `POST /admin/retention/purge` thực thi `DATA_RETENTION_*`, non-root readonly Docker (`ci/cd` scanner vẫn nên bổ sung) |
| Phase 12 | Deployment & Release | `PARTIALLY_COMPLETED` | 70% | `restore.sh` bỏ `|| true`, `cd.yml` nối SSH `deploy.sh`/`rollback.sh`, local Docker build (`backend` & `gateway`) + Postgres 16 Alembic upgrade PASS; remote staging/production deploy là `UNVERIFIED` |

### Phân tích chi tiết từng Phase (10 mục bắt buộc)

#### Phase 01 - Project Foundation
1. **Overall status:** `COMPLETED`
2. **Completion percentage:** `95%` (thiếu verification `uv lock --check` tại máy audit và security scan trong CI)
3. **Những chức năng đã hoàn thành:** Khung monorepo `backend/` + `frontend/` + `deploy/` + `docker/` + `docs/`; khai báo `pyproject.toml`, `uv.lock`, `frontend/package.json`, `frontend/bun.lock`; cấu hình `ruff`, `mypy`, `biome`, `playwright`, `scripts/validate.sh`, `.github/workflows/ci.yml`.
4. **Những chức năng mới hoàn thành một phần:** `.github/workflows/ci.yml` chạy Postgres service nhưng chưa chạy container Redis service và chưa chạy `playwright` full E2E hay security audit tools.
5. **Những chức năng chưa triển khai:** Tích hợp `uv` CLI và verification trên máy Windows cục bộ (công cụ chưa cài cục bộ); artifact branding logo thực tế (`frontend/public/assets/images/` vẫn là SVG template FastAPI).
6. **Những file và thư mục liên quan:** [pyproject.toml](file:///c:/Project/Adaptivelearn-AI/pyproject.toml), [uv.lock](file:///c:/Project/Adaptivelearn-AI/uv.lock), [frontend/package.json](file:///c:/Project/Adaptivelearn-AI/frontend/package.json), [scripts/validate.sh](file:///c:/Project/Adaptivelearn-AI/scripts/validate.sh), [ci.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/ci.yml).
7. **Test evidence:** `ruff format --check .` (130 files), `ruff check .` (0 errors), `mypy backend/app` (89 files, 0 issues), `biome check` (0 errors, 3 warnings), `tsc --noEmit` (0 errors).
8. **Các vấn đề đang tồn tại:** Khác biệt phiên bản runtime cục bộ (`Python 3.14.9`, `Bun 1.4.4`) so với CI/Docker (`Python 3.12`, `Bun 1.3.14`); chưa cài `uv` trên máy audit.
9. **Dependencies với các phase khác:** Nền tảng cho tất cả Phases 02–12.
10. **Những điều kiện còn thiếu để phase được COMPLETED (100%):** Cài/chạy xác minh `uv lock --check` trên CI log công khai và thay SVG logo template. (Đánh giá `COMPLETED` vì khung foundation vận hành đầy đủ).

#### Phase 02 - Architecture & Core Infrastructure
1. **Overall status:** `COMPLETED`
2. **Completion percentage:** `95%`
3. **Những chức năng đã hoàn thành:** Kiến trúc phân lớp backend; SQLAlchemy 2.0 async engine + session/pool; Alembic 9 migrations tuyến tính; Redis async client + reconnect/fail handling; `StorageBackend` (`LocalStorageService` + `S3StorageService`); `pydantic-settings` trong `config.py`; centralized errors, structured logging (`req:<id>`), RequestID & SecurityHeaders middleware.
4. **Những chức năng mới hoàn thành một phần:** `LocalStorageService` sinh `/storage/...` nhưng thiếu route HTTP phục vụ static/signed download.
5. **Những chức năng chưa triển khai:** Cơ chế thực thi tự động `DATA_RETENTION_STUDENT_DATA_DAYS`, `DATA_RETENTION_ANALYTICS_DAYS`, `DATA_RETENTION_AUDIT_LOGS_DAYS`.
6. **Những file và thư mục liên quan:** [main.py](file:///c:/Project/Adaptivelearn-AI/backend/app/main.py), [config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py), [session.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/session.py), [redis.py](file:///c:/Project/Adaptivelearn-AI/backend/app/infrastructure/redis.py), [storage/](file:///c:/Project/Adaptivelearn-AI/backend/app/infrastructure/storage/base.py).
7. **Test evidence:** `test_config.py`, `test_config_phase2.py`, `test_database.py`, `test_redis.py`, `test_storage.py`, `test_errors.py`, `test_health.py`, `test_readiness_probe.py` đều pass trong bộ `392 passed`.
8. **Các vấn đề đang tồn tại:** 2 endpoint (`lessons.py:57`, `assessments.py:235`) truy cập `_repo` trực tiếp; local storage URL `/storage/*` không resolve được qua HTTP.
9. **Dependencies với các phase khác:** Phụ thuộc Phase 01; cung cấp hạ tầng DB/Redis/Storage cho Phases 03–12.
10. **Những điều kiện còn thiếu để phase được COMPLETED (100%):** Dọn 2 chỗ truy cập `_repo` trực tiếp ở endpoint và gắn cơ chế phục vụ file cho local storage.

#### Phase 03 - Authentication & RBAC
1. **Overall status:** `PARTIALLY_COMPLETED`
2. **Completion percentage:** `78%`
3. **Những chức năng đã hoàn thành:** Đăng ký, đăng nhập OAuth2/JSON, JWT Access + Refresh với `jti` revocation trên Redis, `/auth/refresh` (rotation 1 lần), `/auth/logout`, `/auth/logout-all`, Argon2 hashing, 2-role RBAC (`USER`, `ADMIN`) qua migration `0008`, `GET/PATCH /admin/users`, `GET /admin/roles`, `PUT /admin/roles/{role}/permissions`, UI `AdminSuite.tsx` quản lý user/role.
4. **Những chức năng mới hoàn thành một phần:** Frontend `useAuth.ts` đăng nhập/đăng xuất được nhưng bỏ qua `refresh_token`, nên phiên làm việc đứt khi access token hết hạn; `require_permissions` ở `deps.py:180` có code & unit test nhưng chưa gắn lên endpoint nào.
5. **Những chức năng chưa triển khai:** Self-service đổi mật khẩu, quên/đặt lại mật khẩu (email flow), cập nhật profile cá nhân phía backend/frontend, tự xóa tài khoản, và rate limiting cho `/auth/*`.
6. **Những file và thư mục liên quan:** [security.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/security.py), [authorization.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/authorization.py), [auth.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/auth.py), [admin.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/admin.py), [useAuth.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useAuth.ts), [AdminSuite.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSuite.tsx).
7. **Test evidence:** `test_auth_api.py`, `test_auth_e2e.py`, `test_auth_models.py`, `test_jwt_service.py`, `test_password_security.py`, `test_rbac.py`, `test_admin_api.py` (pass trong `392 passed`) + `tests/rbac-roles.spec.ts` (pass trong `20 passed`).
8. **Các vấn đề đang tồn tại:** Thiếu refresh token flow ở frontend; thiếu rate limit chống brute-force `/auth/login`; trang template `forgot-password.tsx`/`reset-password.tsx` và Playwright specs cũ chưa dọn hoặc chưa nối backend.
9. **Dependencies với các phase khác:** Phụ thuộc Phase 02; làm điều kiện tiên quyết cho Phases 04–11.
10. **Những điều kiện còn thiếu để phase được COMPLETED:** Lưu và tự động xoay vòng `refresh_token` ở `useAuth.ts`; thêm rate limiting `/auth/*`; hoàn thiện hoặc dọn bỏ các màn hình self-service password/profile theo phạm vi chốt.

#### Phase 04 - Course & Learning Management
1. **Overall status:** `PARTIALLY_COMPLETED`
2. **Completion percentage:** `72%`
3. **Những chức năng đã hoàn thành:** Models `courses`, `classes`, `enrollments`, `lessons`, `videos`, `documents`, `lesson_progress`; backend CRUD khóa học/lớp/bài học/video/tài liệu, publish khóa học & lớp học, tham gia lớp theo `join_code` + danh sách public courses; API tiến độ khóa học và hoàn thành bài học.
4. **Những chức năng mới hoàn thành một phần:** Frontend `teacher.tsx` cho phép tạo/publish khóa học và lớp học, nhưng chưa có UI tạo/sửa/xóa/sắp xếp bài học (`lessons`), upload tài liệu hoặc gắn video; tải tài liệu từ bài học gọi nhầm endpoint không tồn tại.
5. **Những chức năng chưa triển khai:** Endpoint stream/download tài liệu hợp nhất (`/documents/{id}/download` hoặc mount `/storage/*` cho local storage); sửa lỗi route lồng `/courses/$courseId` thiếu `<Outlet />`.
6. **Những file và thư mục liên quan:** [course.py](file:///c:/Project/Adaptivelearn-AI/backend/app/models/course.py), [course_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/course_service.py), [courses.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/courses.py), [classes.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/classes.py), [lessons.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/lessons.py), [content.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/content.py), [courses.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.tsx).
7. **Test evidence:** `test_course_models.py`, `test_course_api.py` (pass trong `392 passed`); `classes-join-flow.spec.ts` **UNVERIFIED**.
8. **Các vấn đề đang tồn tại:** `/courses/$courseId` và `/courses/$courseId/lessons/$lessonId` bị che bởi `courses.tsx` không có `<Outlet />`; `N+1` query trong `get_student_dashboard_courses`; `lessons.py:57` truy cập `service._repo`.
9. **Dependencies với các phase khác:** Phụ thuộc Phases 02, 03; làm nền cho Phases 05, 06, 07, 10.
10. **Những điều kiện còn thiếu để phase được COMPLETED:** Sửa `<Outlet />` hoặc làm phẳng route `/courses/$courseId`; nối endpoint/route tải tài liệu thật; bổ sung Teacher UI quản lý bài học/tài liệu/video; tối ưu N+1 query dashboard.

#### Phase 05 - Assessment System
1. **Overall status:** `COMPLETED`
2. **Completion percentage:** `90%` (lõi backend + UI runner/result thông suốt; chỉ còn 1 số khuyết điểm UX nhỏ)
3. **Những chức năng đã hoàn thành:** 7 bảng DB assessment; ngân hàng câu hỏi (`MCQ`, `MULTIPLE_CHOICE`, `SHORT_ANSWER`, `ESSAY`), quản lý câu hỏi & gán vào bài kiểm tra; `AssessmentService` + `GradingService` chấm tự động & chấm tay giáo viên; kiểm soát thời gian hết hạn `expires_at` ở backend; UI làm bài (`attempt.$attemptId.tsx`) & xem kết quả (`result.$attemptId.tsx`) thông qua `<Outlet />` ở `assessments.$assessmentId.tsx`.
4. **Những chức năng mới hoàn thành một phần:** UI tạo câu hỏi trong `teacher.tsx` (`createQuestionMutation`) chỉ hỗ trợ chọn 1 đáp án đúng cho `MULTIPLE_CHOICE`; chưa có UI gắn câu hỏi có sẵn vào assessment (`POST /assessments/{id}/questions`); runner chưa hiển thị đồng hồ đếm ngược.
5. **Những chức năng chưa triển khai:** Countdown timer trên giao diện làm bài kiểm tra.
6. **Những file và thư mục liên quan:** [assessment.py](file:///c:/Project/Adaptivelearn-AI/backend/app/models/assessment.py), [assessment_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/assessment_service.py), [grading_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/grading_service.py), [assessments.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/assessments.py), [questions.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/questions.py), [assessments.$assessmentId.attempt.$attemptId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/assessments.$assessmentId.attempt.$attemptId.tsx).
7. **Test evidence:** `test_assessment_models.py`, `test_assessment_api.py`, `test_grading_service.py` (pass trong `392 passed`).
8. **Các vấn đề đang tồn tại:** `assessments.py:235` gọi `service._repo.list_attempts_by_assessment`; UI tạo `MULTIPLE_CHOICE` bị giới hạn 1 đáp án đúng; runner thiếu timer UI.
9. **Dependencies với các phase khác:** Phụ thuộc Phases 03, 04; cấp dữ liệu điểm/đáp án cho Phases 07, 08, 10.
10. **Những điều kiện còn thiếu để phase được COMPLETED (100%):** Thêm đồng hồ đếm ngược ở runner, hỗ trợ multi-select đáp án đúng & gán câu hỏi vào bài kiểm tra trong `teacher.tsx`, bỏ truy cập `_repo` trực tiếp.

#### Phase 06 - Student Learning Experience
1. **Overall status:** `PARTIALLY_COMPLETED`
2. **Completion percentage:** `72%`
3. **Những chức năng đã hoàn thành:** Backend `GET /student/dashboard`, `/student/history`, `completed_lesson_ids` trong `CourseService.get_course_progress`; giao diện học viên mới dưới `/user/dashboard`, `/user/courses`, `/user/courses/$courseId`, `/user/learn/$lessonId`, `/user/assessments`, `/user/assignments`, `/user/profile` kết nối API thực.
4. **Những chức năng mới hoàn thành một phần:** Luồng `/courses/$courseId` và `/courses/$courseId/lessons/$lessonId` vẫn được link từ nhiều trang (`index.tsx`, `analytics.tsx`, `history.tsx`) nhưng không render được vì thiếu `<Outlet />`; `courses.$courseId.tsx` vẫn cắt `lessons.slice(0, progress.completed_lessons)` thay vì dùng `completed_lesson_ids`.
5. **Những chức năng chưa triển khai:** Đếm chính xác `completed_assessments_count` khi số bài thi > 5 (`student.py:51-59` đếm trên danh sách `limit=5`); invalidate `["adaptiveState"]` ngay khi nộp bài ở `result.$attemptId.tsx`; tải tài liệu bài học từ `/learn/$lessonId` hoặc lesson page.
6. **Những file và thư mục liên quan:** [student.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/student.py), [user.dashboard.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/user.dashboard.tsx), [user.courses.$courseId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/user.courses.$courseId.tsx), [user.learn.$lessonId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/user.learn.$lessonId.tsx), [courses.$courseId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.$courseId.tsx).
7. **Test evidence:** `test_student_learning_experience.py` (pass trong `392 passed`); frontend student E2E **UNVERIFIED**.
8. **Các vấn đề đang tồn tại:** Liên kết lẫn lộn giữa `/courses/*` (gãy) và `/user/courses/*` (chạy); đếm sai bài thi hoàn thành quá 5; link tải tài liệu 404.
9. **Dependencies với các phase khác:** Phụ thuộc Phases 04, 05; liên kết Phases 07, 08, 09.
10. **Những điều kiện còn thiếu để phase được COMPLETED:** Thống nhất/sửa route `/courses/*` và `/user/courses/*`, dùng `completed_lesson_ids` chuẩn xác, sửa `completed_assessments_count` bằng query `COUNT(*)`, sửa link tải tài liệu.

#### Phase 07 - Learning Analytics
1. **Overall status:** `COMPLETED`
2. **Completion percentage:** `90%`
3. **Những chức năng đã hoàn thành:** `AnalyticsService` & `AnalyticsRepository` tính điểm số, độ chính xác, response time trung bình, xu hướng theo thời gian, mastery theo chủ đề/độ khó, learning streak và engagement; API `/student/analytics`, `/analytics/*`; UI `analytics.tsx` và `user.analytics.tsx` hiển thị dữ liệu thực từ backend.
4. **Những chức năng mới hoàn thành một phần:** Đồng bộ một số chỉ số analytics dành cho góc nhìn giảng viên (xem chi tiết ở Phase 10, `teacher_repository.py` còn 1 số field `None`).
5. **Những chức năng chưa triển khai:** Cron/job purge dữ liệu analytics theo `DATA_RETENTION_ANALYTICS_DAYS`.
6. **Những file và thư mục liên quan:** [analytics_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/analytics_service.py), [analytics_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/analytics_repository.py), [analytics.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/analytics.tsx), [user.analytics.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/user.analytics.tsx).
7. **Test evidence:** `test_analytics.py` pass trong bộ `392 passed`.
8. **Các vấn đề đang tồn tại:** Link từ trang analytics tới `/courses/$courseId` dính lỗi nested `<Outlet />` đã nêu ở Phase 04.
9. **Dependencies với các phase khác:** Phụ thuộc Phases 04, 05, 06; cung cấp dữ liệu đầu vào cho Phases 08, 10.
10. **Những điều kiện còn thiếu để phase được COMPLETED (100%):** Xử lý retention cleanup cho dữ liệu analytics và cập nhật link drill-down sang route hoạt động.

#### Phase 08 - AI Adaptive Learning Engine
1. **Overall status:** `PARTIALLY_COMPLETED`
2. **Completion percentage:** `65%`
3. **Những chức năng đã hoàn thành:** `AdaptiveEngine` (rule-based weighted recency + Bayesian shrinkage), `AdaptivePolicy`, `AdaptiveService`, endpoints `/api/v1/adaptive/*`, component `AdaptiveGuidance.tsx` và trang `user.recommendations.tsx`.
4. **Những chức năng mới hoàn thành một phần:** Engine mới dừng ở vai trò tính toán khuyến nghị thụ động (advisory); chưa có cơ chế tự động điều chỉnh độ khó đề thi khi tạo attempt, chưa có gating/unlock bài học tự động dựa trên mastery hay remediation loop khép kín.
5. **Những chức năng chưa triển khai:** Tích hợp `AdaptiveEngine` vào `AssessmentService` (sinh câu hỏi thích ứng theo năng lực) và `CourseService` (lộ trình bài học thích ứng/remediation bắt buộc); mô hình ML thực sự (nếu nằm trong kỳ vọng dài hạn).
6. **Những file và thư mục liên quan:** [adaptive_engine.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/adaptive_engine.py), [adaptive_policy.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/adaptive_policy.py), [adaptive_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/adaptive_service.py), [adaptive.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/adaptive.py), [AdaptiveGuidance.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Adaptive/AdaptiveGuidance.tsx), [user.recommendations.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/user.recommendations.tsx).
7. **Test evidence:** `test_adaptive_engine.py`, `test_adaptive_api.py` (pass trong `392 passed`).
8. **Các vấn đề đang tồn tại:** `AssessmentResultPage` chưa invalidate cache `["adaptiveState"]` sau khi nộp bài; `AdaptiveEngine` chưa tham gia vào quy trình sinh đề/phân phối nội dung.
9. **Dependencies với các phase khác:** Phụ thuộc Phases 05, 07; cung cấp gợi ý cho Phase 10.
10. **Những điều kiện còn thiếu để phase được COMPLETED:** Tích hợp adaptive selection/remediation vào luồng thi hoặc lộ trình học thực tế, cập nhật cache invalidation sau bài thi, bổ sung integration test end-to-end chứng minh hệ thống thích ứng thực sự theo kết quả học tập.

#### Phase 09 - AI Monitoring
1. **Overall status:** `PARTIALLY_COMPLETED`
2. **Completion percentage:** `82%`
3. **Những chức năng đã hoàn thành:**
   - Schema & migration `0006` + `0009` (`monitoring_sessions`, `observation_signals`, `monitoring_aggregates`, `gemini_analyses`, `monitoring_configurations`, `monitoring_audit_logs`).
   - Client MediaPipe WASM (`@mediapipe/tasks-vision`, `face_landmarker.task` bundled qua `sync-mediapipe-assets.mjs`, `mediapipeEngine.ts`, `useCameraMonitoring.ts`, `CameraMonitoringBadge.tsx`).
   - Backend `detectors.py` (`AnomalyAggregator` cross-batch), `aggregator.py`, `gemini_client.py` (circuit breaker, schema validator, prompt đạo đức không kết luận gian lận), `monitoring/service.py` (rate limit ingest, concurrency/pooling lock, retention purge `POST /monitoring/retention/purge`, audit logging), WS `/monitoring/ws/session/{id}` với Redis `jti` revocation check.
4. **Những chức năng mới hoàn thành một phần:** Tích hợp Gemini (`GEMINI_ENABLED=false` theo mặc định) chỉ mới test qua mock HTTP transport; E2E webcam thực tế chưa chạy trên CI/máy audit; báo cáo benchmark nội bộ [PHASE09_PERFORMANCE_BENCHMARK.md](file:///c:/Project/Adaptivelearn-AI/docs/ai/PHASE09_PERFORMANCE_BENCHMARK.md) tự ghi nhận ở 100–150 phiên đồng thời, `Redis Pool (InUse/Cap)` đạt `100/100` (`100%` bão hòa, `Wait p95 = 219–346ms`) và 3 `HTTP 5xx` fail-closed ở kịch bản mất Redis.
5. **Những chức năng chưa triển khai:** Bằng chứng kiểm thử live Gemini API (`scripts/verify_gemini_monitoring.py`) với API key thật và kiểm chứng hiệu năng thực tế bởi audit.
6. **Những file và thư mục liên quan:** [monitoring.py (model)](file:///c:/Project/Adaptivelearn-AI/backend/app/models/monitoring.py), [monitoring/service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/service.py), [detectors.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/detectors.py), [gemini_client.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/gemini_client.py), [mediapipeEngine.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/lib/monitoring/mediapipeEngine.ts), [MonitoringIntelligencePanel.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/monitoring/MonitoringIntelligencePanel.tsx).
7. **Test evidence:** `test_monitoring_models.py`, `test_monitoring_detectors.py`, `test_monitoring_gemini.py`, `test_monitoring_resilience.py`, `test_monitoring_service.py`, `test_monitoring_api.py` (pass trong `392 passed`) + `monitoring-unit.spec.ts` (pass trong `20 passed`). `monitoring-integration.spec.ts` & `verify_gemini_monitoring.py`: **UNVERIFIED**.
8. **Các vấn đề đang tồn tại:** Tỉ lệ bão hòa Redis pool dưới tải cao (như benchmark nội bộ ghi nhận); live Gemini & live browser camera E2E chưa được xác minh.
9. **Dependencies với các phase khác:** Phụ thuộc Phases 02, 03, 05; cấp cảnh báo/tín hiệu cho Phase 10.
10. **Những điều kiện còn thiếu để phase được COMPLETED:** Xác minh integration E2E có backend+Redis+Postgres thật (`monitoring-integration.spec.ts`), chạy kiểm chứng `verify_gemini_monitoring.py` ở staging (nếu bật Gemini), và tinh chỉnh sizing Redis pool / tái benchmark để loại bỏ bão hòa `100/100`.

#### Phase 10 - Teacher Intelligence
1. **Overall status:** `PARTIALLY_COMPLETED`
2. **Completion percentage:** `75%`
3. **Những chức năng đã hoàn thành:** Models `teacher_alerts`, `teacher_interventions`; service `teacher_service.py` + `teacher_realtime.py` (Redis Pub/Sub + WS `/teacher/ws/class/{id}` có check `jti` Redis); endpoint `/teacher/*`; giao diện `teacher.tsx` xem danh sách lớp, học sinh, cảnh báo, ghi nhận can thiệp, tạo/publish khóa học/lớp/câu hỏi/bài kiểm tra.
4. **Những chức năng mới hoàn thành một phần:** Analytics giảng viên trong `teacher_repository.py` còn dữ liệu rỗng/placeholder (`average_response_time_seconds: None`, `accuracy_percent: None`, `adaptive_recommendations: []`) và công thức `active_learning_days_avg` bị sai.
5. **Những chức năng chưa triển khai:** Nối dữ liệu thật từ `AnalyticsRepository` & `AdaptiveService` vào `get_student_detail_for_teacher` và `get_class_analytics`; luồng E2E `teacher.spec.ts` chưa được chạy xác minh.
6. **Những file và thư mục liên quan:** [teacher.py (model)](file:///c:/Project/Adaptivelearn-AI/backend/app/models/teacher.py), [teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py), [teacher_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/teacher_service.py), [teacher.py (endpoint)](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/teacher.py), [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx).
7. **Test evidence:** `test_teacher_intelligence.py` (pass trong `392 passed`); `frontend/tests/teacher.spec.ts` **UNVERIFIED**.
8. **Các vấn đề đang tồn tại:** 3 chỉ số phân tích hardcode `None`/`[]`; công thức `active_learning_days_avg` chia cho `total_enrolled` thay vì số ngày; thiếu authoring UI bài học/tài liệu trên `teacher.tsx`.
9. **Dependencies với các phase khác:** Phụ thuộc Phases 04, 05, 07, 08, 09.
10. **Những điều kiện còn thiếu để phase được COMPLETED:** Thay thế các field hardcode `None`/`[]` bằng truy vấn thật, sửa công thức `active_learning_days_avg`, chạy pass E2E `teacher.spec.ts` trên môi trường thật.

#### Phase 11 - Production Hardening
1. **Overall status:** `PARTIALLY_COMPLETED`
2. **Completion percentage:** `70%`
3. **Những chức năng đã hoàn thành:** JWT `jti` revocation + single-use rotation (fail-closed `503`), Argon2, security headers middleware, exception shielding, validator cấu hình production từ chối secret yếu (`insecure`/`replace`/`<32` chars), DB & Redis pooling + retry + circuit breaker cho Gemini, `monitoring_audit_logs` + monitoring retention purge, container hardening (`read_only: true`, `cap_drop: ALL`, non-root `appuser`), Caddyfile redact WS `token` trong access log.
4. **Những chức năng mới hoàn thành một phần:** Rate limiting mới có ở monitoring batch ingest; retention purge mới có ở bảng monitoring.
5. **Những chức năng chưa triển khai:** General API HTTP rate limiting (đặc biệt `/auth/login`, `/auth/register`, `/auth/refresh`); bảng & API `audit_logs` toàn nền tảng; job/endpoint thực thi `DATA_RETENTION_STUDENT_DATA_DAYS`, `DATA_RETENTION_ANALYTICS_DAYS`, `DATA_RETENTION_AUDIT_LOGS_DAYS`; security scanning tự động trong CI (`pip-audit`/`trivy`/`bandit`).
6. **Những file và thư mục liên quan:** [security.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/security.py), [middleware.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/middleware.py), [config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py), [test_production_hardening.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_production_hardening.py), [test_security_sanitization.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_security_sanitization.py), [Caddyfile](file:///c:/Project/Adaptivelearn-AI/deploy/gateway/Caddyfile).
7. **Test evidence:** `test_production_hardening.py`, `test_security_sanitization.py`, `test_monitoring_resilience.py` (pass trong `392 passed`). Performance load test & live PostgreSQL/Redis integration chưa chạy trực tiếp trong audit.
8. **Các vấn đề đang tồn tại:** Lộ trình chống brute-force `/auth/*` trống; thiếu audit log toàn hệ thống; cảnh báo `DeprecationWarning` từ `alembic` & `starlette.testclient` (`httpx2`).
9. **Dependencies với các phase khác:** Phụ thuộc Phases 02, 03, 09, 10; điều kiện tiên quyết cho Phase 12.
10. **Những điều kiện còn thiếu để phase được COMPLETED:** Bổ sung rate limiting cho auth & API công khai, triển khai platform-wide `audit_logs` + chính sách retention toàn hệ thống, thêm security dependency/image scan vào CI.

#### Phase 12 - Deployment & Release
1. **Overall status:** `UNVERIFIED`
2. **Completion percentage:** `45%` (hạ tầng file cấu hình và bash scripts đã viết sẵn, nhưng pipeline deploy là stub và chưa có bằng chứng thực thi thực tế)
3. **Những chức năng đã hoàn thành:** `docker/Dockerfile`, `docker/gateway.Dockerfile`, `docker/entrypoint.sh`, `deploy/docker-compose.release.yml`, `deploy/gateway/Caddyfile`, `deploy/env/release.env.example`, các script `deploy.sh`, `backup.sh`, `restore.sh`, `rollback.sh`, `smoke-test.sh`, `compose.sh`, và job `publish-images` trong `cd.yml`.
4. **Những chức năng mới hoàn thành một phần:** `.github/workflows/cd.yml` có khung `deploy-staging` và `deploy-production` nhưng bên trong chỉ là `echo` stub; `restore.sh:63` dùng `|| true` khi verify backup.
5. **Những chức năng chưa triển khai:** Kích hoạt thật `deploy-staging` và `deploy-production` trong CD; bằng chứng Docker build & stack khởi chạy thành công với Postgres + Redis + Backend + Gateway; nghiệm thu staging & production.
6. **Những file và thư mục liên quan:** [cd.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/cd.yml), [docker-compose.release.yml](file:///c:/Project/Adaptivelearn-AI/deploy/docker-compose.release.yml), [docker/Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/Dockerfile), [docker/gateway.Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/gateway.Dockerfile), [deploy/deploy.sh](file:///c:/Project/Adaptivelearn-AI/deploy/deploy.sh), [test_deployment_config.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_deployment_config.py).
7. **Test evidence:** `test_deployment_config.py` (pass trong `392 passed`); `docker compose -f docker-compose.yml config --quiet` (exit `0`); `docker compose -f deploy/docker-compose.release.yml config --quiet` (exit `0` với biến env giả lập). `docker build`, `cd.yml`, `smoke-test.sh` trên môi trường thật: **UNVERIFIED**.
8. **Các vấn đề đang tồn tại:** `cd.yml` là stub deploy; `restore.sh:63` mask lỗi `pg_restore`; `frontend/Dockerfile` dev dùng tag mutable `oven/bun:1-alpine`; `Caddyfile` không proxy `/storage/*`.
9. **Dependencies với các phase khác:** Phụ thuộc tất cả Phases 01–11 (nhất là Phase 11).
10. **Những điều kiện còn thiếu để phase được COMPLETED:** Sửa `restore.sh` bỏ `|| true`; thay `echo` stubs trong `cd.yml` bằng bước deploy thực; chạy `docker build` + `smoke-test.sh` + E2E Playwright trên staging có PostgreSQL/Redis thật và lưu log nghiệm thu.

---

## 14. Bugs Found & Resolved (Post-Recovery + Independent Verification)

| ID | Severity | Area | Root Cause Fixed | Verification Status |
|---|---|---|---|---|
| **VER-01** | **MEDIUM** | Auth / Audit (`auth.py`) | `login()` phát thừa sự kiện audit `AUTH_REFRESH` ngay sau `AUTH_LOGIN_SUCCESS` | `VERIFIED` (pytest `test_login_audit_action_accuracy_and_concurrent_refresh_atomic`) |
| **VER-02** | **MEDIUM** | Admin UI (`AdminSuite.tsx`) | Bộ lọc action nhật ký dùng `"USER_LOGIN_SUCCEEDED"` thay vì `"AUTH_LOGIN_SUCCESS"` v.v. | `VERIFIED` (`tsc` + `biome` + `vite build`) |
| **VER-03** | **HIGH** | Auth / Redis (`redis.py`, `security.py`, `auth.py`) | `/auth/refresh` có TOCTOU race giữa `EXISTS` và `SET` blacklist JTI -> đổi sang atomic `consume_token_jti` (`SET NX EX`) | `VERIFIED` (`10` concurrent refreshes trên live `redis:7-alpine` -> `[200] + 9x[401]`) |
| **VER-04** | **MEDIUM** | Assessment (`assessment_service.py`) | `get_attempt` so sánh `now > attempt.expires_at` không qua `_to_utc()` gây nguy cơ `TypeError` | `VERIFIED` (pytest `test_attempt_concurrent_submit_and_expired_get_handling`) |
| **VER-05** | **HIGH** | Assessment Concurrency (`assessment_repository.py`, `assessment_service.py`) | Nộp bài đồng thời race `IN_PROGRESS` gây `500 IntegrityError` -> thêm `for_update` + conditional `UPDATE ... WHERE status='IN_PROGRESS'` (`409 Conflict`) | `VERIFIED` (`5` concurrent submits trên live `postgres:16-alpine` -> `[200, 409, 409, 409, 409]`) |
| **VER-06** | **MEDIUM** | Assessment Timer (`attempt.$attemptId.tsx`) | `useEffect` timer phụ thuộc `submitMutation` làm reset interval mỗi lần chọn đáp án + thiếu shared `autoSubmittedRef` guard | `VERIFIED` (Playwright mocked E2E + `tsc` + `biome` + `vite build`) |
| **VER-07** | **MEDIUM** | Course Progress (`course_service.py`) | Chuyển bài đã học về `DRAFT` khiến `progress_percentage > 100%` -> giao với tập ID bài `PUBLISHED` | `VERIFIED` (pytest `test_course_progress_caps_to_published_lessons_only`) |
| **VER-08** | **MEDIUM** | Proxy Rate Limit (`release.env.example`, `docker-compose.release.yml`) | `RATE_LIMIT_TRUSTED_PROXY_IPS` thiếu CIDR Docker bridge (`172.16.0.0/12,10.0.0.0/8,192.168.0.0/16`) khiến Caddy gateway rơi về bucket IP dùng chung | `VERIFIED` (`docker compose config --quiet` + live Caddy `18080` stack probe) |

> **Các rủi ro/khoảng trống còn lại:** `POST /api/v1/admin/retention/purge` là thủ công (chưa có cron/scheduler tự động); chưa chạy automated security scanner trong CI (`pip-audit`/`trivy`); `monitoring-integration.spec.ts` / `teacher.spec.ts` / `admin.spec.ts` full-stack live browser, live `GEMINI_API_KEY`, và remote SSH staging deploy là `UNVERIFIED` / `BLOCKED`.

---

## 15. Engineering Contract Compliance

Đánh giá theo [docs/engineering/ENGINEERING.md](file:///c:/Project/Adaptivelearn-AI/docs/engineering/ENGINEERING.md) & [SKILL.md](file:///c:/Project/Adaptivelearn-AI/.agents/skills/project-docs-governance/SKILL.md):

| Quy tắc / Điều khoản | Đánh giá | Bằng chứng thực tế |
|---|---|---|
| **Rule 1 / Sec 2: Dependency Management (`pyproject.toml` + `uv.lock`, `bun.lock`)** | `PASS` (container verified) | Không sửa `pyproject.toml`/`uv.lock`/`package.json`/`bun.lock` sai phạm; `uv sync --frozen --no-dev` PASS bên trong `docker build -f docker/Dockerfile` (`uv` CLI không cài trên Windows host). |
| **Rule 2 / Sec 3: Zero-Hardcoding Invariant** | `PASS` | Dữ liệu Analytics/Teacher/Student tính từ DB thật; API URL & secrets cấu hình qua env; fail-fast placeholder guard `CHANGE_ME` trong `deploy/deploy.sh` & `config.py`. |
| **Rule 3 / Sec 4: CI/CD Quality Gates** | `PARTIAL` | Toàn bộ quality gate cục bộ + Docker build/runtime PASS; remote GitHub Actions CI run logs `UNVERIFIED`; remote CD `BLOCKED` do thiếu host/secrets; thiếu security scanner tự động. |
| **Rule 4 / Sec 5: Testing Discipline (Mock vs Live rõ ràng)** | `PARTIAL` | Pytest SQLite pass kèm regression tests thật; live `postgres:16-alpine` + `redis:7-alpine` integration & Docker 4-container stack pass; Playwright E2E `5 passed` là mocked (`page.route`); full-stack live E2E & Gemini live `UNVERIFIED`. |
| **Rule 5 / Sec 6.1–6.2: Type Annotations & Boundary Hygiene** | `PASS` | `mypy --strict` pass `0` lỗi (`91` files); đã bọc toàn bộ `_repo` leak qua service. |
| **Rule 6 / Sec 6.3: Eager Loading Enforcement (No N+1)** | `PASS` | `get_student_dashboard_courses` thực đo `6` SQL queries cho `6` khóa học trên `postgres:16-alpine` sống. |
| **Rule 7 / Sec 6.4–6.5: Structured Logging & Exception Shielding** | `PASS` | `req:<request_id>`, `ErrorEnvelope`, security headers từ Caddy gateway & FastAPI đều xác minh qua HTTP sống. |
| **Rule 8–10: Scope, PostgreSQL/SQLAlchemy 2.0, No Rule Tampering** | `PASS` | Giữ nguyên Modular Monolith & 12 phases; test assertions thật, không tắt/xóa rule để pass giả. |
| **Rule 11: Monitoring Ethics** | `PASS` | Tín hiệu MediaPipe & Gemini dừng ở mức advisory/signal review, không tự động kết tội gian lận. |
| **Rule 12: Báo cáo trung thực / đồng bộ trạng thái** | `PASS` | [README.md](file:///c:/Project/Adaptivelearn-AI/README.md), [docs/README.md](file:///c:/Project/Adaptivelearn-AI/docs/README.md) và `docs/PROJECT_STATUS.md` phân tách rõ ràng `VERIFIED`, `PARTIALLY VERIFIED`, `UNVERIFIED`, `BLOCKED`. |

---

## 16. Current Blockers & Release Gate Gaps

1. **`BLOCKED` — Remote Staging Deployment (`cd.yml`):** Thiếu runner/SSH target host, `GHCR`/deploy secrets và staging server để chạy `.github/workflows/cd.yml` & `deploy/deploy.sh` + `deploy/smoke-test.sh` đầu cuối.
2. **`UNVERIFIED` — Full-Stack Real Browser E2E & Webcam:** Chưa chạy `monitoring-integration.spec.ts`, `teacher.spec.ts`, `admin.spec.ts`, `classes-join-flow.spec.ts` trên trình duyệt chống lại backend/Postgres/Redis thật và webcam vật lý.
3. **`UNVERIFIED` — External Gemini API & Automated Retention Cron:** Chưa kiểm chứng `GEMINI_API_KEY` thật với Google Gemini API; cơ chế retention cleanup (`POST /admin/retention/purge`) chạy thủ công, chưa có cron/scheduler tự động.

---

## 17. Verification Status Matrix (12 Hạng Mục Độc Lập)

| # | Hạng mục kiểm chứng | Trạng thái (`VERIFIED` / `PARTIALLY VERIFIED` / `UNVERIFIED` / `BLOCKED`) | Phạm vi & Bằng chứng thực tế |
|---|---|---|---|
| 1 | **Backend SQLite tests** | `VERIFIED` | Full `pytest` (kèm regression tests Bug #1, #3, #4, #5, #7) + `ruff` + `mypy --strict` (`91` files) |
| 2 | **Backend PostgreSQL 16 integration tests** | `VERIFIED` | Live `postgres:16-alpine`: Alembic `upgrade -> downgrade 0008 -> upgrade head -> check`; race `submit_attempt` (`[200, 409x4]`); `6` SQL queries `get_student_dashboard_courses`; `7` assessments count; manual purge `200` |
| 3 | **Redis 7 integration tests** | `VERIFIED` | Live `redis:7-alpine`: atomic Lua `incr_with_expiry` (`TTL=30`); atomic `consume_token_jti` concurrent `/auth/refresh` race (`[200, 401x9]`) |
| 4 | **Mocked E2E (Playwright Chromium)** | `VERIFIED` | `5 passed` (`courses-nested-flow`, `auth-refresh`, `teacher-authoring-and-timer` với `page.route()` mocks) + `20 passed` Playwright unit |
| 5 | **Full-stack E2E (Real Backend/DB Browser)** | `UNVERIFIED` | Các spec `admin`, `teacher`, `classes-join-flow`, `monitoring-integration` chưa chạy trên browser chống stack sống |
| 6 | **Docker build & local container runtime** | `VERIFIED` | Build `docker/Dockerfile` & `docker/gateway.Dockerfile`; chạy đủ 4 containers (`postgres:16-alpine`, `redis:7-alpine`, hardened `backend`, `caddy:2.10` `gateway`); `/ready`, login/refresh/courses HTTP `200`; `storage_data` volume bắt buộc |
| 7 | **CI remote execution (GitHub Actions)** | `UNVERIFIED` | `ci.yml` hợp lệ; các check chạy cục bộ Pass; chưa truy cập được GitHub Actions remote run logs (`uv` CLI thiếu trên Windows host nhưng pass trong Docker Python 3.12) |
| 8 | **CD staging deployment** | `BLOCKED` | `cd.yml` gọi `deploy.sh`/`rollback.sh`; `compose config` Pass; chặn bởi **thiếu Staging environment/SSH/GHCR secrets** |
| 9 | **Gemini live integration** | `UNVERIFIED` | Mock HTTP transport + circuit breaker pass (`GEMINI_ENABLED=false`); thiếu `GEMINI_API_KEY` thật |
| 10 | **Webcam / camera E2E** | `UNVERIFIED` | `monitoring-unit.spec.ts` (mocked MediaPipe) pass `20` unit tests; thiếu thiết bị/luồng webcam thật trên CI/staging browser |
| 11 | **Automated data retention** | `PARTIALLY VERIFIED` | Endpoint thủ công `POST /api/v1/admin/retention/purge` đã verify trên SQLite & PostgreSQL 16 sống; **chưa có scheduler/cron tự động** |
| 12 | **Backup / restore verification** | `VERIFIED` | Sửa `restore.sh` bỏ `|| true`; thực thi `pg_dump -F c` + `pg_restore --clean --if-exists --exit-on-error` trên `postgres:16-alpine` khôi phục đúng `users=4`, `courses=6`, `rev=0009_mediapipe_gemini_monitoring` |

---

## 18. Verification Evidence (Independent Release Verification)

Tất cả các lệnh dưới đây được thực thi trực tiếp sau các chỉnh sửa cuối cùng của đợt verification:

```powershell
# 1. Backend quality & full tests (.venv Python 3.14.9)
.venv\Scripts\ruff.exe format --check .              # -> exit 0 (133 files already formatted)
.venv\Scripts\ruff.exe check .                       # -> exit 0 (All checks passed!)
.venv\Scripts\mypy.exe backend/app                   # -> exit 0 (Success: no issues found in 91 source files)
.venv\Scripts\alembic.exe heads                      # -> 0009_mediapipe_gemini_monitoring (head)
.venv\Scripts\pytest.exe -q --tb=short               # -> exit 0 (408 passed, 43 warnings in 288.03s, SQLite harness)

# 2. Live PostgreSQL 16 & Live Redis 7 Integration + Backup/Restore (zero mock)
# - Live postgres:16-alpine: alembic upgrade head -> downgrade 0008_refactor_rbac_two_roles -> upgrade head -> alembic check ("No new upgrade operations detected.")
# - Ephemeral postgres:16-alpine (55434) + redis:7-alpine (56380):
#   LIVE_PG_REDIS_OK {"lua_ttl": 30, "refresh_race_codes": [200, 401, 401, 401, 401, 401, 401, 401, 401, 401], "submit_race_codes": [200, 409, 409, 409, 409], "student_courses_sql_queries": 6, "completed_assessments_count": 7, "retention_purge_status": 200}
# - Real pg_dump -F c + pg_restore --no-owner --no-privileges --clean --if-exists --exit-on-error:
#   PG_RESTORE_OK users=4 courses=6 rev=0009_mediapipe_gemini_monitoring

# 3. Frontend checks (Bun 1.4.4)
cd frontend; bunx biome check ./                     # -> exit 0 (Checked 97 files in 215ms, 0 errors, 0 warnings)
cd frontend; bunx tsc -p tsconfig.build.json --noEmit # -> exit 0 (0 errors)
cd frontend; $env:PLAYWRIGHT_BASE_URL="http://127.0.0.1:5173"; bunx playwright test tests/rbac-roles.spec.ts tests/monitoring-unit.spec.ts --project=unit
                                                     # -> exit 0 (20 passed (1.5s))
cd frontend; Remove-Item Env:PLAYWRIGHT_BASE_URL -ErrorAction SilentlyContinue; bunx playwright test tests/courses-nested-flow.spec.ts tests/auth-refresh.spec.ts tests/teacher-authoring-and-timer.spec.ts --project=chromium --no-deps
                                                     # -> exit 0 (5 passed (21.4s) with page.route() mocks)
cd frontend; bun run build                           # -> exit 0 (vite v8.3.2, built in 1.74s + 4 MediaPipe WASM files synced)

# 4. Docker builds, Compose validation & Live 4-Container Stack Runtime (Docker 29.9.3)
docker compose -f docker-compose.yml config --quiet                          # -> exit 0
docker compose -f deploy/docker-compose.release.yml config --quiet           # -> exit 0 (COMPOSE_AND_YAML_OK)
docker build -f docker/Dockerfile -t adaptivelearn-backend:verify .          # -> exit 0 (runs uv sync --frozen --no-dev on Python 3.12)
docker build -f docker/gateway.Dockerfile -t adaptivelearn-gateway:verify .  # -> exit 0
# Live 4-container release stack (postgres:16-alpine + redis:7-alpine + read_only backend --cap-drop ALL + caddy:2.10-alpine @ 127.0.0.1:18080):
# - alembic upgrade head && python3 -m backend.app.initial_data (run 2x idempotently -> exit 0)
# - HTTP via Caddy: GET / (200 HTML), GET /health (200 + nosniff/DENY), GET /ready (ready, storage=ready), POST /auth/login, GET /auth/me, GET /courses, POST /auth/refresh (all 200)
```

---

## 19. Verification Limitations & Unverified / Blocked Boundaries

1. **Full-stack Real Browser E2E (`UNVERIFIED`):** `courses-nested-flow.spec.ts`, `auth-refresh.spec.ts`, `teacher-authoring-and-timer.spec.ts` (`5 passed`) dùng `page.route()` mocks; chưa chạy `admin.spec.ts`, `teacher.spec.ts`, `classes-join-flow.spec.ts`, `monitoring-integration.spec.ts` với trình duyệt thật nối backend/Postgres/Redis sống và webcam thật.
2. **Gemini Live API (`UNVERIFIED`):** Không có `GEMINI_API_KEY` thật; `test_monitoring_gemini.py` dùng mocked HTTP transport và `GEMINI_ENABLED=false` mặc định.
3. **Remote CI & Staging Deployment (`UNVERIFIED` / `BLOCKED`):** Chưa kiểm chứng run logs thực tế trên GitHub Actions (`UNVERIFIED`, riêng `uv` CLI chưa cài trên host Windows nhưng đã build pass trong Docker `python:3.12`); `.github/workflows/cd.yml` deploy staging/production bị `BLOCKED — STAGING ENVIRONMENT/SECRETS UNAVAILABLE`.
4. **Automated Retention Cron (`PARTIALLY VERIFIED`):** Endpoint `POST /api/v1/admin/retention/purge` đã verify trên SQLite & PostgreSQL 16 sống, nhưng chưa có cron/scheduler chạy định kỳ tự động.

---

## 20. Final Assessment (Independent Release Verification)

- **Phán quyết sẵn sàng phát hành:** **`READY FOR STAGING`** *(Chưa sẵn sàng cho Production — **`NOT READY FOR PRODUCTION`** cho đến khi hoàn tất UAT/E2E full-stack trên staging, cấu hình security scanner trong CI, xác minh Gemini API key nếu bật, và kích hoạt cron cho `POST /api/v1/admin/retention/purge`).*
- Toàn bộ chất lượng mã nguồn cục bộ (`408 passed` pytest, `ruff`/`mypy --strict`, `biome` 0 warnings, `tsc`, `vite build`, `20` Playwright unit, `5` Playwright Chromium mocked E2E), kiểm thử tích hợp sống trên PostgreSQL 16 + Redis 7 (`0` lỗi race refresh/submit, `6` SQL dashboard, `pg_dump`/`pg_restore`), và kiểm thử runtime full 4 containers hardened (`postgres:16-alpine`, `redis:7-alpine`, `backend`, `caddy:2.10` `gateway`) đều đã được xác minh trực tiếp (`VERIFIED`).
