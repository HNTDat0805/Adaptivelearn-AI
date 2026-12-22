# AdaptiveLearn AI — Information Architecture, Navigation & Button Governance

> **Document Type**: Living Information Architecture & Interaction Contract  
> **Updated**: 2026-12-18  
> **Scope**: Core LMS + Online Classroom + Background AI Attention Monitoring (`STUDENT`, `TEACHER`, `ADMIN` RBAC)

---

## A. Navigation Matrix

### 1. Role `STUDENT` (Học viên)

| Top-Level Item | Target Route | Active Match Paths | Visibility Rule | Source File |
|---|---|---|---|---|
| **Logo (AdaptiveLearn AI)** | `/` | Always links to `/user/dashboard` | `STUDENT` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |
| **Tổng quan** | `/user/dashboard` | `/`, `/user/dashboard` | `STUDENT` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |
| **Khóa học** | `/user/courses` | `/courses`, `/user/courses`, `/user/learn` | `STUDENT` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |
| **Đánh giá ▾ → Bài kiểm tra** | `/user/assessments` | `/user/assessments`, `/assessments` | `STUDENT` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |
| **Đánh giá ▾ → Bài tập** | `/user/assignments` | `/user/assignments` | `STUDENT` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |
| **Đánh giá ▾ → Kết quả** | `/history` | `/history` | `STUDENT` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |
| **Phân tích** | `/user/analytics` | `/user/analytics`, `/analytics` | `STUDENT` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |
| **Account Menu & Mobile Drawer** | `/user/profile`, `/settings`, Logout | — | All authenticated | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |

### 2. Role `TEACHER` (Giảng viên)

| Top-Level Item | Target Route | Active Match Paths | Source File |
|---|---|---|---|
| **Logo (AdaptiveLearn AI)** | `/teacher` | Links to Teacher Workspace | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |
| **Tổng quan giảng dạy** | `/teacher?tab=classroom` | `tab=classroom` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |
| **Giám sát thi** | `/teacher?tab=proctoring` | `tab=proctoring` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |
| **Khóa học** | `/teacher?tab=courses` | `tab=courses` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |
| **Đánh giá** | `/teacher?tab=assessments` | `tab=assessments` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |
| **Học viên** | `/teacher?tab=roster` | `tab=roster` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx) |

### 3. Role `ADMIN` (Sidebar + Topbar Layout)

| Top-Level Item | Target Route | Active Match Paths | Source File |
|---|---|---|---|
| **Bảng điều khiển** | `/admin/dashboard` | `/admin`, `/admin/dashboard` | [AdminLayout.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminLayout.tsx), [adminNavigation.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/adminNavigation.ts) |
| **Quản lý** (`Người dùng`, `Vai trò & Phân quyền`, `Khóa học`, `Lớp học`) | `/admin/{users,roles,courses,classes}` | Exact section route | [adminNavigation.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/adminNavigation.ts) |
| **Học tập & Đánh giá** (`Bài học & Tài liệu`, `Ngân hàng câu hỏi`, `Bài kiểm tra`) | `/admin/{lessons,question-bank,assessments}` | Exact section route | [adminNavigation.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/adminNavigation.ts) |
| **AI & Giám sát** (`Phân tích nền tảng`, `Giám sát AI`, `Chính sách AI`) | `/admin/{analytics,monitoring,ai-configuration}` | Exact section route | [adminNavigation.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/adminNavigation.ts) |
| **Hệ thống** (`Giám sát hệ thống`, `Nhật ký kiểm tra`) | `/admin/{system,audit-logs}` | Exact section route | [adminNavigation.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/adminNavigation.ts) |

---

## B. Page Specification (Public, Student, Teacher, Classroom, Admin)

### 1. Public & Auth Routes
- `/login`: Email/password sign-in → `/` (redirect if already authenticated). Links to `/register`, `/recover-password`. ([login.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/login.tsx))
- `/register`, `/signup`: Account creation (`USER` role forced server-side) → `/login`. ([signup.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/signup.tsx))
- `/recover-password`, `/forgot-password`, `/reset-password`: Honest administrative reset notice (backend intentionally disables unauthenticated self-service email password reset tokens). ([recover-password.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/recover-password.tsx), [reset-password.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/reset-password.tsx))

