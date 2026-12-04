# BÁO CÁO ĐÁNH GIÁ TRẠNG THÁI DỰ ÁN — AdaptiveLearn AI

> **Loại tài liệu:** Full Project Audit, Scope Refactoring (AI Attention Monitoring Only) & Release Verification Report  
> **Ngày cập nhật:** 2026-11-24 (`+07:00`)  
> **Repository:** `HNTDat0805/Adaptivelearn-AI` (`c:\Project\Adaptivelearn-AI`)  
> **Base Commit:** `main` @ `050dfa2` (+ Working tree: Teacher Classroom-First Redesign & Online Classroom Entry Point)  
> **Quy ước trạng thái kiểm chứng:** `VERIFIED` | `PARTIALLY VERIFIED` | `UNVERIFIED` | `BLOCKED` | `FAILED` | `NOT STARTED` | `RETIRED / REMOVED`

---

## 1. Executive Summary (Cập nhật Scope Consolidation: AI Attention Monitoring Only)

Sau đợt **Full Project Audit & Scope Refactoring** trên `main` (`6af2ed1`) nhằm chốt lại ranh giới sản phẩm — **AdaptiveLearn AI là một nền tảng LMS đầy đủ, trong đó AI chỉ thực hiện nhiệm vụ Giám sát Mức độ Tập trung (Attention Monitoring Only)**:
1. **Phạm vi AI ngoài luồng đã gỡ bỏ (`RETIRED / REMOVED`):** Toàn bộ Phase 08 Adaptive Learning Engine (`adaptive_engine.py`, `adaptive_policy.py`, `adaptive_service.py`, `adaptive_repository.py`, `schemas/adaptive.py`, router `/api/v1/adaptive/*`, UI `AdaptiveGuidance.tsx`, `AdaptiveNextStep.tsx`, route `/user/recommendations`, các field `difficulty_tier`/`pacing_state`/`adaptive_recommendations` trong `TeacherRepository` & `AdminAiPolicyConfigResponse`, và các test `test_adaptive_*.py`) đã được loại bỏ triệt để. Nền tảng không còn suy luận năng lực, không hiệu chỉnh độ khó thích ứng và không khuyến nghị lộ trình học tập bằng AI.
2. **Core LMS & Descriptive Analytics (`PASS` trên mã nguồn + SQLite `338 passed` + Playwright):** Các module cốt lõi (`auth`, `rbac` 2 role `USER`/`ADMIN`, `courses`, `classes`, `enrollments`, `lessons`, `documents`, `videos`, `questions`, `assessments`, `grading`, `student/dashboard`, `student/analytics`, `teacher`, `admin`) hoạt động nguyên vẹn. `CourseService.get_course_progress` trả `next_lesson_id` theo thứ tự bài học `PUBLISHED` chuẩn LMS. `AnalyticsService` và `TeacherRepository` giữ vai trò thống kê mô tả thuần túy (điểm số, tỷ lệ đúng, thời gian phản hồi, tiến độ hoàn thành, ngày học tích cực) — **không phải AI**.
3. **AI Attention Monitoring (`UNVERIFIED` live Gemini/Webcam; `PASS` local/mocked):** Là chức năng AI duy nhất của hệ thống, kết hợp MediaPipe `FaceLandmarker` WASM phía trình duyệt (`mediapipeEngine.ts`, `useCameraMonitoring.ts`), bộ tổng hợp quy tắc phía backend (`detectors.py`, `aggregator.py`, `monitoring/service.py`) và tùy chọn Gemini post-observation summarizer (`gemini_client.py`, mặc định `GEMINI_ENABLED=false`, đã siết chặt `GEMINI_SYSTEM_INSTRUCTION` cấm mọi khuyến nghị bài học/độ khó/lộ trình). Bảo toàn nguyên tắc đạo đức: $\text{Observed Signal} \neq \text{Cheating Verdict}$.
4. **Post-Refactor Regression Audit & Sửa lỗi (`PASS`):** Đã phát hiện và khắc phục `5` lỗi thực tế hậu refactor (`REG-01`..`REG-05`: mismatch `attempts`/`recent_monitoring_sessions`/`colSpan` tại `teacher.tsx`, cross-class `create_intervention` IDOR, cross-course `MonitoringSession` leak ở `TeacherRepository`, self-enrollment vào khóa `DRAFT` ở `CourseService`, và WS DB pool hold & `service.repo` leak ở `teacher.py`), kèm `2` test hồi quy mới (`338 passed`).
5. **Hạn chế kiểm chứng tại thời điểm báo cáo:**
   - Do **Docker Desktop trên máy host đang ở trạng thái `manually paused`**, `docker compose -f docker-compose.yml config --quiet` đạt `PASS`, nhưng re-build image & khởi chạy live 4-container stack / PostgreSQL 16 / Redis 7 sau các chỉnh sửa gần nhất bị **`BLOCKED`** (`Docker Desktop is manually paused`).
   - Full-stack real browser E2E (`monitoring-integration.spec.ts`, `teacher.spec.ts`), live `GEMINI_API_KEY` (`verify_gemini_monitoring.py`), remote GitHub Actions CI run logs, và remote Staging/Production SSH deploy (`cd.yml`) vẫn ở trạng thái **`UNVERIFIED`** / **`BLOCKED`**.

---

## 2. Project Metadata

