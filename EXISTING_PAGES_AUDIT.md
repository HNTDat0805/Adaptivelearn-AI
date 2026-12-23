# EXISTING PAGES AUDIT — AdaptiveLearn AI (eduFocus)

> **Ngày khảo sát:** 2026-12-22
> **Phạm vi:** Toàn bộ `frontend/src/` (31 file route, 29 route điều hướng được), đối chiếu chéo với `backend/app/api/v1/` và `docs/PROJECT_STATUS.md`
> **Lưu ý vị trí tài liệu:** File trạng thái dự án thực tế nằm tại [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) (không có `PROJECT_STATUS.md` ở thư mục gốc).
> **Cơ sở mã nguồn (baseline):** Commit `9f86eb3` trên nhánh `main` **cộng thêm** các thay đổi thiết kế lại giao diện chưa commit (bảng màu **Graphite Monochrome + Amber** & bố cục bất đối xứng 2 cột trên `AuthLayout`, `index.tsx`, `teacher.tsx`, `user.assessments.index.tsx`, `courses.tsx`, `analytics.tsx`, `TopNavbar.tsx`, `_layout.tsx`).
> **Phương pháp kiểm chứng runtime:** Chạy `vite preview` tại `http://127.0.0.1:4173` kết hợp Playwright:
> - `--project=unit`: **38/38 PASS** (`monitoring-unit.spec.ts` + `rbac-roles.spec.ts`).
> - `--project=chromium-mocked` (trình duyệt Chromium thật, API mock): **58/67 PASS, 9/67 FAIL** (chi tiết nguyên nhân từng ca lỗi tại Phần VI).
> - Backend live (PostgreSQL, Redis, SMTP, Backblaze B2), webcam vật lý và WebRTC qua mạng WAN thực tế: **`NOT VERIFIED`** trong phiên khảo sát này.
> **Ràng buộc nghiệp vụ bắt buộc:**
> - **Phase 08 — Adaptive Learning:** `RETIRED / REMOVED`. Không khôi phục và không đề xuất khôi phục.
> - **Phạm vi AI:** Chỉ thực hiện **Attention Monitoring** mang tính quan sát hỗ trợ (`Tín hiệu quan sát ≠ Kết luận gian lận`). AI không tự động kết luận gian lận hay xử phạt học viên.
> - **Tính chất nhiệm vụ:** Khảo sát và lập báo cáo thuần túy (read-only). Không sửa mã nguồn hay triển khai đề xuất.

---

## PHẦN I — PROJECT OVERVIEW

### 1.1. Trạng thái dự án theo `docs/PROJECT_STATUS.md`

Theo [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md), lộ trình chuẩn gồm đúng 12 phase:

| Phase | Tên Phase | Trạng thái | Tóm tắt liên quan trực tiếp đến Frontend |
| :--- | :--- | :--- | :--- |
| Phase 01 | Project Foundation | `VERIFIED` | Cấu trúc repo, lockfiles (`uv.lock`, `bun.lock`), env động. |
| Phase 02 | Architecture & Core Infrastructure | `VERIFIED` | FastAPI + SQLAlchemy 2.0 + PostgreSQL 16 + Redis 7. *(Lưu ý: `docs/PROJECT_STATUS.md` ghi migration đến `0013_split_teacher_student` ở bảng tổng quan và nhắc đến `0015` ở mục Phase 09 — có sự lệch cập nhật tài liệu nhẹ).* |
| Phase 03 | Authentication & RBAC | `VERIFIED` | Argon2id, HS256 JWT, rotation/revocation, 3 role `STUDENT` / `TEACHER` / `ADMIN` (backend còn giữ legacy `USER`). |
| Phase 04 | Course & Learning Management | `VERIFIED` | Khóa học, lớp học, bài học `PUBLISHED`, tải tài liệu, tham gia lớp **chỉ bằng mã lớp (UUID)**. |
| Phase 05 | Assessment System | `VERIFIED` | Tạo bài kiểm tra 2 chế độ (nhập tay / import file `.docx`, `.pdf`, `.txt`, `.md`), cấu hình thi giám sát (`require_camera`, `prevent_tab_switch`, `max_violations`), đồng hồ `server_now`. |
| Phase 06 | Student Learning Experience | `VERIFIED` | Routing lồng nhau `/courses/*`, tiến độ theo `completed_lesson_ids`, trung tâm bài kiểm tra & lịch sử. |
| Phase 07 | Learning Analytics | `VERIFIED` | Thống kê mô tả thuần túy cho sinh viên (`/analytics`, `/history`), không dùng AI suy luận năng lực. |
| **Phase 08** | **AI Adaptive Learning Engine** | **`RETIRED / REMOVED`** | **Đã loại bỏ hoàn toàn** khỏi routes, API và UI. Không còn endpoint `/api/v1/adaptive/*`. |
| Phase 09 | AI Monitoring | `PARTIALLY VERIFIED` | MediaPipe `FaceLandmarker` WASM phía trình duyệt, cảnh báo `TeacherAlert` độc lập, Live Exam Inspector (WebSocket + HTTP DB-relay fallback). **Webcam vật lý & WAN WebRTC vẫn `NOT VERIFIED`.** |
| Phase 10 | Teacher Intelligence | `VERIFIED` | Workspace giảng viên (`/teacher`), quản lý lớp, học viên, đề cương, bài kiểm tra, giám sát thi. |
| Phase 11 | Production Hardening | `PARTIALLY VERIFIED` | Đã triển khai P1–P5 (off-loop Argon2id, Redis Pub/Sub, S3/B2 presigned, WS reconnect). Benchmark PG16+Redis7 live và cron retention purge vẫn `NOT VERIFIED`. |
| Phase 12 | Deployment & Release | `PARTIALLY VERIFIED` / `NOT READY` *(prod)* | Staging Free-Tier đã live (`$0`), Production cutover vẫn `NOT READY` (Render Free `0.15 CPU`, thiếu `pg_dump`/`psql` kiểm chứng backup/restore, env production nhạy cảm chưa xác minh giá trị). |

### 1.2. Công nghệ Frontend (`frontend/package.json`)

- **Core:** React `^19.2.8`, React DOM `^19.2.8`, TypeScript `^6.0.3`, Vite `^8.2.0` (`@vitejs/plugin-react-swc`).
- **Routing & Data:** TanStack Router `^1.170.18` (`@tanstack/router-plugin`), TanStack Query `^5.101.4`, TanStack Table `^8.21.3`, Axios `1.18.0`, `@hey-api/openapi-ts` `0.97.3`.
- **UI & Styling:** Tailwind CSS `^4.2.1` (`@tailwindcss/vite`), `tw-animate-css`, Radix UI (`avatar`, `checkbox`, `dialog`, `dropdown-menu`, `label`, `radio-group`, `scroll-area`, `select`, `separator`, `slot`, `tabs`, `tooltip`), `class-variance-authority`, `clsx`, `tailwind-merge`, `lucide-react` `^1.28.0`, `react-icons` `^5.7.0`, `sonner` `^2.0.7`.
- **Forms & Validation:** `react-hook-form` `^7.84.0`, `@hookform/resolvers` `^5.7.1`, `zod` `^4.4.3`.
- **AI Monitoring (Client CV):** `@mediapipe/tasks-vision` `^1.2.3`.
- **Quality & Test:** Biome `^2.5.6`, Playwright `1.62.1`, `dotenv` `^17.4.2`.
- **Error Boundary:** `react-error-boundary` `^6.1.2`.

### 1.3. Cấu trúc thư mục `frontend/src/`

| Thư mục / Nhóm file | Số lượng | Ghi chú kiểm chứng |
| :--- | :---: | :--- |
| `routes/` | 31 file | 2 layout shell (`__root.tsx`, `_layout.tsx`) + 29 route điều hướng được (sinh tự động ra `routeTree.gen.ts`). |
| `components/Admin/` | 9 file | `AdminSuite.tsx` (4,491 dòng), `AdminLayout.tsx`, `AdminSidebar.tsx`, `AdminSidebarGroup.tsx`, `AdminSidebarItem.tsx`, `AdminMobileDrawer.tsx`, `AdminTopbar.tsx`, `AdminBreadcrumb.tsx`, `adminNavigation.ts`. |
| `components/Classroom/` | 2 file | `MediaStreamElements.tsx`, `ScreenShareTile.tsx` (607 dòng). |
| `components/Common/` | 9 file | `Appearance.tsx`, `AuthLayout.tsx`, `ErrorComponent.tsx`, `Footer.tsx`, `Logo.tsx`, `NotFound.tsx`, `RoleGuard.tsx`, `ThemeMenuButton.tsx`, `ThemeProvider.tsx`. |
| `components/DesignSystem/` | 1 file | `AdaptivePrimitives.tsx` (659 dòng). |
| `components/Monitoring/` | 2 file | `CameraMonitoringBadge.tsx` (438 dòng), `MonitoringIntelligencePanel.tsx` (554 dòng). |
| `components/Navigation/` | 1 file | `TopNavbar.tsx` (749 dòng). |
| `components/Student/` | 2 file | `StudentAssessmentCard.tsx`, `StudentClassCards.tsx`. |
| `components/Teacher/` | 5 file | `OnlineClassroomHub.tsx` (1,687 dòng), `AssessmentCreatorPanel.tsx` (1,385 dòng), `LiveExamProctoringTab.tsx`, `LiveStudentInspectorSheet.tsx` (1,570 dòng), `TeacherAttemptReviewDialog.tsx`. |
| `components/UserSettings/` | 4 file | `UserInformation.tsx`, `ChangePassword.tsx`, `DeleteAccount.tsx`, `DeleteConfirmation.tsx`. |
| `components/ui/` | 22 file | Các primitive shadcn/Radix: `alert`, `avatar`, `badge`, `button`, `card`, `checkbox`, `dialog`, `dropdown-menu`, `form`, `input`, `label`, `loading-button`, `password-input`, `progress`, `select`, `separator`, `sheet`, `skeleton`, `sonner`, `table`, `tabs`, `tooltip`. |
| `client/` | 16 file | SDK sinh tự động từ OpenAPI (`sdk.gen.ts`, `types.gen.ts`, `client.gen.ts`, `core/*`). **Đã cũ** — thiếu nhiều endpoint mới. |
| `services/` | 7 file | `accountService.ts`, `adminService.ts`, `authSession.ts`, `classroomService.ts`, `documentService.ts`, `monitoringService.ts`, `teacherService.ts`. |
| `hooks/` | 5 file | `useAuth.ts`, `useCameraMonitoring.ts` (2,191 dòng), `useClassroomWebRTC.ts`, `useCustomToast.ts`, `useMobile.ts`. |
| `lib/monitoring/` | 2 file | `config.ts`, `mediapipeEngine.ts`. |
| `utils/` | 4 file | `activeClassroom.ts`, `index.ts`, `roles.ts`, `violationLabels.ts`. |
| `contexts/` | **0** | **KHÔNG TỒN TẠI.** Context được đặt inline (`ThemeProvider.tsx`, `ui/form.tsx`, `ui/tabs.tsx`). |
| `types/` | **0** | **KHÔNG TỒN TẠI.** DTO nằm ở `client/types.gen.ts` và khai báo cục bộ trong từng service/util. |

### 1.4. Hệ thống Routing, Entrypoint & Shell

- **Entrypoint (`frontend/src/main.tsx:21–88`):**
  - Đọc `VITE_API_URL`; nếu host trình duyệt khác `localhost` nhưng `VITE_API_URL` trỏ `localhost`/`127.0.0.1` thì fallback về `""` (same-origin proxy).
  - Cài `installAuthInterceptors(client.instance, apiBaseUrl)` xử lý refresh token single-flight (`services/authSession.ts`).
  - `QueryClient`: không retry cho `401/403/404`, các lỗi khác retry tối đa 1 lần; mọi `401` global gọi `clearSessionTokens()` và redirect cứng `/login`.
  - Provider stack: `StrictMode` → `ThemeProvider` (`defaultTheme="light"`, `storageKey="vite-ui-theme"`) → `QueryClientProvider` → `RouterProvider` + `<Toaster richColors closeButton />`.
- **Root route (`frontend/src/routes/__root.tsx`):** `HeadContent`, `Outlet`, `NotFound`, `ErrorComponent`; chỉ lazy-load TanStack Devtools khi `import.meta.env.DEV && VITE_ENABLE_DEVTOOLS === "true"`.
- **Layout shell (`frontend/src/routes/_layout.tsx`):**
  - `beforeLoad` kiểm tra `isLoggedIn()` → nếu chưa đăng nhập thì redirect `/login`.
  - Nhánh **Admin** (`/admin` hoặc `/admin/*` khi `isAdmin || isUserLoading`): render `<AdminLayout chromeReady={isAdmin}>` (sidebar trái gập gọn tối `#0f0f10` + `AdminTopbar` + `Footer`, `max-w-7xl`).
  - Nhánh **Student / Teacher / Shared**: render `<TopNavbar />` (`max-w-[1400px]`, menu desktop căn giữa) + banner quay lại phòng học đang mở (`active-classroom-banner`, nếu có phiên trong `sessionStorage`) + `<main>` (`max-w-[1400px]`) + `<Footer />`.

### 1.5. Tổng quan Vai trò (RBAC)

- **3 vai trò hợp lệ phía Frontend (`frontend/src/utils/roles.ts:15–19`):** `STUDENT`, `TEACHER`, `ADMIN`.
- **Lưu ý lệch backend:** `SystemRole.USER` vẫn còn trong enum `roles.ts:11` nhưng bị loại khỏi `ALLOWED_SYSTEM_ROLES`, trong khi backend (`backend/app/core/authorization.py:67`) vẫn chấp nhận `USER`.
- **Phân quyền chi tiết (Permission) CHƯA được thực thi ở runtime** — xem chi tiết tại Phần III.F và `CRIT-01`.

### 1.6. Tổng quan Design System