### 2. Student Workspace (`USER`)
- **Tổng quan học tập (`/`, `/user/dashboard`)**:
  - Header CTA `"Tham gia lớp học"` → `/user/courses?tab=classes`
  - Active/upcoming Online Classroom banner `"Vào phòng học"` → `/classroom/$sessionId`
  - Continue Learning hero `"Học tiếp"` → `/courses/$courseId/lessons/$lessonId` using `next_lesson_id ?? last_accessed_lesson_id`
  - Enrolled courses list → `/courses/$courseId`
  - Recent assessments (`recent_assessments`) `"Xem kết quả"` → `/assessments/$assessmentId/result/$attemptId` (or `"Tiếp tục làm"` → `/assessments/$assessmentId/attempt/$attemptId`) + `"Tất cả kết quả"` → `/history` ([index.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/index.tsx))
- **Khóa học & Lớp học (`/user/courses`, `/courses`)**: Browse published courses (`?tab=courses`) or enrollable classes (`?tab=classes`), join class by ID (`POST /api/v1/classes/{id}/enrollments`), open `/courses/$courseId`. ([courses.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.tsx))
- **Chi tiết khóa học (`/courses/$courseId`, `/user/courses/$courseId`)**: Class enrollment/join, classroom entry card (`/classroom/$sessionId`), lesson syllabus → `/courses/$courseId/lessons/$lessonId`, assessments list → `/assessments/$assessmentId`. ([courses.$courseId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.$courseId.tsx))
- **Học bài (`/courses/$courseId/lessons/$lessonId`, `/user/learn/$lessonId`)**: Video streaming/embed, PDF/document attachment download, mark complete toggle (`POST /lessons/{id}/complete`), previous/next navigation, collapsible mobile syllabus. ([courses.$courseId.lessons.$lessonId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/courses.$courseId.lessons.$lessonId.tsx))
- **Đánh giá — Bài tập (`/user/assignments`)**: Enrolled courses' `ASSIGNMENT` & `PRACTICE` items → `/assessments/$assessmentId`. ([user.assignments.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/user.assignments.tsx))
- **Đánh giá — Bài kiểm tra (`/user/assessments`)**: Enrolled courses' `QUIZ` & `EXAM` items → `/assessments/$assessmentId` (or `/user/assessments/$assessmentId`). ([user.assessments.index.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/user.assessments.index.tsx))
- **Assessment Launcher (`/assessments/$assessmentId`), Attempt Runner (`/assessments/$assessmentId/attempt/$attemptId`), & Result (`/assessments/$assessmentId/result/$attemptId`)**: Rules overview, countdown timer + auto-save answers + submit + honest background AI status pill when monitoring active, objective score & attempt breakdown + review/retake/back to course.
- **Kết quả & Lịch sử (`/history`) & Phân tích (`/analytics`, `/user/analytics`)**: Attempt history + descriptive completion & score charts.
- **Hồ sơ & Cài đặt (`/user/profile`, `/settings`)**: Profile update (`UserInformation`), appearance theme mode (`Appearance`), explicit Admin-managed notices for password change & deletion (`ChangePassword`, `DeleteConfirmation`). ([settings.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/settings.tsx))

### 3. Teacher Workspace (`/teacher`)
- **Minimal Classroom-First Header**: `"Lớp học của tôi"` + strictly 2 buttons: `"Tạo phòng học"` & `"Tạo lớp học"`. Zero standalone monitoring/analytics/alerts/interventions tabs or KPI banners. ([teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx))
- **Primary Tab (`Phòng học & Lớp học` via [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx))**:
  - Open Live/Lobby rooms (`Sao chép mời`, `Kết thúc`, `Tham gia phòng`)
  - My Classes cards (`Bắt đầu buổi học` / `Vào buổi học`, `Quản lý lớp`, copyable class ID)
  - Upcoming scheduled sessions & collapsed Past Meeting History (`Lịch sử buổi học`)
  - **In-workspace Class Detail (`data-testid="teacher-class-detail"`)**: Entered by clicking `"Quản lý lớp"` on any class card **or** automatically after creating a class (`"Tạo lớp học"`). Displays Class Info & status, full Class ID copy button, Linked Course + jump to `"Khóa học & Nội dung"`, Enrolled Student preview + `"Xem toàn bộ"` (`roster` tab), Class Classroom Sessions list, `"Tạo buổi học"`, `"Lên lịch buổi học"`, `"Tham gia phòng học"` (when LIVE/LOBBY), and `"Quay lại"`.