| Thuộc tính | Giá trị quan sát thực tế | Bằng chứng |
|---|---|---|
| **Tên dự án** | AdaptiveLearn AI (`adaptivelearn-ai`) | [pyproject.toml](file:///c:/Project/Adaptivelearn-AI/pyproject.toml#L1-L4) |
| **Git Branch / HEAD** | `main` @ `050dfa21...` | `git log -n 1` |
| **Commit gần nhất** | `2026-11-24` — `refactor(scope,ui): consolidate AI attention monitoring, top-nav redesign, and regression fixes` (`050dfa2`) | `git log -n 1` |
| **Tổng số commit** | `32` commits | `git rev-list --count HEAD` |
| **Trạng thái Working Tree** | Thay đổi chưa commit: Teacher Classroom-First Redesign + Online Classroom Sessions & WebRTC Signaling | `git status --short -uall` |
| **Quy mô mã nguồn hiện tại** | Backend app: `92` `.py`; Backend tests: `37` `.py`; Frontend `src/` checked by Biome: `98` files | Kiểm đếm trực tiếp từ `mypy`/`ruff`/`biome` |
| **Python runtime (máy audit / yêu cầu)** | `.venv`: `Python 3.14.9` / `pyproject.toml`: `>=3.12` (CI & Docker ghim `3.12`) | `.venv\Scripts\python.exe --version`, [pyproject.toml](file:///c:/Project/Adaptivelearn-AI/pyproject.toml), [ci.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/ci.yml) |
| **Frontend toolchain (máy audit / CI)** | `Bun 1.4.4` (máy audit) / `1.3.14` (CI & `gateway.Dockerfile`) | `bun --version`, [gateway.Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/gateway.Dockerfile) |
| **Docker engine (máy audit)** | `Docker version 29.9.3, build 5457199` *(Image builds OK; Daemon manually paused khi thử chạy live stack)* | `docker --version` |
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
│   │   │       ├── router.py           # Gắn 12 endpoint routers vào /api/v1 (đã bỏ adaptive)
│   │   │       └── endpoints/          # admin, assessments, auth, classes, content,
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
│   │   ├── repositories/               # analytics, assessment, course, monitoring, teacher
│   │   ├── schemas/                    # admin, analytics, assessment, auth, common,
│   │   │                               # course, health, monitoring, student, teacher
│   │   └── services/
│   │       ├── analytics_service.py, assessment_service.py, audit_service.py, course_service.py, grading_service.py
│   │       ├── teacher_realtime.py, teacher_service.py
│   │       └── monitoring/             # aggregator.py, base.py, detectors.py, gemini_client.py, service.py
│   └── tests/                          # conftest.py + 36 test modules (338 test cases passed)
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
│   │   ├── components/                 # Admin, Common, DesignSystem, Navigation, UserSettings, monitoring, ui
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
| **AI / Vision / LLM** | Browser `@mediapipe/tasks-vision` (`^1.2.3`) & Gemini HTTP via stdlib `urllib.request` (**Attention Monitoring Only**; mặc định `GEMINI_ENABLED=false`) | [mediapipeEngine.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/lib/monitoring/mediapipeEngine.ts), [gemini_client.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/gemini_client.py) |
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
  - Nghiệp vụ được tách theo chuẩn `Endpoints -> Services -> Repositories -> Models`.
  - Đã bọc toàn bộ truy cập `_repo` / `repo` qua method service ở `lessons.py`, `assessments.py` và `teacher.py` WS; đồng thời WS `teacher.py` đã chuyển sang giải phóng `AsyncSession` ngay sau handshake giống `monitoring.py`.
  - **Không phát hiện circular dependency** khi import và chạy toàn bộ `85` file qua `mypy --strict` + full `pytest`.

---

## 6. Backend Audit

### 6.1. Thành phần đã triển khai & xác minh
- **Entrypoint & Middleware ([main.py](file:///c:/Project/Adaptivelearn-AI/backend/app/main.py), [middleware.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/middleware.py), [errors.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/errors.py), [logging.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/logging.py)):**
  - `lifespan` xác thực cấu hình, khởi tạo DB engine, chạy/kiểm tra `init_redis()` và `init_db()` có `finally` dọn dẹp `close_redis()` + `dispose_engine()`.
  - Middleware gắn `RequestID` (`X-Request-ID`), log cấu trúc (`req:<id>`), chuẩn hóa mọi lỗi sang `ErrorEnvelope`, và chặn leak stack trace.
  - Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store` cho API, `CSP` theo môi trường, HSTS khi HTTPS).
- **API Routers ([router.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/router.py)):** Mount 12 routers dưới `/api/v1`: `auth`, `admin`, `courses`, `classes`, `lessons`, `content`, `questions`, `assessments` (+ `attempts_router`), `student`, `monitoring`, `teacher` (plus `root` & `health` ở app root; router `adaptive` đã gỡ bỏ).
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
  4. Dữ liệu thật `teacher_repository.py` (`accuracy_percent`, `average_response_time_seconds`, `active_learning_days_avg`), `completed_assessments_count` `COUNT(*)`, tối ưu N+1 `get_student_dashboard_courses`, và sửa `CourseService` lọc `completed_lesson_ids` theo lesson `PUBLISHED` (đồng thời gỡ bỏ logic adaptive khỏi `CourseService` & `TeacherRepository`).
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
  - **Student workspace (`/user/dashboard`, `/user/courses/$courseId`, `/user/learn/$lessonId`, `/user/assessments/$assessmentId`, `/user/assignments`, `/user/analytics`, `/user/profile`):** hoạt động tốt; route ngoài phạm vi `/user/recommendations` đã được gỡ bỏ hoàn toàn.
  - **Assessment runner & result:** `assessments.$assessmentId.tsx:35-37` đã dùng `useChildMatches()` + `<Outlet />`, mở thông tuyến `/assessments/$assessmentId/attempt/$attemptId` và `/assessments/$assessmentId/result/$attemptId`.
  - **Teacher dashboard & Monitoring (`teacher.tsx`, `CameraMonitoringBadge.tsx`, `MonitoringIntelligencePanel.tsx`, `useCameraMonitoring.ts`):** Đã kết nối `/teacher/dashboard`, WebSocket realtime, publish khóa học/lớp học, tạo câu hỏi & bài kiểm tra, đồng thời chạy thật `@mediapipe/tasks-vision` + `face_landmarker.task` trên trình duyệt và gửi batch signals lên `/monitoring/signals/batch`.

### 7.2. Trạng thái xử lý lỗi & UI/UX Refinement Frontend
- **Đã khắc phục & chuẩn hóa (`VERIFIED` qua Biome/TSC/Vite build, Chrome 36/36 responsive & shell, Playwright 20 unit, 16 mocked E2E, và visual-identity login):**
  1. Nested `<Outlet />` trong `courses.tsx` & `courses.$courseId.tsx` thông suốt; dùng `completed_lesson_ids` chuẩn xác; tải tài liệu qua `downloadAuthenticatedDocument`; single-flight `refresh_token` (`authSession.ts`); timer neo `server_now` với zero gọi `/api/v1/adaptive/*`.
  2. Teacher authoring UI (Lesson CRUD/reorder, upload tài liệu, video attach, multi-correct `MULTIPLE_CHOICE`, attach questions) và đồng bộ bộ lọc `AUTH_*` trong `AdminSuite.tsx`.
  3. **Top Navigation & Designer-Led UI/UX Redesign + Scope Cleanup:**
     - **Horizontal Top Navigation Bar (`TopNavbar.tsx` + `_layout.tsx`):** Loại bỏ hoàn toàn App Sidebar cố định bên trái (`AppSidebar.tsx`, `Main.tsx`, `User.tsx`); thay bằng thanh điều hướng ngang trên cùng (`h-14`, `bg-surface` `#FFFFFF`, `0` `[data-sidebar="sidebar"]`) với kiến trúc nhóm mục ưu tiên theo ngữ cảnh & quyền (`USER`: `Tổng quan`, `Khóa học`, `Đánh giá ▾`, `Phân tích` trỏ thẳng `/user/analytics` + `Giảng dạy` nếu có quyền lớp học; `ADMIN`: `Tổng quan`, `Học vụ ▾`, `Trí tuệ & Giám sát ▾`, `Hệ thống ▾`), menu tài khoản hợp nhất (`data-testid="user-menu"`), bộ chọn giao diện (`data-testid="theme-button"`), và menu top-dropdown trên mobile hỗ trợ bàn phím/`Escape`.
     - **Mandated Color System (`index.css` & `Logo.tsx`):** Áp dụng đồng nhất bảng màu quy định (`#167C78` Primary, `#126B67` Hover, `#0F5C59` Active, `#E8F4F2` Soft, `#103B3B` Deep Teal, `#F6F7F4` Canvas, `#FFFFFF` Surface & Top Navbar, `#F0F3F1` Secondary, `#E9EEEB` Muted, `#172B2A`/`#637472`/`#8A9895` Text, `#E1E8E5`/`#CBD6D1` Borders, semantic Success/Warning/Danger/Info).
     - **Goal-Driven Page Layouts (`index.tsx`, `courses*.tsx`, `user.assignments.tsx`, `user.assessments.index.tsx`, `history.tsx`, `analytics.tsx`, `teacher.tsx`, `AdminSuite.tsx`, `settings.tsx`):** Chuẩn hóa độ rộng đọc cho tác vụ tập trung (`max-w-5xl` / `max-w-4xl`), chuyển danh sách bài tập/khóa học sang `ListRow` dễ quét, bổ sung null-guard dữ liệu cho `/analytics`, giữ progressive disclosure `"Chi tiết"` cho `CameraMonitoringBadge.tsx`, và kiểm thử không có thanh điều hướng cạnh tranh.
- **Đã cập nhật & chưa xác minh đầu cuối với backend sống (`UNVERIFIED` live full-stack):** `visual-identity.spec.ts` đã được cập nhật khớp bảng màu mới (`#F6F7F4` / `#FFFFFF`) và `top-navbar` (case màn hình `/login` đã pass với server Vite cục bộ), nhưng các case E2E full-stack cần backend/PostgreSQL/Redis sống và webcam vật lý thật (`monitoring-integration.spec.ts`, `teacher.spec.ts` auth setup, `visual-identity.spec.ts` USER/ADMIN workspace) chưa được chạy trong đợt kiểm chứng UI này.

---

## 8. Database Audit

- **Engine & Session ([session.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/session.py)):** PostgreSQL 16 (production/CI) + `asyncpg`, SQLite `aiosqlite` (unit/API tests). Pool có `POOL_SIZE`, `MAX_OVERFLOW`, `POOL_TIMEOUT`, `POOL_RECYCLE`, `pool_pre_ping=True`, autocommit/rollback rõ ràng trong `get_db()`.
- **Migration History (Alembic):** Chuỗi tuyến tính duy nhất từ `0001_initial_baseline` -> `0010_online_classroom_sessions` (`alembic heads` trả đúng 1 head, `alembic branches` rỗng).
- **Schema Inventory (30 bảng across 6 modules trong `backend/app/models/`):**
  - `auth.py` (5): `users`, `roles`, `permissions`, `user_roles`, `role_permissions`.
  - `course.py` (7): `courses`, `classes`, `enrollments`, `lessons`, `videos`, `documents`, `lesson_progress`.
  - `assessment.py` (7): `questions`, `question_options`, `assessments`, `assessment_questions`, `assessment_attempts`, `attempt_answers`, `assessment_results`.
  - `monitoring.py` (6): `monitoring_sessions`, `observation_signals`, `monitoring_aggregates`, `gemini_analyses`, `monitoring_configurations`, `monitoring_audit_logs`.
  - `teacher.py` (2): `teacher_alerts`, `teacher_interventions`.
  - `classroom.py` (3): `classroom_sessions`, `classroom_participants`, `classroom_chat_messages`.
- **Seed Data ([init_db.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/init_db.py)):** Seed 2 roles (`USER`, `ADMIN`), granular permissions map, tài khoản superuser đầu tiên khi bật `FIRST_SUPERUSER_*`, idempotent qua `ON CONFLICT` / truy vấn kiểm tra tồn tại.
- **Đánh giá schema hiện tại:**
  - `monitoring_audit_logs` lưu cả monitoring & platform security/governance audit logs (`audit_service.py` + `GET /api/v1/admin/audit-logs`).
  - Không có bảng `adaptive_*` nào trong schema DB (`0001`..`0009`); giữ nguyên 27 bảng cốt lõi (LMS + Attention Monitoring + Teacher Alerts/Interventions) để bảo toàn dữ liệu lịch sử mà không cần migration phá hủy.

---

## 9. AI Components Audit (Scope: AI Attention Monitoring Only)

| Chức năng | 1. Có implementation? | 2. Tích hợp Backend? | 3. Tích hợp Frontend? | 4. Dùng dữ liệu thật? | 5. Bản chất kỹ thuật (AI vs Non-AI) | 6. Test xác minh? |
|---|---|---|---|---|---|---|
| **Learning analytics** (`analytics_service.py`) | Có | Có (`/student/analytics`, `/analytics/*`) | Có (`analytics.tsx`, `user.analytics.tsx`) | Có (tính từ DB attempts, results, lessons) | **Non-AI Descriptive LMS Stats** (trung bình, độ chính xác, streak, response time) | Có (`test_analytics.py`) — **VERIFIED** (SQLite) |
| **Phase 08 Adaptive Engine / Knowledge Tracking / Recommendation** | **ĐÃ GỠ BỎ** (`Removed`) | **ĐÃ GỠ BỎ** (`/api/v1/adaptive/*` trả `404`) | **ĐÃ GỠ BỎ** (`AdaptiveGuidance.tsx`, `/user/recommendations` đã xóa) | N/A | Nằm ngoài phạm vi sản phẩm đã chốt | Đã verify negative test `test_removed_adaptive_routes_return_404` — **VERIFIED** |
| **AI Attention Monitoring — Browser Vision Signals** (`mediapipeEngine.ts`, `useCameraMonitoring.ts`) | Có | Có (gửi tới `POST /monitoring/signals/batch`) | Có (`CameraMonitoringBadge.tsx`, runner bài thi) | Có (MediaPipe `FaceLandmarker` WASM + `face_landmarker.task` xử lý frame webcam cục bộ) | **AI Attention Monitoring Layer 1:** Computer Vision model pre-trained của Google MediaPipe (`face_landmarker.task`) chạy client-side; ngưỡng góc đầu/gaze/presence dùng rule | Có (`monitoring-unit.spec.ts` `20 passed` với mock frame/engine; camera thật chưa verify) — **PARTIAL** |
| **AI Attention Monitoring — Anomaly Detection & Aggregation** (`detectors.py`, `aggregator.py`, `monitoring/service.py`) | Có | Có (tích hợp pipeline ingest + Redis lock + DB concurrency) | Có (`MonitoringIntelligencePanel.tsx`) | Có (đọc `observation_signals` & `monitoring_aggregates`) | **AI Attention Monitoring Layer 2 (Deterministic):** Rule đa cửa sổ (`AnomalyAggregator`, tuân thủ quy tắc đạo đức không kết luận gian lận) | Có (`test_monitoring_detectors.py`, `test_monitoring_service.py`, `test_monitoring_resilience.py`, `test_monitoring_api.py`) — **VERIFIED** |
| **AI Attention Monitoring — Gemini Summarizer** (`gemini_client.py`) | Có | Có (async/on-demand trong `monitoring/service.py` + `GET /admin/ai/config`) | Có (`MonitoringIntelligencePanel.tsx` nếu bật Gemini) | Phụ thuộc cấu hình (`GEMINI_ENABLED=false` mặc định) | **AI Attention Monitoring Layer 2 (Optional LLM):** Gemini qua HTTP `urllib` + circuit breaker + schema validator; chỉ nhận telemetry quan sát ẩn danh, tuyệt đối không nhận năng lực/điểm số hay đề xuất bài học | Unit test dùng **mocked HTTP transport** (`test_monitoring_gemini.py`) — **VERIFIED**; live Gemini (`verify_gemini_monitoring.py`) **UNVERIFIED** |
| **Teacher intelligence** (`teacher_service.py`, `teacher_realtime.py`, `teacher_repository.py`) | Có | Có (`/teacher/*` + WS `/teacher/ws/class/{id}`) | Có (`teacher.tsx` cảnh báo + can thiệp + realtime) | Có (truy vấn SQL thật độ chính xác, response time, tiến độ, monitoring signals) | **Non-AI Rule-Based LMS + Monitoring Alerts** (cảnh báo điểm thấp/ngưng học/dấu hiệu mất tập trung, đã bỏ `difficulty_tier`/`pacing_state`/`adaptive_recommendations`) | Có (`test_teacher_intelligence.py`) — **VERIFIED** (backend), UI E2E `teacher.spec.ts` **UNVERIFIED** |

> [!IMPORTANT]
> Không có mô hình ML tự huấn luyện hay tính năng Adaptive Learning / Knowledge Tracing / Learning Recommendation nào còn trong codebase. Toàn bộ AI trong hệ thống chỉ phục vụ **Attention Monitoring** (`MediaPipe FaceLandmarker` client-side + backend deterministic detectors/aggregator + optional anonymized `Gemini` session attention summary mặc định tắt).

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

### 11.1. Lịch sử đối soát số lượng Test (`392` -> `408` -> `336` -> `338`)

| Mốc | Số test collected/passed | Diễn giải chênh lệch chính xác |
|---|---|---|
| **Commit `80d19d7`** | `392` | Baseline audit ban đầu trước đợt hardening recovery |
| **Commit `6af2ed1`** | `408` | Bổ sung `16` net new hardening tests across 10 modules (`test_rate_limit.py`, `test_admin_api.py`, `test_assessment_api.py`, `test_auth_api.py`, `test_course_api.py`, `test_storage.py`, `test_student_learning_experience.py`, `test_teacher_intelligence.py`, `test_redis.py`, `test_adaptive_api.py`) |
| **Scope Refactor (`AI Attention Monitoring Only`)** | `336` | Gỡ bỏ `72` adaptive tests (`test_adaptive_api.py`: `26` cases mở rộng từ `17` hàm; `test_adaptive_engine.py`: `46` cases mở rộng từ `42` hàm) và `test_ai_failure_isolation_graceful_fallback` (`1` test); thêm `test_removed_adaptive_routes_return_404` (`1` test). `408 - 73 + 1 = 336` (`0` skipped, `0` deselected) |
| **Post-Refactor Regression Audit** | `338` | Bổ sung `2` security/IDOR regression tests (`test_teacher_cross_class_intervention_idor_and_monitoring_course_isolation` & `test_self_enrollment_rejected_when_parent_course_is_draft`) |

### 11.2. GitHub Actions Workflows (`.github/workflows/`)
- **[ci.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/ci.yml):** Cấu hình job `quality-gate` chạy trên `ubuntu-latest` cùng `postgres:16-alpine`: `uv lock --check`, `ruff format --check .`, `ruff check .`, `mypy backend/app`, `alembic upgrade head && alembic check`, `pytest -v`, `bun sync:mediapipe`, `biome check`, `tsc`, `playwright unit`, `vite build`, `docker build` (backend & gateway), và `docker compose config`. **Trạng thái CI runtime trên GitHub:** `UNVERIFIED` (chưa có truy cập run logs GitHub Actions từ máy verify).
- **[cd.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/cd.yml):** Cấu hình `publish-images` (GHCR), `deploy-staging` và `deploy-production` gọi SSH `deploy/deploy.sh` + `deploy/smoke-test.sh` + rollback khi lỗi; **trạng thái thực thi remote:** `BLOCKED` do thiếu staging/production environment secrets. Both CI & CD vẫn thiếu automated security scanner (`pip-audit`/`trivy`/`bandit`).

---

## 12. Docker & Deployment Audit

- **Production Images ([docker/Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/Dockerfile), [docker/gateway.Dockerfile](file:///c:/Project/Adaptivelearn-AI/docker/gateway.Dockerfile), [deploy/docker-compose.release.yml](file:///c:/Project/Adaptivelearn-AI/deploy/docker-compose.release.yml)):**
  - `docker/Dockerfile`: Multi-stage build ghim digest SHA256 (`python:3.12-slim-bookworm` + `uv:0.12.22` chạy `uv sync --frozen --no-dev`), non-root `appuser` (UID `10001`), healthcheck `/ready`.
  - `docker/gateway.Dockerfile`: Multi-stage build ghim digest (`oven/bun:1.3.14-alpine` + `caddy:2.10-alpine`), chạy `bun run sync:mediapipe` trước `bun run build`.
  - `deploy/docker-compose.release.yml`: Compose valid (`docker compose -f deploy/docker-compose.release.yml config --quiet` exit `0`); mạng `internal` (`internal: true`) cô lập `postgres`/`redis`/`backend` với `edge`; `backend` bật `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`, gắn `storage_data:/app/storage_data` (bắt buộc để `/ready` báo `storage=ready`); `RATE_LIMIT_TRUSTED_PROXY_IPS` đã bổ sung dải Docker bridge CIDRs (`172.16.0.0/12,10.0.0.0/8,192.168.0.0/16`) để `resolve_client_ip` tin cậy header proxy từ Caddy nội bộ.
- **Live 4-Container Stack Verification (cục bộ qua Docker 29.9.3 tại commit `6af2ed1`):** `VERIFIED` trước đợt refactor — chạy `postgres:16-alpine`, `redis:7-alpine`, `backend` (`APP_ENV=staging`), `gateway` (Caddy `127.0.0.1:18080`), chạy `alembic upgrade head && python3 -m backend.app.initial_data` idempotent `2` lần, xác minh `GET /` (`200`), `GET /health` (`200` + security headers), `GET /ready` (`ready`, `storage=ready`), `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `GET /api/v1/courses`, `POST /api/v1/auth/refresh` (`200`). *(Lượt re-run hậu refactor & REG-01..05 hiện `BLOCKED` do Docker Desktop `manually paused`.)*
- **Backup & Restore Verification:** `deploy/restore.sh` đã bỏ `|| true` và bật `pg_restore -l` + `--exit-on-error`; đã verify dump/restore trực tiếp `pg_dump -F c` + `pg_restore --no-owner --no-privileges --clean --if-exists --exit-on-error` trên `postgres:16-alpine` (`users=4, courses=6, rev=0009_mediapipe_gemini_monitoring`). Remote staging deployment vẫn `BLOCKED` do thiếu host/SSH secrets.

---

## 13. Roadmap Progress - Core LMS & AI Attention Monitoring

| Phase | Name | Status | Evidence |
|---|---|---|---|
| Phase 01 | Project Foundation | `PASS` | `pyproject.toml`, `uv.lock`, `bun.lock`, `ci.yml`, `ruff`/`mypy`/`biome`/`tsc` PASS |
| Phase 02 | Architecture & Core Infrastructure | `PASS` | Modular Monolith, PostgreSQL 16 Alembic (`0001`–`0009`), Lua Redis pool, Local/S3 streaming, không còn `_repo` leak hoặc WS DB hold |
| Phase 03 | Authentication & RBAC | `PASS` | JWT + atomic `consume_token_jti`, Redis rate limit `/auth/*`, 2-role RBAC (`USER`, `ADMIN`) |
| Phase 04 | Course & Learning Management | `PASS` | Nested `/courses/*` `<Outlet />`, streaming download, kiểm tra khóa học `PUBLISHED` khi self-enroll |
| Phase 05 | Assessment System | `PASS` | Q-bank + `MULTIPLE_CHOICE` + `GradingService` + countdown timer `server_now` + double-submit `409` |
| Phase 06 | Student Learning Experience | `PASS` | `completed_lesson_ids`, `COUNT(*)`, `TopNavbar.tsx` không sidebar, đã gỡ `/user/recommendations` |
| Phase 07 | Descriptive Learning Analytics | `PASS` | `AnalyticsService` tính điểm, accuracy, response time, streak (Non-AI LMS stats) |
| Phase 08 | AI Adaptive Learning Engine | `RETIRED / REMOVED` | Đã loại bỏ hoàn toàn ngoài phạm vi; `/api/v1/adaptive/*` trả `404` (`test_removed_adaptive_routes_return_404`) |
| Phase 09 | AI Attention Monitoring | `PARTIAL (Mocked)` | MediaPipe WASM, `detectors.py`, `aggregator.py`, `gemini_client.py` (prompt cấm khuyến nghị học tập); live Gemini & webcam thật là `UNVERIFIED` |
| Phase 10 | Teacher Intelligence | `PARTIAL (WebRTC P2P Local Only)` | Classroom-first redesign (`/teacher`), `classroom_sessions`/`participants`/`chat`, WebRTC Signaling WS `/classrooms/ws/{session_id}`, `341 passed` pytest, Playwright `25` E2E mocked; multi-peer WAN A/V & SFU/TURN `BLOCKED`/`UNVERIFIED` |
| Phase 11 | Production Hardening | `PASS (Cục bộ)` | Rate limiting REST/Auth, `audit_service.py` + `/admin/audit-logs`, `/admin/retention/purge` thủ công (chưa có cron/CI scanner) |
| Phase 12 | Deployment & Release | `PARTIAL / BLOCKED` | `docker build` PASS; live stack re-run hậu refactor `BLOCKED` do Docker Desktop `manually paused`; remote CD `BLOCKED` |

### Phân tích chi tiết từng Phase (Cập nhật Post-Recovery & Scope Refactoring)

#### Phase 01 - Project Foundation
1. **Overall status:** `VERIFIED (Cục bộ)` (`98%`)
2. **Đã hoàn thành:** Monorepo `backend/` + `frontend/` + `deploy/` + `docker/` + `docs/`, `pyproject.toml`, `uv.lock`, `frontend/package.json`, `frontend/bun.lock`, `ruff`, `mypy`, `biome`, `playwright`, `ci.yml`.
3. **Test evidence:** `ruff format --check .` (`125` files), `ruff check .` (`0` errors), `mypy backend/app` (`85` files, `0` issues), `biome check ./` (`94` files, `0` errors), `tsc --noEmit` (`0` errors).
4. **Khoảng trống còn lại:** `uv` CLI không cài trên máy Windows host (nhưng Docker `python:3.12` chạy `uv sync --frozen --no-dev` pass); chưa có remote CI run log.

#### Phase 02 - Architecture & Core Infrastructure
1. **Overall status:** `VERIFIED` (`98%`)
2. **Đã hoàn thành:** Modular Monolith inward-layered architecture; SQLAlchemy 2.0 async pool; Alembic 9 migrations tuyến tính (`0001`..`0009`); Redis pool + `incr_with_expiry` Lua; `LocalStorageService` + `S3StorageService` + `/documents/{document_id}/download`; `RequestID` & `SecurityHeadersMiddleware`; bọc toàn bộ truy cập `_repo` qua method service.
3. **Test evidence:** `test_config*.py`, `test_database.py`, `test_redis.py`, `test_storage.py`, `test_errors.py`, `test_health.py`, `test_readiness_probe.py` pass trong `338 passed`.

#### Phase 03 - Authentication & RBAC
1. **Overall status:** `VERIFIED (Cốt lõi) / PARTIALLY VERIFIED (Self-service ngoài scope)` (`92%`)
2. **Đã hoàn thành:** Argon2, JWT Access + Refresh với atomic `consume_token_jti` (`SET NX EX`) & fail-closed `503`, Redis rate limiting `/auth/*`, 2-role RBAC (`USER`, `ADMIN`) qua `0008`, `GET/PATCH /admin/users`, `GET/PUT /admin/roles*`, frontend single-flight refresh (`authSession.ts`) & `AdminSuite.tsx`.
3. **Test evidence:** `test_auth_*.py`, `test_jwt_service.py`, `test_password_security.py`, `test_rbac.py`, `test_admin_api.py` pass trong `338 passed`; `rbac-roles.spec.ts` (`20` unit) & `auth-refresh.spec.ts` (`16` mocked E2E) pass.

#### Phase 04 - Course & Learning Management
1. **Overall status:** `VERIFIED (SQLite + Mocked E2E)` (`96%`)
2. **Đã hoàn thành:** CRUD khóa học/lớp/bài học/video/tài liệu; `join_code` enrollment; `CourseService` lọc `completed_lesson_ids` theo `PUBLISHED` & tiến độ tuần tự LMS (đã bỏ adaptive prioritization); nested `<Outlet />` trong `courses.tsx` & `courses.$courseId.tsx`; Teacher authoring UI; tải tài liệu có xác thực; tối ưu N+1 `get_student_dashboard_courses`.
3. **Test evidence:** `test_course_models.py`, `test_course_api.py` pass trong `338 passed`; `courses-nested-flow.spec.ts`, `classes-join-flow.spec.ts`, `teacher-authoring-and-timer.spec.ts` pass.

#### Phase 05 - Assessment System
1. **Overall status:** `VERIFIED (SQLite + Mocked E2E)` (`96%`)
2. **Đã hoàn thành:** 7 bảng assessment; Question Bank (`SINGLE_CHOICE`, `MULTIPLE_CHOICE`, `TRUE_FALSE`, `SHORT_ANSWER`, `ESSAY`), immutable question snapshots; `AssessmentService` + `GradingService`; countdown timer neo `server_now`; chống race condition double-submit (`409 Conflict`); multi-correct MCQ & gán câu hỏi trong `teacher.tsx`.
3. **Test evidence:** `test_assessment_models.py`, `test_assessment_api.py`, `test_grading_service.py` pass trong `338 passed`; `teacher-authoring-and-timer.spec.ts` pass (cùng assertion `0` request tới `/api/v1/adaptive/**`).

#### Phase 06 - Student Learning Experience
1. **Overall status:** `VERIFIED (SQLite + Mocked E2E)` (`95%`)
2. **Đã hoàn thành:** `GET /student/dashboard` (`COUNT(*)` chính xác), `/student/history`, `completed_lesson_ids` chuẩn xác; Top Navigation Bar (`TopNavbar.tsx`) không còn App Sidebar và đã loại bỏ `AdaptiveGuidance`, `AdaptiveNextStep`, `/user/recommendations`.
3. **Test evidence:** `test_student_learning_experience.py` pass trong `338 passed`; `top-navigation.spec.ts`, `courses-nested-flow.spec.ts`, `classes-join-flow.spec.ts` pass.

#### Phase 07 - Descriptive Learning Analytics
1. **Overall status:** `VERIFIED` (`95%`)
2. **Đã hoàn thành:** `AnalyticsService` & `AnalyticsRepository` tính toán thống kê mô tả LMS thuần túy (điểm số, độ chính xác, response time, tiến độ hoàn thành, streak, engagement — **không phải AI**); API `/student/analytics`, `/analytics/*`; UI `analytics.tsx` & `user.analytics.tsx` truy cập trực tiếp qua mục `Phân tích` trên `TopNavbar.tsx`.
3. **Test evidence:** `test_analytics.py` pass trong `338 passed`.

#### Phase 08 - AI Adaptive Learning Engine *(Historical / Retired Out of Scope)*
1. **Overall status:** `RETIRED / REMOVED` (Scope Consolidation: AI Attention Monitoring Only)
2. **Completion percentage:** `N/A (Removed)`
3. **Lý do & phạm vi xử lý:** Theo phạm vi sản phẩm đã chốt (hệ thống là Core LMS + AI chỉ thực hiện Attention Monitoring), toàn bộ mã nguồn Adaptive Learning Engine (`adaptive_engine.py`, `adaptive_policy.py`, `adaptive_service.py`, `adaptive_repository.py`, `schemas/adaptive.py`, `endpoints/adaptive.py`, `AdaptiveGuidance.tsx`, `AdaptiveNextStep.tsx`, `user.recommendations.tsx`, `test_adaptive_*.py`, và các field `difficulty_tier`/`pacing_state`/`adaptive_recommendations`) đã được gỡ bỏ sạch khỏi codebase.
4. **Kiểm chứng:** `test_removed_adaptive_routes_return_404` khẳng định `/api/v1/adaptive/*` trả `404`; `teacher-authoring-and-timer.spec.ts` khẳng định `0` request tới `/api/v1/adaptive/**`.
5. **Tác động DB:** Không cần xóa bảng vì hệ thống không có bảng `adaptive_*` nào trong Alembic (`0001`..`0009`).

#### Phase 09 - AI Attention Monitoring
1. **Overall status:** `PARTIALLY VERIFIED`
2. **Completion percentage:** `88%` (duy nhất chức năng AI trong phạm vi sản phẩm)
3. **Những chức năng đã hoàn thành:**
   - Schema & migration `0006` + `0009` (`monitoring_sessions`, `observation_signals`, `monitoring_aggregates`, `gemini_analyses`, `monitoring_configurations`, `monitoring_audit_logs`).
   - Client MediaPipe WASM (`@mediapipe/tasks-vision`, `face_landmarker.task` bundled qua `sync-mediapipe-assets.mjs`, `mediapipeEngine.ts`, `useCameraMonitoring.ts`, `CameraMonitoringBadge.tsx`).
   - Backend `detectors.py` (`AnomalyAggregator` cross-batch), `aggregator.py`, `gemini_client.py` (circuit breaker, schema validator, prompt đạo đức chỉ phân tích Attention Monitoring và cấm đề xuất bài học/độ khó/lộ trình), `monitoring/service.py` (rate limit ingest, concurrency/pooling lock, retention purge, audit logging), WS `/monitoring/ws/{session_id}` với Redis `jti` check.
4. **Phần chưa xác minh:** Live Gemini API (`verify_gemini_monitoring.py` thiếu `GEMINI_API_KEY`) và live webcam browser E2E (`monitoring-integration.spec.ts` trên backend/DB thật).
5. **Test evidence:** `test_monitoring_*.py` pass trong `338 passed` SQLite; `monitoring-unit.spec.ts` pass trong `20 passed`.

#### Phase 10 - Teacher Intelligence
1. **Overall status:** `VERIFIED (Backend) / PARTIALLY VERIFIED (Full-Stack E2E)`
2. **Completion percentage:** `90%`
3. **Những chức năng đã hoàn thành:** `teacher_service.py`, `teacher_realtime.py` (Redis Pub/Sub + WS `/teacher/ws/class/{id}`), endpoint `/teacher/*`; `teacher_repository.py` truy vấn SQL thực (`accuracy_percent`, `average_response_time_seconds`, `active_learning_days_avg`); authoring UI trong `teacher.tsx` (tạo/sắp xếp bài học, upload tài liệu, gắn video, multi-correct MCQ, gán câu hỏi) và `MonitoringIntelligencePanel.tsx`. Đã gỡ bỏ hoàn toàn `difficulty_tier`, `pacing_state`, `adaptive_recommendations` ngoài phạm vi.
4. **Test evidence:** `test_teacher_intelligence.py` pass trong `338 passed`; `teacher-authoring-and-timer.spec.ts` & `classes-join-flow.spec.ts` pass ở mocked Chromium E2E; `teacher.spec.ts` trên backend/DB sống còn `UNVERIFIED`.

#### Phase 11 - Production Hardening
1. **Overall status:** `PARTIALLY VERIFIED`
2. **Completion percentage:** `88%`
3. **Những chức năng đã hoàn thành:** Argon2, JWT `jti` atomic `consume_token_jti` + fail-closed `503`, Redis atomic Lua rate limiting `/auth/*`, `SecurityHeadersMiddleware`, exception shielding, config validation, sensitive log redaction, `audit_service.py` + `GET /admin/audit-logs`, `POST /admin/retention/purge` (thủ công), hardened non-root read-only containers.
4. **Khoảng trống còn lại:** `POST /admin/retention/purge` chưa có cron tự động; CI chưa có security dependency/image scanner.

#### Phase 12 - Deployment & Release
1. **Overall status:** `PARTIALLY VERIFIED (Images & Config Verified; Remote Staging BLOCKED)`
2. **Completion percentage:** `72%`
3. **Những file đã hoàn thiện:** `docker/Dockerfile`, `docker/gateway.Dockerfile`, `docker/entrypoint.sh`, `deploy/docker-compose.release.yml`, `deploy/gateway/Caddyfile`, `deploy/env/release.env.example`, `deploy/{backup,compose,deploy,restore,rollback,smoke-test}.sh`, `.github/workflows/cd.yml`.
4. **Khoảng trống còn lại:** Remote Staging/Production SSH deploy (`cd.yml`) bị `BLOCKED` do thiếu host/secrets; lần re-check container runtime hậu refactor tại máy cục bộ bị gián đoạn do Docker Desktop đang ở trạng thái `manually paused` (dù `docker build` cho cả 2 image vừa pass exit `0`).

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
| **REG-01** | **HIGH** | Teacher UI / Schema (`teacher.tsx`, `teacherService.ts`, `schemas/teacher.py`, `teacher_repository.py`) | `teacher.tsx` gọi `.attempts.length` và `.monitoring_sessions.length` trong khi backend chỉ trả `recent_monitoring_sessions` và thiếu `attempts` (cùng `colSpan={7}` ở bảng 6 cột) -> bổ sung `attempts` ở backend, đồng bộ `recent_monitoring_sessions` + null-guard | `PASS` (`338 passed` pytest + `tsc` + `biome` + `vite build`) |
| **REG-02** | **HIGH** | IDOR (`teacher_service.py`, `teacher_repository.py`) | `create_intervention` không kiểm tra `student_id` đang ghi danh trong `class_id` và cho phép truyền `alert_id` thuộc lớp khác để tự động acknowledge alert trái phép | `PASS` (`test_teacher_cross_class_intervention_idor_and_monitoring_course_isolation`) |
| **REG-03** | **HIGH** | Privacy / Cross-Course Leak (`teacher_repository.py`) | `get_student_detail_for_teacher` query `MonitoringSession` chỉ lọc `student_id`, làm lộ phiên monitoring thuộc khóa học của giảng viên khác -> join `AssessmentAttempt`/`Assessment` lọc `Assessment.course_id == course_id` | `PASS` (`test_teacher_cross_class_intervention_idor_and_monitoring_course_isolation`) |
| **REG-04** | **HIGH** | Enrollment Auth (`course_service.py`) | Self-enrollment chỉ kiểm tra `class_.status == PUBLISHED` mà bỏ qua `course.status`, cho phép học viên tự ghi danh vào khóa học `DRAFT`/`ARCHIVED` -> chặn bằng `COURSE_NOT_PUBLISHED` | `PASS` (`test_self_enrollment_rejected_when_parent_course_is_draft`) |
| **REG-05** | **MEDIUM** | Architecture / Pool (`teacher.py` WS, `teacher_service.py`) | WS `/ws/classes/{class_id}` truy cập trực tiếp `service.repo` và giữ `AsyncSession` suốt vòng đời WS idle -> chuyển sang `service.verify_class_access` + `_open_ws_db_session` giải phóng session trước `accept()` | `PASS` (`test_teacher_websocket_auth_and_handshake`) |

> **Các rủi ro/khoảng trống còn lại:** `POST /api/v1/admin/retention/purge` là thủ công (chưa có cron/scheduler tự động); chưa chạy automated security scanner trong CI (`pip-audit`/`trivy`); `monitoring-integration.spec.ts` / `teacher.spec.ts` / `admin.spec.ts` full-stack live browser, live `GEMINI_API_KEY`, và remote SSH staging deploy là `UNVERIFIED` / `BLOCKED`.

---

## 15. Engineering Contract Compliance

Đánh giá theo [docs/engineering/ENGINEERING.md](file:///c:/Project/Adaptivelearn-AI/docs/engineering/ENGINEERING.md) & [SKILL.md](file:///c:/Project/Adaptivelearn-AI/.agents/skills/project-docs-governance/SKILL.md):

| Quy tắc / Điều khoản | Đánh giá | Bằng chứng thực tế |
|---|---|---|
| **Rule 1 / Sec 2: Dependency Management (`pyproject.toml` + `uv.lock`, `bun.lock`)** | `PASS` (container verified) | Không sửa `pyproject.toml`/`uv.lock`/`package.json`/`bun.lock` sai phạm; `uv sync --frozen --no-dev` PASS bên trong `docker build -f docker/Dockerfile` (`uv` CLI không cài trên Windows host). |
| **Rule 2 / Sec 3: Zero-Hardcoding Invariant** | `PASS` | Dữ liệu Analytics/Teacher/Student tính từ DB thật; API URL & secrets cấu hình qua env; fail-fast placeholder guard `CHANGE_ME` trong `deploy/deploy.sh` & `config.py`. |
| **Rule 3 / Sec 4: CI/CD Quality Gates** | `PARTIAL` | Toàn bộ quality gate cục bộ (`338 passed` SQLite, `ruff`, `mypy`, `biome`, `tsc`, `vite build`, `docker compose config`) PASS; live container re-run hậu refactor bị `BLOCKED` (Docker Desktop `manually paused`); remote GitHub Actions CI run logs `UNVERIFIED`; remote CD `BLOCKED` do thiếu host/secrets; thiếu security scanner tự động. |
| **Rule 4 / Sec 5: Testing Discipline (Mock vs Live rõ ràng)** | `PARTIAL` | Pytest SQLite (`338 passed`) kèm regression tests thật; live `postgres:16-alpine` + `redis:7-alpine` đạt pass tại `6af2ed1` (lượt re-run hậu REG-01..05 `BLOCKED`); Playwright `20` unit + `16` mocked E2E (`page.route`) + `1` visual-identity `/login` pass; full-stack live E2E & Gemini live `UNVERIFIED`. |
| **Rule 5 / Sec 6.1–6.2: Type Annotations & Boundary Hygiene** | `PASS` | `mypy --strict` pass `0` lỗi (`85` source files); đã bọc toàn bộ `_repo` / `service.repo` leak qua method service. |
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

## 17. Verification Status Matrix (Post-Refactor Regression Audit 2026-11-24)

> **Xác nhận phạm vi bắt buộc:** (1) Hệ thống chỉ có đúng **2 role `USER` và `ADMIN`** (`0` role `TEACHER`/`STUDENT`). (2) **AI chỉ phục vụ Attention Monitoring Only** (`0` suy luận năng lực hay tự động kết tội gian lận). (3) **Không còn chức năng Adaptive Learning đang hoạt động** (`/api/v1/adaptive/*` trả `404`, `/user/recommendations` đã xóa).

| # | Hạng mục kiểm chứng | Trạng thái (`PASS` / `FAIL` / `BLOCKED` / `UNVERIFIED`) | Phạm vi & Bằng chứng thực tế |
|---|---|---|---|
| 1 | **Backend SQLite tests & static gates** | `PASS` | `ruff format` (`133` files), `ruff check` (`0` errors), `mypy` (`92` files, `0` issues), `pytest` (`341 passed`, `0` failed, `0` skipped), `13` deps khớp `uv.lock` |
| 2 | **Backend PostgreSQL 16 integration tests** | `BLOCKED` | `alembic heads` (`0010`, `0` branches) `PASS`; các bài test PG16/restore đã chạy tại commit `6af2ed1`, nhưng lượt chạy lại hậu refactor & migration `0010` bị `BLOCKED` do Docker Desktop `manually paused` |
| 3 | **Redis 7 integration tests** | `BLOCKED` | Đã chạy tại commit `6af2ed1`; lượt chạy lại hậu refactor bị `BLOCKED` do Docker Desktop `manually paused` |
| 4 | **Frontend build & Playwright (unit + mocked E2E)** | `PASS` | `biome` (`98` files, `0` errors), `tsc` (`0` errors), `vite build` (`2358 modules`), Playwright unit (`20 passed`), Playwright Chromium mocked E2E (`25 passed` với `page.route()`), `visual-identity.spec.ts` `/login` (`1 passed`) |
| 5 | **Full-stack E2E (Real Backend/DB Browser)** | `UNVERIFIED` | Các spec phụ thuộc backend sống (`monitoring-integration.spec.ts`, `teacher.spec.ts` auth setup, `visual-identity.spec.ts` USER/ADMIN workspace) chưa chạy chống stack Postgres/Redis/Backend sống |
| 6 | **Docker Compose & image/container checks** | `BLOCKED` *(Config `PASS`)* | `docker compose -f docker-compose.yml config --quiet` `PASS`; `docker build` cho `backend` & `gateway` đã pass ở lượt refactor đầu, nhưng `docker build`/live 4-container stack sau sửa lỗi REG-01..05 bị `BLOCKED` do Docker Desktop `manually paused` |
| 7 | **CI remote execution (GitHub Actions)** | `UNVERIFIED` | `ci.yml` hợp lệ; không có quyền/truy cập GitHub Actions remote run logs (`uv` CLI thiếu trên Windows host) |
| 8 | **CD staging deployment** | `BLOCKED` | `cd.yml` gọi `deploy.sh`/`rollback.sh`; chặn bởi **thiếu Staging environment/SSH/GHCR secrets** |
| 9 | **Gemini live integration** | `UNVERIFIED` | Mock HTTP transport + circuit breaker `PASS` (`GEMINI_ENABLED=false`, prompt cấm đề xuất bài học/lộ trình); thiếu `GEMINI_API_KEY` thật |
| 10 | **Webcam / camera E2E** | `UNVERIFIED` | `monitoring-unit.spec.ts` (`20` unit tests) `PASS`; thiếu webcam vật lý trên CI/staging browser |
| 11 | **Automated data retention** | `UNVERIFIED` *(Thủ công `PASS`)* | Endpoint thủ công `POST /api/v1/admin/retention/purge` `PASS` trên SQLite; chưa có scheduler/cron tự động |

---

## 18. Verification Evidence (Thực thi trực tiếp sau lần sửa cuối 2026-11-24)

Tất cả các lệnh dưới đây được thực thi trực tiếp sau các chỉnh sửa cuối cùng (Classroom Redesign & Online Classroom):

```powershell
# 1. Backend quality, Alembic & full tests (.venv Python 3.14.9)
.venv\Scripts\ruff.exe format --check .              # -> exit 0 (133 files already formatted)
.venv\Scripts\ruff.exe check .                       # -> exit 0 (All checks passed!)
.venv\Scripts\mypy.exe backend/app                   # -> exit 0 (Success: no issues found in 92 source files)
.venv\Scripts\alembic.exe heads                      # -> 0010_online_classroom_sessions (head)
.venv\Scripts\alembic.exe branches                   # -> empty (single linear chain)
.venv\Scripts\pytest.exe -q --tb=short               # -> exit 0 (341 passed, 49 warnings in 353.49s, SQLite harness)

# 2. Frontend checks after final edits (Bun 1.4.4)
cd frontend; bunx biome check ./                     # -> exit 0 (Checked 98 files in 321ms, 0 errors, 0 warnings)
cd frontend; bunx tsc -p tsconfig.build.json --noEmit # -> exit 0 (0 errors)
cd frontend; bun run build                           # -> exit 0 (vite v8.3.2, 2358 modules, 4 MediaPipe WASM files synced)
cd frontend; bunx playwright test tests/rbac-roles.spec.ts tests/monitoring-unit.spec.ts --project=unit
                                                     # -> exit 0 (20 passed)
cd frontend; bunx playwright test tests/teacher.spec.ts tests/online-classroom.spec.ts tests/teacher-authoring-and-timer.spec.ts tests/classes-join-flow.spec.ts tests/top-navigation.spec.ts tests/auth-refresh.spec.ts tests/admin.spec.ts tests/courses-nested-flow.spec.ts --project=chromium --no-deps --workers=2
                                                     # -> exit 0 (25 passed (1.2m) with page.route() mocks)
cd frontend; bunx playwright test tests/visual-identity.spec.ts -g "login screen enforces default light identity colors" --project=chromium --no-deps
                                                     # -> exit 0 (1 passed (9.8s))

# 3. Docker Compose & Daemon status check
docker compose -f docker-compose.yml config --quiet  # -> exit 0
docker info --format "{{.ServerVersion}}"            # -> Error response from daemon: Docker Desktop is manually paused
```

---

## 19. Verification Limitations & Unverified / Blocked Boundaries

1. **Docker Desktop Paused (`BLOCKED`):** Daemon Docker trên máy Windows đang ở trạng thái `manually paused`, khiến việc re-build image/khởi chạy cụm container `postgres:16-alpine` + `redis:7-alpine` + `backend` + `gateway` sau sửa lỗi REG-01..05 không thể thực thi.
2. **Full-stack Real Browser E2E (`UNVERIFIED`):** `admin.spec.ts`, `auth-refresh.spec.ts`, `classes-join-flow.spec.ts`, `courses-nested-flow.spec.ts`, `teacher-authoring-and-timer.spec.ts`, `top-navigation.spec.ts` (`16 passed`) dùng `page.route()` mocks; chỉ case `/login` của `visual-identity.spec.ts` (`1 passed`) chạy với dev server thực.
3. **Gemini Live API (`UNVERIFIED`):** Không có `GEMINI_API_KEY` thật; `test_monitoring_gemini.py` dùng mocked HTTP transport và `GEMINI_ENABLED=false` mặc định.
4. **Remote CI & Staging Deployment (`UNVERIFIED` / `BLOCKED`):** Chưa kiểm chứng run logs thực tế trên GitHub Actions (`UNVERIFIED`, riêng `uv` CLI chưa cài trên host Windows); `.github/workflows/cd.yml` deploy staging/production bị `BLOCKED — STAGING ENVIRONMENT/SECRETS UNAVAILABLE`. Toàn bộ thay đổi hiện nằm trên working tree cục bộ (chưa commit/push).
5. **Automated Retention Cron (`UNVERIFIED`):** Endpoint `POST /api/v1/admin/retention/purge` đã verify thủ công trên SQLite, nhưng chưa có cron/scheduler chạy định kỳ tự động.

---

## 20. Final Assessment (Post-Refactor Regression Audit — AI Attention Monitoring Only)

- **Phán quyết kiểm chứng:** **`PASS WITH LIMITATIONS`** *(Mã nguồn Core LMS + AI Attention Monitoring Only + Teacher Classroom-First & Online Classroom Sessions đã pass `341` pytest SQLite, `ruff` (`133` files), `mypy` (`92` files), `alembic head 0010`, `biome` (`98` files), `tsc`, `vite build` (`2358` modules), Playwright `20` unit + `25` mocked Chromium E2E + `1` visual-identity `/login`. Video conferencing multi-peer WAN/production là **`UNVERIFIED` / `BLOCKED`** do chưa có `coturn` STUN/TURN & SFU server (`WEBRTC_P2P_MESH` chỉ phù hợp nhóm nhỏ/mạng cục bộ), Docker Desktop host đang `manually paused`, và full-stack real-browser E2E chưa chạy chống stack sống).*

---

## 21. Teacher Classroom-First Redesign & Online Classroom Entry Point (2026-11-24)

### 21.1. Tóm tắt kiến trúc & phạm vi triển khai (`Within Phase 04 & Phase 10`)
- **Backend (`Endpoints -> Services -> Repositories -> Models`, 2-role `USER` / `ADMIN`):**
  - Migration [0010_online_classroom_sessions.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/migrations/versions/0010_online_classroom_sessions.py) thêm 3 bảng: `classroom_sessions`, `classroom_participants`, `classroom_chat_messages`.
  - [classrooms.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/classrooms.py) (`/api/v1/classrooms/*`): `POST/GET /sessions`, `GET /sessions/by-code/{room_code}`, `GET/PATCH /sessions/{id}`, `POST /lobby`, `POST /start`, `POST /join`, `PATCH /media-state`, `POST /leave`, `POST /end`, `POST /cancel`, `GET/POST /messages`, và kênh signaling WebRTC riêng **`WS /api/v1/classrooms/ws/{session_id}`** (tách biệt hoàn toàn khỏi `/monitoring/ws/*`, giải phóng DB session trước `accept()`).
  - [teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py) & [schemas/teacher.py](file:///c:/Project/Adaptivelearn-AI/backend/app/schemas/teacher.py): bổ sung `description` và `next_or_active_session` (single batch query) vào `TeacherClassItem`.
  - [config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py) & [.env.example](file:///c:/Project/Adaptivelearn-AI/.env.example): thêm cấu hình env `WEBRTC_ICE_SERVERS` (Zero-Hardcoding).
  - [middleware.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/middleware.py) & [Caddyfile](file:///c:/Project/Adaptivelearn-AI/deploy/gateway/Caddyfile): cập nhật `Permissions-Policy` thành `camera=(self), microphone=(self), display-capture=(self), geolocation=()`.
- **Frontend:**
  - [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx) & [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx): chuyển sang hướng **Classroom-first, Teaching-first, Monitoring-second** (`Lớp học của tôi`, tạo phòng / lên lịch / sửa / hủy / lịch sử phòng học, danh sách lớp với mã lớp & buổi học sắp tới, đẩy Monitoring/Analytics/Roster/Alerts/Interventions vào các tab phụ).
  - [classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx) & [useClassroomWebRTC.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useClassroomWebRTC.ts): trải nghiệm Lobby (`getUserMedia` device preview thật), Active Meeting (Video Grid, bật/tắt Mic/Cam thật, `getDisplayMedia` chia sẻ màn hình, Chat lưu DB, danh sách thành viên, phân quyền Teacher End Meeting vs Student Leave), Ended Summary.
  - [courses.$courseId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.$courseId.tsx) & [index.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/index.tsx): lối vào `Vào phòng học` cho học viên đã ghi danh.
  - [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx): nâng breakpoint menu desktop sang `lg:` (`1024px+`) để loại bỏ tràn ngang `814px` trên tablet `768px`.

### 21.2. Dependency & Hạ tầng WebRTC (Đánh giá trung thực)
- **Dependency thay đổi:** **Không thêm package nào** (`pyproject.toml`, `uv.lock`, `frontend/package.json`, `frontend/bun.lock` giữ nguyên 100%).
- **Blocker / Thiếu hụt hạ tầng media thực tế:**
  1. **Chưa có STUN/TURN server (`coturn`)** trong `docker-compose.yml` / `deploy/docker-compose.release.yml` (`WEBRTC_ICE_SERVERS` mặc định `[]`) → kết nối WebRTC xuyên NAT/WAN qua Internet **BLOCKED** nếu không cấu hình STUN/TURN ngoài.
  2. **Chưa có SFU server (`LiveKit` / `mediasoup`)** → chế độ `WEBRTC_P2P_MESH` chỉ phù hợp nhóm nhỏ (khuyến nghị `≤ 6` người), chưa hỗ trợ lớp đông hoặc ghi hình server.
  3. **Mức xác minh thực tế:**
     - `VERIFIED (SQLite / Local)`: Room CRUD, RBAC/IDOR (`Teacher` vs `Enrolled Student` vs `Outsider`), Lobby/Start/Join/MediaPolicy/Chat/End lifecycle, WebSocket signaling relay (`test_classroom_sessions.py`, `341 passed`), Migration `0010` upgrade/downgrade, Biome (`98` files), `tsc`, `vite build` (`2358` modules), Playwright mocked E2E (`teacher.spec.ts` + `online-classroom.spec.ts` trong `25 passed`).
     - `UNVERIFIED`: Truyền tải audio/video/screen-share hai chiều qua WebRTC giữa 2 trình duyệt/thiết bị thực có phần cứng thật và trên PostgreSQL 16/Redis 7 sống (`Docker Desktop is manually paused`).

### 21.3. File thay đổi & thêm mới (`git status --short`)
- **Modified:** `.env.example`, `backend/app/api/deps.py`, `backend/app/api/v1/router.py`, `backend/app/core/config.py`, `backend/app/core/middleware.py`, `backend/app/models/__init__.py`, `backend/app/repositories/__init__.py`, `backend/app/repositories/teacher_repository.py`, `backend/app/schemas/teacher.py`, `backend/app/services/__init__.py`, `deploy/gateway/Caddyfile`, `docs/PROJECT_STATUS.md`, `frontend/src/client/teacherService.ts`, `frontend/src/components/Navigation/TopNavbar.tsx`, `frontend/src/routeTree.gen.ts`, `frontend/src/routes/_layout/courses.$courseId.tsx`, `frontend/src/routes/_layout/index.tsx`, `frontend/src/routes/_layout/teacher.tsx`, `frontend/tests/teacher.spec.ts`.
- **Added:** `backend/app/models/classroom.py`, `backend/app/db/migrations/versions/0010_online_classroom_sessions.py`, `backend/app/db/migrations/versions/0011_classroom_background_monitoring.py`, `backend/app/schemas/classroom.py`, `backend/app/repositories/classroom_repository.py`, `backend/app/services/classroom_realtime.py`, `backend/app/services/classroom_service.py`, `backend/app/api/v1/endpoints/classrooms.py`, `backend/tests/test_classroom_sessions.py`, `backend/tests/test_classroom_monitoring_lifecycle.py`, `frontend/public/assets/images/favicon.svg`, `frontend/src/client/classroomService.ts`, `frontend/src/hooks/useClassroomWebRTC.ts`, `frontend/src/components/Teacher/OnlineClassroomHub.tsx`, `frontend/src/routes/_layout/classroom.$sessionId.tsx`, `frontend/tests/online-classroom.spec.ts`.

---

## 22. Brand Identity Redesign, Minimal Teacher UI & Classroom Background AI Monitoring Integration (2026-11-24)

### 22.1. Tổng quan thay đổi sau lần cập nhật gần nhất
1. **Nhận diện thương hiệu riêng (Brand-first, Zero FastAPI/Teal legacy):**
   - Thiết kế logo hình học phẳng riêng cho AdaptiveLearn AI ([Logo.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Common/Logo.tsx)) và [favicon.svg](file:///c:/Project/Adaptivelearn-AI/frontend/public/assets/images/favicon.svg); loại bỏ tham chiếu `/vite.svg` và tiêu đề cũ chứa `"Học tập Thích ứng"` khỏi [frontend/index.html](file:///c:/Project/Adaptivelearn-AI/frontend/index.html).
   - Chuyển đổi toàn bộ design tokens ([index.css](file:///c:/Project/Adaptivelearn-AI/frontend/src/index.css)), màn hình đăng nhập ([AuthLayout.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Common/AuthLayout.tsx)) và video placeholder sang bảng màu chính **Navy `#172554` / Blue `#2563EB` / Sky `#38BDF8` / Light Neutral `#F8FAFC`** (giữ tương phản Light/Dark sạch, không lạm dụng gradient).
2. **Đơn giản hóa giao diện Teacher (`/teacher` — Classroom-first & Minimal UI):**
   - Header giữ gọn tiêu đề `"Lớp học của tôi"`, mô tả ngắn và đúng **2 hành động chính**: `Tạo phòng học` & `Tạo lớp học`.
   - Loại bỏ toàn bộ các tab giám sát/cảnh báo/phân tích rời rạc (`overview`, `analytics`, `monitoring`, `alerts`, `interventions`), dải KPI và nút quét thủ công khỏi `/teacher` ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx)); giữ lại các luồng cốt lõi (`Phòng học & Lớp học`, `Danh sách học viên`, `Khóa học & Nội dung`, `Ngân hàng Câu hỏi`).
3. **Tích hợp AI Attention Monitoring chạy nền theo vòng đời Online Classroom:**
   - **Database & Migration:** [0011_classroom_background_monitoring.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/migrations/versions/0011_classroom_background_monitoring.py) (`alembic head`) bổ sung `classroom_session_id` (FK -> `classroom_sessions.id CASCADE`) trên `monitoring_sessions` kèm index `(classroom_session_id, student_id, status)` và cho phép `attempt_id` nullable trên `monitoring_sessions`, `observation_signals`, `monitoring_aggregates` (tương thích SQLite & PostgreSQL qua `batch_alter_table`, bảo toàn nguyên vẹn luồng giám sát bài thi theo `attempt_id`).
   - **Backend Lifecycle & Idempotency:** [MonitoringSessionCreate](file:///c:/Project/Adaptivelearn-AI/backend/app/schemas/monitoring.py#L38) xác thực XOR (`attempt_id` hoặc `classroom_session_id`). Khi học viên tham gia phòng `LIVE` ([ClassroomService.join_session](file:///c:/Project/Adaptivelearn-AI/backend/app/services/classroom_service.py)), backend tự động khởi tạo/gắn tối đa **1 phiên `MonitoringSession` đang hoạt động** cho mỗi cặp `(classroom_session_id, student_id)` (chống trùng lặp); khi học viên rời phòng (`leave_session`) hoặc giảng viên kết thúc phòng (`end_session`/`cancel_session`), backend dừng sạch các phiên giám sát mở và lưu `MonitoringAggregate` cuối cùng.
   - **Contextual Alerts & Real-time Notification:** Khi `MonitoringService.ingest_batch` nhận tín hiệu bất thường vượt ngưỡng cho phòng học trực tuyến, hệ thống gộp/chống spam qua `TeacherRepository.create_or_coalesce_alert` (`TEACHER_ALERT_DEDUP_WINDOW_MINUTES`) và đẩy sự kiện `classroom_attention_notice` qua `ClassroomRealtimeManager.send_to_user` **chỉ tới host** (ngôn từ quan sát trung lập, không kết luận gian lận).
   - **In-room UX ([classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx), [useCameraMonitoring.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts), [useClassroomWebRTC.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useClassroomWebRTC.ts)):** Chỉ thị trạng thái trung thực (`"AI đang hoạt động"` | `"AI tạm gián đoạn"` | `"AI không khả dụng"`), thông báo minh bạch quyền riêng tư cho học viên, panel thông báo ngữ cảnh không che video cho host (kèm nút `"Đã xem"` / `"Đóng"`), và tóm tắt trung lập sau khi kết thúc buổi học.

### 22.2. Mức độ xác minh & Hạn chế thực tế
- **`VERIFIED` (Local / SQLite / Chromium Mocked E2E):**
  - Backend: `ruff format --check backend` (`133` files), `ruff check backend` (`0` errors), `mypy backend/app` (`93` files, `0` issues), Alembic `0011_classroom_bg_monitoring` upgrade/downgrade/upgrade roundtrip trên SQLite, `test_classroom_monitoring_lifecycle.py` (`3 passed`), và full `pytest -q --tb=short` (`344 passed`).
  - Frontend: `biome check ./` (`99` files, `0` errors), `tsc -p tsconfig.build.json --noEmit` (`0` errors), `vite build` (`2358 modules`), Playwright `20` unit tests (`mediapipeEngine` + `rbac-roles`) + `26` mocked Chromium E2E tests (`online-classroom`, `teacher`, `top-navigation`, `teacher-authoring-and-timer`, `visual-identity /login`, `admin`, `auth-refresh`, `classes-join-flow`, `courses-nested-flow`), `docker compose config --quiet`.
- **`UNVERIFIED` / `BLOCKED`:**
  - Truyền tải media WebRTC A/V nhiều peer thực tế qua Internet (`UNVERIFIED` — thiếu phần cứng webcam/mic kép và `coturn` STUN/TURN + SFU server).
  - Full-stack real browser E2E chống stack PostgreSQL 16 + Redis 7 sống sau đợt thay đổi này (`UNVERIFIED` — chưa khởi chạy full 4-container release stack).
  - Live Google Gemini API (`UNVERIFIED` — mặc định `GEMINI_ENABLED=false`, thiếu `GEMINI_API_KEY` thật).
  - Staging CD deploy `.github/workflows/cd.yml` (`BLOCKED` — thiếu staging SSH/secrets).

---

## 23. Information Architecture, Navigation Contract & UX Refinement (2026-11-24)

### 23.1. Chuẩn hóa Điều hướng, Luồng Trang & Button Governance
1. **Global Top Navigation & Account Menu ([TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx)):**
   - Chuẩn hóa dropdown `Đánh giá` cho `USER`: `Bài tập` (`/user/assignments`), `Bài kiểm tra` (`/user/assessments`), `Kết quả` (`/history`).
   - Tách rõ Account Menu cho mọi tài khoản: `Hồ sơ cá nhân` (`/user/profile`), `Cài đặt` (`/settings`), switcher `Bảng điều khiển Quản trị` / `Không gian Học tập` (chỉ `ADMIN`), và `Đăng xuất` (`/login`).
2. **Student Dashboard ([index.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/index.tsx)):**
   - Nút `Học tiếp` ưu tiên `next_lesson_id ?? last_accessed_lesson_id` theo hợp đồng tiến độ từ backend (`StudentEnrolledCourseItem`).
   - Bổ sung mục gọn `Kết quả gần đây` hiển thị `dashboard.recent_assessments` dẫn tới `/assessments/$assessmentId/result/$attemptId` (hoặc tiếp tục làm bài nếu `IN_PROGRESS`) và `/history`.
3. **Teacher Class Creation & Class Detail ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx)):**
   - Giữ gọn header `/teacher` (`Lớp học của tôi`) với đúng 2 nút: `Tạo phòng học` và `Tạo lớp học`.
   - Sau khi `Tạo lớp học` thành công hoặc khi nhấn `Quản lý lớp` trên card lớp học, giao diện mở panel **Chi tiết lớp học (`teacher-class-detail`)** với đầy đủ: thông tin lớp, mã lớp sao chép được, khóa học liên kết, xem trước danh sách học viên, danh sách buổi học trực tuyến của lớp, nút `Tạo buổi học`, `Lên lịch buổi học`, `Tham gia phòng học` (khi `LIVE`/`LOBBY`), và nút `Quay lại`.
4. **Admin Governance & Destructive Confirmation ([AdminSuite.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSuite.tsx)):**
   - Gỡ bỏ các liên kết cũ trỏ về `/teacher` tại `/admin/analytics` và `/admin/monitoring`; thay bằng bảng tổng hợp lớp học thực (`TeacherService.getClasses`) liên kết `/admin/classes` và thông tin nguyên tắc giám sát nền liên kết `/admin/ai-configuration` (không có màn hình theo dõi webcam tập trung).
   - Bổ sung hộp thoại xác nhận bắt buộc (`Xác nhận Dọn dẹp Dữ liệu Lưu trữ`) trước khi nút `Thực thi Dọn dẹp Lưu trữ` tại `/admin/audit-logs` gọi `POST /api/v1/admin/retention/purge`.
5. **Tài liệu IA chính thức:** [INFORMATION_ARCHITECTURE.md](file:///c:/Project/Adaptivelearn-AI/docs/product/INFORMATION_ARCHITECTURE.md) (Navigation Matrix, Page Specification, Button Inventory, Mermaid Route Flows, Implementation Status Ledger).

### 23.2. Kết quả kiểm chứng sau hoàn thiện IA & UX (`2026-11-24`)
- **`VERIFIED`:**
  - Frontend static & build: `biome check` (`99` files, `0` errors), `tsc -p tsconfig.build.json --noEmit` (`0` errors), `vite build` (`2358` modules), `docker compose -f docker-compose.yml config --quiet` (`exit 0`).
  - Playwright Unit (`--project=unit`): `20 passed` (`monitoring-unit.spec.ts`, `rbac-roles.spec.ts`).
  - Playwright Chromium Mocked E2E (`8` specs): `28 passed` (`admin`, `auth-refresh`, `classes-join-flow`, `courses-nested-flow`, `online-classroom`, `teacher`, `teacher-authoring-and-timer`, `top-navigation`) + `visual-identity.spec.ts -g "login screen"` (`1 passed`).
- **`UNVERIFIED` / `BLOCKED`:**
  - 2 test case trong `visual-identity.spec.ts` (`USER workspace` và `ADMIN workspace` đăng nhập trực tiếp vào backend thật) timeout 15s tại `/login` do chưa khởi chạy backend stack sống; các luồng đầy đủ với PostgreSQL/Redis thực, WebRTC multi-peer WAN, Gemini Live API và CD staging vẫn giữ nguyên trạng thái `UNVERIFIED`/`BLOCKED` như Mục 22.2.

---

## 24. Sửa lỗi Luồng Tạo & Quản lý Nhiều Khóa học cho Giảng viên (2026-11-24)

### 24.1. Nguyên nhân gốc & Chỉnh sửa đã triển khai
1. **Nguyên nhân khiến giáo viên bị kẹt sau khi tạo khóa học đầu tiên:**
   - Trong [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), khi giáo viên chưa có lớp nào (`classList.length === 0`), component `return` sớm màn hình `teacher-empty-classes` và ẩn toàn bộ tab `Khóa học & Nội dung`; sau khi lưu khóa học qua modal, modal tự đóng lại mà không có danh sách khóa học, không có điều hướng sau tạo, và cũng không có luồng quay lại/chỉnh sửa metadata từng khóa học.
   - `GET /api/v1/courses` chưa hỗ trợ tham số `mine_only` cho phép giảng viên tải đầy đủ tất cả khóa học thuộc quyền sở hữu của mình (cả `DRAFT` lẫn `PUBLISHED`) mà không bị lẫn hoặc bị che bởi các khóa học đã xuất bản của người khác qua giới hạn `page_size=50`.
2. **Backend ([courses.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/courses.py), [course_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/course_service.py)):**
   - Thêm query param tùy chọn `mine_only: bool = False` trên `GET /api/v1/courses` để trả chính xác danh sách khóa học do `current_user.id` tạo (giữ nguyên 2-role `USER`/`ADMIN` và kiểm soát quyền sở hữu `assert_course_ownership` — `403 COURSE_ACCESS_DENIED`).
3. **Frontend ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx)):**
   - Giữ hệ thống tab Teacher Workspace (`Phòng học & Lớp học`, `Khóa học & Nội dung`, ...) luôn truy cập được ngay cả khi giáo viên chưa có lớp (`teacher-empty-classes` đặt trong tab `classroom`).
   - Chuẩn hóa luồng 4 màn hình con trong `Khóa học & Nội dung`: **Danh sách** (`list` kèm tìm kiếm, lọc trạng thái, phân trang được bảo toàn khi quay lại và nút `Quay lại Teacher Workspace`), **Tạo mới** (`create` kèm breadcrumb, nút `Quay lại danh sách khóa học`, và thẻ thành công `course-create-success` cung cấp đầy đủ 3 lựa chọn `Tiếp tục quản lý khóa học`, `Tạo khóa học khác` reset sạch form, `Quay lại danh sách khóa học`), **Chi tiết & Biên soạn bài học** (`detail` kèm `Quay lại danh sách khóa học` & `Chỉnh sửa khóa học`), và **Chỉnh sửa thông tin khóa học** (`edit` với `Quay lại chi tiết khóa học` & `Quay lại danh sách khóa học`), đồng bộ query `?tab=courses` khi F5 reload.

### 24.2. Kết quả kiểm chứng sau sửa lỗi (`2026-11-24`)
- **`VERIFIED`:**
  - Backend: `ruff format --check backend` (`133` files), `ruff check backend` (`0` errors), `mypy backend/app` (`93` files, `0` issues), `pytest -q --tb=short` -> **`345 passed`** (bao gồm test mới `test_teacher_multi_course_creation_isolation_and_mine_only_listing` trong [test_course_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_course_api.py)).
  - Frontend: `biome check` (`99` files, `0` errors), `tsc -p tsconfig.build.json --noEmit` (`0` errors), `vite build` (`2358` modules, `920ms`).
  - Playwright Unit (`--project=unit`): **`20 passed`**; Playwright Chromium Mocked E2E (`8` specs, bao gồm kịch bản multi-course + preserved filter + edit + cross-user isolation trong [teacher.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/teacher.spec.ts)): **`29 passed`**; `visual-identity.spec.ts -g "login screen"`: **`1 passed`**.
- **`UNVERIFIED` / `BLOCKED`:** Giữ nguyên phạm vi chưa chạy chống backend stack PostgreSQL/Redis sống hoặc dịch vụ ngoài như Mục 22.2 & 23.2.

---

## 25. Thiết kế lại Giao diện Trang Đăng nhập (Centered LMS Authentication UI — 2026-11-25)

### 25.1. Tổng quan thay đổi (`Phase 03 — Authentication & RBAC UI/UX`)
- **Chuyển từ Split-Screen sang Centered LMS Authentication ([AuthLayout.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Common/AuthLayout.tsx)):**
  - Loại bỏ bố cục chia đôi màn hình (`lg:grid-cols-2`); sử dụng lưới `grid-rows-[minmax(3.5rem,1fr)_auto_minmax(3.5rem,1fr)]` giúp cụm Logo + Login Card nằm chính giữa viewport theo cả chiều ngang và chiều dọc, không bị dịch chuyển bởi Footer.
  - Bổ sung nền gradient trắng-xanh dịu nhẹ (`#F8FAFC` -> `#EAF2FF` ở chế độ sáng; nền navy tối ở Dark Mode), lưới chấm radial có mask vùng trung tâm và các họa tiết SVG hình học giáo dục (`aria-hidden="true"`, opacity thấp, ẩn trên màn hình nhỏ) để giữ sự tập trung cho biểu mẫu.
  - Hiển thị [Logo.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Common/Logo.tsx) (`size="lg"`, giữ nguyên biểu tượng sách & wordmark hiện có) kèm tagline `"Nền tảng học tập trực tuyến thông minh"` căn giữa phía trên Login Card (`max-w-[440px]`, `rounded-[18px]`, `bg-card`, `border`, shadow nhẹ).
  - Cập nhật [Footer.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Common/Footer.tsx) với `variant="auth"` đặt ở đáy màn hình bên ngoài card, hiển thị `AdaptiveLearn AI`, năm hiện tại (`© YYYY`) và thông điệp `"Học tập trực tuyến an toàn và tôn trọng quyền riêng tư"` (giữ nguyên `variant="default"` cho `_layout.tsx`).
- **Chuẩn hóa Form Đăng nhập & Đăng ký ([login.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/login.tsx), [signup.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/signup.tsx), [password-input.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/ui/password-input.tsx), [loading-button.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/ui/loading-button.tsx)):**
  - Header card mới: `"Chào mừng trở lại!"` + `"Đăng nhập để tiếp tục hành trình học tập của bạn."`.
  - Ô nhập cao `48px` (`h-12`), bo góc `rounded-xl`, icon `Mail` / `Lock` / `User`, focus ring màu Primary (`#2563EB`), nút hiện/ẩn mật khẩu giữ nguyên khả năng truy cập (`aria-label`), link `"Quên mật khẩu?"` (`/recover-password`), nút `"Đăng nhập"` full-width `h-12`, và footer card `"Chưa có tài khoản? Đăng ký ngay"` (`/signup`).

### 25.2. Chức năng giữ nguyên
- Giữ nguyên toàn bộ luồng xác thực JWT (`useAuth.ts`, `authSession.ts`, `/api/v1/auth/login`, `/api/v1/auth/refresh`, `/api/v1/auth/me`), RBAC 2 role (`USER`, `ADMIN`), kiểm tra hợp lệ Zod/React Hook Form, toast lỗi từ API, và điều hướng `/signup`, `/recover-password`, `/forgot-password`, `/reset-password`.
- Không thêm role `TEACHER`/`STUDENT`, không thêm tab chọn vai trò, không thêm checkbox/OAuth giả lập chưa có backend, không thay đổi API backend hoặc dependency (`package.json` / `bun.lock` / `pyproject.toml`).

### 25.3. File đã thay đổi & thêm mới
- **Modified:** `frontend/src/components/Common/AuthLayout.tsx`, `frontend/src/components/Common/Footer.tsx`, `frontend/src/components/Common/Logo.tsx`, `frontend/src/components/ui/loading-button.tsx`, `frontend/src/components/ui/password-input.tsx`, `frontend/src/routes/login.tsx`, `frontend/src/routes/signup.tsx`, `frontend/tests/visual-identity.spec.ts`, `docs/PROJECT_STATUS.md`.
- **Added:** `frontend/tests/login-redesign.spec.ts`.

### 25.4. Kiểm thử đã chạy & Kết quả thực tế (`2026-11-25`)
- **`VERIFIED` (Static checks & Production build):**
  - `bunx biome check ./` → **PASS** (`Checked 100 files`, `0` errors, `0` warnings).
  - `bunx tsc -p tsconfig.build.json --noEmit` → **PASS** (`0` errors).
  - `bun run build` (`sync-mediapipe-assets` + `tsc` + `vite build`) → **PASS** (`2358` modules, `2.18s`).
- **`VERIFIED` (Playwright Unit & Chromium Mocked E2E):**
  - `bunx playwright test tests/rbac-roles.spec.ts tests/monitoring-unit.spec.ts --project=unit` → **20 passed (1.8s)**.
  - `bunx playwright test tests/login-redesign.spec.ts tests/auth-refresh.spec.ts --project=chromium --no-deps --workers=2` → **7 passed (12.1s)** (kiểm tra card căn giữa viewport desktop `1440x900`, độ rộng `420–460px`, responsive `1440x900` / `768x1024` / `375x812` không tràn ngang, chiều cao input `>= 48px`, toggle hiện/ẩn mật khẩu, validation email/mật khẩu, login thất bại `401` & login thành công mocked `200`, điều hướng `/recover-password` và `/signup`, cùng single-flight refresh token).
  - `bunx playwright test tests/visual-identity.spec.ts -g "login screen enforces default light identity colors" --project=chromium --no-deps` → **1 passed (3.2s)**.
- **Hạn chế / Phần chưa chạy (`UNVERIFIED`):**
  - Bộ test Playwright E2E phụ thuộc backend/PostgreSQL/Redis sống (`tests/login.spec.ts`, `tests/sign-up.spec.ts`, `tests/reset-password.spec.ts` cần mailpit/backend sống, và các case USER/ADMIN workspace của `tests/visual-identity.spec.ts`) chưa được chạy đối chứng với backend stack đang chạy.
  - Chưa có trang chính sách quyền riêng tư chuyên biệt trong dự án nên footer không gắn link chết.

---

## 26. Thiết kế lại Trang Khóa học & Lớp học (Modern LMS Course & Class Experience — 2026-11-25)

### 26.1. Tổng quan thay đổi (`Phase 04 & Phase 06 — Course & Student Learning Experience`)
- **Trang `Khóa học & Lớp học` ([courses.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.tsx), dùng chung cho `/courses` và `/user/courses`):**
  - Chuẩn hóa `PageHeader` (`hideBorder`) với tiêu đề `"Khóa học & Lớp học"`, mô tả `"Khám phá khóa học, tham gia lớp học và tiếp tục hành trình học tập."`, ô tìm kiếm có nút xóa nhanh và nút `"Tham gia bằng mã lớp"`; chuyển 3 tab (`Lớp đã tham gia`, `Lớp học đang mở`, `Danh mục khóa học`) sang **Underline LMS Tab Bar** không khung xám bao ngoài (gạch chân `#2563EB`, badge số đếm từ dữ liệu thực).
  - **Adaptive Layout theo trạng thái enrollment thực tế (không phải Adaptive Learning):**
    - Khi người dùng chưa tham gia lớp nào (`enrolledCourses.length === 0` và không tìm kiếm), hiển thị banner nhỏ gọn (`CompactNoEnrollmentBanner`, thay cho khung trống lớn cũ) kèm hai khu vực khám phá nổi bật ngay bên dưới: **Lớp học đang mở** và **Danh mục khóa học** (hiển thị từ dữ liệu API thật, hỗ trợ đầy đủ Loading/Error/Empty).
    - Khi người dùng đã tham gia lớp, ưu tiên hiển thị lưới **Course Cards** (`3` cột desktop, `2` cột tablet, `1` cột mobile).
  - Bổ sung xử lý lỗi API (`ErrorStateCard` với nút `"Thử lại"` gọi `refetch`) và skeleton dạng lưới (`CardGridSkeleton`) cho cả 3 tab.
  - Cải thiện modal `"Tham gia lớp học"` bằng mã UUID (`<form>` hỗ trợ Enter, kiểm tra định dạng UUID nội tuyến, loading state `"Đang tham gia..."`, giữ nguyên `POST /api/v1/classes/{id}/enrollments`).
- **Thẻ Khóa học & Lớp học ([CourseDiscoveryCards.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Courses/CourseDiscoveryCards.tsx)):**
  - `CourseCoverBanner`: Ảnh bìa SVG/gradient hình học đồng bộ bảng màu AdaptiveLearn AI (`#172554` / `#2563EB` / `#0284C7`), không dùng ảnh ngẫu nhiên ngoài hệ thống.
  - `EnrolledCourseCard`: Hiển thị bìa khóa học, tên lớp, trạng thái (`Đang học` / `Hoàn thành`), tiêu đề, mô tả (nếu có), giảng viên (`teacher_name`, chỉ hiển thị khi API trả về), thanh tiến độ `<MasteryIndicator>` với dữ liệu thật (`progress_percentage`, `${completed_lessons}/${total_lessons} bài`) và nút `"Vào học ngay"`.
  - `OpenClassCard`: Hiển thị tên lớp, khóa học liên kết (`course_title`), trạng thái (`Đang mở` / `Đã tham gia`), mô tả lớp (nếu có), giảng viên (nếu có), `student_count` học viên, link `"Xem chi tiết"` và nút `"Tham gia lớp học"` / `"Vào học ngay"`.
  - `CatalogCourseCard`: Hiển thị bìa khóa học, `<StatusBadge status={course.status} />`, huy hiệu `"Đã tham gia"` nếu đã ghi danh, tiêu đề, mô tả (nếu có) và nút `"Xem chi tiết"` / `"Vào học ngay"` (không tạo category giả).

- **Đồng bộ Underline LMS Tabs trên các trang có `TabsList` ([tabs.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/ui/tabs.tsx), [history.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/history.tsx), [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [analytics.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/analytics.tsx), [settings.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/settings.tsx)):**
  - Bổ sung `variant="underline"` (qua `TabsVariantContext` với thanh gạch chân `after:` `#2563EB`) vào `TabsList`/`TabsTrigger` và gỡ khung hộp xám bao ngoài thanh tab ở toàn bộ 5 trang (`courses`, `history`, `teacher`, `analytics`, `settings`).

### 26.2. Component tái sử dụng & Chức năng giữ nguyên
- **Tái sử dụng:** `PageHeader`, `SectionHeader`, `MasteryIndicator`, `StatusBadge`, `EmptyStateCard`, `ErrorStateCard` từ `AdaptivePrimitives.tsx`; `Card`, `Tabs`, `Dialog`, `Button`, `Badge`, `Input`, `Label`, `Skeleton`; các service hiện có (`StudentService.listStudentCoursesApiV1StudentCoursesGet`, `TeacherService.listAvailableClasses`, `CoursesService.listCoursesApiV1CoursesGet`, `ClassesService.enrollStudentApiV1ClassesClassIdEnrollmentsPost`).
- **Giữ nguyên:** TopNavbar toàn cục, nested routing `/courses/$courseId` và `/courses/$courseId/lessons/$lessonId`, luồng enrollment & RBAC 2 role (`USER`/`ADMIN`), không thay đổi backend API hay lockfile.

### 26.3. File đã chỉnh sửa & thêm mới
- **Added:** `frontend/src/components/Courses/CourseDiscoveryCards.tsx`, `frontend/tests/courses-redesign.spec.ts`.
- **Modified:** `frontend/src/components/DesignSystem/AdaptivePrimitives.tsx`, `frontend/src/components/ui/tabs.tsx`, `frontend/src/routes/_layout/courses.tsx`, `frontend/src/routes/_layout/history.tsx`, `frontend/src/routes/_layout/teacher.tsx`, `frontend/src/routes/_layout/analytics.tsx`, `frontend/src/routes/_layout/settings.tsx`, `docs/PROJECT_STATUS.md`.

### 26.4. Kiểm thử đã chạy & Kết quả thực tế (`2026-11-25`)
- **`VERIFIED` (Static checks & Production build):**
  - `bunx biome check ./` → **PASS** (`Checked 102 files`, `0` errors, `0` warnings).
  - `bunx tsc -p tsconfig.build.json --noEmit` → **PASS** (`0` errors).
  - `bun run build` (`sync-mediapipe-assets` + `tsc` + `vite build`) → **PASS** (`2359` modules, `1.27s`).
- **`VERIFIED` (Playwright Unit & Chromium Mocked E2E):**
  - `bunx playwright test tests/rbac-roles.spec.ts tests/monitoring-unit.spec.ts --project=unit` → **20 passed (1.4s)**.
  - `bunx playwright test tests/courses-nested-flow.spec.ts tests/classes-join-flow.spec.ts tests/courses-redesign.spec.ts tests/teacher.spec.ts tests/teacher-authoring-and-timer.spec.ts tests/top-navigation.spec.ts --project=chromium --no-deps --workers=2` → **23 passed (41.7s)** (`courses-nested-flow`: `2`, `classes-join-flow`: `3`, `courses-redesign`: `5`, `teacher`: `7`, `teacher-authoring-and-timer`: `2`, `top-navigation`: `4`).
- **Phần chưa xác minh / bị chặn (`UNVERIFIED` / `BLOCKED`):**
  - Các kiểm thử full-stack đối chứng trực tiếp backend FastAPI + PostgreSQL 16 + Redis 7 sống chưa được chạy trong đợt cập nhật UI này (`UNVERIFIED`; Docker Desktop trước đó ở trạng thái `manually paused`).

---

## 27. Kiểm tra & Gia cố Luồng Điều hướng Đa Khóa học trong Teacher Workspace (2026-11-25)

### 27.1. Hiện trạng & Các điểm đã gia cố ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [teacher.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/teacher.spec.ts))
- **Xác nhận luồng cốt lõi từ Mục 24 vẫn nguyên vẹn:** `GET /api/v1/courses?mine_only=true`, 4 màn hình con (`list`, `create`, `detail`, `edit`), màn hình `course-create-success` có đủ 3 lựa chọn (`Tiếp tục quản lý khóa học`, `Tạo khóa học khác`, `Quay lại danh sách khóa học`), giữ bộ lọc/tìm kiếm/phân trang và cô lập quyền sở hữu giữa các USER (`COURSE_ACCESS_DENIED`).
- **Các edge-case vừa khắc phục thêm trong [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx):**
  1. Ẩn thanh ngữ cảnh `"Lớp đang xem"` khỏi tab `Khóa học & Nội dung` (chỉ hiển thị ở `roster` và `assessments`) để tránh nhầm lẫn rằng khóa học bị ràng buộc vào một lớp duy nhất.
  2. Đồng bộ URL search params (`?tab=courses&view=create|detail|edit&courseId=...`) và `useEffect` theo `routerSearch` để hỗ trợ F5 reload trên trang chi tiết/chỉnh sửa cũng như nút Back của trình duyệt; đồng thời tự động dọn `createdCourseForActions` khi rời tab hoặc chuyển mục.
  3. Bổ sung trạng thái loading skeleton (`teacher-course-list-loading`), error retry cho danh sách khóa học và màn hình fallback an toàn `teacher-course-edit-unavailable` khi USER không sở hữu khóa học truy cập thẳng URL chỉnh sửa.

### 27.2. Kết quả kiểm chứng sau sửa lỗi (`2026-11-25`)
- **Backend:** `.venv\Scripts\pytest.exe backend/tests/test_course_api.py -q --tb=short` → **16 passed (33.92s)** (bao gồm `test_teacher_multi_course_creation_isolation_and_mine_only_listing`).
- **Frontend static & build:** `bunx biome check ./` (`102` files, `0` lỗi), `bunx tsc -p tsconfig.build.json --noEmit` (`0` lỗi), `bun run build` (`2359` modules, `1.02s`).
- **Playwright:**
  - `--project=unit` (`rbac-roles.spec.ts`, `monitoring-unit.spec.ts`) → **20 passed (1.2s)**.
  - `--project=chromium --no-deps` (`teacher.spec.ts`, `teacher-authoring-and-timer.spec.ts`, `classes-join-flow.spec.ts`, `courses-nested-flow.spec.ts`, `courses-redesign.spec.ts`, `top-navigation.spec.ts`) → **23 passed (40.0s)** (bao gồm F5 reload giữ `teacher-course-detail` và kiểm tra `teacher-course-edit-unavailable` khi USER khác truy cập thẳng URL chỉnh sửa).
- **`UNVERIFIED`:** Full-stack E2E trình duyệt thật chống backend/PostgreSQL/Redis sống giữ nguyên trạng thái chưa chạy như Mục 26.4.

---

## 28. Chuẩn hóa Teacher Workspace: Lớp theo Khóa học, Học viên theo Lớp, Quét Ngân hàng Câu hỏi PDF/Word & Xóa Phòng học Online (2026-11-25)

### 28.1. Tổng quan thay đổi
1. **Nhóm & lọc lớp học theo Khóa/Môn học ([OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx)):**
   - Bổ sung bộ lọc `"Lọc lớp theo khóa học"` (`courseFilterId`) và nhóm danh sách `"Lớp học của bạn"` thành từng cụm theo `course_id` / `course_title` (`data-testid="course-class-group-${courseId}"`, tiêu đề `"Khóa/Môn: ..."`), thay vì hiển thị danh sách phẳng không phân môn.
2. **Xem danh sách học viên theo từng lớp ([OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx), [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx)):**
   - Mỗi thẻ lớp học có nút nhanh `"Học viên"` chuyển thẳng sang tab `Danh sách học viên` (`roster`) của đúng lớp đó (`onManageClass(cls.id, "roster")`).
   - Tab `Danh sách học viên` hiển thị rõ tên lớp (`"Học viên lớp: ..."`) kèm khóa học liên kết, thanh nút chuyển nhanh giữa các lớp (`fieldset` `"Chuyển nhanh theo lớp"`) và trạng thái rỗng hướng dẫn khi chưa có lớp.
3. **Loại bỏ icon Sparkles & ngôn từ Adaptive khỏi Ngân hàng Câu hỏi ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx)):**
   - Thay biểu tượng `<Sparkles>` trên tab, tiêu đề và dialog của `Ngân hàng Câu hỏi` bằng `<ClipboardList>` (chỉ giữ `<Sparkles>` cho các trang/cảnh báo AI Monitoring). Làm sạch dòng mô tả dư thừa trước đây còn nhắc `"sinh đề thích ứng động"`.
4. **Chọn Khóa/Môn học & Upload PDF / Word (`.docx`) / `.txt` quét tạo Ngân hàng Câu hỏi ([question_import_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/question_import_service.py), [questions.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/questions.py), [assessment_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/assessment_service.py), [assessment.py](file:///c:/Project/Adaptivelearn-AI/backend/app/schemas/assessment.py), [QuestionImportDialog.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/QuestionImportDialog.tsx), [teacherService.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/client/teacherService.ts)):**
   - Backend thuần Python stdlib (`zipfile`, `xml.etree.ElementTree`, `zlib`, `re` — không thêm dependency vào `pyproject.toml`/`uv.lock`) cung cấp 2 endpoint mới:
     - `POST /api/v1/questions/course/{course_id}/scan`: kiểm tra quyền sở hữu khóa học (`USER` tạo khóa học hoặc `ADMIN`), tách văn bản từ `.docx`, `.pdf` (hỗ trợ text stream `FlateDecode` / `ToUnicode` CMap; từ chối có thông báo rõ ràng đối với `.doc` nhị phân cũ, PDF mã hóa hoặc PDF chỉ chứa ảnh scan), `.txt`/`.md`, nhận diện câu hỏi, đáp án A/B/C/D và đáp án đúng để trả về danh sách xem trước (`QuestionScanResponse`).
     - `POST /api/v1/questions/course/{course_id}/bulk`: xác thực danh sách đã chỉnh sửa (`QuestionBulkCreateRequest`) và lưu hàng loạt vào Ngân hàng Câu hỏi của đúng khóa/môn học.
   - Frontend bổ sung `<Select aria-label="Chọn khóa học cho ngân hàng câu hỏi">` trong tab `Ngân hàng Câu hỏi` cùng nút `"Nhập từ PDF / Word"` mở modal `<QuestionImportDialog>` cho phép upload tệp, xem trước & chỉnh sửa nội dung/độ khó/đáp án đúng trước khi lưu hàng loạt.
5. **Cho phép xóa phòng học trực tuyến ([classroom_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/classroom_repository.py), [classroom_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/classroom_service.py), [classrooms.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/classrooms.py), [classroomService.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/client/classroomService.ts), [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx)):**
   - Bổ sung `DELETE /api/v1/classrooms/sessions/{session_id}` (`204 No Content`), kiểm tra `_require_session_access(..., require_manager=True)`, tự động đóng phiên AI monitoring nền nếu đang chạy và phát sự kiện `session_ended` (`reason: "session_deleted"`) trước khi xóa (dữ liệu bảng con xóa theo `ondelete="CASCADE"`).
   - Giao diện phòng học online bổ sung nút xóa (`aria-label="Xóa phòng ..."`) kèm hộp thoại xác nhận `"Xác nhận xóa phòng học trực tuyến"` trên các danh sách phòng đang mở, sắp diễn ra, lịch sử và chi tiết lớp.
6. **Tinh gọn giao diện — xóa các câu mô tả dư thừa dưới tiêu đề & thẻ ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx), [AdminSuite.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSuite.tsx), [courses.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.tsx), [analytics.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/analytics.tsx), [history.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/history.tsx), [settings.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/settings.tsx), [user.assessments.index.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/user.assessments.index.tsx), [user.assignments.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/user.assignments.tsx)):**
   - Gỡ bỏ các câu mô tả giải thích lặp lại tiêu đề/nút bấm ngay bên dưới (ví dụ: `"Tạo và quản lý nhiều khóa học theo từng môn học..."`, `"Quản lý lớp học và tổ chức các buổi học trực tuyến."`, `"Quản lý bộ câu hỏi theo từng khóa/môn học..."`, `"Các lớp học được nhóm theo từng khóa/môn học..."`, các `SectionHeader`/`PageHeader`/`CardDescription` giải thích dư thừa ở User & Admin), chỉ giữ dữ liệu động và các thông báo trạng thái/cảnh báo/chính sách cần thiết.

### 28.2. File đã chỉnh sửa & thêm mới
- **Added:** `backend/app/services/question_import_service.py`, `backend/tests/test_question_import.py`, `frontend/src/components/Teacher/QuestionImportDialog.tsx`.
- **Modified:** `backend/app/api/v1/endpoints/classrooms.py`, `backend/app/api/v1/endpoints/questions.py`, `backend/app/repositories/classroom_repository.py`, `backend/app/schemas/assessment.py`, `backend/app/services/assessment_service.py`, `backend/app/services/classroom_service.py`, `backend/tests/test_classroom_sessions.py`, `frontend/src/client/classroomService.ts`, `frontend/src/client/teacherService.ts`, `frontend/src/utils.ts`, `frontend/src/components/Teacher/OnlineClassroomHub.tsx`, `frontend/src/components/Admin/AdminSuite.tsx`, `frontend/src/routes/_layout/teacher.tsx`, `frontend/src/routes/_layout/courses.tsx`, `frontend/src/routes/_layout/analytics.tsx`, `frontend/src/routes/_layout/history.tsx`, `frontend/src/routes/_layout/settings.tsx`, `frontend/src/routes/_layout/user.assessments.index.tsx`, `frontend/src/routes/_layout/user.assignments.tsx`, `frontend/tests/online-classroom.spec.ts`, `frontend/tests/teacher-authoring-and-timer.spec.ts`, `frontend/tests/teacher.spec.ts`, `docs/PROJECT_STATUS.md`.

### 28.3. Kiểm thử đã chạy & Kết quả thực tế (`2026-11-25`)
- **`VERIFIED` (Backend Lint, Typecheck & Pytest):**
  - `.venv\Scripts\ruff.exe format --check backend` → **PASS** (`135 files already formatted`).
  - `.venv\Scripts\ruff.exe check backend` → **PASS** (`All checks passed!`).
  - `.venv\Scripts\mypy.exe backend/app` → **PASS** (`Success: no issues found in 94 source files`).
  - `.venv\Scripts\pytest.exe backend/tests/test_classroom_sessions.py backend/tests/test_question_import.py -q --tb=short` → **7 passed, 7 warnings (13.34s)** (ngoài ra `test_course_api.py` + `test_assessment_api.py` cùng bộ trên đạt **30 passed** ở lần chạy trước khi chỉnh thêm regex không dấu trong `question_import_service.py`).
- **`VERIFIED` (Live Docker Stack HTTP + PostgreSQL 16 + Redis 7):**
  - Đã rebuild & khởi động lại `adaptivelearn-backend` (`docker compose up -d --build backend`) để đồng bộ route mới (`DELETE /api/v1/classrooms/sessions/{session_id}`, `POST /api/v1/questions/course/{course_id}/scan` và `/bulk`).
  - Xác minh trực tiếp qua HTTP tới `http://127.0.0.1:8000`: xóa phòng học trạng thái `ENDED` → **204**, xóa phòng học trạng thái `LIVE` → **204**, quét câu hỏi mẫu không dấu (`Dap an: A`) → **200** (`opt0_correct: True`).
  - Bổ sung `getApiErrorMessage` trong [utils.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/utils.ts) và áp dụng cho [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx), [QuestionImportDialog.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/QuestionImportDialog.tsx) để hiển thị đúng thông báo lỗi trả về từ API thay vì thông báo tĩnh.
- **`VERIFIED` (Frontend Static, Build, Unit & Playwright Chromium Mocked E2E):**
  - `bunx biome check ./` → **PASS** (`103 files`, `0` errors).
  - `bunx tsc -p tsconfig.build.json --noEmit` → **PASS** (`0` errors).
  - `bun run build` (`sync-mediapipe-assets` + `tsc` + `vite build`) → **PASS** (`2360` modules, `1.16s`).
  - `bunx playwright test --project=unit --no-deps` → **20 passed**.
  - `bunx playwright test tests/teacher.spec.ts tests/online-classroom.spec.ts tests/teacher-authoring-and-timer.spec.ts tests/classes-join-flow.spec.ts tests/courses-nested-flow.spec.ts tests/courses-redesign.spec.ts tests/top-navigation.spec.ts --project=chromium --no-deps --workers=2` → **29 passed (47.1s)**.
- **Hạn chế / Phần chưa xác minh (`UNVERIFIED`):**
  - E2E trình duyệt đầy đủ toàn bộ spec chống PostgreSQL/Redis sống chưa chạy lại toàn bộ qua UI; bộ quét PDF thuần Python không hỗ trợ OCR đối với tệp PDF chỉ chứa ảnh scan (trả về lỗi hướng dẫn chuyển sang PDF văn bản chọn được, `.docx` hoặc `.txt`).

---

## 29. Hỗ trợ Xóa Lớp học & Khóa học (Teacher Workspace + Admin + PostgreSQL Cascade Fix — 2026-11-25)

### 29.1. Tổng quan thay đổi
1. **Khắc phục lỗi cascade PostgreSQL & dọn tệp tài liệu khi xóa khóa học ([course_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/course_repository.py), [course_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/course_service.py)):**
   - Phát hiện lỗi `ForeignKeyViolationError` ở ràng buộc `assessment_questions_question_id_fkey` (`ON DELETE RESTRICT`) khi PostgreSQL thực thi `DELETE FROM courses` cho khóa học đã gắn câu hỏi ngân hàng vào đề kiểm tra (`assessments`).
   - Cập nhật `CourseRepository.delete_course` dọn các bản ghi liên kết `AssessmentQuestion` thuộc `assessments`/`questions` của khóa học trước khi xóa khóa học; đồng thời cập nhật `CourseService.delete_course` nạp bài giảng/tài liệu (`include_relations=True`) để xóa tệp vật lý trên storage tương ứng.
2. **Giao diện Xóa Lớp học & Khóa học có hộp thoại xác nhận:**
   - **Teacher Workspace — Lớp học ([OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx), [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx)):** Bổ sung nút `"Xóa lớp"` (`aria-label="Xóa lớp ..."`) trên từng thẻ lớp học và trang chi tiết lớp, kèm modal xác nhận `"Xác nhận xóa lớp học"` gọi `DELETE /api/v1/classes/{class_id}`.
   - **Teacher Workspace — Khóa học ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx)):** Bổ sung nút `"Xóa"` / `"Xóa khóa học"` (`aria-label="Xóa khóa học ..."`) trên thẻ khóa học (danh sách), trang chi tiết khóa học và trang chỉnh sửa khóa học (giới hạn đúng chủ sở hữu hoặc `ADMIN`), kèm modal xác nhận `"Xác nhận xóa khóa học"` gọi `DELETE /api/v1/courses/{course_id}` và tự động đồng bộ lại danh sách khóa học, lớp học, buổi học trực tuyến.
   - **Admin Portal ([AdminSuite.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSuite.tsx)):** Bổ sung nút `"Xóa khóa học"` và modal xác nhận vào bảng `Quản lý Khóa học` (Admin trước đó mới chỉ có xóa lớp học).

### 29.2. Kiểm thử đã chạy & Kết quả thực tế (`2026-11-25`)
- **`VERIFIED` (Backend Lint, Typecheck & Pytest):**
  - `.venv\Scripts\ruff.exe format --check backend` → **PASS** (`135 files already formatted`).
  - `.venv\Scripts\ruff.exe check backend` → **PASS** (`All checks passed!`).
  - `.venv\Scripts\mypy.exe backend/app` → **PASS** (`Success: no issues found in 94 source files`).
  - `.venv\Scripts\pytest.exe backend/tests/test_course_api.py backend/tests/test_classroom_sessions.py backend/tests/test_question_import.py -q --tb=short` → **24 passed, 7 warnings (56.62s)** (bao gồm `test_delete_course_and_class_cascades_and_rbac` trong [test_course_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_course_api.py)).
- **`VERIFIED` (Live Docker Stack HTTP + PostgreSQL 16):**
  - Đã rebuild & khởi động lại `adaptivelearn-backend` (`docker compose up -d --build backend`).
  - Xác minh trực tiếp qua HTTP tới `http://127.0.0.1:8000`: xóa lớp (`DELETE /api/v1/classes/{id}`) → **204**, xóa khóa học có bài học, câu hỏi gắn vào đề thi, lớp học và buổi học trực tuyến (`DELETE /api/v1/courses/{id}`) → **204**.
- **`VERIFIED` (Frontend Static, Build, Unit & Playwright Chromium Mocked E2E):**
  - `bunx biome check ./` → **PASS** (`103 files`, `0` errors).
  - `bunx tsc -p tsconfig.build.json --noEmit` → **PASS** (`0` errors).
  - `bun run build` → **PASS** (`2360` modules, `917ms`).
  - `bunx playwright test --project=unit --no-deps` → **20 passed**.
  - `bunx playwright test tests/teacher.spec.ts tests/online-classroom.spec.ts tests/teacher-authoring-and-timer.spec.ts tests/classes-join-flow.spec.ts tests/courses-nested-flow.spec.ts tests/courses-redesign.spec.ts tests/top-navigation.spec.ts --project=chromium --no-deps --workers=2` → **30 passed (53.3s)** (bao gồm test `"Teacher can delete a class and delete a course with confirmation dialogs"` trong [teacher.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/teacher.spec.ts)).

---

## 30. Cô lập vai trò Người tạo phòng (Giảng viên) vs Học viên & Thông báo chú ý tức thì (2026-11-27)

### 30.1. Tổng quan thay đổi
1. **Tách biệt chặt vai trò người tạo phòng (`HOST` / `"Giảng viên"`) và ràng buộc chỉ học viên của lớp mới được vào phòng học:**
   - **Backend ([classroom_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/classroom_service.py), [classroom_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/classroom_repository.py), [monitoring_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/monitoring_repository.py), [monitoring/service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/service.py)):**
     - Sửa `_serialize_session` (`caller_can_manage = session_obj.host_id == caller.id`) và `_require_session_access` sao cho chỉ người tạo phòng (`session_obj.host_id == user.id`) được cấp vai trò `HOST` / `"Giảng viên"` và quyền điều khiển phòng (`update`, `start`, `end`, `cancel`); tất cả người còn lại khi tham gia đều chỉ mang vai trò `PARTICIPANT` (`"Học viên"`), riêng `delete_session` giữ cờ `allow_admin_or_class_manager=True`.
     - Siết chặt kiểm tra truy cập phòng trong `_require_session_access`: ngoại trừ người tạo phòng (`is_room_host`) và luồng xóa phòng (`allow_admin_or_class_manager`), mọi người dùng khác (kể cả `ADMIN` hoặc giáo viên khác) **bắt buộc phải có `Enrollment` trạng thái `ACTIVE` trong đúng `session_obj.class_id`** mới được xem chi tiết phòng, tra theo mã (`by-code`), vào phòng chờ, tham gia phòng (`join`) hoặc kết nối WebSocket signaling; người ngoài dù có liên kết mời hoặc mã phòng đều nhận `403 CLASSROOM_ACCESS_DENIED` / `WS_1008_POLICY_VIOLATION`.
     - Thêm `.execution_options(populate_existing=True)` vào `get_session_by_id` và `get_session_by_code` để danh sách `participants` luôn phản ánh đúng thành viên mới vào phòng ngay trong cùng transaction.
     - Cập nhật `MonitoringService._start_or_attach_classroom_session` và `MonitoringRepository.get_classroom_context_for_ingest` (nạp `User.roles`) để chặn `cs.host_id == student_id` và yêu cầu `Enrollment.status == ACTIVE` trong đúng `cs.class_id`.
   - **Frontend ([classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx)):**
     - Sửa `isCreatorHost` / `isHost` để đối chiếu trực tiếp `user?.id && sessionDetail.host_id === user.id`, đảm bảo người không tạo phòng luôn thấy `"Bạn (Học viên)"`, không hiển thị `"Thông báo chú ý"` / `"Kết thúc buổi học"`, và chạy giám sát nền.
     - Cập nhật thông báo lỗi `403`: `"Chỉ giảng viên tạo phòng hoặc học viên của lớp học này mới có thể tham gia buổi học."`.
     - Rà soát & tinh gọn thanh trạng thái/nhãn nút trong phòng học: đổi `"Thử Micro"` / `"Thử Camera"` thành `"Mở Micro"` / `"Mở Camera"` và bỏ các badge `"AI đang hoạt động"`, `"Đã kết nối"`, `"Giảng viên"` dư thừa ở header phòng học.
2. **Thông báo tức thì tới người tạo phòng khi tắt cam, làm việc riêng hoặc mất tập trung:**
   - **Backend ([monitoring/service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/service.py), [classroom_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/classroom_service.py)):**
     - Khi học viên/người tham gia vào phòng ở trạng thái tắt camera (`join_session`) hoặc tắt camera giữa buổi (`update_media_state`), gọi `MonitoringService.emit_classroom_camera_off_notice` để phát thông báo `"{Tên}: tắt cam"`.
     - Mở rộng `_dispatch_classroom_attention_notices` và hợp nhất vào `emit_classroom_attention_event` cho các nhóm tín hiệu: tắt cam (`CAMERA_UNAVAILABLE`, `ANOMALY_CAMERA_DROPOUT`, `ANOMALY_STREAM_INTERRUPTED`, `CAMERA_QUALITY_WARNING`, `CAMERA_STATE_CHANGED` thuộc nhóm tắt/lỗi cam → `"{Tên}: tắt cam"`), làm việc riêng (`TAB_SWITCH`, `WINDOW_BLUR` → `"{Tên}: làm việc riêng"`), mất tập trung (`POSSIBLE_ATTENTION_DROP`, `ANOMALY_REPEATED_STATE`, `PROLONGED_EYE_CLOSURE` → `"{Tên}: mất tập trung"`, `PROLONGED_ABSENCE_SIGNAL` / `ANOMALY_SUSTAINED_ABSENCE` → `"{Tên}: mất tập trung (rời khung hình)"`), nhiều người (`MULTIPLE_PERSON_SIGNAL` / `ANOMALY_MULTIPLE_PERSONS`).
     - Bỏ giới hạn chỉ bắn WebSocket khi `is_new`: gửi `classroom_attention_notice` tới `cs.host_id` bất cứ khi nào là cảnh báo mới, đổi loại vi phạm (`prev_category != category`), hoặc lặp lại sau ≥ 20 giây (và kích hoạt lại từ `ACKNOWLEDGED` về `ACTIVE` khi đổi loại).
   - **Frontend ([useCameraMonitoring.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts), [classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx)):**
     - Cập nhật `pauseMonitoring` đẩy tín hiệu `CAMERA_STATE_CHANGED` (`"camera_disabled"`) và `flushSignals()` trước khi dừng media; nút `"Tạm tắt quan sát"` / `"Bật lại quan sát"` gọi trực tiếp `pauseMonitoring()` / `resumeMonitoring()` mà không phá phiên giám sát; giảng viên nhận `toast.warning(notice.title, { description: notice.message })`.

### 30.2. Kiểm thử đã chạy & Kết quả thực tế (`2026-11-27`)
- **`VERIFIED` (Backend Lint, Typecheck & Pytest):**
  - `.venv\Scripts\ruff.exe format --check backend` → **PASS** (`135 files already formatted`).
  - `.venv\Scripts\ruff.exe check backend` → **PASS** (`All checks passed!`).
  - `.venv\Scripts\mypy.exe backend/app` → **PASS** (`Success: no issues found in 94 source files`).
  - `.venv\Scripts\pytest.exe backend/tests/test_classroom_sessions.py backend/tests/test_monitoring_api.py -q --tb=short` → **10 passed, 7 warnings (29.17s)** (bao gồm `test_non_creator_admin_is_participant_and_triggers_host_notices`: xác minh người ngoài/giáo viên khác/`ADMIN` chưa ghi danh vào lớp đều bị chặn `403` trên `/sessions/{id}`, `/sessions/by-code/{room_code}`, `/lobby`, `/join` và `WS_1008_POLICY_VIOLATION` trên WebSocket ngay cả khi có liên kết mời; đồng thời học viên `ADMIN` đã ghi danh vào lớp chỉ có `room_role == "PARTICIPANT"`, `caller_can_manage is False`, `403` khi cố `patch`/`end`/`cancel`, và host nhận WebSocket `"{Tên}: tắt cam"`, `"{Tên}: làm việc riêng"`, `"{Tên}: mất tập trung"`).
- **`VERIFIED` (Frontend Lint, Typecheck, Build & Playwright E2E Mocked):**
  - `bunx biome check ./` → **PASS** (`103 files`, `0` errors).
  - `bunx tsc -p tsconfig.build.json --noEmit` & `bun run build` → **PASS** (`2360 modules`, `1.48s`).
  - `bunx playwright test tests/online-classroom.spec.ts --project=chromium --no-deps --workers=2` → **6 passed (16.4s)** (xác minh card lỗi `403` với thông báo chỉ giảng viên tạo phòng hoặc học viên của lớp mới được tham gia và case `Non-creator ADMIN joining another user's classroom sees Học viên role and never Giảng viên`).
- **`VERIFIED` (Live Docker Container Rebuild & Health Check):**
  - `docker compose up -d --build backend` → build lại và khởi động `adaptivelearn-backend`; `http://127.0.0.1:8000/api/v1/health` trả `{"status":"healthy","version":"0.1.0","environment":"local"}`.
- **Hạn chế / Phần chưa xác minh (`UNVERIFIED`):**
  - Chưa thực hiện kiểm thử E2E hai trình duyệt sống song song có webcam vật lý trên UI `localhost:5173` (luồng WebSocket cảnh báo trực tiếp và phân vai đã được xác minh qua `TestClient` + Playwright mocked E2E).

---

## 31. Đổi `first user` thành `First User 1` và bổ sung `First User 2` (2026-11-27)

### 31.1. Tổng quan thay đổi
1. **Cấu hình môi trường ([config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py), [.env.example](file:///c:/Project/Adaptivelearn-AI/.env.example), [.env](file:///c:/Project/Adaptivelearn-AI/.env)):**
   - Bổ sung `FIRST_USER_1`, `FIRST_USER_1_PASSWORD`, `FIRST_USER_2`, `FIRST_USER_2_PASSWORD` trong `Settings` và giữ alias tương thích ngược `FIRST_USER` / `FIRST_USER_PASSWORD` qua `resolved_first_user_1` / `resolved_first_user_1_password`.
   - Áp dụng cùng quy tắc kiểm tra mật khẩu staging/production (tối thiểu 12 ký tự, từ chối placeholder) cho cả `FIRST_USER_PASSWORD`, `FIRST_USER_1_PASSWORD`, `FIRST_USER_2_PASSWORD`.
   - Cấu hình `.env` local: `user1@adaptivelearn.ai` (`First User 1`) và `user2@adaptivelearn.ai` (`First User 2`) cùng mật khẩu `user123`.
2. **Seed & Migration tại chỗ ([init_db.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/init_db.py), [initial_data.py](file:///c:/Project/Adaptivelearn-AI/backend/app/initial_data.py)):**
   - Trích xuất helper `_upsert_standard_user` dùng chung cho cả `init_initial_user` (`First User 1`) và `init_initial_user_2` (`First User 2`), gọi qua `init_initial_users` trong `initial_data.py`.
   - Khi khởi chạy trên DB đã có tài khoản cũ `user@adaptivelearn.ai` (`Standard User`), `init_initial_user` tự động cập nhật tại chỗ thành `user1@adaptivelearn.ai` / `First User 1` trên đúng UUID cũ để bảo toàn toàn bộ khóa học và lớp học đã tạo.

### 31.2. Kiểm thử đã chạy & Kết quả thực tế (`2026-11-27`)
- **`VERIFIED` (Backend Lint, Typecheck & Pytest):**
  - `.venv\Scripts\ruff.exe format --check backend` → **PASS** (`135 files already formatted`).
  - `.venv\Scripts\ruff.exe check backend` → **PASS** (`All checks passed!`).
  - `.venv\Scripts\mypy.exe backend/app` → **PASS** (`Success: no issues found in 94 source files`).
  - `.venv\Scripts\pytest.exe backend/tests/test_config.py backend/tests/test_deployment_config.py backend/tests/test_init_db.py -q --tb=short` → **38 passed (2.31s)** (bao gồm test chuyển đổi tại chỗ `user@adaptivelearn.ai` → `user1@adaptivelearn.ai` và khởi tạo `user2@adaptivelearn.ai`).
- **`VERIFIED` (Frontend Lint):**
  - `bunx biome check ./` → **PASS** (`103 files`, `0` errors; đã cập nhật [visual-identity.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/visual-identity.spec.ts) đọc `FIRST_USER_1 || FIRST_USER`).
- **`VERIFIED` (Live Docker PostgreSQL & Auth API):**
  - `docker compose up -d --build backend` khởi chạy lại `initial_data`: PostgreSQL bảng `users` có `user1@adaptivelearn.ai` (`First User 1`, giữ nguyên `1` khóa học & `1` lớp học) và `user2@adaptivelearn.ai` (`First User 2`).
  - `POST /api/v1/auth/login` xác thực thành công cả `user1@adaptivelearn.ai` (`First User 1`, `roles: ['USER']`) và `user2@adaptivelearn.ai` (`First User 2`, `roles: ['USER']`) với mật khẩu `user123`.

---

## 32. Hỗ trợ triển khai Vercel Serverless Fullstack (Storage `/tmp`, SQLite/In-Memory Redis Fallback & SPA Serving — 2026-11-27)

### 32.1. Tổng quan thay đổi
1. **Khắc phục crash `500 FUNCTION_INVOCATION_FAILED` trên hệ thống tệp Read-Only của Vercel ([local.py](file:///c:/Project/Adaptivelearn-AI/backend/app/infrastructure/storage/local.py)):**
   - Trong `LocalStorageService.__init__`, khi phát hiện môi trường `VERCEL` với đường dẫn mặc định `./storage_data` hoặc khi `mkdir` gặp `OSError` (read-only filesystem `/var/task`), tự động chuyển sang thư mục tạm ghi được `tempfile.gettempdir() / "adaptivelearn_storage_data"`.
2. **Hỗ trợ Serverless DB & Redis Fallback khi chưa gắn dịch vụ Cloud ngoài ([config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py), [session.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/session.py), [redis.py](file:///c:/Project/Adaptivelearn-AI/backend/app/infrastructure/redis.py), [init_db.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/init_db.py), [main.py](file:///c:/Project/Adaptivelearn-AI/backend/app/main.py), [pyproject.toml](file:///c:/Project/Adaptivelearn-AI/pyproject.toml), [uv.lock](file:///c:/Project/Adaptivelearn-AI/uv.lock)):**
   - Bổ sung `is_vercel_serverless`, `uses_vercel_sqlite_fallback`, `uses_vercel_inmemory_redis_fallback` và hỗ trợ `postgres://` → `postgresql+asyncpg://` trong `Settings`.
   - Khi chạy trên Vercel mà chưa cấu hình `DATABASE_URL` / `REDIS_URL` ngoài (đang ở mặc định `localhost`), tự động dùng `sqlite+aiosqlite` tại `/tmp/adaptivelearn_vercel.db` (khởi tạo schema + seed `USER`/`ADMIN`, `admin@adaptivelearn.ai`, `user1@adaptivelearn.ai`, `user2@adaptivelearn.ai` qua `ensure_serverless_sqlite_seeded`) và `InMemoryRedisClient`, đồng thời dùng `NullPool` và bỏ `warm_db_pool` trên serverless.
   - Cố định UUID (`uuid.uuid5` theo email) cho các tài khoản seed và cache băm mật khẩu Argon2 trong bộ nhớ tiến trình ([init_db.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/init_db.py)), đồng thời bổ sung tra cứu dự phòng theo `payload.email` và đồng bộ user từ JWT đã xác thực chữ ký trong [deps.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/deps.py) và [auth.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/auth.py) để không bao giờ xảy ra lỗi `401 USER_NOT_FOUND` khi các request song song rơi vào nhiều Serverless Container Instances khác nhau.
   - Đưa `aiosqlite>=0.20.0` vào `[project].dependencies` và đồng bộ `uv.lock` (`uv sync --frozen --no-dev` cài `44` gói bao gồm `aiosqlite==0.22.1`).
3. **Phục vụ giao diện React SPA trực tiếp từ FastAPI, tự động khớp Origin & tắt retry 401/403/404 ([main.py](file:///c:/Project/Adaptivelearn-AI/backend/app/main.py), [main.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/main.tsx), [classroomService.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/client/classroomService.ts), [teacherService.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/client/teacherService.ts), [.gitignore](file:///c:/Project/Adaptivelearn-AI/.gitignore)):**
   - Mount `/assets` và các route SPA (`/`, `/login`, `/courses`, `/teacher`, `/admin`, `/classroom/{subpath:path}`, ...) trả `backend/app/frontend/index.html` trong `create_app` (ngoài môi trường `APP_ENV="test"`), giữ nguyên chuẩn `404 RESOURCE_NOT_FOUND` cho đường dẫn API không tồn tại.
   - Khi trình duyệt chạy trên domain từ xa (như `*.vercel.app`), client tự động bỏ qua `VITE_API_URL` trỏ về `localhost`/`127.0.0.1` để gọi trực tiếp cùng origin; cấu hình `QueryClient` không retry khi gặp `401`/`403`/`404` để tránh treo màn hình loading 7–10 giây.

### 32.2. Kiểm thử đã chạy & Kết quả thực tế (`2026-11-27`)
- **`VERIFIED` (Backend Lint, Typecheck & Pytest):**
  - `.venv\Scripts\ruff.exe check backend` → **PASS** (`All checks passed!`).
  - `.venv\Scripts\mypy.exe backend/app` → **PASS** (`Success: no issues found in 94 source files`).
  - `.venv\Scripts\pytest.exe backend/tests/test_config.py backend/tests/test_init_db.py backend/tests/test_errors.py backend/tests/test_root.py backend/tests/test_storage.py -q --tb=short` → **36 passed (4.72s)**.
- **`VERIFIED` (Frontend Build & Serverless Fullstack Simulation):**
  - `bunx biome check ./` & `bun run build` → **PASS** (`2360 modules`, `1.37s`).
  - Mô phỏng `VERCEL=1` với `Settings(_env_file=None)` và `TestClient(create_app(cfg))`: `GET /` → **200** (`text/html`), `GET /login` → **200** (`text/html`), `GET /api/v1/health` → **200**, `POST /api/v1/auth/login` cho `user1@adaptivelearn.ai`, `user2@adaptivelearn.ai`, `admin@adaptivelearn.ai` → **200** (`VERCEL_SERVERLESS_FULLSTACK_OK`).
  - `docker compose up -d --build backend` → **PASS** (`uv sync --frozen --no-dev` cài `aiosqlite==0.22.1`).

---

## 33. Kiểm toán & Kiểm thử Toàn diện Hệ thống End-to-End (QA Audit, Live Stack, Security, AI Monitoring & Bug Fixes — 2026-11-30)

### 33.1. Tổng quan kiểm thử (`PARTIALLY VERIFIED`)
- **Phạm vi thực hiện:** Kiểm toán kho mã nguồn (Git HEAD `17be994b7848859fbf085df23a408d5764398cc4`, nhánh `main`), kiểm tra phân tích tĩnh & unit/integration backend (`pytest`, `ruff`, `mypy`, `alembic`), chạy Docker Compose thực tế (`adaptivelearn-frontend :5173`, `adaptivelearn-backend :8000`, `adaptivelearn-postgres :5432`, `adaptivelearn-redis :6379`), kiểm thử tương tác trình duyệt Chrome thực tế across 4 luồng nghiệp vụ (`Auth`, `Teacher Authoring & Classroom`, `Student Enrollment & Assessment`, `Admin RBAC`), kiểm thử thăm dò live API/DB/Redis/WebSocket/Gemini/Bảo mật, sửa các lỗi phát hiện được và chạy lại quality gates.
- **Kết luận tổng quát:** **`PARTIALLY VERIFIED`** — Toàn bộ các luồng nghiệp vụ chính, RBAC 2-role (`USER` / `ADMIN`), cô lập phạm vi AI Attention Monitoring (không còn Phase 08 adaptive), bảo mật IDOR/JWT/upload/rate-limit, PostgreSQL schema/migrations (`0011_classroom_bg_monitoring`), Redis và phân tích Gemini live đều đã được xác minh đạt trên môi trường Docker thực tế; các hạng mục cần phần cứng camera vật lý, mạng WAN/TURN NAT thật, dịch vụ Mailpit và GitHub Actions runner từ xa được ghi nhận rõ là **`UNVERIFIED`** / bị chặn bởi môi trường cục bộ.
- **Lưu ý sai lệch tài liệu cũ:** Dòng tóm tắt migration trước đây trong tài liệu này nhắc đến `0010_online_classroom_sessions`, trong khi trạng thái thực tế trên mã nguồn và PostgreSQL đang chạy là **`0011_classroom_bg_monitoring` (`head`)**.

### 33.2. Kết quả kiểm thử thực tế (`2026-11-30`)

| Nhóm kiểm thử | Lệnh / Phạm vi thực hiện | Kết quả thực tế | Trạng thái |
| :--- | :--- | :--- | :--- |
| **Static Analysis (Backend)** | `.venv\Scripts\ruff.exe format --check backend`; `ruff check backend`; `mypy backend/app` | `136` tệp chuẩn format, `All checks passed!`, `95` nguồn Python `0` lỗi Mypy | `VERIFIED` |
| **Backend Automated Suite** | `.venv\Scripts\pytest.exe -q --tb=short` | **`352 passed`**, 49 warnings (`413.69s`) | `VERIFIED` |
| **Database Schema & Alembic** | `alembic heads`, `alembic branches`, `docker exec ... alembic current` & `alembic check`, kiểm tra live PostgreSQL | Head duy nhất `0011_classroom_bg_monitoring`, không rẽ nhánh, `31` relations (`30` bảng + `alembic_version`), `62` FK, `144` index | `VERIFIED` |
| **Infra & Docker Compose Live** | `docker compose config --quiet`, `deploy/docker-compose.release.yml config --quiet`, `/health`, `/ready`, Redis `PING`, `pg_isready` | `GET /health` `200`, `GET /ready` `200` (`db 1.76ms`, `redis 0.58ms`, `storage 1.41ms`), 4 container `Up/healthy` | `VERIFIED` |
| **Live API, Security & AI Probe** | Kịch bản kiểm thử live qua HTTP + WebSocket + Postgres + Redis + Gemini (`live_qa_probe.py`) | **`16/16 passed`** (health/security headers, mass-assignment `422`, RBAC `401/403/200`, JWT `alg:none`/tamper `401`, refresh rotation & logout blacklist `401`, `/adaptive/recommendations` `404`, upload `.exe`/traversal `422`, IDOR trước enroll `403`, enroll + tải tài liệu `200`, monitoring signals + `ANOMALY_*` + ack/resolve/intervention + Gemini `COMPLETED` + no-cheating label, classroom bg monitoring summary, WS auth/IDOR, concurrent submit `[200, 409]`, analytics live, cascade delete `204`, Redis rate limit `429`) | `VERIFIED` |
| **Live Chrome E2E (Real Browser)** | Thao tác trực tiếp trên Chrome (`http://localhost:5173`) với `user1`, `user2`, `admin` + kiểm tra hậu sửa lỗi | Luồng Giáo viên (`QA Auto Course` → bài học → lớp → câu hỏi → bài đánh giá → phòng học live & kết thúc phòng → xóa khóa học dọn DB), Luồng Học viên (tham gia lớp bằng mã → hoàn thành bài học persist qua F5 → thi tính giờ đạt 100% → `/history`, `/analytics`, `/user/assignments`, `/user/assessments`, `/user/profile`, `/settings`, từ chối `/admin/dashboard`), Luồng Admin (toàn bộ 10 route `/admin/*`), và xác minh lại cảnh báo lỗi đăng nhập + sạch cảnh báo WS | `VERIFIED` |
| **Frontend Lint, Typecheck & Build** | `cd frontend; bun run lint; bunx tsc -p tsconfig.build.json --noEmit; bun run build` | `103` tệp `0` lỗi Biome, TypeScript `0` lỗi, Vite build `2360 modules` trong `1.25s` xuất ra [backend/app/frontend/](file:///c:/Project/Adaptivelearn-AI/backend/app/frontend/index.html) | `VERIFIED` |
| **Frontend Unit Tests** | `bunx playwright test --project=unit --reporter=list` | **`20 passed (1.1s)`** ([rbac-roles.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/rbac-roles.spec.ts), [monitoring-unit.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/monitoring-unit.spec.ts)) | `VERIFIED` |
| **Frontend E2E / Mocked Playwright** | `bunx playwright test` (`teacher`, `teacher-authoring-and-timer`, `courses-redesign`, `courses-nested-flow`, `classes-join-flow`, `top-navigation`, `admin`, `online-classroom`, `auth-refresh`, `login-redesign`, `monitoring-integration`, `visual-identity`, `login`) `--project=chromium --no-deps` | **`58 passed (1.4m)`** (tổng `78/78` trên `unit` + 13 bộ Chromium đã chạy) | `VERIFIED` |
| **Template Legacy / Email Specs** | `sign-up.spec.ts`, `user-settings.spec.ts`, `reset-password.spec.ts` | Không chạy vì thiếu Mailpit container cục bộ và bộ selector tiếng Anh cũ từ template; project `setup` thiếu binary `chrome-headless-shell` nên cần cờ `--no-deps` dùng Chrome hệ thống | `UNVERIFIED` |

### 33.3. Danh sách lỗi phát hiện & tình trạng xử lý (Bug Report)

| Mã lỗi | Mức độ | Mô tả & Nguyên nhân gốc rễ | Trạng thái & Xác minh |
| :--- | :--- | :--- | :--- |
| **BUG-UI-01** | `P2` | Nút thao tác trùng lặp trên giao diện giảng viên & học viên: hai nút `"Tải tài liệu lên"` + nút `"Đóng"` thừa tại biên soạn đề cương và header khóa học ở [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), nút `"Tạo lớp mới"` trùng tại [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx), và nút `"Tham gia bằng mã lớp"` thừa ở [courses.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.tsx). | **Đã sửa** và xác minh qua Playwright + build |
| **BUG-AUTH-01** | `P2` | Khi nhập sai mật khẩu tại `/login` (`401 INVALID_CREDENTIALS`), UI chỉ bật toast biến mất sau ~4 giây mà không có thông báo lỗi cố định trên form (`role="alert"`), khiến người dùng dễ bỏ sót; ngoài ra [login.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/login.spec.ts#L65) kỳ vọng chuỗi cũ `"Incorrect email or password"` thay vì `"Invalid email or password"`. | **Đã sửa**: bổ sung `role="alert"` `[data-testid="login-error-alert"]` tự xóa khi sửa input tại [login.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/login.tsx), export `extractErrorMessage` tại [utils.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/utils.ts), cập nhật `login.spec.ts`; xác minh lại trên Chrome (hiển thị ổn định >18s) & Playwright PASS |
| **BUG-WS-01** | `P3` | Đóng trực tiếp `ws.close()` khi socket còn trạng thái `WebSocket.CONNECTING` trong lúc React unmount/chuyển trang gây cảnh báo console Chrome `"WebSocket is closed before the connection is established"`. | **Đã sửa**: trích xuất `safeCloseWebSocket` tại [utils.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/utils.ts), áp dụng cho [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [useCameraMonitoring.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts), [useClassroomWebRTC.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useClassroomWebRTC.ts); xác minh sạch log trên Chrome |
| **BUG-TEST-01** | `P3` | Bộ [monitoring-integration.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/monitoring-integration.spec.ts) lỗi 3/3 do dùng nhãn/tab cũ (`"Cho phép bật giám sát camera"`, tab `"Giám sát"`) sau đợt Classroom-First Redesign; 2 test mocked trong [teacher.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/teacher.spec.ts) thiếu catch-all mock `**/api/v1/**` nên bị văng về `/login` khi chạy cạnh backend Docker live. | **Đã sửa** đồng bộ với `CameraMonitoringBadge` & Student Detail Sheet (`"Xem báo cáo"`) + bổ sung catch-all route; `58/58` Playwright Chromium PASS |

### 33.4. Các hạng mục chưa thể kiểm chứng đầy đủ (`UNVERIFIED` / Environment-Blocked)
- **MediaPipe FaceLandmarker trên webcam vật lý thật:** Đã xác minh logic CV (`monitoring-unit.spec.ts` 9/9), xử lý từ chối/thiếu camera (`monitoring-integration.spec.ts`), và ingest tín hiệu + Gemini API live; luồng trích xuất khung hình từ camera vật lý thật trên trình duyệt người dùng cuối chưa chạy trong môi trường không có webcam.
- **WebRTC media peer-to-peer qua mạng WAN / TURN NAT đối xứng:** Signaling WebSocket và luồng tạo/vào/kết thúc phòng học đã xác minh; truyền audio/video/chia sẻ màn hình xuyên NAT thực tế nhiều máy chưa kiểm thử.
- **Email SMTP / Mailpit & CI/CD Runner từ xa:** Các tệp [sign-up.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/sign-up.spec.ts), [user-settings.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/user-settings.spec.ts), [reset-password.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/reset-password.spec.ts) và workflow GitHub Actions / script triển khai server Linux thực tế ([deploy.sh](file:///c:/Project/Adaptivelearn-AI/deploy/deploy.sh), [rollback.sh](file:///c:/Project/Adaptivelearn-AI/deploy/rollback.sh), [backup.sh](file:///c:/Project/Adaptivelearn-AI/deploy/backup.sh)) chỉ được kiểm tra mã nguồn và cấu hình tĩnh trên Windows.

### 33.5. Tệp đã thay đổi trong đợt kiểm toán này
- Frontend UI & Utilities: [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx), [courses.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.tsx), [login.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/login.tsx), [utils.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/utils.ts), [useCameraMonitoring.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts), [useClassroomWebRTC.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useClassroomWebRTC.ts).
- Frontend Build Output (tạo lại từ `bun run build`): [backend/app/frontend/](file:///c:/Project/Adaptivelearn-AI/backend/app/frontend/index.html).
- Frontend Tests: [teacher.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/teacher.spec.ts), [teacher-authoring-and-timer.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/teacher-authoring-and-timer.spec.ts), [courses-redesign.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/courses-redesign.spec.ts), [login.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/login.spec.ts), [monitoring-integration.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/monitoring-integration.spec.ts).

---

## 34. Kiểm toán UI/UX & Chuẩn hóa Bố cục Responsive Đa thiết bị (2026-11-30)

### 34.1. Phạm vi giao diện & Viewport đã kiểm tra (`PARTIALLY VERIFIED`)
- **Trang & Không gian làm việc đã kiểm tra trực tiếp trên Chrome (`http://localhost:5173`, 28 route + 4 tab Teacher):**
  - **Dùng chung & Xác thực:** `/login`, `/signup`, `/recover-password`, `/reset-password?token=invalid`, `TopNavbar`, `Footer`, `Logo`, `Tabs`, `Table`, `PageHeader`, `SectionHeader`.
  - **USER Workspace:** `/user/dashboard`, `/user/courses`, `/courses/$courseId`, `/user/assignments`, `/user/assessments`, `/history`, `/user/analytics`, `/user/profile`, `/settings`.
  - **Teacher Workspace & Classroom:** `/teacher` (4 tab: `Phòng học & Lớp học`, `Danh sách học viên`, `Khóa học & Nội dung`, `Ngân hàng Câu hỏi`) và `/classroom/$sessionId` (trạng thái phòng đã kết thúc trên DB live; luồng phòng chờ/đang họp và màn hình làm bài kiểm tra được kiểm tra qua mã nguồn + Playwright mocked).
  - **ADMIN Workspace (13 section):** `/admin/dashboard`, `/admin/users`, `/admin/roles`, `/admin/courses`, `/admin/classes`, `/admin/lessons`, `/admin/question-bank`, `/admin/assessments`, `/admin/analytics`, `/admin/monitoring`, `/admin/ai-configuration`, `/admin/system`, `/admin/audit-logs`.
- **Các viewport đã đo tự động & chụp ảnh đối chiếu:** Mobile `375x812`, Mobile lớn `430x932`, Tablet `768x1024`, Laptop `1366x768`, Desktop `1920x1080`.
- **Trạng thái đối chiếu các lỗi cũ:** Đã xác minh trên ảnh chụp & DOM thực tế rằng nút `"Tải tài liệu lên"` / `"Đóng"` trùng, nút `"Tạo lớp mới"` trùng và nút `"Tham gia bằng mã lớp"` trùng đều **không tái xuất hiện**.

### 34.2. Các vấn đề phát hiện & Kết quả khắc phục

| Mã | Mức độ | Khu vực / Component gốc | Mô tả & Bằng chứng | Xử lý & Kết quả |
| :--- | :--- | :--- | :--- | :--- |
| **UI-A11Y-01** | `P1` | [Logo.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Common/Logo.tsx) | Trên `< 640px` (`375px`, `430px`), `variant="responsive"` ẩn wordmark nên thẻ `<Link>` chỉ còn SVG `aria-hidden`, gây thiếu accessible name trên mọi trang xác thực. | **Đã sửa:** Bổ sung `aria-label="AdaptiveLearn AI - Trang chủ"` cho link khi `variant !== "full"`; còn `0` nút/link thiếu nhãn ở `375px` & `430px`. |
| **UI-RESP-01** | `P1` | [tabs.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/ui/tabs.tsx) | `TabsList variant="underline"` dùng `overflow-x-auto` một hàng không ngắt dòng, cắt chữ `"Thành"` ở `/user/analytics` (`375px`), đẩy `"Danh mục khóa học"` khỏi khung `/user/courses` và cắt `"Ngân hàng Câu hỏi"` tại `768px` `/teacher`. | **Đã sửa:** Chuyển sang `flex-wrap` + p\adding/gap responsive (`min-h-9`), giữ nguyên 1 hàng trên desktop và xuống hàng gọn gàng không cắt chữ trên mobile/tablet. |
| **UI-RESP-02** | `P1` | [AdminSuite.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSuite.tsx), [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [useMobile.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useMobile.ts), [table.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/ui/table.tsx) | Bảng dữ liệu ở `/teacher` (`Danh sách học viên`) và các trang Admin (`/admin/dashboard`, `/admin/users`, `/admin/roles`, `/admin/courses`, `/admin/classes`, `/admin/analytics`, `/admin/system`, `/admin/audit-logs`) bị cắt ngang cột trên `375px`–`768px`. Việc render song song 2 nhánh CSS hidden gây xung đột strict-mode trong Playwright. | **Đã sửa:** Bổ sung hook `useMediaBelow` tại [useMobile.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useMobile.ts) để render có điều kiện danh sách card responsive dưới `768px` / `1024px` và `<Table>` trên màn hình rộng (chỉ 1 nhánh DOM tại một thời điểm), đồng thời chỉnh padding `px-3 sm:px-4` trong `table.tsx`. |
| **UI-TOUCH-01** | `P2` | [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx), [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [AdminSuite.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSuite.tsx), [assessments.$assessmentId.attempt.$attemptId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/assessments.$assessmentId.attempt.$attemptId.tsx), [classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx) | Nút sao chép `"Mã: ..."` chỉ cao `15px`; nút điều hướng câu hỏi chỉ `24x24px` (`size-6`); các nút thao tác `h-7` (`28px`) ở Teacher/Admin/Classroom và checkbox `16px` tại `/admin/roles` mobile quá nhỏ khi chạm. | **Đã sửa:** Nâng vùng chạm lên `min-h-8`/`h-8`–`h-9`, nút số câu hỏi lên `size-8 sm:size-7`, và đổi ô chọn quyền trên mobile `/admin/roles` thành nút toggle `h-8` (`"Đã cấp"` / `"Chưa cấp"`). |
| **UI-A11Y-02** | `P2` | [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [AdminSuite.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSuite.tsx), [classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx) | Các ô tìm kiếm học viên/người dùng/khóa học, ô tạo khóa học Admin, ô nhập chat và nút biểu tượng thu gọn trên thanh điều khiển phòng học thiếu `aria-label`. | **Đã sửa:** Bổ sung đầy đủ `aria-label` rõ nghĩa cho tất cả input và nút biểu tượng liên quan. |
| **UI-LAYOUT-01** | `P2` | [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx), [AdaptivePrimitives.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/DesignSystem/AdaptivePrimitives.tsx), [classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx) | Thẻ lớp học bị rớt lẻ nút `"Xóa lớp"` xuống dòng 2 trên desktop/mobile; `SectionHeader` đẩy action `"Xem tất cả"` xuống dưới tiêu đề trên mobile; thanh điều khiển dưới đáy Online Classroom chưa phân nhóm rõ nút rời phòng / kết thúc buổi học trên màn hình hẹp. | **Đã sửa:** Tổ chức CTA `"Bắt đầu buổi học"` thành hàng chính (`w-full h-9`) và nhóm 3 nút phụ thành hàng cân đối phía dưới; giữ `SectionHeader` `flex-wrap justify-between`; tách nhóm nút media và nút rời/kết thúc phòng trên mobile. |
| **UI-BG-01** | `P3` | [AuthLayout.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Common/AuthLayout.tsx) | Phần tử trang trí nền mờ (`aria-hidden="true"`) nằm trong container `overflow-hidden` nên vẫn đo `getBoundingClientRect().right > vw` dù `docOverflow = 0` và không tràn hiển thị. | **Giữ nguyên (không lỗi thị giác):** Không gây thanh cuộn ngang (`docOverflow = 0`). |

### 34.3. Kết quả kiểm thử sau chỉnh sửa (`2026-11-30`)
- **`VERIFIED` (Lint, Typecheck & Build):** `cd frontend; bun run lint` (`103 files`, `0` lỗi Biome), `bunx tsc -p tsconfig.build.json --noEmit` (exit `0`), `bun run build` (`2361 modules`, `1.26s`, xuất ra [backend/app/frontend/](file:///c:/Project/Adaptivelearn-AI/backend/app/frontend/index.html)).
- **`VERIFIED` (Chrome Audit 5 Viewports `375px`, `430px`, `768px`, `1366px`, `1920px`):** `0` lỗi trên toàn bộ `24` route sau đăng nhập và `4` tab Teacher (`docOverflow=0`, `overflowEls=0`, `unlabeledBtns=0`, `unlabeledInputs=0`, `smallTouch=0`, `rawTables=0`, `consoleErrors=0`); `4` route Auth đạt `docOverflow=0` (chỉ có 1 phần tử nền mờ `aria-hidden="true"` nằm trong vùng `overflow-hidden`).
- **`VERIFIED` (Playwright Automated Suites):**
  - `--project=unit`: **`20 passed (1.1s)`**.
  - `--project=chromium --no-deps` (13 suite: `admin`, `auth-refresh`, `classes-join-flow`, `courses-nested-flow`, `courses-redesign`, `login`, `login-redesign`, `monitoring-integration`, `online-classroom`, `teacher`, `teacher-authoring-and-timer`, `top-navigation`, `visual-identity`): **`58 passed (1.2m)`**.
- **`UNVERIFIED` / Giới hạn môi trường:**
  - Giao diện live với dữ liệu thật cho bài học (`/courses/$courseId/lessons/$lessonId`), phiên làm bài đang diễn ra với camera thật (`/assessments/$assessmentId/attempt/$attemptId`) và phòng học WebRTC đa người dùng qua mạng WAN (do tài khoản seed `user2` chưa có bài học/bài thi đang mở và không có phần cứng webcam/nhiều peer WAN; mới xác minh qua mã nguồn + test Playwright mocked).
  - Các spec cũ phụ thuộc Mailpit (`sign-up.spec.ts`, `user-settings.spec.ts`, `reset-password.spec.ts`) chưa chạy.

### 34.4. Các file đã thay đổi
- Components & Primitives: [Logo.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Common/Logo.tsx), [AdaptivePrimitives.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/DesignSystem/AdaptivePrimitives.tsx), [tabs.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/ui/tabs.tsx), [table.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/ui/table.tsx), [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx), [AdminSuite.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSuite.tsx).
- Hooks & Routes: [useMobile.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useMobile.ts), [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx), [assessments.$assessmentId.attempt.$attemptId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/assessments.$assessmentId.attempt.$attemptId.tsx).
- Build Output: [backend/app/frontend/](file:///c:/Project/Adaptivelearn-AI/backend/app/frontend/index.html).

---

## 35. Chuẩn hóa Bố cục Form Biên soạn Bài học (2026-11-30)

- **Thay đổi trong [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx):**
  - Gom toàn bộ ô nhập liệu (`Tiêu đề bài học`, `Mô tả ngắn`, `Tên hiển thị tài liệu (tùy chọn)`, `Tiêu đề video`, `Đường dẫn lưu trữ / URL video` + nút `Đính kèm`) lên phía trên cụm nút hành động chính trong thẻ **Biên soạn Đề cương & Tài nguyên**.
  - Đặt nút `Tải tài liệu lên` (giữ duy nhất 1 nút) nằm cạnh nút `+ Tạo Bài học`, hỗ trợ đồng thời tạo bài học kèm URL video khi nhập sẵn URL video.
  - Sửa wrap thanh nút hành động header chi tiết khóa học (bỏ `shrink-0`) và chuyển hàng nhập URL video sang `flex-col sm:flex-row` để không bị tràn ngang hoặc cắt placeholder trên viewport `375px`.
  - Sửa race condition giữa `deleteLessonMutation` và `useEffect` chọn bài học khiến khung `Tài nguyên cho:` vẫn hiển thị tài liệu mồ côi khi `Danh sách Bài học (0)` và gây lỗi `"Không thể xóa tài liệu"` (`404`) khi bấm xóa tài liệu của bài học đã bị xóa; cập nhật đồng bộ cache `teacherAuthorLessons`, xóa cache `teacherAuthorLessonDetail`, chuẩn hóa `effectiveAuthorLessonId`, và vô hiệu hóa nút xóa trong lúc `deleteDocumentMutation.isPending`.
- **Kiểm chứng (`VERIFIED`):**
  - `cd frontend; bun run lint` (`103 files`, `0` lỗi), `bunx tsc -p tsconfig.build.json --noEmit` (exit `0`), `bun run build` (`2361 modules`, `1.93s`, cập nhật [backend/app/frontend/](file:///c:/Project/Adaptivelearn-AI/backend/app/frontend/index.html)).
  - Playwright `--project=chromium --no-deps`: [teacher.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/teacher.spec.ts) & [teacher-authoring-and-timer.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/teacher-authoring-and-timer.spec.ts) (**`12 passed (37.7s)`**, bao gồm test hồi quy xóa bài học duy nhất trong trạng thái refetch chậm).

---

## 36. Đồng bộ Tạo Bài học + Tài liệu & Nhất quán Snapshot SQLite trên Vercel (2026-11-30)

- **Nguyên nhân đã xác định qua Production Runtime Logs (`dpl_2GZ1gG59Sa8fvEjRtgfTHa4mpmJA`):**
  1. **Tạo trùng 2 bài học trong luồng biên soạn ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx)):** Khi khóa học chưa có bài học (hoặc đang nhập tiêu đề bài học mới), chọn tệp qua `Tải tài liệu lên` tự động tạo ngay bài học `#1` theo tên tệp; sau đó người dùng bấm `Tạo Bài học` lại tạo thêm bài học `#2` thay vì gộp chung vào 1 bài học.
  2. **Lỗi `404 Lesson not found` ngay sau khi tạo bài học trên Vercel Serverless ([blob_sync.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/blob_sync.py)):** Overwrite cùng pathname `state/adaptivelearn_vercel.db` gặp trễ cache CDN cạnh biên (~1s) và `max_age_seconds = 1.5` bỏ qua kiểm tra snapshot mới giữa các Lambda container.
- **Khắc phục:**
  - Frontend ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx)): Khi khóa học chưa có bài học hoặc đã nhập `Tiêu đề bài học`, chọn tệp qua `Tải tài liệu lên` sẽ giữ tệp đã chọn (hiện chip tên tệp và nút `Bỏ chọn`); bấm `Tạo Bài học` sẽ tạo **duy nhất 1 bài học** kèm tải lên tài liệu (và video nếu có). Vẫn giữ upload ngay khi đã có bài học và không nhập tiêu đề mới.
  - Backend ([blob_sync.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/blob_sync.py)): Dùng pathname snapshot immutable theo millisecond (`state/adaptivelearn_vercel-<ms>-<hex>.db`), kiểm tra snapshot mới nhất trên mỗi API request (`max_age_seconds = 0.0`), và dọn snapshot cũ giữ lại 3 bản gần nhất.
- **Kiểm chứng (`VERIFIED`):**
  - Backend: `.venv/Scripts/python.exe -m ruff check backend/app/db/blob_sync.py backend/tests/test_blob_sync.py` (0 lỗi), `.venv/Scripts/python.exe -m pytest backend/tests/test_blob_sync.py -v` (**`2 passed`**).
  - Frontend: `bun run lint` (`103 files`), `bunx tsc -p tsconfig.build.json --noEmit`, `bun run build` (`2361 modules`, `1.97s`, xuất ra [backend/app/frontend/](file:///c:/Project/Adaptivelearn-AI/backend/app/frontend/index.html)), Playwright `--project=chromium --no-deps` (**`13 passed (44.1s)`**, gồm test hồi quy chọn tệp trước khi tạo bài học).
  - Xác minh trực quan qua ảnh chụp tại `1366x768` và `375x812` không tràn ngang và các nút đúng vị trí.

---

## 37. Thiết kế lại Giao diện Quản trị ADMIN theo Mô hình Sidebar SaaS Dashboard (2026-12-02)

### 37.1. Kiến trúc Component & Thay đổi Đã Triển khai
- **Cấu hình điều hướng tách biệt ([adminNavigation.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/adminNavigation.ts)):**
  - Tổ chức đúng `13` module quản trị thực có trong [AdminSuite.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSuite.tsx) thành `5` nhóm (`Tổng quan`: `/admin/dashboard`; `Quản lý`: `/admin/users`, `/admin/roles`, `/admin/courses`, `/admin/classes`; `Học tập & Đánh giá`: `/admin/lessons`, `/admin/question-bank`, `/admin/assessments`; `AI & Giám sát`: `/admin/analytics`, `/admin/monitoring`, `/admin/ai-configuration`; `Hệ thống`: `/admin/system`, `/admin/audit-logs`), kèm helper `isAdminNavItemActive` & `resolveAdminRouteMeta`. Tuyệt đối không tạo route giả, không thêm role `TEACHER`/`STUDENT`, và không có Adaptive Learning.
- **Hệ thống Component Sidebar Layout dùng chung cho toàn bộ `/admin/*`:**
  - [AdminLayout.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminLayout.tsx): Shell dùng chung gồm Sidebar trái sticky toàn chiều cao viewport, Topbar, nội dung chính (`max-w-7xl`), và Footer; lưu trạng thái thu gọn vào `localStorage` (`adaptivelearn_admin_sidebar_collapsed`), tự thu gọn mặc định ở tablet (`< 1024px`), hỗ trợ `chromeReady` để không remount `<Outlet />` trong lúc kiểm tra RBAC và tự đóng mobile drawer khi chuyển route.
  - [AdminSidebar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSidebar.tsx), [AdminSidebarGroup.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSidebarGroup.tsx), [AdminSidebarItem.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSidebarItem.tsx): Sidebar nền Dark Navy (`#0f172a`), phần Brand (`AdaptiveLearn AI` + `Administration`), navigation nhóm có trạng thái active (`aria-current="page"`), thu gọn chỉ còn icon kèm Radix `Tooltip` khi hover, và Footer hiển thị Avatar, tên tài khoản, badge `ADMIN` và nút `Đăng xuất`.
  - [AdminTopbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminTopbar.tsx), [AdminBreadcrumb.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminBreadcrumb.tsx), [AdminMobileDrawer.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminMobileDrawer.tsx): Topbar chứa nút toggle sidebar / mở drawer, breadcrumb theo route, badge `Quản trị`, [ThemeMenuButton.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Common/ThemeMenuButton.tsx) dùng chung với [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx), và menu tài khoản Admin; Mobile (`< 768px`) mở Radix `Sheet` overlay drawer và tự đóng khi chọn mục.
  - [\_layout.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout.tsx) & [Logo.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Common/Logo.tsx): Áp dụng `AdminLayout` cho `/admin` và `/admin/$section` khi người dùng mang role `ADMIN`; giữ nguyên `TopNavbar` và zero sidebar cho toàn bộ giao diện `USER` cũng như trường hợp `USER` bị từ chối quyền (`Truy cập bị từ chối`) khi truy cập `/admin/*`. Không chỉnh sửa backend, API, DB schema, hay `routeTree.gen.ts`.

### 37.2. Kiểm chứng Thực tế (`2026-12-02`)
- **`VERIFIED` (Biome, TypeScript & Production Build):**
  - `cd frontend; bun run lint` (`112 files`, `0` lỗi).
  - `cd frontend; bunx tsc -p tsconfig.build.json --noEmit` (exit `0`).
  - `cd frontend; bun run build` (`2374 modules transformed`, `993ms`, cập nhật [backend/app/frontend/](file:///c:/Project/Adaptivelearn-AI/backend/app/frontend/index.html)).
- **`VERIFIED` (Playwright Unit & Mocked E2E Suites):**
  - `--project=unit`: **`20 passed`** ([rbac-roles.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/rbac-roles.spec.ts), [monitoring-unit.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/monitoring-unit.spec.ts)).
  - 11 suite mocked Chromium (`admin`, `top-navigation`, `teacher`, `teacher-authoring-and-timer`, `courses-redesign`, `courses-nested-flow`, `classes-join-flow`, `online-classroom`, `auth-refresh`, `login-redesign`, `monitoring-integration`): **`53 passed`** trên 11 bộ mocked (riêng `login.spec.ts` truyền vào cùng lệnh ghi nhận `2 passed / 4 failed` do backend Docker cục bộ chưa chạy; tổng lần chạy đó là `55 passed / 4 failed`). Cụ thể:
    - [admin.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/admin.spec.ts): xác minh `7/7` case gồm toàn bộ `13` route `/admin/*`, active state (`aria-current="page"`), `AdminBreadcrumb`, không lỗi console/overflow trên `1440x900` / `768x1024` / `375x812`, expand/collapse + tooltip + reload persistence, mobile drawer + auto-close, logout, và `Truy cập bị từ chối` cho `USER`.
    - [top-navigation.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/top-navigation.spec.ts): xác minh `4/4` case (3 luồng `USER` giữ nguyên `TopNavbar` & zero sidebar + 1 luồng `ADMIN` dùng Sidebar + Topbar).
    - [visual-identity.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/visual-identity.spec.ts) (`-g "login screen"`): **`1 passed`**.
- **`VERIFIED` (Kiểm tra Trực quan qua Ảnh Chụp Chrome):**
  - Kiểm tra ảnh chụp render thực tế ở `1440x900` (mở rộng & thu gọn `68px`) và `375x812` (mobile drawer): lockup `AdaptiveLearn AI` + `Administration` rõ nét, không cắt chữ, không đè nút đóng drawer.
- **`UNVERIFIED` / Giới hạn Môi trường:**
  - `login.spec.ts` (4 case đăng nhập/đăng xuất với API sống), `visual-identity.spec.ts` (2 case `USER`/`ADMIN` đăng nhập sống), `sign-up.spec.ts`, `user-settings.spec.ts`, `reset-password.spec.ts` chưa chạy đối chứng với backend PostgreSQL/Redis/Mailpit sống (chỉ mới chạy xác minh đầy đủ luồng Admin & RBAC qua Playwright mocked E2E).

---

## 38. Dataset-Driven Synthetic Telemetry & Khắc phục Toàn diện AI Attention Monitoring (2026-12-03)

### 38.1. Kiểm toán Dataset Thực tế & Quy tắc Mapping (`VERIFIED`)
- **Tài liệu đặc tả chi tiết:** [DATASET_SYNTHETIC_TELEMETRY.md](file:///c:/Project/Adaptivelearn-AI/docs/ai/DATASET_SYNTHETIC_TELEMETRY.md) và [AI.md](file:///c:/Project/Adaptivelearn-AI/docs/ai/AI.md).
- **Danh mục 3 tệp CSV thực tế trong `docs/Students Attention Detection Dataset/` (tổng `16,244` dòng dữ liệu hợp lệ):**
  1. `attention_detection_dataset_v1.csv`: `440,743` bytes, `4,000` dòng dữ liệu, `17` cột (`v1_v2_17col`: `no_of_face`, `face_x`, `face_y`, `face_w`, `face_h`, `face_con`, `no_of_hand`, `pose`, `pose_x`, `pose_y`, `phone`, `phone_x`, `phone_y`, `phone_w`, `phone_h`, `phone_con`, `label`).
  2. `attention_detection_dataset_v2.csv`: `650,206` bytes, `6,000` dòng dữ liệu, `17` cột (`v1_v2_17col`).
  3. `attention_detection_dataset_v3.csv`: `1,609,237` bytes, `6,244` dòng dữ liệu, `38` cột (`v3_38col`: dùng `face_present`, `no_of_face`, `face_conf`, `head_pose` có `259` dòng `'None'`, `head_pitch`/`head_yaw`/`head_roll` thang radian nhỏ, `gaze_direction` có `1,179` dòng `'None'`, tọa độ mắt/mũi/miệng/tay/điện thoại và `label`).
- **Chuẩn hóa & Giới hạn dữ liệu:**
  - Chuẩn hóa `normalized_confidence = raw_confidence / 100.0` (`[0, 100] -> [0.0, 1.0]`), từ chối nghiêm ngặt `null`, chuỗi rỗng, `NaN`, `Infinity`, số âm hoặc `> 100`.
  - Mapping sang enum thực tế trong [monitoring.py](file:///c:/Project/Adaptivelearn-AI/backend/app/models/monitoring.py): `no_of_face == 0 -> FACE_ABSENT`, `no_of_face == 1 -> FACE_PRESENT`, `no_of_face >= 2 -> MULTIPLE_FACES_DETECTED`, `pose == "forward" -> HEAD_FORWARD`, `pose == "down" -> HEAD_DOWN`, `pose in {"left", "right", "up"} -> HEAD_AWAY` (+ `HEAD_DIRECTION_CHANGED` khi đổi hướng); lưu `pose_x`/`pose_y`/`pose_roll` làm `signal_metadata`.
  - **Các trường cấm sinh signal giả / cấm làm ground truth:** Toàn bộ nhóm điện thoại (`phone*`), bàn tay (`no_of_hand`, `hand*`), tọa độ hộp giới hạn thô (`face_x/y/w/h`), các dòng `head_pose='None'` / `gaze_direction='None'`, và đặc biệt **cấm dùng cột `label` làm ground truth** (do `label=1` gán cho cả điện thoại/bàn tay và có hàng nghìn dòng `no_of_face=1, pose=forward` mang `label=1`, đồng thời vi phạm nguyên tắc $\text{Observed Signal} \neq \text{Cheating Verdict}$).

### 38.2. Kiến trúc `SyntheticTelemetryGenerator` & Kết quả 10 Kịch bản (`VERIFIED`)
- **Cấu trúc generator tái sử dụng ([synthetic_telemetry.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/synthetic_telemetry.py)):**
  - Dùng đường dẫn tương đối tới `docs/Students Attention Detection Dataset/`, `random.Random(seed)` xác định 100% (cùng `seed` sinh đúng cùng dòng CSV, `client_event_id` và chuỗi `timestamp`), bước thời gian tính động từ `Settings.MONITORING_MEDIAPIPE_FPS` ($\Delta t = 1 / \text{FPS}$), tự chia batch theo `Settings.MONITORING_MAX_SIGNALS_PER_BATCH`, hỗ trợ nạp qua `MonitoringService` và HTTP API `/api/v1/monitoring/sessions/{id}/signals` mà không chèn dữ liệu giả vào DB production.
- **Báo cáo định lượng thực thi (`seed = 20261202`):**
  - `rows_read`: **`16,250`** (`16,244` dòng từ 3 CSV thực tế + `6` dòng CSV lỗi chủ đích trong `SCENARIO_10_INVALID_DATA`)
  - `valid_rows_count`: **`16,244`** (`v1: 4,000`, `v2: 6,000`, `v3: 6,244`)
  - `rejected_rows_count`: **`6`** (`confidence_null: 1`, `confidence_negative: 1`, `confidence_above_100: 1`, `confidence_nan_or_infinity: 1`, `invalid_pose: 1`, `negative_face_count: 1`; cộng thêm 2 payload sai drift thời gian & thiếu `signal_type` bị từ chối ở tầng schema/service)
  - `total_signals_generated`: **`228`**
  - `scenarios_passed` / `scenarios_failed`: **`10 / 0`** (`SCENARIO_01_NORMAL`, `SCENARIO_02_FACE_ABSENCE`, `SCENARIO_03_MULTIPLE_FACES`, `SCENARIO_04_HEAD_AWAY`, `SCENARIO_05_HEAD_DOWN`, `SCENARIO_06_RECOVERY`, `SCENARIO_07_CAMERA_DISABLED`, `SCENARIO_08_TAB_SWITCH`, `SCENARIO_09_MIXED_SIGNALS`, `SCENARIO_10_INVALID_DATA` đều `PASS`).

### 38.3. Các Lỗi Đã Phát hiện, Nguyên nhân Gốc rễ & Cách Khắc phục (`VERIFIED`)
| Mã lỗi | Nguyên nhân gốc rễ trong mã nguồn | Giải pháp khắc phục đã triển khai |
| :--- | :--- | :--- |
| **BUG-01: User 2 tắt camera nhưng Giáo viên nhận cảnh báo `"làm việc riêng"`** | 1) [classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx) chạy `useCameraMonitoring` trên luồng `getUserMedia` riêng biệt, không đồng bộ với `rtc.cameraEnabled`/`rtc.localMediaStream` của WebRTC nên tắt cam trong phòng không dừng MediaPipe và không cập nhật `camera_state`.<br>2) `window.blur` bắn khi hộp thoại quyền trình duyệt/chuyển tiêu điểm xuất hiện (`WINDOW_BLUR` -> `"làm việc riêng"`).<br>3) [teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py) gộp cảnh báo chỉ theo `(class_id, student_id, alert_type="MONITORING_ANOMALY")`, khiến `WINDOW_BLUR` ghi đè trực tiếp dòng cảnh báo `"tắt cam"`.<br>4) `ClassroomService.join_session` đặt nhầm `camera_available` thay vì `camera_disabled` khi vào phòng với cam tắt. | - Đồng bộ `externalCameraEnabled={rtc.cameraEnabled}` & `externalMediaStream={rtc.localMediaStream}` vào [useCameraMonitoring.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts); dừng xử lý frame CV và xóa buffer quang học cũ khi tắt cam mà vẫn giữ `MonitoringSession` `ACTIVE` (không tạo trùng phiên khi bật lại).<br>- Bổ sung `CameraState.CAMERA_STREAM_INTERRUPTED`, `SignalType.CAMERA_DISABLED`, `SignalType.CAMERA_STREAM_INTERRUPTED` (lưu cột `String`, **không cần Alembic migration mới**).<br>- Chặn `WINDOW_BLUR` giả trong lúc `isAcquiringMediaRef` hoặc khi `document.hidden` đã phát `TAB_SWITCH`; lọc bỏ signal quang học trễ tại `MonitoringService.ingest_batch` khi `camera_state == "camera_disabled"` và đồng bộ qua `ClassroomService.update_media_state` -> `record_classroom_camera_state_change`. |
| **BUG-02: Các loại cảnh báo ghi đè nhau & thiếu xử lý phục hồi** | 1) `TeacherRepository.create_or_coalesce_alert` không phân tách theo `notice_category` và `classroom_session_id`/`monitoring_session_id`.<br>2) `MonitoringService._select_realtime_anomaly_spec` chỉ lấy 1 signal ưu tiên cao nhất mỗi batch, làm rớt các loại cảnh báo khác cùng xuất hiện.<br>3) Chưa tự động `RESOLVED` cảnh báo `camera_off`/`camera_unavailable`/`stream_interrupted` khi camera bật lại. | - Cô lập `create_or_coalesce_alert` theo `(class_id, student_id, alert_type, notice_category, classroom_session_id / monitoring_session_id)`, giữ deduplicate cùng loại trong cửa sổ thời gian và bảo toàn `ACKNOWLEDGED` trừ khi tăng mức `severity`.<br>- Nâng cấp `_select_realtime_anomaly_specs` chọn tối đa 1 đại diện cho **mỗi danh mục khác nhau** trong batch.<br>- Bổ sung `_apply_recovery_transitions` tự `RESOLVED` cảnh báo camera khi phục hồi (bắn WS `classroom_attention_notice` status `RESOLVED` + `alert_resolved`) và gắn `recovered=True` cho `absence`/`distracted`/`tab_switch`. |
| **BUG-03: Suy diễn sai Gaze từ góc đầu & thiếu phân biệt chớp mắt / nhắm mắt kéo dài** | 1) `estimateApproximateGaze` trong [mediapipeEngine.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/lib/monitoring/mediapipeEngine.ts) dùng `\|\| headDiverted`, tự bịa `POSSIBLE_OFF_SCREEN_GAZE` ngay cả khi dữ liệu mắt không khả dụng.<br>2) Chưa tách biệt chớp mắt ngắn (`EYES_CLOSED`) với nhắm mắt kéo dài (`PROLONGED_EYE_CLOSURE` $\ge 3.0\text{s}$) và thiếu phát định kỳ `HEAD_DOWN` / `HEAD_AWAY` / `HEAD_FORWARD`. | - Sửa `estimateApproximateGaze` trả về `available: false` khi thiếu dữ liệu blendshape/mống mắt, tuyệt đối không suy diễn ánh nhìn từ hướng đầu.<br>- Bổ sung `evaluateEyeState`, cấu hình `MONITORING_PROLONGED_EYE_CLOSURE_THRESHOLD_SECONDS = 3.0` tại [config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py) và `prolongedEyeClosureMs = 3000` tại [config.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/lib/monitoring/config.ts); loại `EYES_CLOSED` ngắn khỏi chuỗi mất tập trung và chỉ tổng hợp `PROLONGED_EYE_CLOSURE` khi kéo dài $\ge 3.0\text{s}$. |

### 38.4. Danh sách File Đã Sửa / Thêm Mới & Trạng thái Migration
- **Database Migration:** **`NONE`** (giữ nguyên head duy nhất `0011_classroom_bg_monitoring`).
- **Dependency Changes:** **`NONE`** (`pyproject.toml`, `uv.lock`, `frontend/package.json`, `frontend/bun.lock` không thay đổi).
- **Backend đã sửa:** [monitoring.py](file:///c:/Project/Adaptivelearn-AI/backend/app/models/monitoring.py), [config.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/config.py), [detectors.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/detectors.py), [aggregator.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/aggregator.py), [monitoring_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/monitoring_repository.py), [teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py), [service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/service.py), [classroom_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/classroom_service.py).
- **Frontend đã sửa:** [config.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/lib/monitoring/config.ts), [mediapipeEngine.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/lib/monitoring/mediapipeEngine.ts), [useCameraMonitoring.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts), [useClassroomWebRTC.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useClassroomWebRTC.ts), [classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx), [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [MonitoringIntelligencePanel.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/monitoring/MonitoringIntelligencePanel.tsx), và bundle build tại [backend/app/frontend/](file:///c:/Project/Adaptivelearn-AI/backend/app/frontend/index.html).
- **Tests & Docs thêm mới / cập nhật:** [synthetic_telemetry.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/synthetic_telemetry.py), [test_dataset_synthetic_telemetry.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_dataset_synthetic_telemetry.py), [test_monitoring_regressions.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_monitoring_regressions.py), [monitoring-unit.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/monitoring-unit.spec.ts), [online-classroom.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/online-classroom.spec.ts), [DATASET_SYNTHETIC_TELEMETRY.md](file:///c:/Project/Adaptivelearn-AI/docs/ai/DATASET_SYNTHETIC_TELEMETRY.md), [AI.md](file:///c:/Project/Adaptivelearn-AI/docs/ai/AI.md), [README.md](file:///c:/Project/Adaptivelearn-AI/docs/README.md).

### 38.5. Kết quả Kiểm chứng Thực tế (`2026-12-03`)
| Hạng mục | Lệnh thực thi | Kết quả | Trạng thái |
| :--- | :--- | :--- | :--- |
| **Backend Format, Lint & Typecheck** | `.\.venv\Scripts\ruff.exe format --check backend`; `ruff check backend`; `mypy backend/app` | `140 files already formatted`, `All checks passed!`, `Success: no issues found in 95 source files` | `VERIFIED` |
| **Backend Full Pytest Suite** | `.\.venv\Scripts\pytest.exe -q --tb=short` | **`363 passed`**, 49 warnings (`343.15s`), bao gồm `10/10` kịch bản synthetic dataset và toàn bộ `20` case hồi quy bắt buộc | `VERIFIED` |
| **Alembic Migrations** | `.\.venv\Scripts\alembic.exe heads`; `alembic branches`; `alembic upgrade head` (SQLite sạch) | Head duy nhất `0011_classroom_bg_monitoring (head)`, `0` nhánh rẽ, upgrade `0001 -> 0011` exit `0` | `VERIFIED` |
| **Frontend Lint, Typecheck & Build** | `cd frontend; bunx biome check ./; bunx tsc -p tsconfig.build.json --noEmit; bun run build` | `112` tệp `0` lỗi Biome, `0` lỗi TypeScript, đồng bộ `4` tệp WASM MediaPipe, Vite build `2374 modules` (`1.32s`) | `VERIFIED` |
| **Frontend Playwright Unit & E2E** | `bunx playwright test --project=unit` & 11 bộ Chromium mocked (`--project=chromium --no-deps --workers=2`) | **`22 passed`** (unit) + **`51 passed`** (Chromium E2E, gồm kịch bản `Student toggling camera ON -> OFF -> ON`) | `VERIFIED` |
| **Live Two-Browser Full-Stack Check** | Khởi chạy thực tế Alembic + Uvicorn (`:8000`) + Vite (`:5173`) + 2 Chrome context (`user1` Giáo viên & `user2` Học viên + MediaPipe WASM thực + WebSocket thực) | `/health` `200`, `/ready` `200`; `User 2` tắt cam -> `User 1` nhận tức thì `"First User 2: tắt cam"` (`ACTIVE`), `camera_state="camera_disabled"`, **`0` cảnh báo `"làm việc riêng"`**; bật lại cam -> cảnh báo tự `RESOLVED` (`[]`), giữ nguyên `monitoringSessionId` không tạo trùng | `VERIFIED` |
| **Docker Compose Config** | `docker compose -f docker-compose.yml config --quiet` & `deploy/docker-compose.release.yml config --quiet` | Cả 2 cấu hình Compose đều hợp lệ (`exit 0`) | `VERIFIED` |
| **Docker Engine / Live Postgres & Redis Containers** | `docker ps` | `BLOCKED`: Docker Desktop Linux Engine chưa chạy trên máy host (`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.`) | `BLOCKED` |
| **Webcam Vật lý & Mạng WAN Đa Máy** | — | Đã chạy MediaPipe WASM `FaceLandmarker` thực trên luồng fake-device của Chrome (`XNNPACK delegate`); chưa kiểm thử với phần cứng webcam vật lý thật ngoài đời và TURN WAN đa máy | `UNVERIFIED` |

---

## 39. Tinh gọn Nút Thao tác & Hiển thị Khóa học kèm Lớp thuộc Khóa tại Tab Phòng học & Lớp học (2026-12-03)

- **Nguyên nhân đã xác định:**
  - Tại [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), tab `Phòng học & Lớp học` trước đây kiểm tra `classList.length === 0` để hiển thị khối trống `"Chưa có Lớp học được phân công"` kèm 2 nút lớn (`"+ Tạo Lớp học mới"` và `"Tạo Khóa học mới"`) ngay cả khi giảng viên **đã có sẵn khóa học** (ví dụ `"Giải tích"`).
  - Tại [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx), danh sách nhóm khóa học (`groupedClasses`) chỉ được dựng từ `classList`, nên những khóa học chưa mở lớp nào sẽ không xuất hiện cùng các khóa học khác.
- **Khắc phục:**
  - [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx): Chỉ hiển thị khối trống `teacher-empty-classes` khi giảng viên chưa có cả khóa học lẫn lớp học (`classList.length === 0 && manageableCourses.length === 0`, chờ `isCoursesLoading` hoàn tất); khi đã có khóa học, ẩn nút `"Tạo phòng học"` trên header nếu chưa có lớp nào (giữ duy nhất 1 nút `"Tạo lớp học"`) và chuyển thẳng vào `OnlineClassroomHub`.
  - [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx): Hợp nhất toàn bộ `manageableCourses` và `classList` theo từng khóa học để hiển thị mỗi khóa học (trạng thái `Đã xuất bản`/`Bản nháp`, số lượng lớp, liên kết `Biên soạn nội dung`) kèm đầy đủ các thẻ lớp thuộc khóa học đó (hoặc khung trạng thái khóa chưa có lớp kèm nút chọn nhanh khóa khi có nhiều khóa học), đồng thời ẩn mục `"Buổi học sắp tới"` khi chưa tồn tại lớp học nào.
- **Kiểm chứng (`VERIFIED`):**
  - `cd frontend; bunx biome check ./` (`112 files`, `0` lỗi), `bunx tsc -p tsconfig.build.json --noEmit` (exit `0`), `bun run build` (`2374 modules`, `784ms`, đồng bộ [backend/app/frontend/](file:///c:/Project/Adaptivelearn-AI/backend/app/frontend/index.html)).
  - Playwright `--project=chromium --no-deps`: **`28/28 passed`** trên 5 bộ ([teacher.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/teacher.spec.ts) `10/10` gồm test mới cho khóa `"Giải tích"` chưa có lớp & đa khóa học, [classes-join-flow.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/classes-join-flow.spec.ts), [online-classroom.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/online-classroom.spec.ts), [teacher-authoring-and-timer.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/teacher-authoring-and-timer.spec.ts), [top-navigation.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/top-navigation.spec.ts)).

---

## 40. Khắc phục Đồng bộ Cảnh báo Blob WebSocket, Khôi phục MediaPipe Production & Polling Phòng học (2026-12-04)

- **Nguyên nhân đã xác định từ Production Runtime Logs (`dpl_FcQDERdaBcuExo4VprgQXgV4Wyya`):**
  1. **Lỗi `404 Alert not found` khi bấm `"Đã xem"` / `"Đóng"` thông báo:** `VercelSqliteBlobSyncMiddleware` tại [blob_sync.py](file:///c:/Project/Adaptivelearn-AI/backend/app/db/blob_sync.py) chỉ bọc HTTP request, không đồng bộ khi WebSocket `/api/v1/monitoring/ws/{session_id}` ghi `TeacherAlert` vào `/tmp` trên container khác region (`hkg1` vs `sin1`), khiến HTTP `/acknowledge` hoặc `/resolve` không tìm thấy alert.
  2. **Lỗi `404` cho `/models/face_landmarker.task` và `/mediapipe/wasm/*` trên Production:** [.gitignore](file:///c:/Project/Adaptivelearn-AI/.gitignore) loại trừ `*.task` và `wasm/*` khỏi Git trong khi Vercel triển khai trực tiếp từ Git, làm `MediaPipeFaceMonitor.init()` lỗi `404` và chuyển âm thầm về `fallback_unavailable` — khiến mọi nhận diện biến mất (`NO_FACE_DETECTED`) và biểu hiện lạ (`HEAD_AWAY`, `HEAD_DOWN`, `MULTIPLE_FACES_DETECTED`, `PROLONGED_EYE_CLOSURE`, `POSSIBLE_OFF_SCREEN_GAZE`) đều không hoạt động.
  3. **Thẻ `<video>` ẩn bằng `display: none` và WebSocket in-memory khác region:** `<video className="hidden">` tại [classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx) có thể làm trình duyệt ngừng giải mã frame; socket Giáo viên (`sin1`) và Học viên (`hkg1`) tách rời khiến push WS cần kèm polling nhẹ theo phòng học.
- **Khắc phục đã triển khai:**
  - **Đồng bộ SQLite Blob trong WebSocket ([monitoring.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/monitoring.py), [teacher.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/teacher.py), [classrooms.py](file:///c:/Project/Adaptivelearn-AI/backend/app/api/v1/endpoints/classrooms.py)):** Gọi `maybe_refresh_sqlite_from_vercel_blob` khi handshake/trước khi ghi batch và gọi `sync_sqlite_to_vercel_blob` ngay sau khi transaction WebSocket commit xong (`saved_count > 0`).
  - **MediaPipe Same-Origin First + Fallback CDN chính thức & CSP ([main.py](file:///c:/Project/Adaptivelearn-AI/backend/app/main.py), [middleware.py](file:///c:/Project/Adaptivelearn-AI/backend/app/core/middleware.py), [config.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/lib/monitoring/config.ts), [mediapipeEngine.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/lib/monitoring/mediapipeEngine.ts), [useCameraMonitoring.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts)):** Phục vụ `/models` từ `frontend/public/models` nếu thiếu trong `backend/app/frontend/models`; mở CSP tối thiểu cho `https://cdn.jsdelivr.net` & `https://storage.googleapis.com`; bổ sung `resolveReachableAssetUrl` (ưu tiên same-origin, tự fallback sang CDN `@mediapipe/tasks-vision@1.2.3` / `mediapipe-models` nếu trả `404` hoặc `text/html`); giảm nhịp lặp `NO_FACE_DETECTED` & `MULTIPLE_FACES_DETECTED` xuống `3s` và ghi log `mediapipe_cv_init_failed`.
  - **Giao diện Phòng học ([classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx)):** Thay `className="hidden"` bằng `className="pointer-events-none fixed left-0 top-0 h-px w-px opacity-0"`; hiển thị badge trạng thái CV thật cho học viên; giảm `refetchInterval` phòng `LIVE` xuống `5s` kèm chống lặp toast bằng `seenNoticeIdsRef`; dọn sạch notice stale khi backend trả `404` ở `acknowledgeNoticeMutation`/`resolveNoticeMutation`.
- **Kiểm chứng (`VERIFIED`):**
  - **Backend (`VERIFIED`):** `ruff format --check backend` (`140 files`), `ruff check backend` (`0` lỗi), `mypy backend/app` (`95` nguồn Python `0` lỗi), `pytest` trên `test_blob_sync.py`, `test_production_hardening.py`, `test_monitoring_regressions.py`, `test_monitoring_service.py`, `test_classroom_monitoring_lifecycle.py`, `test_dataset_synthetic_telemetry.py` (**`31 passed`**).
  - **Frontend (`VERIFIED`):** `biome check ./` (`112 files`, `0` lỗi), `tsc -p tsconfig.build.json --noEmit` (`0` lỗi), `bun run build` (`2374 modules`, `1.98s`, bundle mới [backend/app/frontend/](file:///c:/Project/Adaptivelearn-AI/backend/app/frontend/index.html)), Playwright `--project=unit` (**`24 passed`** tại [monitoring-unit.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/monitoring-unit.spec.ts) & [rbac-roles.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/rbac-roles.spec.ts)), và Playwright `--project=chromium --no-deps` (**`11 passed`** tại [online-classroom.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/online-classroom.spec.ts) & [monitoring-integration.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/monitoring-integration.spec.ts)).
  - **Môi trường Production thực tế (`UNVERIFIED` đến khi deploy lại):** Chỉ kiểm thử và xác minh cục bộ trong phiên này; chưa push/deploy lên Vercel theo phạm vi công việc hiện tại.

---

## 41. Refactor CV & Attention Monitoring (Phase 09, 2026-12-04)

- **Phạm vi tuân thủ nghiêm ngặt:** Giữ nguyên Phase 09, duy trì đúng `2` vai trò `USER` và `ADMIN`, **không** khôi phục Phase 08 Adaptive Learning, **0** dependency mới, **0** Alembic migration (head giữ nguyên `0011_classroom_bg_monitoring`), **0** chỉnh sửa ORM model hay cấu hình deploy.
- **Chuẩn hóa Computer Vision Frontend ([mediapipeEngine.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/lib/monitoring/mediapipeEngine.ts), [config.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/lib/monitoring/config.ts), [useCameraMonitoring.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/hooks/useCameraMonitoring.ts)):**
  - Xác minh trước bằng unit test ma trận xoay và đồng bộ quy ước dấu `roll` giữa `extractHeadPoseFromMatrix` và `extractHeadPoseFromLandmarks` kèm kiểm tra tính hợp lệ ma trận 4x4 (chiều dài, hữu hạn, trực giao, định thức `[0.85, 1.15]`).
  - Triển khai fallback EAR 6 điểm Euclid (`confidence_basis: "landmark_geometry_proxy"`) và giữ nguyên disclaimer `2 FPS` không đo chớp mắt/PERCLOS.
  - Chuẩn hóa ánh nhìn (`estimateApproximateGaze`) bù góc `roll`, gắn `calibrated: false`, hysteresis `2` frame và tách biệt confidence heuristic thông qua `confidence_basis` + `quality_metadata`.
  - Tách bạch 4 trục trạng thái độc lập (`camera_device_state`, `image_quality_state`, `lens_occlusion_state`, `face_detection_state`), 5 mức ưu tiên chất lượng ảnh (`LOW_VISIBILITY` không bao giờ ánh xạ thành `CAMERA_INTERRUPTED`, `SUSPECTED_LENS_OCCLUSION` yêu cầu đủ `>= 6` frame nền trước khi suy giảm `>= 80%`), và fail-closed khi `MonitoringService.getConfig()` lỗi.
- **Chuẩn hóa Temporal Engine, Giao dịch Đơn Atomic & Explainability Backend ([detectors.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/detectors.py), [aggregator.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/aggregator.py), [service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/monitoring/service.py), [monitoring_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/monitoring_repository.py), [teacher_repository.py](file:///c:/Project/Adaptivelearn-AI/backend/app/repositories/teacher_repository.py)):**
  - Tách độc lập 5 kênh ngắn (`abs`, `away`, `hdown`, `eye`, `mface`), cắt dữ liệu khuyết (`max_step_target=5.5s`, `credit_cap_target=3.5s`, `0s` cho mọi khoảng trống vượt ngưỡng), cô lập `BRIDGE_GAP < 1.5s` (không bắc cầu qua hard break hoặc `multi_face`, không phá chuỗi bởi tín hiệu trực giao `FACE_PRESENT`), đánh giá persistence `MULTIPLE_FACES` hoàn toàn phía server (`2 obs`, `>= 1.5s`, `spacing >= 0.4s`), và cửa sổ trung bình `W_med=60s` + xu hướng `300s` (`alerts_generated=0`).
  - Xử lý ổn định theo event-time với watermark (`L_late_max=15s`), vòng đời `OPEN -> FINALIZABLE -> FINALIZED`, snapshot `config_snapshot` theo thời điểm sự kiện, khóa tuần tự + giao dịch đơn atomic (`acquire_ingestion_locks`, `processed_anomaly_ids`), hysteresis phục hồi (`N_rec=2`, `T_rec=1.5s`, `min_spacing=0.4s`), và `7` trường explainability trên `ClassroomAttentionNoticeResponse` cùng nhãn trung lập hoàn toàn (cấm `"làm việc riêng"`).
- **Bộ kiểm thử & Benchmark bổ sung:**
  - `19` ca kiểm thử bất biến ([test_monitoring_temporal_invariants.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_monitoring_temporal_invariants.py)) + `12` kịch bản benchmark tách biệt 3 tầng (`detector_accuracy: NOT VERIFIED`, `temporal_aggregation_correctness: TESTED`, `attention_inference: NOT MEASURED`) tại [test_monitoring_benchmark.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_monitoring_benchmark.py), [benchmark-monitoring-video.mjs](file:///c:/Project/Adaptivelearn-AI/frontend/scripts/benchmark-monitoring-video.mjs), và [MONITORING_BENCHMARK_PROTOCOL.md](file:///c:/Project/Adaptivelearn-AI/docs/MONITORING_BENCHMARK_PROTOCOL.md).
- **Giới hạn môi trường (`BLOCKED`):** PostgreSQL và Docker Engine cục bộ chưa khởi chạy nên `alembic current` và `docker ps` không thực thi được live đối chứng container trong phiên này.