- **Typography (`frontend/index.html:15`, `frontend/src/index.css`):** `Be Vietnam Pro` (chỉ tải weights **400, 500, 600**) và `JetBrains Mono` (**400, 500**).
- **Bảng màu ("Graphite Monochrome + Amber Accent"):**
  - Light: `--background: #fafafa`, `--surface/#card: #ffffff`, `--surface-secondary: #f4f4f5`, `--primary: #18181b`, `--ai-accent/--brand-amber: #b45309`, `--brand-sky: #f59e0b`, `--sidebar: #0f0f10`.
  - Dark: `--background: #111113`, `--surface/#card: #18181b`, `--primary: #f4f4f5`, `--primary-foreground: #18181b`, `--ai-accent/--ring: #f59e0b`.
- **Radius:** `--radius: 0.625rem` (`sm` 6px, `md` 8px, `lg` 10px, `xl` 14px).
- **Motion:** Có `@media (prefers-reduced-motion: reduce)` toàn cục (`index.css:278–293`).

---

## PHẦN II — COMPLETE PAGE INVENTORY

### 2.1. Bảng kiểm kê đầy đủ 29 Route điều hướng được (`routeTree.gen.ts`)

*(Không tính 2 file layout shell: `frontend/src/routes/__root.tsx` và `frontend/src/routes/_layout.tsx`. Tổng số file trong `frontend/src/routes/` = **31 file**.)*

| STT | Role | Tên trang | Route | Source file | Trạng thái |
| :---: | :--- | :--- | :--- | :--- | :--- |
| 1 | Public | Đăng nhập | `/login` | `frontend/src/routes/login.tsx` | `PARTIALLY VERIFIED` *(3 test `login-redesign.spec.ts` fail do assertion cũ lệch layout 2 cột mới)* |
| 2 | Public | Đăng ký tài khoản | `/signup` | `frontend/src/routes/signup.tsx` | `VERIFIED (Mocked Chromium)` *(chưa kiểm live API)* |
| 3 | Public | Đăng ký tài khoản *(alias → `/signup`)* | `/register` | `frontend/src/routes/register.tsx` | `SOURCE-ONLY (Live Backend NOT VERIFIED)` |
| 4 | Public | Khôi phục mật khẩu | `/recover-password` | `frontend/src/routes/recover-password.tsx` | `PARTIALLY VERIFIED (Mocked Navigation)` *(SMTP live `NOT VERIFIED`)* |
| 5 | Public | Quên mật khẩu *(alias → `/recover-password`)* | `/forgot-password` | `frontend/src/routes/forgot-password.tsx` | `SOURCE-ONLY (Live Backend NOT VERIFIED)` |
| 6 | Public | Đặt lại mật khẩu (qua token email) | `/reset-password` | `frontend/src/routes/reset-password.tsx` | `SOURCE-ONLY (Live Backend NOT VERIFIED)` *(có `reset-password.spec.ts` nhưng không nằm trong project `chromium-mocked`)* |
| 7 | Shared (Auth) | Cài đặt tài khoản | `/settings` | `frontend/src/routes/_layout/settings.tsx` | `PARTIALLY VERIFIED (Mocked Chromium)` *(có `user-settings.spec.ts` ngoài `chromium-mocked`)* |
| 8 | Shared (Auth) | Hồ sơ cá nhân *(alias → `/settings`)* | `/user/profile` | `frontend/src/routes/_layout/user.profile.tsx` | `SOURCE-ONLY (Live Backend NOT VERIFIED)` |
| 9 | Shared (Host/Student) | Phòng học trực tuyến (Lobby / Live / Summary) | `/classroom/$sessionId` | `frontend/src/routes/_layout/classroom.$sessionId.tsx` | `VERIFIED (Mocked Chromium)` *(11/11 `online-classroom.spec.ts` PASS; webcam/WAN WebRTC thật `NOT VERIFIED`)* |
| 10 | STUDENT *(Admin/Dual)* | Bảng điều khiển học tập | `/` | `frontend/src/routes/_layout/index.tsx` | `PARTIALLY VERIFIED` *(`login-redesign.spec.ts` fail regex greeting cũ; `top-navigation.spec.ts` fail màu nền `#fafafa` mới)* |
| 11 | STUDENT *(Admin/Dual)* | Bảng điều khiển học tập *(alias → `/`)* | `/user/dashboard` | `frontend/src/routes/_layout/user.dashboard.tsx` | `VERIFIED (Mocked Chromium)` *(dùng chung component với `/`)* |
| 12 | STUDENT *(Admin/Dual)* | Danh sách lớp học đã tham gia | `/courses` | `frontend/src/routes/_layout/courses.tsx` | `PARTIALLY VERIFIED` *(1 test `courses-redesign.spec.ts` fail do bỏ dấu chấm cuối câu)* |
| 13 | STUDENT *(Admin/Dual)* | Danh sách lớp học *(alias → `/courses`)* | `/user/courses` | `frontend/src/routes/_layout/user.courses.index.tsx` | `PARTIALLY VERIFIED` *(cùng component `/courses`, `<title>` lỗi thời)* |
| 14 | STUDENT / TEACHER / ADMIN | Chi tiết khóa học & đề cương lớp | `/courses/$courseId` | `frontend/src/routes/_layout/courses.$courseId.tsx` | `VERIFIED (Mocked Chromium)` *(`courses-nested-flow.spec.ts`, `classes-join-flow.spec.ts`, `student-assessments-hub.spec.ts` PASS)* |
| 15 | STUDENT / TEACHER / ADMIN | Chi tiết khóa học *(alias → `/courses/$courseId`)* | `/user/courses/$courseId` | `frontend/src/routes/_layout/user.courses.$courseId.tsx` | `SOURCE-ONLY` *(re-export `/courses/$courseId`)* |
| 16 | STUDENT / TEACHER / ADMIN | Học bài (Video / Nội dung / Tài liệu) | `/courses/$courseId/lessons/$lessonId` | `frontend/src/routes/_layout/courses.$courseId.lessons.$lessonId.tsx` | `VERIFIED (Mocked Chromium)` *(`courses-nested-flow.spec.ts` PASS; stream video thật `NOT VERIFIED`)* |
| 17 | STUDENT / TEACHER / ADMIN | Học bài rút gọn *(alias không có `$courseId`)* | `/user/learn/$lessonId` | `frontend/src/routes/_layout/user.learn.$lessonId.tsx` | `SOURCE-ONLY` *(có lỗi back-link khi fetch fail)* |
| 18 | STUDENT *(Admin/Dual)* | Trung tâm Kiểm tra & Đánh giá | `/user/assessments` | `frontend/src/routes/_layout/user.assessments.index.tsx` | `PARTIALLY VERIFIED` *(1 test `student-assessments-hub.spec.ts` timeout do `fieldset`→role `group` + bố cục mới)* |
| 19 | STUDENT / TEACHER / ADMIN | Chi tiết / Quy chế & Bắt đầu bài kiểm tra | `/assessments/$assessmentId` | `frontend/src/routes/_layout/assessments.$assessmentId.tsx` | `VERIFIED (Mocked Chromium)` *(bỏ sót guard với pure TEACHER)* |
| 20 | STUDENT / TEACHER / ADMIN | Chi tiết bài kiểm tra *(alias)* | `/user/assessments/$assessmentId` | `frontend/src/routes/_layout/user.assessments.$assessmentId.tsx` | `SOURCE-ONLY` *(re-export `/assessments/$assessmentId`)* |
| 21 | STUDENT *(Admin/Dual)* | Làm bài kiểm tra (Runner + Giám sát thi) | `/assessments/$assessmentId/attempt/$attemptId` | `frontend/src/routes/_layout/assessments.$assessmentId.attempt.$attemptId.tsx` | `VERIFIED (Mocked Chromium)` *(9/9 `exam-proctoring.spec.ts` + timer PASS; camera/WAN thật `NOT VERIFIED`)* |
| 22 | STUDENT / TEACHER / ADMIN | Kết quả bài kiểm tra | `/assessments/$assessmentId/result/$attemptId` | `frontend/src/routes/_layout/assessments.$assessmentId.result.$attemptId.tsx` | `VERIFIED (Mocked Chromium)` *(chưa có xem lại từng câu hỏi)* |
| 23 | STUDENT *(Admin/Dual)* | Bài tập & Lộ trình học phần | `/user/assignments` | `frontend/src/routes/_layout/user.assignments.tsx` | `VERIFIED (Mocked Chromium)` *(`ux-redesign-responsive.spec.ts`)* |
| 24 | STUDENT *(Admin/Dual)* | Lịch sử học tập & nộp bài | `/history` | `frontend/src/routes/_layout/history.tsx` | `VERIFIED (Mocked Chromium)` *(có bug xử lý lượt `IN_PROGRESS`)* |
| 25 | STUDENT *(Admin/Dual)* | Phân tích học tập | `/analytics` | `frontend/src/routes/_layout/analytics.tsx` | `VERIFIED (Mocked Chromium)` *(có lỗi skeleton 5→4 & tooltip hover)* |
| 26 | STUDENT *(Admin/Dual)* | Phân tích học tập *(alias → `/analytics`)* | `/user/analytics` | `frontend/src/routes/_layout/user.analytics.tsx` | `SOURCE-ONLY` *(re-export `/analytics`)* |
| 27 | TEACHER / ADMIN | Không gian Giảng dạy (5 tab con) | `/teacher` | `frontend/src/routes/_layout/teacher.tsx` | `PARTIALLY VERIFIED` *(3 test `teacher.spec.ts` / `teacher-authoring-and-timer.spec.ts` fail do 2 input file & rail trái lặp tên lớp)* |
| 28 | ADMIN | Bảng điều khiển Quản trị (mặc định `dashboard`) | `/admin/` | `frontend/src/routes/_layout/admin.index.tsx` | `VERIFIED (Mocked Chromium)` *(`admin.spec.ts`, `top-navigation.spec.ts`, `ux-redesign-responsive.spec.ts`)* |
| 29 | ADMIN | Trung tâm Quản trị động (13 `$section`) | `/admin/$section` | `frontend/src/routes/_layout/admin.$section.tsx` | `PARTIALLY VERIFIED` *(xem bảng 2.3 — nhiều section là read-only / stub)* |

### 2.2. Bảng phụ: 5 Tab nội bộ dưới `/teacher?tab=*`

| Tab (`?tab=`) | Alias | Component chính | Có trên `TopNavbar`? | Trạng thái |
| :--- | :--- | :--- | :---: | :--- |
| `classroom` *(mặc định)* | — | `OnlineClassroomHub.tsx` | Có (`Lớp học của tôi`) | `VERIFIED (Mocked Chromium)` |
| `proctoring` | — | `LiveExamProctoringTab.tsx` + `LiveStudentInspectorSheet.tsx` + `MonitoringIntelligencePanel.tsx` | Có (`Giám sát thi`) | `VERIFIED (Mocked Chromium)` *(camera/WAN thật `NOT VERIFIED`)* |
| `assessments` | — | `AssessmentCreatorPanel.tsx` + `TeacherAttemptReviewDialog.tsx` | Có (`Đánh giá`) | `VERIFIED (Mocked Chromium)` *(thiếu edit/chấm tay/NG câu hỏi)* |
| `roster` | — | Inline trong `teacher.tsx:1609–1831` | Có (`Học viên`) | `VERIFIED (Mocked Chromium)` *(thiếu loading state & debounce)* |
| `syllabus` | `courses` | Inline trong `teacher.tsx:1833–2424` | **KHÔNG** *(chỉ vào từ thẻ/chi tiết lớp)* | `PARTIALLY VERIFIED` *(2 test upload tài liệu fail do thêm input video)* |

### 2.3. Bảng phụ: 13 Section nội bộ dưới `/admin/$section` (`AdminSuite.tsx`)

| # | `$section` | Nhóm Sidebar | Mức độ hoàn thiện thực tế | Trạng thái |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `dashboard` | Tổng quan | Read-only KPIs + danh sách mới nhất + health + AI status | `PARTIALLY VERIFIED` *(thiếu error UI, đếm bài KT chỉ 10 khóa đầu)* |
| 2 | `users` | Quản lý | **Full CRUD** (server search, role filter, pagination) | `VERIFIED (Mocked Chromium)` *(bug ghi đè multi-role)* |
| 3 | `roles` | Quản lý | Ma trận quyền 3 role (lưu DB qua `PUT`) | **`UI WIRED, NO RUNTIME EFFECT`** *(xem `CRIT-01`)* |
| 4 | `courses` | Quản lý | Create / Publish toggle / Delete (thiếu Edit title/desc) | `SOURCE-ONLY` *(thiếu empty/error state & pagination)* |
| 5 | `classes` | Quản lý | **Full CRUD + Roster** (ghi danh / gỡ HV, sao chép UUID) | `VERIFIED (Mocked Chromium)` |
| 6 | `lessons` | Học tập & Đánh giá | **STUB / Directory** — chỉ hiện lưới thẻ khóa học dẫn sang `/user/courses/$courseId` | `STUB / INCOMPLETE` |
| 7 | `question-bank` | Học tập & Đánh giá | **Read-only table** theo khóa học (không CRUD, không tìm kiếm/phân trang) | `STUB / INCOMPLETE` |
| 8 | `assessments` | Học tập & Đánh giá | **Read-only table** theo khóa học (không CRUD, không tìm kiếm/phân trang) | `STUB / INCOMPLETE` |
| 9 | `analytics` | AI & Giám sát | **STUB** — tái sử dụng `GET /teacher/classes`, không có biểu đồ hay số liệu học thuật | `STUB / INCOMPLETE` |
| 10 | `monitoring` | AI & Giám sát | Thông tin chính sách + 2 card đọc `/monitoring/config` (không có danh sách phiên/log) | `STUB / INCOMPLETE` |
| 11 | `ai-configuration` | AI & Giám sát | 2 card tĩnh env + form `PUT /monitoring/config` | `PARTIALLY VERIFIED` *(xung đột giá trị tĩnh vs runtime)* |
| 12 | `system` | Hệ thống | Bảng health 4 thành phần (`application`, `database`, `redis`, `storage`) | `SOURCE-ONLY` *(không có error state)* |
| 13 | `audit-logs` | Hệ thống | Log phân trang + lọc action (thiếu 7 action mới) + **Purge retention** | `SOURCE-ONLY` *(live DB purge `NOT VERIFIED`)* |
| — | *`$section` không hợp lệ* | — | **Im lặng fallback** về `AdminOverviewDashboard` (không 404/redirect) | `BUG / INCONSISTENT` |