- **Secondary Tabs**: `Danh sách học viên` (`roster`), `Khóa học & Nội dung` (`courses` — create/publish course, create/edit/reorder/publish/delete lesson, upload video/PDF), `Ngân hàng Câu hỏi` (`assessments` — questions & exams).

### 4. Online Classroom (`/classroom/$sessionId`)
- **Phòng chờ (Lobby)**: Local camera/mic preview (`getUserMedia`), room info & permissions, `"Vào phòng học"`, `"Quay lại"`, host-only `"Mở phòng ngay"`.
- **Phòng học trực tuyến (Live / Active Room)**: WebRTC P2P Mesh grid (`useClassroomWebRTC`) với chế độ trình chiếu màn hình kiểu Google Meet (tự động ghim/phóng to màn hình chia sẻ kèm dải video thành viên thu gọn, thu phóng/kéo thả 100%–300% bằng nút/con lăn/chạm đúp, và xem toàn màn hình), background MediaPipe attention monitoring for enrolled students (`useCameraMonitoring` synced automatically on `join_session` / `leave_session` / `end_session` with privacy notice + honest `"AI đang hoạt động"` / `"AI tạm gián đoạn"` / `"AI không khả dụng"` status indicator), collapsible Chat & Participants side panel (strictly mutually exclusive on `< 1024px` mobile), neutral teacher-only attention notice drawer (`classroom_attention_notice`, `Đã xem`), `"Rời phòng"` / host `"Kết thúc buổi học"`.
- **Phòng đã kết thúc (Ended Summary)**: Neutral session summary, `"Về trang lớp học"` (`/teacher` or `/`), `"Về khóa học"`. ([classroom.$sessionId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/classroom.$sessionId.tsx))

### 5. Admin Suite (`/admin/$section`)
- `dashboard`: Platform KPIs + service health (`/api/v1/health/ready`) + AI engine summary (`/api/v1/admin/ai/config`)
- `users`: User directory, 3-role filter/search, edit full name / active status / `STUDENT`, `TEACHER`, or `ADMIN` role
- `roles`: 3-role RBAC permission mapping (`STUDENT`, `TEACHER`, `ADMIN`) with legacy `USER` fallback if needed
- `courses`, `classes`, `lessons`, `question-bank`, `assessments`: Full CRUD academic governance
- `analytics`: Cross-platform class enrollment summary table + link to `/admin/classes` (no stale `/teacher` link)
- `monitoring`: AI Attention Monitoring configuration & privacy policy summary (`/api/v1/monitoring/config`) + link to `/admin/ai-configuration` (no centralized student webcam wall, no stale `/teacher` link)
- `ai-configuration`: Read-only runtime env AI policy thresholds (`/api/v1/admin/ai/config`)
- `system`: Live health readiness probe
- `audit-logs`: Filterable security audit logs (`/api/v1/admin/audit-logs`) + `"Thực thi Dọn dẹp Lưu trữ"` protected by an explicit confirmation `<Dialog>` before calling `POST /api/v1/admin/retention/purge`. ([AdminSuite.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSuite.tsx))

---

## C. Button & Action Governance Inventory (Core Controls)