---

## PHẦN III — PAGE-BY-PAGE ANALYSIS

### A. Nhóm Public & Authentication (6 route)

#### A1. `/login` (`frontend/src/routes/login.tsx`)
- **Thông tin cơ bản:** Public. Guard `beforeLoad`: nếu `isLoggedIn()` → redirect `/`. Dùng `AuthLayout.tsx` (bố cục 2 cột desktop: cột trái giới thiệu + bản xem trước tối giản, cột phải thẻ form).
- **Chức năng:**
  - *Hoạt động:* Form email + mật khẩu (`react-hook-form` + `zod`, `mode: "onBlur"`), bật/tắt hiện mật khẩu (`PasswordInput`), `LoadingButton`, inline `role="alert"` (`data-testid="login-error-alert"`) dịch lỗi `"Invalid email or password"`, reset lỗi khi gõ (`onChange`), liên kết `/recover-password` và `/signup`.
  - *Chưa hoàn thiện / Lệch:* Mật khẩu validate `min(6)` (`login.tsx:31`) trong khi đăng ký/đặt lại dùng `min(8)`. Dùng `z.string().email()` cũ (Zod v4). Bắn **trùng 2 thông báo lỗi** khi sai mật khẩu (inline tiếng Việt + toast tiếng Anh từ `useAuth.ts:108`).
- **API:** `POST /api/v1/auth/login` (qua `useAuth().loginMutation`).
- **Điều hướng & Redirect:** `useAuth.ts:95–107` chuyển pure `TEACHER` → `/teacher`, **nhưng chuyển `ADMIN` và dual-role `TEACHER+STUDENT` sai** (Admin → `/` thay vì `/admin/dashboard`, Dual → `/teacher` lệch `TopNavbar.tsx:350`).
- **UI/UX & Responsive:** Cột trái desktop ẩn dưới `lg` (`hidden lg:flex`), mobile có logo ở header phải; 1 `<footer>` duy nhất. Heading `<h2>` trong `<aside>` xuất hiện trước `<h1>` trong `<main>` (`AuthLayout.tsx:33`).
- **Trạng thái kiểm chứng:** `PARTIALLY VERIFIED` — `login-redesign.spec.ts` fail 3 test do assertion cũ kiểm tra card căn giữa, brand trên card và greeting có dấu phẩy. Live API: `NOT VERIFIED`.

#### A2. `/signup` & `/register` (`frontend/src/routes/signup.tsx`, `frontend/src/routes/register.tsx`)
- **Thông tin cơ bản:** Public. `/register` re-export `SignUp`. Guard `beforeLoad`: redirect `/` nếu đã đăng nhập.
- **Chức năng:** Chọn vai trò (`STUDENT` mặc định / `TEACHER` qua 2 thẻ `aria-pressed`), họ tên, email (`z.email()`), mật khẩu (`min(8)`), xác nhận mật khẩu. Submit gọi `POST /api/v1/auth/register` rồi chuyển `/login`.
- **Vấn đề:** Thiếu `noValidate` trên `<form>` (`signup.tsx:90`). Thiếu toast báo thành công trước khi chuyển về `/login`. `<FormLabel>` ở field `role` (`signup.tsx:112–158`) không gắn với `<FormControl>` (nên dùng `fieldset/legend` hoặc `radiogroup`).
- **Trạng thái kiểm chứng:** `VERIFIED (Mocked Chromium)` qua `top-navigation.spec.ts:292` (riêng `/register` là `SOURCE-ONLY`).

#### A3. `/recover-password` & `/forgot-password` (`frontend/src/routes/recover-password.tsx`, `frontend/src/routes/forgot-password.tsx`)
- **Thông tin cơ bản:** Public. `/forgot-password` re-export `RecoverPassword`. Guard redirect `/` nếu đã đăng nhập.
- **Chức năng:** Form nhập email (`useState` + native `required`) gọi `POST /api/v1/auth/password-recovery` (`AccountService.requestPasswordRecovery`). Khi thành công đổi sang hộp `role="status"` hướng dẫn kiểm tra email.
- **Vấn đề:** Khác hẳn kiểu form của `login`/`signup` (không dùng RHF+Zod, không dùng `LoadingButton`, input mặc định `h-9 rounded-md` không có icon). `services/authSession.ts:116–124` chưa đưa `/auth/password-recovery` vào `isPublicAuthPath`.
- **Trạng thái kiểm chứng:** `PARTIALLY VERIFIED` (điều hướng OK; gửi email SMTP thực tế `NOT VERIFIED`).

#### A4. `/reset-password` (`frontend/src/routes/reset-password.tsx`)
- **Thông tin cơ bản:** Public. `validateSearch` đọc `{ token: string }`; thiếu token thì redirect im lặng về `/login` (không có cảnh báo). **Không** redirect nếu user đang đăng nhập.
- **Chức năng:** Nhập mật khẩu mới + xác nhận (`minLength={8}`), gọi `POST /api/v1/auth/reset-password`, sau đó xóa token + `queryClient.clear()` + chuyển `/login`.
- **Vấn đề:** Heading vẫn căn giữa + `font-bold` (faux-bold do chỉ load weight 400–600), dùng `useState` + toast, không có `isPublicAuthPath` exclusion trong `authSession.ts`.
- **Trạng thái kiểm chứng:** `SOURCE-ONLY (Live Backend NOT VERIFIED)`.

---

### B. Nhóm Shared Account & Online Classroom (3 route)

#### B1. `/settings` & `/user/profile` (`frontend/src/routes/_layout/settings.tsx`, `frontend/src/routes/_layout/user.profile.tsx`)
- **Thông tin cơ bản:** Yêu cầu đăng nhập (`_layout`). `/user/profile` render chung `UserSettings` nhưng tiêu đề gây hiểu nhầm là *"Hồ sơ cá nhân & Phiên đăng nhập - eduFocus"* (chưa có UI quản lý phiên đăng nhập).
- **Chức năng (3 tab underline):**
  1. `Hồ sơ của tôi` (`UserInformation.tsx`): Xem/chỉnh sửa `full_name` & `email` qua `PATCH /api/v1/auth/me`. *(Không hiển thị vai trò người dùng.)*
  2. `Mật khẩu` (`ChangePassword.tsx`): Đổi mật khẩu (`POST /api/v1/auth/change-password`, validate >=8 ký tự, khác mật khẩu cũ) + nút gửi email đặt lại (`POST /api/v1/auth/password-recovery`).
  3. `Tài khoản` (`DeleteAccount.tsx` + `DeleteConfirmation.tsx`): Xóa tài khoản xác thực bằng mật khẩu hiện tại (`DELETE /api/v1/auth/me`), xóa session & điều hướng `/login`.
- **Vấn đề:** `TopNavbar` hiển thị cả `"Hồ sơ cá nhân"` và `"Cài đặt"` cạnh nhau dù trỏ cùng 1 trang. `settings.tsx:30–32` trả `null` khi `!currentUser` (màn hình trắng lúc tải lại thay vì skeleton). `UserInformation.tsx:24–35` đăng ký trùng `queryKey: ["currentUser"]` với `queryFn` nuốt lỗi (`return null`), xung đột với `useAuth.ts`. Nhảy cấp heading `<h1>` → `<h3>`.
- **Trạng thái kiểm chứng:** `PARTIALLY VERIFIED` (đã test qua smoke/flow cục bộ; `user-settings.spec.ts` không nằm trong `chromium-mocked`; live backend `NOT VERIFIED`).

#### B2. `/classroom/$sessionId` (`frontend/src/routes/_layout/classroom.$sessionId.tsx` — 2,175 dòng)
- **Thông tin cơ bản:** Shared (Teacher Host / Student / Admin). Không dùng `StudentRouteGuard`. Có `beforeLoad` thừa kiểm tra `localStorage.getItem("access_token")` thô thay vì `isLoggedIn()`.
- **Chức năng (3 giai đoạn):**
  1. **Lobby / Waiting Room (`916–1122`):** Xem trước camera/mic (`MediaStreamVideo`), bật/tắt mic/cam theo quyền phòng, chi tiết buổi học, sao chép link mời. Host bấm **"Bắt đầu & Vào phòng học"**; Student bấm **"Tham gia buổi học"** hoặc đợi Host.
  2. **Active Live Meeting (`1124–2174`):**
     - **WebRTC P2P Mesh (`useClassroomWebRTC`):** Unified Plan 3 transceiver (audio, camera, screen share), WS signaling chính + HTTP DB-relay fallback tự động.
     - **Bố cục sân khấu:** Lưới thích ứng (1/2/3 cột) hoặc Spotlight + filmstrip khi ghim; tự spotlight chia sẻ màn hình.
     - **`ScreenShareTile`:** Zoom 100–300% (toolbar, wheel, `+/-`/`0`, double-click), drag-pan, ghim, fullscreen.
     - **`MediaStreamAudio`:** Mount cố định ngoài vùng đổi layout để không ngắt âm thanh; banner mở khóa autoplay.
     - **Giám sát quan sát nền cho Student (`useCameraMonitoring`):** Tái sử dụng stream camera qua `<video>` 1×1 ẩn kèm thông báo minh bạch (*chỉ lưu tín hiệu tham khảo, không lưu video*).
     - **Bảng thông báo chú ý cho Host (`1468–1636`):** Xem mức độ, dialog giải thích bằng chứng (`source_observation_ids`), **"Đã xem"** (`acknowledgeAlert`), **"Đóng"** (`resolveAlert`), công tắc tắt thông báo (`sessionStorage`).
     - **Panel phụ:** Danh sách người tham gia + Chat thời gian thực.
     - **Thanh điều khiển dưới:** Mic, Cam, Chia sẻ màn hình, Copy invite, Danh sách, Chat, Rời phòng, Kết thúc buổi học (Host, có dialog xác nhận).
  3. **Ended / Cancelled Summary (`810–911`):** Host xem `monitoring_summary` trung lập + lịch sử chat chỉ đọc.
- **API & WebSocket:** `GET/POST /api/v1/classrooms/sessions/{id}`, `/lobby`, `/join`, `/media-state`, `/leave`, `/end`, `/messages`, `WS /api/v1/classrooms/ws/{id}`, fallback `GET/POST .../signals`, `POST /api/v1/teacher/alerts/{id}/acknowledge|resolve`.
- **Vấn đề:** File monolithic 2,175 dòng; polling toàn bộ session mỗi **2.5 giây** ngay cả khi WS đang kết nối (`167–171`) và ghi đè snapshot lên state realtime; chat không tự cuộn xuống cuối; panel thông báo Host đẩy dọc vùng video; `leaveMutation.onError` nuốt lỗi; nhãn công tắc đảo ngược ngữ nghĩa (`"Tắt thông báo"` bật = đang tắt); `MediaStreamVideo` chưa gán `srcObject = null` khi unmount.
- **Trạng thái kiểm chứng:** `VERIFIED (Mocked Chromium)` — **11/11** bài trong `online-classroom.spec.ts` PASS. Webcam vật lý & WAN WebRTC thật: **`NOT VERIFIED`**.

---

### C. Nhóm STUDENT (17 route — 11 trang chuẩn + 6 alias)

#### C1. `/` & `/user/dashboard` (`index.tsx`, `user.dashboard.tsx`)
- **Chức năng:** Banner phòng học trực tuyến đang/sắp mở, card **Tiếp tục học** (viền trái hổ phách, `MasteryIndicator`), mục **Bài kiểm tra & Kỳ thi hiện có** (tối đa 4 bài ưu tiên `IN_PROGRESS` trước), lưới **Lớp đang học** (2 cột), cột phải sticky (tổng quan tiến độ 3 hàng, tối đa 3 kết quả gần đây, liên kết nhanh Lịch sử / Phân tích; hoặc hướng dẫn 3 bước khi chưa có lớp).
- **API:** `GET /api/v1/student/dashboard`, `GET /api/v1/classrooms/sessions?scope=student`, `GET /api/v1/assessments?page_size=50`.
- **Vấn đề:** `listAssessments` giới hạn cứng `page_size: 50` và nuốt lỗi (`80–87`). `attemptsByAssessment` dựng từ `dashboard.recent_assessments` (có thể thiếu lượt cũ so với `/history`). Ternary class rỗng dư thừa (`241–246`). Chỉ hiện `.find()` phòng đầu tiên. Lẫn link `/courses` và `/user/courses`.
- **Trạng thái kiểm chứng:** `PARTIALLY VERIFIED` (UI chạy tốt ở `courses-nested-flow.spec.ts`, `student-assessments-hub.spec.ts`, `ux-redesign-responsive.spec.ts`; fail ở `login-redesign.spec.ts` và `top-navigation.spec.ts` do đổi tiêu đề & màu nền `#fafafa`).

#### C2. `/courses` & `/user/courses` (`courses.tsx`, `user.courses.index.tsx`)
- **Chức năng:** Lưới lớp đã tham gia (`EnrolledCourseCard`, 1/2/3 cột responsive), tìm kiếm client-side theo tên lớp/khóa học/giảng viên có nút xóa `X`, dialog **Tham gia bằng mã lớp (UUID)** (tự mở với `?join=1` hoặc `?tab=classes`, validate UUID, xử lý 409/404/403).
- **API:** `GET /api/v1/student/courses`, `POST /api/v1/classes/{id}/enrollments`.
- **Vấn đề:** `StudentClassCards.tsx:125–135` không hiển thị `course.course_title` dù bộ tìm kiếm có lọc trường này. Đóng dialog không xóa `?join=1` khỏi URL. Validate UUID sai bắn kép cả inline alert lẫn toast. `user.courses.index.tsx:9` giữ `<title>` lỗi thời (*"Khám phá & Đăng ký Khóa học"*). Nhân bản logic join UUID với `courses.$courseId.tsx`.
- **Trạng thái kiểm chứng:** `PARTIALLY VERIFIED` (`courses-redesign.spec.ts` fail 1/5 test do bỏ dấu chấm cuối description).

#### C3. `/courses/$courseId` & `/user/courses/$courseId` (`courses.$courseId.tsx`, `user.courses.$courseId.tsx`)
- **Chức năng:** Header khóa/lớp + tiến độ + CTA học tiếp/bắt đầu, dải phòng học trực tuyến, danh sách đề cương bài học (khóa nếu chưa tham gia & không phải GV/Admin), panel **Bài kiểm tra của lớp**, thẻ danh sách lớp (GV/Admin) hoặc cổng nhập mã lớp (SV chưa ghi danh). **Không gắn `StudentRouteGuard`** để GV/Admin xem trước.
- **API:** `GET /api/v1/courses/{id}`, `/classes`, `/lessons`, `/progress`, `GET /api/v1/classes/enrollments/me?status=ACTIVE`, `GET /api/v1/assessments?course_id=...`, `GET /api/v1/classrooms/sessions?class_id=...&scope=student`, `POST /api/v1/classes/{id}/enrollments`.
- **Vấn đề:** Query assessments chạy cả khi chưa ghi danh và không lọc `status === "PUBLISHED"` cho SV (`222–231, 685–781`), luôn hiện **"Bắt đầu làm bài"**. `<h1>` hiển thị `enrolledClassName || course.title` làm lặp tên lớp 2 lần và mất tên khóa học (`419–421`). `myEnrollments.find(...)` chỉ lấy lớp đầu nếu SV học 2 lớp cùng khóa.
- **Trạng thái kiểm chứng:** `VERIFIED (Mocked Chromium)` (`courses-nested-flow.spec.ts`, `classes-join-flow.spec.ts`, `student-assessments-hub.spec.ts`).

#### C4. `/courses/$courseId/lessons/$lessonId` & `/user/learn/$lessonId` (`courses.$courseId.lessons.$lessonId.tsx`, `user.learn.$lessonId.tsx`)
- **Chức năng:** Trình phát video 3 chế độ (stream nội bộ `<video src="/api/v1/videos/{id}/stream?token=...">`, file trực tiếp `.mp4/.webm/.mov/.ogg`, YouTube embed), nội dung text thuần (`whitespace-pre-line`), danh sách tài liệu tải xuống dạng Blob qua `downloadDocumentFile()`, nút **Đánh dấu hoàn thành**, đề cương sticky phải `280px` (desktop) / `<details>` (mobile), thanh trước/hoàn thành/sau dính đáy điện thoại.
- **API:** `GET /api/v1/lessons/{id}`, `GET /api/v1/courses/{id}/lessons`, `GET /api/v1/courses/{id}/progress`, `POST /api/v1/lessons/{id}/progress`, `GET /api/v1/videos/{id}/stream?token=...`, `GET /api/v1/documents/{id}/download`.
- **Vấn đề:** Truy cập `/user/learn/$lessonId` bị lỗi fetch sẽ tạo back-link hỏng `/courses/` (`194–201`). JWT gắn thô trên query string `<video src>` (lộ trong log/history, không tự refresh khi hết hạn). Không có xem trước PDF/ảnh nội tuyến. YouTube không hỗ trợ `/shorts/` & `/live/`. GV/Admin xem trước vẫn thấy nút **"Đánh dấu hoàn thành"** (gọi `require_student` → `403`). Thanh dính đáy mobile thiếu `env(safe-area-inset-bottom)`.
- **Trạng thái kiểm chứng:** `VERIFIED (Mocked Chromium)` (tải tài liệu & tiến độ); streaming video thật: `NOT VERIFIED`.

#### C5. `/user/assessments` (`user.assessments.index.tsx`)
- **Chức năng:** Bố cục bất đối xứng 2 cột (cột trái sticky `260px` gồm bảng đếm 4 chỉ số + bộ lọc loại bài & lớp học; cột phải 2 tab **Bài kiểm tra & Đề thi** và **Lịch sử & Bảng điểm**), ô tìm kiếm trên header.
- **API:** `GET /api/v1/student/history`, `GET /api/v1/student/courses`, `GET /api/v1/assessments?page_size=100` (nuốt lỗi).
- **Vấn đề:** Bộ lọc loại bài và lớp học bên trái **không có tác dụng** trên tab **Lịch sử & Bảng điểm** (`167–172`). `isLoading` không đợi `assessmentsData` (nháy empty state). Không phân trang (`page_size=100`). Nút **"Vào thi lại"** luôn hiện dù hết lượt làm. `<SelectItem key={c.course_id}>` trùng key nếu học 2 lớp cùng khóa.
- **Trạng thái kiểm chứng:** `PARTIALLY VERIFIED` (1 test `student-assessments-hub.spec.ts:327` timeout vì đổi markup `fieldset` khiến Playwright không tìm thấy button).

#### C6. `/assessments/$assessmentId` & `/user/assessments/$assessmentId` (`assessments.$assessmentId.tsx`, `user.assessments.$assessmentId.tsx`)
- **Chức năng:** Thông tin đề (loại, thời gian, số lượt, điểm đạt), hộp quy chế thi nghiêm ngặt (camera bắt buộc, chống chuyển tab, thông báo AI quan sát trung lập), nút Bắt đầu/Tiếp tục, lịch sử các lượt làm trước đó.
- **API:** `GET /api/v1/assessments/{id}`, `GET /api/v1/assessments/{id}/attempts`, `POST /api/v1/assessments/{id}/attempts`.
- **Vấn đề:** Hiển thị nguyên mã trạng thái tiếng Anh (`GRADED`, `SUBMITTED`, `EXPIRED`) và ngày không có locale `vi-VN` (`410–421`). Lượt `EXPIRED` lại hiển thị nút **"Tiếp tục"** trỏ vào runner gây lỗi (`433–456`). GV/Admin vẫn thấy nút **"Bắt đầu Làm bài"** (`403`). Back-link cho Admin luôn về `/admin/courses` kể cả khi đi từ `/admin/assessments`.
- **Trạng thái kiểm chứng:** `VERIFIED (Mocked Chromium)`.

#### C7. `/assessments/$assessmentId/attempt/$attemptId` (`assessments.$assessmentId.attempt.$attemptId.tsx` — 923 dòng)
- **Chức năng:** Header dính kèm đồng hồ đếm ngược neo `server_now` (tự nộp ở 0s), badge cảnh báo vi phạm quy chế `X/Y`, danh sách pill nhảy câu hỏi, banner tin nhắn nhắc nhở trực tiếp từ giám thị (`proctor_message`), tích hợp `useCameraMonitoring` + `CameraMonitoringBadge` (cổng khóa camera bắt buộc khi `EXAM`/`require_camera`), theo dõi `TAB_SWITCH` / `WINDOW_BLUR` (debounce 450ms) / mất hoặc che camera (`POST .../violations`, tự nộp khi chạm ngưỡng), modal xác nhận nộp bài.
- **API:** `GET /api/v1/attempts/{id}`, `POST /api/v1/attempts/{id}/submit`, `POST /api/v1/attempts/{id}/violations`, các endpoint monitoring/proctor qua `useCameraMonitoring`.
- **Vấn đề:** **Không lưu nháp câu trả lời** — refresh trình duyệt mất hết đáp án đã chọn (`64–66`). Câu chọn 1 đáp án vẫn dùng `<Checkbox>` thay vì Radio Group (`786–795`). Nút nộp bài ở header & chân trang vẫn bấm được ngay cả khi cổng camera đang che câu hỏi (`560–571, 814–831`). Biểu thức `attempt?.require_camera ?? attempt?.assessment_type === "EXAM"` (`107–112`) lệch với logic `||` ở trang launch và card. `onWindowBlur` không tạm ngưng khi modal `violationWarning` đang mở.
- **Trạng thái kiểm chứng:** `VERIFIED (Mocked Chromium)` (**9/9** `exam-proctoring.spec.ts` PASS + timer sync PASS). Webcam vật lý & WAN WebRTC: **`NOT VERIFIED`**.

#### C8. `/assessments/$assessmentId/result/$attemptId` (`assessments.$assessmentId.result.$attemptId.tsx`)
- **Chức năng:** Banner giải thích tự động nộp bài (đã Việt hóa qua `violationLabels.ts`), thẻ kết quả (Đạt/Cần ôn tập, điểm số, %, câu đúng/sai, thanh tiến độ), liên kết điều hướng.
- **API:** `GET /api/v1/attempts/{id}/result`, `GET /api/v1/assessments/{id}`.
- **Vấn đề:** Không có xem lại chi tiết từng câu hỏi/đáp án đúng/giải thích. Không invalidate `studentHistory` / `assessmentAttempts`. Trỏ `/analytics` và `/` thay vì `/user/analytics` và `/user/dashboard`. Màn lỗi thiếu nút Retry.
- **Trạng thái kiểm chứng:** `VERIFIED (Mocked Chromium)`.

#### C9. `/user/assignments` (`user.assignments.tsx`)
- **Chức năng:** Danh sách bài loại `ASSIGNMENT` đang mở (`StudentAssessmentCard`), cộng phần lộ trình bài học của các lớp đã ghi danh.
- **API:** `GET /api/v1/student/dashboard`, `GET /api/v1/assessments?page_size=100`.
- **Vấn đề:** Không có tìm kiếm/lọc/sắp xếp hạn nộp. Dùng `dashboard.recent_assessments` (thiếu lịch sử đầy đủ) và bỏ qua `next_lesson_id`. Thuật ngữ pha trộn `"Mở học phần"` / `"Lớp học"` / `"Khóa học"`.
- **Trạng thái kiểm chứng:** `VERIFIED (Mocked Chromium)` (`ux-redesign-responsive.spec.ts`).

#### C10. `/history` (`history.tsx`)
- **Chức năng:** Tìm kiếm + 2 tab (**Bài học đã mở**, **Bài kiểm tra đã nộp**).
- **API:** `GET /api/v1/student/history`.
- **Vấn đề:** **Lỗi logic nghiêm trọng ở lượt `IN_PROGRESS` (`270–333`):** Không kiểm tra `status === "IN_PROGRESS"` nên gắn nhãn `"Đã chấm"`, in điểm rỗng `" điểm"` và dẫn link **"Xem kết quả"** sang trang result (bị lỗi với bài chưa nộp). Ô tìm kiếm bài kiểm tra không lọc `course_title` hay nhãn tiếng Việt. Thiếu phân trang.
- **Trạng thái kiểm chứng:** `VERIFIED (Mocked Chromium)` (`top-navigation.spec.ts`, `ux-redesign-responsive.spec.ts`).

#### C11. `/analytics` & `/user/analytics` (`analytics.tsx`, `user.analytics.tsx`)
- **Chức năng:** Bộ lọc thời gian (`all`/`7d`/`30d`/`90d`), 4 KPI, 4 tab bất đối xứng (**Điểm số & Hiệu suất**, **Độ chính xác & Tốc độ**, **Thành thạo Giáo trình**, **Hoạt động & Chuyên cần** với biểu đồ cột 14 ngày CSS).
- **API:** `GET /api/v1/student/analytics?time_range=...`.
- **Vấn đề:** Skeleton hiện 5 thẻ (`lg:grid-cols-5`) nhưng thực tế có 4 (`lg:grid-cols-4`). Tooltip biểu đồ chỉ hiện khi hover (`hidden group-hover:flex`), không hỗ trợ touch/keyboard focus. Tiêu đề cứng `"Tần suất Hoạt động 14 ngày"` kể cả khi chọn `7d`/`30d`/`90d`. Nút lọc thời gian thiếu `aria-pressed`. Key React có thể trùng khi `graded_at`/`submitted_at` null.
- **Trạng thái kiểm chứng:** `VERIFIED (Mocked Chromium)` (`ux-redesign-responsive.spec.ts`).

---

### D. Nhóm TEACHER (1 route, 5 tab + 5 component chuyên biệt)

**Route:** `/teacher` (`frontend/src/routes/_layout/teacher.tsx` — 2,669 dòng)  
**Guard:** `beforeLoad` kiểm `localStorage.getItem("access_token")` thô + RBAC nội bộ `canTeach = isTeacher || isAdmin` (trùng lặp với `TeacherRouteGuard`).  
**Bố cục:** Cột trái sticky `264px` (`Danh sách lớp`) trên desktop + vùng nội dung tab bên phải. **Không có `<TabsList>` trong trang** — điều khiển hoàn toàn bằng `TopNavbar` (`?tab=classroom|proctoring|assessments|roster`).

1. **Tab `classroom` (`OnlineClassroomHub.tsx` — 1,687 dòng):**
   - *Hoạt động:* Tạo lớp (tự tạo backing course `1:1`), mở ghi danh (`DRAFT` → `PUBLISHED`), xóa lớp (có confirm), sao chép mã lớp UUID, chi tiết lớp (xem trước 6 HV + phiên học), danh sách buổi học (Live/Upcoming/History), tạo buổi học tức thì/lên lịch (`WEBRTC_P2P_MESH`), sửa buổi đã lên lịch, copy link mời, Start/End/Cancel/Delete phiên.
   - *Thiếu:* Không có **Sửa thông tin lớp**, không có thêm/gỡ học viên thủ công, không có xác nhận trước khi End/Cancel phiên, lộ chuỗi thô `detailSession.room_mode` (`"WEBRTC_P2P_MESH"`).
2. **Tab `syllabus` (`teacher.tsx:1833–2424`, alias `courses`):**
   - *Hoạt động:* Tạo bài học (có thể đính kèm sẵn tài liệu + link video), gắn URL video, upload file video (`.mp4,.webm,.mov,.ogg`), upload tài liệu (`.pdf,.doc,.docx,.txt,.md`), sắp xếp thứ tự lên/xuống, đổi trạng thái Published/Draft, xóa bài học/video/tài liệu.
   - *Thiếu:* **Không có trên `TopNavbar`** (chỉ vào từ thẻ/chi tiết lớp). Không có Sửa bài học, không có tải xuống/xem trước tài liệu từ màn GV, không có modal xác nhận xóa, toast lỗi chung chung làm mất message chi tiết từ server.