| Page / Component | Button Label | Action / Side Effect | Target / Outcome | Safety Rule |
|---|---|---|---|---|
| Dashboard (`/`) | `Tham gia lớp học` | Navigate | `/user/courses?tab=classes` | — |
| Dashboard (`/`) | `Học tiếp` | Navigate to `next_lesson_id ?? last_accessed_lesson_id` | `/courses/$courseId/lessons/$lessonId` | Falls back cleanly to `/courses/$courseId` |
| Dashboard (`/`) | `Vào phòng học` | Navigate | `/classroom/$sessionId` | — |
| Dashboard (`/`) | `Xem kết quả` | Navigate | `/assessments/$assessmentId/result/$attemptId` | — |
| Course Detail | `Tham gia: {class}` | `POST /classes/{id}/enrollments` | Toast + refresh syllabus/progress | Disabled while pending |
| Course Detail | `Vào phòng học` | Navigate | `/classroom/$sessionId` | Shown only when enrolled & active/scheduled room exists |
| Lesson Learning | `Đánh dấu hoàn thành` | `POST /lessons/{id}/complete` | Updates progress badge | Disabled if already done / pending |
| Teacher Header (`/teacher`) | `Tạo phòng học` | Open Instant Room Modal | Submit → navigates `/classroom/$sessionId` | 1 of 2 header buttons |
| Teacher Header (`/teacher`) | `Tạo lớp học` | Open Create Class Modal | Submit → opens Class Detail for created class | 1 of 2 header buttons |
| Teacher Class Card | `Bắt đầu buổi học` / `Vào buổi học` | Reuse active or `POST /classrooms/sessions` | Navigates to `/classroom/$sessionId` | Disabled while pending |
| Teacher Class Card | `Quản lý lớp` | Open in-workspace Class Detail | Shows Class Info, Code, Roster, Course, Sessions, `Quay lại` | — |
| Teacher Class Detail | `Quay lại` | Clear `detailClassId` | Returns to Classroom & Classes Hub | — |
| Teacher Class Detail | `Tạo buổi học` / `Lên lịch buổi học` | Open Create Room Modal bound to class | Creates live or scheduled session | — |
| Online Classroom | `Kết thúc buổi học` (Host) | `POST /classrooms/sessions/{id}/end` | Closes room + stops active monitoring + persists aggregates | Host/Admin only; distinct from `Rời phòng` |
| Admin Audit Logs | `Thực thi Dọn dẹp Lưu trữ` | Opens confirmation Dialog → `POST /admin/retention/purge` | Purges expired audit/attempt/enrollment records | **Requires explicit confirmation** |

---

## D. Route Flow Diagrams

```mermaid
flowchart LR
    Login["/login"] -->|"ROLE = USER"| Dash["/user/dashboard"]
    Login -->|"ROLE = ADMIN"| AdminDash["/admin/dashboard"]

    Dash -->|"Tham gia lớp học"| Courses["/user/courses?tab=classes"]
    Dash -->|"Học tiếp"| Lesson["/courses/:courseId/lessons/:lessonId"]
    Dash -->|"Vào phòng học"| Room["/classroom/:sessionId"]
    Dash -->|"Xem kết quả"| Result["/assessments/:id/result/:attemptId"]

    Courses -->|"Chọn khóa học"| CourseDetail["/courses/:courseId"]
    CourseDetail -->|"Chọn bài học"| Lesson
    CourseDetail -->|"Làm bài kiểm tra"| Assess["/assessments/:id"]
    Assess -->|"Bắt đầu"| Attempt["/assessments/:id/attempt/:attemptId"]
    Attempt -->|"Nộp bài"| Result

    Dash -->|"Nếu có quyền Giảng dạy"| Teacher["/teacher"]
    Teacher -->|"Tạo lớp học / Quản lý lớp"| ClassDetail["Teacher Class Detail"]
    ClassDetail -->|"Quay lại"| Teacher
    Teacher -->|"Tạo phòng / Bắt đầu buổi học"| Room
```

---

## E. Implementation & Verification Status Ledger

| Item / Flow | Status | Evidence |
|---|---|---|
| Global TopNavbar (`USER` & `ADMIN`), `Đánh giá` (`Bài tập`, `Bài kiểm tra`, `Kết quả`), Account Menu (`Hồ sơ cá nhân`, `Cài đặt`, `Đăng xuất`) | `IMPLEMENTED` | [TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx), [top-navigation.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/top-navigation.spec.ts) |
| Student Dashboard `next_lesson_id` resume & `recent_assessments` section | `IMPLEMENTED` | [index.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/index.tsx) |
| Teacher Create Class → Class Detail + Class Card `Quản lý lớp` → Class Detail + `Quay lại` | `IMPLEMENTED` | [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [OnlineClassroomHub.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/OnlineClassroomHub.tsx), [teacher.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/teacher.spec.ts) |
| Admin stale `/teacher` links removed (`/admin/analytics`, `/admin/monitoring`) + Audit retention purge confirmation dialog | `IMPLEMENTED` | [AdminSuite.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSuite.tsx), [admin.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/admin.spec.ts) |
| Self-service password reset / change-password / account deletion flows | `HONESTLY DISABLED (BY BACKEND DESIGN)` | Backend intentionally delegates user credential governance to Admin (`/admin/users`); UI shows explicit guidance instead of broken forms. |
| Multi-peer WAN WebRTC & real live Gemini API verification | `UNVERIFIED / BLOCKED` | Requires external `coturn` STUN/TURN server (`WEBRTC_ICE_SERVERS`) and live `GEMINI_API_KEY`. |