3. **Tab `assessments` (`AssessmentCreatorPanel.tsx` — 1,385 dòng + `TeacherAttemptReviewDialog.tsx`):**
   - *Hoạt động:* 2 chế độ nhập câu hỏi (nhập tay 4 đáp án + quét file `.pdf/.docx/.txt/.md` nhận diện đáp án in đậm kèm preview chỉnh sửa), tạo bài 4 bước (tự publish), xem câu hỏi trong đề & gỡ câu hỏi, danh sách bài nộp (`GET /assessments/{id}/submissions`), xem chi tiết bài làm (`GET /attempts/{id}/review`, **chỉ đọc**), xóa bài kiểm tra.
   - *Thiếu:* Không có **quản lý Ngân hàng câu hỏi** cho GV, không có **Sửa bài kiểm tra**, không có **chấm điểm tay / câu tự luận**, không có UI chỉnh `max_attempts`/điểm từng câu/độ khó/giải thích, không có confirm trước khi xóa. Quy trình tạo 4 bước **không atomic** (lỗi giữa chừng để lại `DRAFT` rỗng). Lookup câu hỏi bị cắt ở `page_size: 100` (vượt 100 câu hiện UUID thô).
4. **Tab `roster` (`teacher.tsx:1609–1831, 2448–2629`):**
   - *Hoạt động:* Danh sách HV phân trang theo lớp (responsive card `<768px` / table `>=768px`), tìm kiếm theo tên/email, Sheet chẩn đoán chi tiết (tiến độ, độ chính xác, chủ đề mạnh/yếu, 5 bài gần nhất kèm `"Xem bài làm"`, 3 phiên giám sát gần nhất kèm `"Xem báo cáo"`).
   - *Thiếu:* Không hiển thị `active_alerts`/`interventions` dù API trả về. Thiếu loading state (gây nháy empty state). Không debounce ô tìm kiếm. Query `teacherStudents` chạy cả trên các tab khác.
5. **Tab `proctoring` (`LiveExamProctoringTab.tsx` + `LiveStudentInspectorSheet.tsx` + `MonitoringIntelligencePanel.tsx`):**
   - *Hoạt động:* WebSocket lớp (`/api/v1/teacher/ws/classes/{classId}`), banner AI quan sát trung lập, 3 KPI, lưới SV đang thi (poll 4s, tự theo `session_id` mới theo `attempt_id`), danh sách cảnh báo (Acknowledge / Resolve), lịch sử phiên (8s poll). **`LiveStudentInspectorSheet`:** signaling kép (WS chính + HTTP fallback), WebRTC HD video 1 chiều (`offer_id`, grace 5s, timeout 12s, chẩn đoán TURN) + snapshot fallback, telemetry trực tiếp, gửi tin nhắc nhở `proctor_message`. **`MonitoringIntelligencePanel`:** timeline sự hiện diện khuôn mặt, phân bố hướng đầu, tóm tắt rule-based, danh sách sự kiện chuẩn + raw signals.
   - *Thiếu / Lỗi:* Chưa có UI hiển thị/kích hoạt Gemini analysis (dù panel vẫn fetch `listSessionAnalyses`). WebSocket lớp không tự reconnect. Không có lọc/lịch sử cảnh báo đã xử lý, ghi chú resolve hardcode (`teacher.tsx:1580`). Không có thao tác can thiệp kỳ thi (tạm dừng/gia hạn/buộc nộp). `teacher.tsx:1239` thiếu case `"CRITICAL"` khi tô badge đỏ. Vẫn rò tiếng Anh thô: `sess.camera_state`, `effectiveGaze` (`left`/`right`), `detail?.status`.

**API Teacher được định nghĩa trong `teacherService.ts` nhưng KHÔNG được gọi ở đâu trong UI:** `getClassDashboard`, `getClassAnalytics`, `evaluateAlerts`, `createIntervention`, `getInterventions`, `listAvailableClasses`.

**Khoảng trống điều hướng nghiêm trọng:** Tài khoản **ADMIN** và **dual-role (`TEACHER + STUDENT`)** vào `/teacher` **không có bất kỳ nút chuyển tab nào trên giao diện** vì `teacher.tsx` không có `TabsList` còn `TopNavbar` không hiện `TEACHER_PRIMARY_NAV` cho họ.

---

### E. Nhóm ADMIN (2 route, 13 section)

**Routes:** `/admin/` (`admin.index.tsx`) và `/admin/$section` (`admin.$section.tsx`) → render `AdminSuite.tsx` (4,491 dòng) trong `AdminLayout.tsx`.  
**Shell:** Sidebar trái gập gọn (`w-64`/`w-[68px]`, lưu `localStorage` key `adaptivelearn_admin_sidebar_collapsed`), `AdminMobileDrawer` (`<768px`), `AdminTopbar`, `AdminBreadcrumb`. **Không có link sang `/teacher`.**

| Section | Chức năng đã hoạt động | Thiếu / Lỗi cụ thể |
| :--- | :--- | :--- |
| **`dashboard`** | 4 KPI (Users, Courses, Classes, Published Assessments), top 5 users/classes mới, 4 health cards, AI status card, nút làm mới. | **Không có `isError` UI** cho 7 query. Đếm bài kiểm tra chỉ lấy **10 khóa học đầu** (`slice(0, 10)`). Va chạm `queryKey` `["adminUsers", 1, "", "ALL"]` (`pageSize=6` vs `20` ở `users`). Bảng Recent Users hiện mã role thô (`ADMIN`, `STUDENT`). |
| **`users`** | **Full CRUD** (tạo, sửa tên/email/mật khẩu mới/trạng thái/role, xóa trừ bản thân), server-side search, filter role, pagination 20/trang. | **Single-select role ghi đè mất đa vai trò** (`roles: [editRole]`) khi sửa tài khoản giữ nhiều role. Lỗi layout filter mobile (`flex` thiếu `flex-col sm:flex-row`). |
| **`roles`** | Ma trận quyền `STUDENT`/`TEACHER` (fallback `USER`) × `available_permissions`, `ADMIN` read-only, toggle lưu ngay qua `PUT /admin/roles/{role}/permissions`. | **Vô hiệu hoàn toàn ở runtime (`CRIT-01`)** — backend/frontend đều không kiểm permission chi tiết. Hiện key thô `course:create`, thiếu empty state. |
| **`courses`** | Tạo inline, đổi Publish/Draft, link sang `/user/courses/$courseId`, xóa có confirm, tìm kiếm client-side. | **Thiếu Sửa tên/mô tả khóa học.** Không filter status, không pagination (cứng `page_size=100`), thiếu empty & error state. |
| **`classes`** | **Full CRUD + Roster** (tạo/sửa/xóa lớp, xem chi tiết, copy UUID, mở ghi danh, ghi danh/gỡ học viên), search/filter/pagination 10/trang client-side. | Đầy đủ nhất trong các mục học vụ; chỉ cần đồng nhất từ `"Người học"`/`"Học viên"` và chữ hoa/thường filter status. |
| **`lessons`** | Chỉ hiện lưới tối đa 50 thẻ khóa học dẫn tới `/user/courses/$courseId`. | **STUB** — không quản lý/tạo/sửa/xóa bài học, không search/filter/pagination, không error state. |
| **`question-bank`** | Dropdown chọn khóa học + bảng phẳng câu hỏi chỉ đọc. | **STUB** — không CRUD/scan/import, không search/filter/pagination (chỉ 20 câu mặc định), lộ enum tiếng Anh (`SINGLE_CHOICE`, `EASY`), vỡ mobile table. |
| **`assessments`** | Dropdown chọn khóa học + bảng phẳng chỉ đọc + link `/user/assessments/$assessmentId`. | **STUB** — không CRUD/submissions, không search/filter/pagination, vỡ mobile table. |
| **`analytics`** | Tái sử dụng `GET /teacher/classes` hiện tổng lớp, tổng ghi danh và bảng lớp. | **STUB** — không có biểu đồ, điểm số, tỷ lệ hoàn thành hay phân tích nền tảng. |
| **`monitoring`** | Card giải thích chính sách AI quan sát + 2 card đọc `/monitoring/config`. | **STUB** — không hiển thị phiên giám sát, không có `/monitoring/audit-logs`, không có loading/empty/error state. |
| **`ai-configuration`** | 2 card đọc tĩnh env (`GET /admin/ai/config`) + form chỉnh sửa runtime (`PUT /monitoring/config`). | **Xung đột số liệu trên cùng 1 trang:** lưu runtime không cập nhật 2 card tĩnh và không invalidate `["adminMonitoringConfig"]` của tab `monitoring`. Runtime card thiếu error state. Hiện chuỗi `"PUT /api/v1/monitoring/config"` và `"Attention Monitoring Only"` tiếng Anh. |
| **`system`** | Bảng health 4 thành phần (`application`, `database`, `redis`, `storage`) + latency + nút Kiểm tra lại. | Gọi `GET /ready` (root) thay vì `GET /api/v1/ready` — rủi ro khi proxy chỉ chuyển `/api/*`. Thiếu error state. |
| **`audit-logs`** | Bảng log phân trang server-side (15/trang), filter action, nút **Thực thi Dọn dẹp Lưu trữ** (`POST /admin/retention/purge`, có confirm). | Dropdown action thiếu 7 mã mới (`ADMIN_USER_CREATED`, `ADMIN_USER_DELETED`, `AUTH_PROFILE_UPDATED`, ...). Thiếu filter `resource_type`/`actor_user_id`/`since`. Cột action in mã thô tiếng Anh (`AUTH_LOGIN_SUCCESS`). |
| *Unknown `$section`* | Fallback im lặng về `AdminOverviewDashboard`. | Không redirect URL và không hiện trang 404. |

---

### F. Đối chiếu Frontend ↔ Backend API & RBAC

1. **Endpoint sai / 404 / 405:** **Không phát hiện lỗi 404/405** giữa các URL mà frontend đang gọi và các router trong `backend/app/api/v1/endpoints/` + `backend/app/main.py`.
2. **Rủi ro cấu hình & SDK cũ:**
   - `AdminSuite.tsx:367,4094` gọi `GET /ready` (root) thay vì `GET /api/v1/ready`.
   - `frontend/src/client/sdk.gen.ts` **bị cũ** — thiếu nhiều endpoint mới (`POST/DELETE /admin/users`, `/auth/me` PATCH/DELETE, `/auth/change-password`, `/auth/password-recovery`, `/auth/reset-password`, `/videos/upload`, `/videos/{id}/stream`, `/questions/course/{id}/scan|bulk`, `/assessments/{id}/questions/bulk`, `/assessments/{id}/submissions`, `/attempts/{id}/violations|review`, `/classrooms/*`, `/proctor-signals/*`).
3. **Danh sách Backend endpoints KHÔNG có UI Frontend:**
   - `root.py`: `GET /api/v1/`
   - `health.py`: `GET /health`, `GET /api/v1/ready`
   - `classes.py`: `GET /api/v1/classes` *(đang gắn `require_teacher` dù docstring ghi dành cho enrollment!)*
   - `lessons.py`: `POST /api/v1/lessons/{lesson_id}/documents` (chỉ đăng ký metadata)
   - `content.py`: `GET/PATCH /api/v1/videos/{id}`, `GET/PATCH /api/v1/documents/{id}`
   - `questions.py`: `POST /api/v1/questions`, `GET/PATCH/DELETE /api/v1/questions/{id}`
   - `assessments.py`: `POST /api/v1/assessments/{id}/questions` (gắn lẻ)
   - `student.py`: `GET /api/v1/student/courses/{course_id}/analytics`
   - `monitoring.py`: `GET /versions`, `GET /sessions/{id}/summary`, `GET /sessions/{id}/aggregate`, `POST /sessions/{id}/analyze`, `POST /retention/purge`, `GET /audit-logs`
   - `teacher.py`: `GET /classes/{id}/dashboard`, `GET /classes/{id}/analytics`, `POST /classes/{id}/alerts/evaluate`, `POST /interventions`, `GET /classes/{id}/interventions`
   - `classrooms.py`: `GET /sessions/by-code/{room_code}`, `GET /sessions/{id}/messages`
4. **Lệch RBAC & Bảo mật Frontend ↔ Backend:**
   - **`require_permissions` (backend) và `hasPermission*` (frontend) có 0 nơi gọi** → ma trận phân quyền `/admin/roles` chỉ lưu DB, không có hiệu lực thực thi.
   - **Legacy `USER` role:** backend cho phép, frontend loại khỏi `ALLOWED_SYSTEM_ROLES`; thông báo lỗi backend `admin.py:72,91–93,387,434` vẫn ghi *"Only USER and ADMIN roles exist"*.
   - **Pure `TEACHER` xem trước bài học/đề thi** vẫn thấy nút học viên (`Đánh dấu hoàn thành`, `Bắt đầu Làm bài`) và dính `403`.
   - **Lệch `beforeLoad`:** `admin.index.tsx`, `admin.$section.tsx`, `teacher.tsx`, `classroom.$sessionId.tsx` check raw `localStorage.getItem("access_token")` thay vì `isLoggedIn()` (bỏ qua kiểm tra hết hạn JWT).
   - **Rò rỉ session phòng học:** `clearSessionTokens()` không xóa `adaptivelearn_active_classroom` trong `sessionStorage`.
   - **Tồn dư Phase 08 (không phải chức năng):** chỉ còn comment `# Phase 8 / Phase 9` ở `backend/app/core/config.py:275`, tên file `AdaptivePrimitives.tsx` và key `localStorage` `adaptivelearn_*`. Không còn endpoint hay UI Adaptive Learning nào.

---

## PHẦN IV — USER FLOW

### 4.1. Student Flow

```mermaid
flowchart TD
  S_Login["/login (Đăng nhập)"] -->|"STUDENT"| S_Dash["/ hoặc /user/dashboard (Tổng quan)"]
  S_Signup["/signup hoặc /register"] --> S_Login
  S_Forgot["/recover-password hoặc /forgot-password"] --> S_Reset["/reset-password?token=..."] --> S_Login

  S_Dash -->|"Tham gia lớp học"| S_Courses["/courses hoặc /user/courses"]
  S_Courses -->|"Dialog UUID"| S_CourseDetail["/courses/$courseId hoặc /user/courses/$courseId"]
  S_Dash --> S_CourseDetail
  S_CourseDetail -->|"Học bài"| S_Lesson["/courses/$courseId/lessons/$lessonId hoặc /user/learn/$lessonId"]
  S_CourseDetail -->|"Vào phòng học"| S_Room["/classroom/$sessionId (Phòng học trực tuyến)"]
  S_Dash -->|"Banner phòng trực tuyến"| S_Room

  S_Dash --> S_AssHub["/user/assessments (Trung tâm kiểm tra)"]
  S_CourseDetail -->|"Panel bài kiểm tra"| S_AssLaunch["/assessments/$assessmentId hoặc /user/assessments/$assessmentId"]
  S_AssHub --> S_AssLaunch
  S_Dash -->|"Card bài kiểm tra"| S_AssLaunch
  S_AssLaunch -->|"Bắt đầu / Tiếp tục"| S_Attempt["/assessments/$assessmentId/attempt/$attemptId"]
  S_Attempt -->|"Nộp bài / Tự nộp"| S_Result["/assessments/$assessmentId/result/$attemptId"]
  S_Result --> S_CourseDetail
  S_Result --> S_Analytics["/analytics hoặc /user/analytics"]

  S_Dash --> S_Assign["/user/assignments (Bài tập)"]
  S_Dash --> S_History["/history (Lịch sử & Kết quả)"]
  S_Dash --> S_Analytics
  S_History -.->|"LỖI: IN_PROGRESS trỏ sai"| S_Result
  S_Dash --> S_Settings["/settings hoặc /user/profile"]
```

### 4.2. Teacher Flow

```mermaid
flowchart TD
  T_Login["/login (Đăng nhập)"] -->|"TEACHER"| T_Class["/teacher?tab=classroom (Lớp học của tôi)"]
  T_Login -->|"TEACHER + STUDENT (lệch homeHref)"| T_Class

  T_Class -->|"Nút trên card lớp (không có trên TopNavbar)"| T_Syllabus["/teacher?tab=syllabus (alias: courses)"]
  T_Class -->|"TopNavbar"| T_Proctor["/teacher?tab=proctoring (Giám sát thi)"]
  T_Class -->|"TopNavbar"| T_Assess["/teacher?tab=assessments (Đánh giá)"]
  T_Class -->|"TopNavbar"| T_Roster["/teacher?tab=roster (Học viên)"]

  T_Class -->|"Bắt đầu / Tham gia phòng"| T_Room["/classroom/$sessionId (Host: Lobby / Live / Summary)"]
  T_Proctor -->|"Kiểm tra trực tiếp"| T_Inspector["Sheet: LiveStudentInspectorSheet (WebRTC + HTTP fallback)"]
  T_Proctor -->|"Xem báo cáo"| T_Intel["Sheet: MonitoringIntelligencePanel"]
  T_Assess -->|"Xem bài làm (chỉ đọc)"| T_Review["Dialog: TeacherAttemptReviewDialog"]
  T_Roster -->|"Chi tiết học viên"| T_StudentSheet["Sheet chẩn đoán học viên"]
  T_StudentSheet --> T_Review
  T_StudentSheet --> T_Intel
  T_Class --> T_Settings["/settings hoặc /user/profile"]
```

### 4.3. Admin Flow

```mermaid
flowchart TD
  A_Login["/login (Đăng nhập)"] -->|"LỖI REDIRECT: ADMIN vào / thay vì /admin/dashboard"| A_StudentDash["/ (Dashboard Học viên)"]
  A_StudentDash -->|"Dropdown avatar"| A_Dash["/admin hoặc /admin/dashboard"]

  A_Dash --> A_Users["/admin/users (CRUD Người dùng)"]
  A_Dash --> A_Roles["/admin/roles (Ma trận quyền - chưa thực thi runtime)"]
  A_Dash --> A_Courses["/admin/courses (Khóa học - thiếu Edit)"]
  A_Dash --> A_Classes["/admin/classes (CRUD Lớp & Ghi danh)"]
  A_Dash --> A_Lessons["/admin/lessons (STUB: thư mục khóa học)"]
  A_Dash --> A_QBank["/admin/question-bank (STUB: bảng chỉ đọc)"]
  A_Dash --> A_Assess["/admin/assessments (STUB: bảng chỉ đọc)"]
  A_Dash --> A_Analytics["/admin/analytics (STUB: bảng lớp)"]
  A_Dash --> A_Monitor["/admin/monitoring (STUB: config read-only)"]
  A_Dash --> A_AIConfig["/admin/ai-configuration (Config tĩnh + runtime)"]
  A_Dash --> A_System["/admin/system (Health 4 thành phần)"]
  A_Dash --> A_Audit["/admin/audit-logs (Log + Purge retention)"]

  A_Lessons -.->|"Mở Bài học"| A_CourseView["/user/courses/$courseId"]
  A_Assess -.->|"Xem chi tiết"| A_AssessView["/user/assessments/$assessmentId"]
  A_CourseView -.->|"Thiếu link /teacher từ AdminSidebar"| A_TeacherGap["/teacher (không có TabsList nội trang)"]
  A_Dash --> A_Settings["/settings hoặc /user/profile"]
```

### 4.4. Kiểm tra điều hướng tổng thể

- **Route trùng lặp (9 alias):** `/register` ↔ `/signup`, `/forgot-password` ↔ `/recover-password`, `/user/profile` ↔ `/settings`, `/user/dashboard` ↔ `/`, `/user/courses` ↔ `/courses`, `/user/courses/$courseId` ↔ `/courses/$courseId`, `/user/learn/$lessonId` ↔ `/courses/$courseId/lessons/$lessonId`, `/user/assessments/$assessmentId` ↔ `/assessments/$assessmentId`, `/user/analytics` ↔ `/analytics`.
- **Trang bị bỏ sót khỏi Navigation:**
  - `/teacher?tab=syllabus` (không có trong `TopNavbar.tsx`).
  - `/teacher` (không có link từ `AdminSidebar` / `AdminTopbar` dù Admin có quyền vào).
  - Admin & dual-role vào `/teacher` không có UI chuyển tab (`proctoring`, `assessments`, `roster`, `syllabus`).
- **Lỗi Redirect / Back-link:**
  - `useAuth.ts:95–107` đưa `ADMIN` về `/` thay vì `/admin/dashboard`; dual-role đưa về `/teacher` lệch `TopNavbar.tsx:350`.
  - Trang public auth (`login`, `signup`, `recover-password`, ...) luôn redirect user đã đăng nhập về `/` (gây double redirect với pure `TEACHER`).
  - `teacher.tsx:419,1182` gọi `setActiveTab("classroom")` thay vì `selectWorkspaceTab("classroom")` → URL giữ query `?tab=` cũ.
  - `/user/learn/$lessonId` khi fetch lỗi tạo back-link `/courses/` không hợp lệ (`lessons.$lessonId.tsx:194–201`).
  - Admin đi từ `/admin/assessments` vào `/user/assessments/$assessmentId` bị đưa về `/admin/courses`.
  - `/admin/$section` với `$section` lạ không redirect mà âm thầm render Dashboard.

---

## PHẦN V — DESIGN SYSTEM AUDIT

### 5.1. Shared Components & `components/ui/*`

- **`AdaptivePrimitives.tsx` (659 dòng):** Tái sử dụng tốt `PageHeader`, `SectionHeader`, `KpiMetricCard`, `MasteryIndicator`, `StatusBadge`, `FilterToolbar`, `LoadingSkeletonState`, `EmptyStateCard`, `BackNavButton`, `ErrorStateCard`.
  - *Điểm lệch:* `MasteryIndicator` `tone="ai"` vẽ `bg-primary` (khác `KpiMetricCard` dùng `text-brand-amber`). `StatusBadge` còn key sai chính tả `PROFFICIENT`. `KpiMetricCard` giữ prop `icon` không còn dùng. `LoadingSkeletonState` thiếu `role="status"`/`aria-busy`; `ErrorStateCard` thiếu `role="alert"`.
- **22 primitive trong `components/ui/*`:** Sạch (`0` `font-bold`, `0` `uppercase`, `0` `transition-all`).
  - *Ngoại lệ:* `ui/loading-button.tsx` tự copy `buttonVariants` đã bị lệch so với `ui/button.tsx` (radius `rounded-md` vs `rounded-lg`, thiếu `active:scale-[0.98]`, thiếu `aria-busy`, `mr-2` + `gap-2` gây khoảng trống đôi). `ui/password-input.tsx:43` ép `h-9 w-9` bằng chiều cao input mặc định. Còn chỉ thị `"use client"` thừa (Vite SPA) ở `dropdown-menu`, `label`, `sheet`, `sonner`. `sheet.tsx:61` dùng shorthand `transition`.
- **Component trùng lặp:** `Appearance.tsx` (chỉ dùng ở `AuthLayout`) vs `ThemeMenuButton.tsx` (dùng ở `TopNavbar` & `AdminTopbar`). Cả 2 không đánh dấu theme đang được chọn.
- **Toast không đồng nhất:** `useAuth.ts` dùng `useCustomToast` (có title cố định `"Thành công!"`/`"Đã xảy ra lỗi!"`), còn auth recovery/reset và `UserSettings/*` gọi `sonner` trực tiếp.

### 5.2. Typography

- **Google Fonts (`frontend/index.html:15`):** Chỉ nạp `Be Vietnam Pro:wght@400;500;600` và `JetBrains Mono:wght@400;500`.
- **Faux-bold (`font-bold` / 700 chưa được tải):** Còn sót ở `routes/reset-password.tsx:84`, `components/Common/ErrorComponent.tsx:12,15`, `components/Common/NotFound.tsx:12,15`, `components/Common/RoleGuard.tsx:71`.
- **Micro-text `< 12px`:** Xuất hiện dày đặc `text-[10px]` và `text-[11px]` trên badge, metadata và caption trong `teacher.tsx`, `OnlineClassroomHub.tsx`, `AssessmentCreatorPanel.tsx`, `LiveStudentInspectorSheet.tsx`, `TeacherAttemptReviewDialog.tsx`.

### 5.3. Colors & Dark Mode

- **Điểm tốt:** Toàn bộ shell chính (`_layout`, `TopNavbar`, `AuthLayout`, `AdminLayout`, `AdminSidebar`) đã dùng bảng màu **Graphite Monochrome + Amber** nhất quán.
- **Lỗi Dark Mode `Logo.tsx:23`:** `AdaptiveLogoIcon` hardcode `fill="#18181B"`, trùng chính xác `--surface: #18181b` ở dark mode (`index.css:187`) khiến ô vuông icon biến mất vào nền. `Logo` prop `tone="sidebar"` không được xử lý (rơi về `"default"`).
- **Tên biến CSS gây nhầm lẫn (`index.css`):** Comment dòng 22 vẫn ghi *"Forest Green brand accent"* trong khi `--ai-accent` là `#b45309` (amber). `--brand-navy`, `--brand-blue`, `--brand-deep-teal` đều trỏ `#18181b`; `--brand-sky`, `--brand-mint` trỏ amber (`#f59e0b`, `#fbbf24`). `--ease-unslop` được khai báo nhưng không được dùng.
- **Màu hardcode ngoài token:** `MonitoringIntelligencePanel.tsx:72–82` dùng `bg-amber-400/70` và `bg-orange-500/70`. `ui/button.tsx:15`, `ui/badge.tsx:17`, `ui/loading-button.tsx:14` dùng `text-white` thay vì `text-destructive-foreground`.

### 5.4. Spacing, Layout & File Monolith

- **Lệch chiều rộng container:** `_layout.tsx` và `TopNavbar.tsx` dùng `max-w-[1400px]`, trong khi `AdminLayout.tsx` và `Footer.tsx` giữ `max-w-7xl` (`1280px`).
- **3 file monolithic quá lớn:** `AdminSuite.tsx` (4,491 dòng), `teacher.tsx` (2,669 dòng), `classroom.$sessionId.tsx` (2,175 dòng), cộng thêm `useCameraMonitoring.ts` (2,191 dòng) làm giảm khả năng bảo trì và gây re-render rộng.
- **Lệch chiều cao header mobile (`TopNavbar.tsx:361,599`):** Header `h-15` (`3.75rem`) nhưng menu mobile dùng `max-h-[calc(100vh-3.5rem)]` (chênh 4px).

### 5.5. Responsive Design

- **Playwright 5-viewport (`ux-redesign-responsive.spec.ts`):** Đạt **3/3 PASS** (không tràn ngang trên các trang chính của Student, Teacher, Admin đã kiểm).
- **Điểm yếu còn tồn tại (từ khảo sát code):**
  - `AdminQuestionBankSection` & `AdminAssessmentsSection` không có fallback card mobile và thiếu wrapper `overflow-x-auto`.
  - `UserManagementSection` (`AdminSuite.tsx:2112–2150`): thanh tìm kiếm + filter role thiếu `flex-col sm:flex-row`.
  - `AdminQuestionBankSection`, `AdminAssessmentsSection`, `AuditLogsSection`: `<SelectTrigger>` cố định `w-64` / `w-[240px]` dễ tràn trên màn nhỏ.
  - `teacher.tsx`: trùng lặp **2–3 bộ chọn lớp mobile** liền nhau trên tab `roster`/`proctoring`/`assessments` (`1400–1457`, `1084–1155`, `1640–1662`).
  - `analytics.tsx`: tooltip biểu đồ 14 ngày chỉ hoạt động bằng `:hover`, không dùng được trên mobile/touch hoặc bàn phím.

### 5.6. Nhất quán thuật ngữ tiếng Việt & Giữa các Role

- **Thuật ngữ người học không đồng nhất:** `"Học viên"` vs `"Người học"` (trộn ngay trong cùng `AdminSuite.tsx`).
- **Thuật ngữ đơn vị học không đồng nhất:** `"Lớp học"` vs `"Khóa học"` vs `"Học phần"` (`user.assignments.tsx:294`, `courses.$courseId.tsx`).
- **Thuật ngữ giảng viên không đồng nhất:** `"Giảng viên"` (đa số UI) vs `"Cần giáo viên xem xét"` (`AdaptivePrimitives.tsx:321`).
- **Chuỗi tiếng Anh / mã enum thô lọt ra UI:** `WEBRTC_P2P_MESH`, `SINGLE_CHOICE`, `EASY`, `GRADED`, `SUBMITTED`, `EXPIRED`, `ACTIVE`, `STOPPED`, `ADMIN`, `left`/`right`, `AUTH_LOGIN_SUCCESS`, `camera_stream_started`, `"Administrator"`, `"Attention Monitoring Only"`, `"MediaPipe Observational Attention Monitoring"`, `"PUT /api/v1/monitoring/config"`.
- **Tên menu Admin không đồng nhất:** `AdminSidebar` (`adminNavigation.ts`: 5 nhóm, `"Chính sách AI"`, `"Bài học & Tài liệu"`) khác `TopNavbar` (4 nhóm, `"Cấu hình AI"`, `"Bài học"`).
- **Cảnh báo nhỏ về phrasing AI:** Core banner đều chuẩn nguyên tắc `Tín hiệu quan sát ≠ Kết luận gian lận`. Tuy nhiên `teacher.tsx:1214` (*"Phát hiện & Báo cáo Bất thường Thời gian thực"*) và `MonitoringIntelligencePanel.tsx:167` (*"phát hiện X tín hiệu bất thường"*) nên làm mềm thành *"Tín hiệu quan sát cần xem xét"*. `CameraMonitoringBadge.tsx:76–81` còn nhãn diễn giải cảm xúc (`"Căng thẳng / lo âu"`, `"Biểu cảm phân tâm"`).

---

## PHẦN VI — ISSUES & TECHNICAL DEBT

### 6.1. Bảng vấn đề toàn diện

| ID | Trang / Module | Vấn đề | Mức độ | Bằng chứng | Đề xuất |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **CRIT-01** | `/admin/roles` & RBAC toàn hệ thống | Fine-grained `SystemPermission` hoàn toàn không được kiểm tra ở backend lẫn frontend — toggle quyền trong ma trận chỉ lưu DB, không có hiệu lực thực tế. | **Critical** | `backend/app/api/deps.py:214` (0 call sites); `hooks/useAuth.ts:140–183` (0 call sites); `AdminSuite.tsx:2645–2890` | Gắn `require_permissions` ở endpoint trọng yếu & ẩn/vô hiệu hóa UI tương ứng, hoặc ghi rõ ma trận chỉ để tham chiếu. |
| **CRIT-02** | `/assessments/$assessmentId/attempt/$attemptId` | Đáp án chọn chỉ nằm trong React state — tải lại trang hoặc crash tab làm **mất toàn bộ bài làm đang dở**. | **Critical** | `assessments.$assessmentId.attempt.$attemptId.tsx:64–66` | Đồng bộ nháp lên `sessionStorage`/`localStorage` (theo `attempt_id`) hoặc API autosave backend. |
| **CRIT-03** | `hooks/useAuth.ts` | Mọi lỗi khi gọi `/api/v1/auth/me` (500/502/mất mạng) đều bị `catch` xóa token và ép logout về `/login`, không chỉ riêng `401`. | **Critical** | `frontend/src/hooks/useAuth.ts:53–63` | Chỉ clear session khi HTTP `401`; các lỗi mạng/5xx giữ session và hiện nút Thử lại. |
| **HIGH-01** | `/login` & `useAuth.ts` | `ADMIN` đăng nhập bị redirect về `/` (dashboard học viên) thay vì `/admin/dashboard`; dual-role bị redirect lệch `TopNavbar`. | **High** | `hooks/useAuth.ts:95–107`, `TopNavbar.tsx:349–351` | Thống nhất helper `getDefaultHomeRoute(user)` dùng chung cho `useAuth`, `TopNavbar` và public auth `beforeLoad`. |
| **HIGH-02** | `/admin/users` | Chỉnh sửa user bằng single-select dropdown (`roles: [editRole]`) **âm thầm xóa các vai trò phụ** của tài khoản multi-role. | **High** | `AdminSuite.tsx:1988–1993,2583` | Đổi sang multi-select checkboxes giữ nguyên mọi vai trò đang gán. |
| **HIGH-03** | `/history` | Lượt làm `IN_PROGRESS` bị gắn nhãn `"Đã chấm"`, hiện điểm rỗng và dẫn link sang trang `result` (bị lỗi). | **High** | `routes/_layout/history.tsx:270–333` | Xử lý nhánh `IN_PROGRESS` giống `index.tsx` & `user.assessments.index.tsx` (link sang `/attempt/$attemptId`). |
| **HIGH-04** | `/courses/$courseId` | Query assessments chạy cả khi chưa ghi danh và không lọc `PUBLISHED` cho sinh viên, luôn hiện nút **"Bắt đầu làm bài"**. | **High** | `routes/_layout/courses.$courseId.tsx:222–231,685–781` | Chỉ bật query khi có quyền xem; lọc `PUBLISHED` cho SV và tái sử dụng `StudentAssessmentCard`. |
| **HIGH-05** | `/teacher` (Admin & Dual-role) | Không có `<TabsList>` nội trang trên `/teacher`, khiến Admin và tài khoản `TEACHER+STUDENT` **không thể chuyển sang tab `proctoring`/`assessments`/`roster`**. Tab `syllabus` không có trên `TopNavbar`. | **High** | `teacher.tsx:1390–1394`, `TopNavbar.tsx:129–177,310–316` | Thêm tab switcher gọn trong trang cho role không dùng `TEACHER_PRIMARY_NAV` và bổ sung link vào `/teacher` cho Admin. |
| **HIGH-06** | `/courses/$courseId/lessons/$lessonId` | Gắn JWT thô qua `?token=` trên `<video src>` (lộ log/history, không refresh khi hết hạn). | **High** | `courses.$courseId.lessons.$lessonId.tsx:60–65` | Chuyển sang signed short-lived playback URL hoặc HTTP cookie scoped cho stream. |
| **HIGH-07** | `/assessments/$assessmentId/attempt/$attemptId` | Nút **"Nộp bài"** ở header & chân trang vẫn hoạt động ngay cả khi cổng camera bắt buộc đang che toàn bộ câu hỏi; logic `requireCamera` dùng `??` lệch với `||`. | **High** | `attempt.$attemptId.tsx:107–112,560–571,814–831` | Vô hiệu hóa nút nộp khi `!isCameraGateSatisfied` và đồng nhất logic `||`. |
| **HIGH-08** | `/teacher` (`AssessmentCreatorPanel`) | Quy trình tạo đề 4 bước không atomic — lỗi ở bước 2–4 để lại đề `DRAFT` rỗng mồ côi. | **High** | `AssessmentCreatorPanel.tsx:346–412` | Bổ sung rollback client khi lỗi hoặc gom 1 endpoint atomic ở backend. |
| **HIGH-09** | `/admin/dashboard` & `/admin/users` & `/admin/courses` | Va chạm React Query cache key (`["adminUsers", 1, "", "ALL"]` `pageSize=6` vs `20`; `["adminCoursesList"]` `pageSize=50` vs `100`). | **High** | `AdminSuite.tsx:251,295,914,1999,2908,3256,3313,3417` | Đưa `pageSize` vào `queryKey`. |
| **HIGH-10** | `/admin/ai-configuration` & `/admin/monitoring` | Số liệu cấu hình tĩnh env (`GET /admin/ai/config`) và runtime DB (`PUT /monitoring/config`) xung đột trên cùng trang và không invalidate cache `["adminMonitoringConfig"]`. | **High** | `AdminSuite.tsx:3647–4059` | Tách rõ nhãn "Mặc định env" vs "Cấu hình đang áp dụng (DB)" và invalidate `["adminMonitoringConfig"]` sau khi lưu. |
| **HIGH-11** | `/admin/lessons`, `question-bank`, `assessments`, `analytics`, `monitoring` | 5 mục Admin chỉ là stub/read-only (không CRUD, không biểu đồ, không danh sách phiên giám sát/audit monitoring). | **High** | `AdminSuite.tsx:3253–3715` | Hoàn thiện dần hoặc chuyển hướng rõ sang workspace tương ứng / gắn nhãn "Chỉ xem". |
| **HIGH-12** | `/classroom/$sessionId` | Polling toàn bộ session mỗi **2.5s** ngay cả khi WS đã kết nối và ghi đè snapshot lên state realtime; file dài 2,175 dòng. | **High** | `classroom.$sessionId.tsx:167–215` | Tăng chu kỳ poll dự phòng khi WS healthy (vd 15–30s) và tách component theo 3 stage. |
| **MED-01** | `/user/assessments` | Bộ lọc loại bài và lớp học bên trái không lọc tab **Lịch sử & Bảng điểm**; nút **"Vào thi lại"** không kiểm `max_attempts`; lỗi `assessmentsData` bị nuốt. | **Medium** | `user.assessments.index.tsx:80–100,167–172,504–518` | Áp filter cho cả 2 tab hoặc ẩn filter không áp dụng; kiểm tra lượt còn lại. |
| **MED-02** | `/assessments/$assessmentId` | Lượt `EXPIRED` render nút **"Tiếp tục"** trỏ vào runner lỗi; lộ enum tiếng Anh (`GRADED`, `SUBMITTED`, `EXPIRED`); ngày thiếu `vi-VN`. | **Medium** | `assessments.$assessmentId.tsx:410–456` | Việt hóa trạng thái, khóa nút với `EXPIRED`, thêm locale `vi-VN`. |
| **MED-03** | `/courses/$courseId` & `/user/learn/$lessonId` & `/assessments/$assessmentId` | Pure `TEACHER` xem trước vẫn thấy nút học viên (`Đánh dấu hoàn thành`, `Bắt đầu Làm bài`) gây lỗi `403`; back-link `/user/learn/$lessonId` lỗi thành `/courses/`. | **Medium** | `lessons.$lessonId.tsx:134,151,194–201`; `assessments.$assessmentId.tsx:119,371–382` | Ẩn nút mutation học viên khi `!isStudent` và fallback back-link về `/courses` hoặc `/teacher`. |
| **MED-04** | `/admin/audit-logs` & `/admin/system` | Audit filter thiếu 7 action mới; `system`/`dashboard` gọi `GET /ready` (root) thay vì `/api/v1/ready`. | **Medium** | `AdminSuite.tsx:367,4094,4290–4310` | Bổ sung action vào dropdown & dùng `getReadyApiV1ReadyGet()`. |
| **MED-05** | `services/authSession.ts` | Không xóa `adaptivelearn_active_classroom` khi logout/xóa tài khoản; thiếu `/auth/password-recovery` & `/auth/reset-password` trong `isPublicAuthPath`. | **Medium** | `authSession.ts:108–124,177–180` | Xóa key phòng học khi clear session và thêm 2 endpoint public vào whitelist. |
| **MED-06** | `components/Common/Logo.tsx` | Icon SVG hardcode `fill="#18181B"` trùng màu `--surface` dark mode (tàng hình trên nền tối). | **Medium** | `Logo.tsx:23`, `index.css:187` | Dùng token/variant sáng cho dark mode hoặc viền hairline nổi bật. |
| **MED-07** | `/teacher` (Roster & Syllabus & Proctoring) | Thiếu loading state & debounce ở Roster; thiếu confirm xóa bài học/video/tài liệu/đề thi & End/Cancel phòng; class WS không auto-reconnect; `page_size=100` ở question lookup gây lộ UUID. | **Medium** | `teacher.tsx:207–308,608–882`; `AssessmentCreatorPanel.tsx:194,435,456` | Thêm Skeleton/debounce/AlertDialog, reconnect WS, fetch câu hỏi theo IDs hoặc tăng phân trang. |
| **MED-08** | `/admin/*` & `/teacher` & `/analytics` | Responsive: bảng `question-bank`/`assessments` vỡ mobile, Select cố định `w-64`/`w-[240px]`, trùng 2–3 bộ chọn lớp mobile trên `/teacher`, tooltip biểu đồ chỉ hỗ trợ hover. | **Medium** | `AdminSuite.tsx:2112,3347,3369,3451,3474,4286`; `teacher.tsx:1084,1400,1640`; `analytics.tsx:821` | Thêm `overflow-x-auto`/card mobile, `w-full sm:w-*`, bỏ selector trùng, thêm focus/click tooltip. |
| **MED-09** | `/`, `/user/assignments`, `UserInformation.tsx` | `index.tsx` & `user.assignments.tsx` dựa vào `dashboard.recent_assessments` (thiếu lịch sử đầy đủ) và nuốt lỗi API assessments; `UserInformation.tsx` trùng `queryKey: ["currentUser"]` nuốt lỗi. | **Medium** | `index.tsx:80–87,125`; `user.assignments.tsx:68–75,108`; `UserInformation.tsx:24–35` | Tách hook query lịch sử/lỗi rõ ràng; tái sử dụng `useAuth()` trong `UserInformation`. |
| **MED-10** | `backend/app/api/v1/endpoints/admin.py` & `utils/roles.ts` | Lệch role `USER` giữa backend và frontend; thông báo lỗi backend vẫn ghi *"Only USER and ADMIN roles exist"*. | **Medium** | `utils/roles.ts:11,15–20`; `admin.py:72,91–93,387,434` | Đồng bộ danh sách vai trò & thông báo lỗi 3 role. |
| **MED-11** | `frontend/src/client/sdk.gen.ts` | OpenAPI generated client bị cũ, thiếu nhiều endpoint mới đang gọi tay qua `services/*`. | **Medium** | `frontend/src/client/sdk.gen.ts` vs `services/*.ts` | Chạy lại `openapi-ts` đồng bộ schema để tránh drift kiểu dữ liệu. |
| **LOW-01** | `login.tsx`, `signup.tsx`, `recover-password.tsx`, `reset-password.tsx` | Không đồng nhất validate (`min(6)` vs `min(8)`), `z.string().email()` cũ, thiếu `noValidate` ở signup, lỗi login báo kép (inline + toast tiếng Anh), auth form reset/recover không dùng RHF+Zod. | **Low** | `login.tsx:27,31,163`; `signup.tsx:90`; `recover-password.tsx`; `reset-password.tsx` | Chuẩn hóa schema & UI form xác thực dùng chung. |
| **LOW-02** | `analytics.tsx`, `history.tsx`, `courses.tsx`, `StudentClassCards.tsx` | Skeleton 5 thẻ vs 4 thẻ thực (`analytics`); tiêu đề cứng `"14 ngày"`; `StudentClassCards` không hiển thị `course_title`; `user.courses.index.tsx` & `user.profile.tsx` sai `<title>`; `courses.tsx` không xóa `?join=1` khi đóng dialog. | **Low** | `analytics.tsx:142,788`; `StudentClassCards.tsx:125`; `user.courses.index.tsx:9`; `user.profile.tsx:9` | Chỉnh đồng bộ metadata, skeleton và hiển thị title khóa học. |
| **LOW-03** | Toàn UI (Thuật ngữ & Typography & A11y) | Trộn `"Học viên"`/`"Người học"`, `"Khóa học"`/`"Lớp học"`/`"Học phần"`, `"Giảng viên"`/`"Giáo viên"`; rò enum tiếng Anh; `font-bold` faux-bold ở 4 file; thiếu `aria-hidden` trên một số icon; `loading-button` lệch `button`; `AdminSidebar` collapsed avatar `<button>` không có `onClick`; key `adaptivelearn_*` cũ. | **Low** | `AdminSidebar.tsx:101–106`; `reset-password.tsx:84`; `ErrorComponent.tsx:12`; `NotFound.tsx:12`; `RoleGuard.tsx:71`; `loading-button.tsx:61`; `index.css:22,91` | Chuẩn hóa bộ từ điển thuật ngữ, xóa `font-bold` dư, gắn `aria-hidden`, hợp nhất `ThemeMenuButton` & `loading-button`. |

### 6.2. Chi tiết 9 ca FAIL của Playwright `chromium-mocked` (Chạy trong phiên khảo sát)

*(38/38 `unit` PASS; 58/67 `chromium-mocked` PASS; 9/67 FAIL — toàn bộ 9 ca đều do **test assertion cũ chưa cập nhật** sau đợt đổi bảng màu Graphite + Amber, đổi bố cục 2 cột, bỏ dấu chấm cuối câu, và thêm input upload video)*:

| # | Test file:line | Nguyên nhân chính xác từ log |
| :---: | :--- | :--- |
| 1 | `courses-redesign.spec.ts:107` | Tìm chuỗi có dấu chấm cuối câu `"Các lớp học bạn đã tham gia... mới."` nhưng UI đã bỏ dấu chấm theo `unslop`. |
| 2 | `login-redesign.spec.ts:17` | Tìm `edu` bên trong `[data-testid="auth-brand"]` (nay Logo nằm ở cột trái desktop của bố cục 2 cột). |
| 3 | `login-redesign.spec.ts:107` | Assert thẻ đăng nhập nằm chính giữa viewport `1440px` (`abs(centerX - 720) <= 2`), thực tế lệch `388.8px` do layout chia 2 cột. |
| 4 | `login-redesign.spec.ts:174` | Chờ greeting cũ `/Chào mừng trở lại,/` sau login, nay trang đổi thành `Không gian học tập · <tên>`. |
| 5 | `student-assessments-hub.spec.ts:327` | Timeout chờ `getByRole('group', { name: 'Lọc theo loại bài kiểm tra' }).getByRole('button', { name: 'Kỳ thi' })` sau khi chuyển bộ lọc sang cột trái. |
| 6 | `teacher-authoring-and-timer.spec.ts:40` | Strict mode violation: `locator('input[type="file"]')` khớp **2** phần tử (thêm input upload video mới). |
| 7 | `teacher-authoring-and-timer.spec.ts:738` | Cùng lỗi strict mode violation 2 `input[type="file"]` (tài liệu & video). |
| 8 | `teacher.spec.ts:191` | Strict mode violation: `"Calculus I - Cohort A"` khớp **2** phần tử (1 ở cột trái Danh sách lớp mới + 1 ở thẻ lớp). |
| 9 | `top-navigation.spec.ts:111` | Assert màu nền cũ `rgb(248, 250, 252)` (`#F8FAFC`), thực tế đã đổi sang `rgb(250, 250, 250)` (`#FAFAFA` Graphite). |

---

## PHẦN VII — IMPROVEMENT OPPORTUNITIES

*(Chỉ đề xuất định hướng — **không tự triển khai** trong nhiệm vụ này. Không đề xuất khôi phục Phase 08 và không gộp các trang khác nghiệp vụ/role.)*

1. **Bảo vệ dữ liệu bài thi & độ tin cậy phiên đăng nhập** *(Ưu tiên: **P0 — Critical**)*
   - **Trang liên quan:** `/assessments/$assessmentId/attempt/$attemptId`, `hooks/useAuth.ts`, `services/authSession.ts`.
   - **Vấn đề:** Mất đáp án khi reload, lỗi 5xx/mạng ép logout, nút nộp mở sau cổng camera.
   - **Lý do:** Ảnh hưởng trực tiếp trải nghiệm làm bài thi thực tế và tính công bằng của kỳ thi.
   - **Hướng cải thiện:** Lưu nháp đáp án cục bộ/server theo `attempt_id`, chỉ logout khi `401`, khóa nút nộp khi chưa qua cổng camera, xóa `adaptivelearn_active_classroom` khi logout.

2. **Đồng nhất RBAC & Hoàn thiện quản trị người dùng** *(Ưu tiên: **P0 — Critical**)*
   - **Trang liên quan:** `/admin/roles`, `/admin/users`, `/login`, `TopNavbar.tsx`.
   - **Vấn đề:** Ma trận quyền không có hiệu lực runtime; sửa user làm mất multi-role; Admin login vào sai dashboard.
   - **Lý do:** Tránh rủi ro bảo mật, mất quyền bất ngờ và nhầm luồng ngay sau đăng nhập.
   - **Hướng cải thiện:** Gắn `require_permissions`/`hasPermission` thực tế, chuyển sửa role sang multi-select, thống nhất hàm `getDefaultHomeRoute(user)`.

3. **Sửa lỗi điều hướng & logic hiển thị học vụ** *(Ưu tiên: **P1 — High**)*
   - **Trang liên quan:** `/history`, `/courses/$courseId`, `/user/assessments`, `/assessments/$assessmentId`, `/teacher`, `/user/learn/$lessonId`.
   - **Vấn đề:** Lượt `IN_PROGRESS` trỏ sai result; `EXPIRED` có nút "Tiếp tục"; SV chưa ghi danh vẫn thấy nút bắt đầu thi; Admin/dual-role thiếu tab switcher trên `/teacher`; `syllabus` thiếu link từ nav.
   - **Lý do:** Trực tiếp gây lỗi dead-end hoặc `403`/`404` khi người dùng bấm vào các nút đang hiển thị.
   - **Hướng cải thiện:** Bổ sung nhánh `IN_PROGRESS`/`EXPIRED`, lọc `PUBLISHED` & quyền ghi danh, thêm tab switcher nội trang cho non-pure-Teacher trên `/teacher`, sửa back-link `/user/learn/$lessonId` và Admin back-link.

4. **Hoàn thiện các chức năng quản trị & giảng dạy đang còn stub / thiếu UI** *(Ưu tiên: **P1 — High**)*
   - **Trang liên quan:** `/teacher` (`assessments`, `syllabus`, `roster`, `proctoring`), `/admin/{lessons,question-bank,assessments,analytics,monitoring,ai-configuration}`.
   - **Vấn đề:** Thiếu sửa lớp/bài học/bài kiểm tra, thiếu quản lý ngân hàng câu hỏi & chấm tay cho GV, thiếu xác nhận xóa; 5 section Admin còn ở mức stub/read-only; nhiều API backend (`teacher/analytics`, `interventions`, `monitoring/audit-logs`, `student/courses/{id}/analytics`) chưa có UI.
   - **Lý do:** Khai thác hết năng lực backend đã có và khép kín vòng lặp giảng dạy – đánh giá – giám sát.
   - **Hướng cải thiện:** Ưu tiên modal confirm xóa + Sửa lớp/bài/đề + Bank câu hỏi cho GV + dashboard Analytics thực cho Admin + đồng bộ `ai-configuration` vs `monitoring`.

5. **Tách nhỏ file monolithic & tối ưu polling/realtime** *(Ưu tiên: **P2 — Medium**)*
   - **Trang liên quan:** `AdminSuite.tsx` (4,491 dòng), `teacher.tsx` (2,669 dòng), `classroom.$sessionId.tsx` (2,175 dòng), `useCameraMonitoring.ts` (2,191 dòng).
   - **Vấn đề:** Khó bảo trì, polling 2.5s ghi đè WS trên phòng học, va chạm `queryKey` trong Admin.
   - **Lý do:** Giảm lỗi hồi quy và hạ tải máy chủ ở giai đoạn mở rộng CCU (Phase 11).
   - **Hướng cải thiện:** Tách mỗi Admin section / Teacher tab / Classroom stage thành module riêng, giảm tần suất poll dự phòng khi WS ổn định, chuẩn hóa `queryKey` factory và regenerate `sdk.gen.ts`.

6. **Chuẩn hóa Design System, Dark Mode, Tiếng Việt & Responsive nhỏ** *(Ưu tiên: **P2 — Medium**)*
   - **Trang liên quan:** `Logo.tsx`, `index.css`, `ui/loading-button.tsx`, `AdminSuite.tsx`, `analytics.tsx`, `teacher.tsx` (mobile).
   - **Vấn đề:** Logo tối màu tàng hình trong dark mode, 2 bộ chọn lớp trùng lặp trên mobile Teacher, bảng Admin chưa cuộn tốt trên mobile, còn thuật ngữ pha trộn & enum tiếng Anh thô.
   - **Lý do:** Nâng độ hoàn thiện thị giác, khả năng tiếp cận (a11y) và trải nghiệm di động đồng nhất.
   - **Hướng cải thiện:** Sửa fill icon dark mode, tạo từ điển nhãn tiếng Việt dùng chung cho toàn app, loại bỏ `font-bold` faux-bold, thay tooltip hover-only bằng focus/tap popover, sửa `w-64` cố định trên mobile.

7. **Cập nhật bộ test Playwright khớp thiết kế Graphite + Amber & bố cục 2 cột** *(Ưu tiên: **P2 — Medium**)*
   - **Trang liên quan:** `courses-redesign.spec.ts`, `login-redesign.spec.ts`, `student-assessments-hub.spec.ts`, `teacher-authoring-and-timer.spec.ts`, `teacher.spec.ts`, `top-navigation.spec.ts` (và `visual-identity.spec.ts`).
   - **Vấn đề:** 9/67 test `chromium-mocked` đang fail chỉ do selector/assertion cũ (không phải do crash ứng dụng).
   - **Lý do:** Khôi phục CI xanh tin cậy trước khi tiếp tục refactor UI/UX.
   - **Hướng cải thiện:** Cập nhật selector theo `data-testid`/`aria-label` rõ ràng (đặc biệt tách input file tài liệu & video) và đổi assertion màu/layout cũ sang baseline mới.

---

## PHẦN VIII — FINAL SUMMARY

| Hạng mục | Số lượng / Kết quả |
| :--- | :--- |
| **Tổng số file trong `frontend/src/routes/`** | **31 file** (2 layout shells: `__root.tsx`, `_layout.tsx` + **29 route điều hướng được**) |
| **Phân bổ 29 route điều hướng theo Role** | Public: **6** *(4 chuẩn + 2 alias)* · Shared Account: **2** *(1 chuẩn + 1 alias)* · Shared Classroom: **1** · STUDENT: **17** *(11 chuẩn + 6 alias)* · TEACHER: **1** *(chứa **5 tab** `?tab=`)* · ADMIN: **2** *(chứa **13 section** `$section`)* |
| **Tổng số màn hình nghiệp vụ độc lập** | **20 trang duy nhất** + 4 tab GV phụ + 12 section Admin phụ = **36 đơn vị giao diện** |
| **Số file route đã kiểm tra mã nguồn** | **31/31 (100%)** *(cùng toàn bộ `components/*`, `services/*`, `hooks/*`, `utils/*` và đối chiếu `backend/app/api/v1/*`)* |
| **Kiểm chứng runtime (local `vite preview` + Playwright)** | `unit`: **38/38 PASS** · `chromium-mocked`: **58/67 PASS, 9/67 FAIL** *(do drift selector/assertion sau redesign)* |
| **Chưa thể kiểm chứng live** | Backend live (PostgreSQL, Redis, SMTP, B2), stream video thật, webcam vật lý, WebRTC qua mạng WAN thực tế: **`NOT VERIFIED`** |
| **Số section/luồng còn Stub hoặc thiếu hoàn thiện** | **5 section Admin** (`lessons`, `question-bank`, `assessments`, `analytics`, `monitoring`) + **1 ma trận vô hiệu runtime** (`roles`) + các thao tác thiếu ở Teacher (Sửa lớp/bài/đề, Bank câu hỏi, chấm tay, confirm xóa) + Student (lưu nháp đáp án, xem lại từng câu ở Result) |
| **Tổng số backend endpoints chưa có UI** | **28 endpoint** (rải trên `teacher`, `monitoring`, `questions`, `content`, `lessons`, `assessments`, `student`, `classes`, `classrooms`, `health`, `root`) |
| **Lỗi & nợ kỹ thuật ghi nhận** | **Critical: 3** · **High: 12** · **Medium: 11** · **Low: 3** *(Tổng: **29 mục** tại Phần VI.1 + **9 ca test drift** tại Phần VI.2)* |

**Khu vực cần ưu tiên xử lý trước khi redesign/mở rộng tiếp:**
1. An toàn thi & phiên đăng nhập: lưu nháp đáp án (`CRIT-02`), sửa `useAuth` logout khi lỗi mạng (`CRIT-03`), khóa nút nộp khi chưa qua cổng camera (`HIGH-07`).
2. RBAC & điều hướng đúng vai trò: quyết định thực thi `SystemPermission` (`CRIT-01`), sửa redirect đăng nhập Admin (`HIGH-01`), sửa multi-role overwrite (`HIGH-02`), mở tab switcher trên `/teacher` cho Admin/dual-role (`HIGH-05`), sửa `history.tsx` với `IN_PROGRESS` (`HIGH-03`) và `courses.$courseId.tsx` với đề chưa ghi danh (`HIGH-04`).
3. Đồng bộ chất lượng kiểm thử & tách nhỏ các file monolith (`AdminSuite.tsx`, `teacher.tsx`, `classroom.$sessionId.tsx`).
