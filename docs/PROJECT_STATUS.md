# Báo cáo Trạng thái Dự án — AdaptiveLearn AI

> **Vai trò tài liệu:** Sổ theo dõi trạng thái dự án & kết quả kiểm chứng độc lập  
> **Repository:** `HNTDat0805/Adaptivelearn-AI` (`main`)  
> **Quy ước trạng thái:** `VERIFIED` | `PARTIALLY VERIFIED` | `NOT VERIFIED` | `BLOCKED` | `RETIRED / REMOVED`  
> **Nguyên tắc AI cốt lõi:** `Tín hiệu quan sát ≠ Kết luận gian lận` — AI chỉ hỗ trợ Giám sát Mức độ Tập trung (Attention Monitoring), không tự động kết luận hay xử phạt học viên, và không thực hiện Adaptive Learning.

---

## 1. Tiến độ theo Lộ trình 12 Phase (Roadmap Governance)

> Tuân thủ lộ trình chuẩn gồm đúng 12 phase (`Phase 01` – `Phase 12`). Không tạo phase mới ngoài phạm vi này.

| Phase | Tên Phase | Trạng thái | Tóm tắt phạm vi & Bằng chứng kiểm chứng |
| :--- | :--- | :--- | :--- |
| **Phase 01** | Project Foundation | `VERIFIED` | Khởi tạo cấu trúc dự án, quản lý dependency chuẩn hóa (`pyproject.toml` + `uv.lock`, `bun.lock`), cấu hình môi trường động không hardcode. |
| **Phase 02** | Architecture & Core Infrastructure | `VERIFIED` | Backend modular monolith bất đồng bộ (FastAPI + SQLAlchemy 2.0 + PostgreSQL 16 + Redis 7). Alembic migrations `0001`–`0013_split_teacher_student` (upgrade/downgrade verified); Redis pooling + Lua rate limiting. |
| **Phase 03** | Authentication & RBAC | `VERIFIED` | Argon2id password hashing, HS256 JWT, atomic single-use `consume_token_jti` chống race `/auth/refresh`, phân quyền 3 role tách biệt (`STUDENT`, `TEACHER`, `ADMIN`) kèm IDOR defense. |
| **Phase 04** | Course & Learning Management | `VERIFIED` | Quản lý lớp học, khóa học, bài học `PUBLISHED`, streaming tải tài liệu (`/api/v1/documents/{document_id}/download`), tham gia lớp chỉ qua mã mời (`invite_code`). |
| **Phase 05** | Assessment System | `VERIFIED` | Ngân hàng câu hỏi, tạo bài kiểm tra đơn giản hóa 2 chế độ (nhập trực tiếp / import file `.docx`, `.pdf`, `.txt`, `.md` nhận diện đáp án in đậm), cấu hình thi giám sát (`require_camera`, `prevent_tab_switch`, `max_violations=3`), đồng hồ `server_now` và chống nộp trùng (`409`). |
| **Phase 06** | Student Learning Experience | `VERIFIED` | Routing lồng nhau `/courses/*` với `<Outlet />`, theo dõi `completed_lesson_ids` giao với bài học `PUBLISHED`, luồng tìm bài kiểm tra, làm bài và xem lại lịch sử nộp bài. |
| **Phase 07** | Learning Analytics | `VERIFIED` | Thống kê mô tả thuần túy cho Học viên (`/analytics`, `/history`) và Giáo viên (tiến độ, điểm số, tỷ lệ đúng, ngày học tích cực) — không sử dụng AI suy luận năng lực. |
| **Phase 08** | AI Adaptive Learning Engine | `RETIRED / REMOVED` | Đã loại bỏ hoàn toàn khỏi phạm vi sản phẩm và mã nguồn (`adaptive_engine`, route `/api/v1/adaptive/*`, UI Adaptive Guidance). Không khôi phục. |
| **Phase 09** | AI Monitoring | `PARTIALLY VERIFIED` | MediaPipe `FaceLandmarker` WASM phía trình duyệt, detector/aggregator tín hiệu (trạng thái camera, khuôn mặt, nhiều khuôn mặt, hướng nhìn, ARKit blendshapes), cảnh báo `TeacherAlert` phân loại độc lập, Live Exam Inspector WebSocket (`/ws/{session_id}/inspect`), suite telemetry tổng hợp từ CSV (`16,244` dòng `v1`/`v2`/`v3`, `10/10` kịch bản đạt), kiểm chứng 2 trình duyệt Chrome/FastAPI WebSocket local. Webcam vật lý thực tế và WAN WebRTC vẫn `NOT VERIFIED`. |
| **Phase 10** | Teacher Intelligence | `VERIFIED` | Workspace giáo viên quản lý lớp học, danh sách học viên theo ngữ cảnh lớp, ngân hàng câu hỏi, theo dõi bài nộp, lịch sử & bảng điều khiển cảnh báo tập trung phục vụ giáo viên tự xem xét. |
| **Phase 11** | Production Hardening | `PARTIALLY VERIFIED` | Endpoint dọn dữ liệu thủ công `POST /api/v1/admin/retention/purge` đã kiểm chứng trên SQLite & PostgreSQL 16 (chưa có cron tự động); `restore.sh` + `pg_dump`/`pg_restore` đã kiểm chứng trước đó. |
| **Phase 12** | Deployment & Release | `PARTIALLY VERIFIED` / `BLOCKED` | Đã chuẩn hóa bộ CI/CD toàn diện trên GitHub Actions gồm: [ci.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/ci.yml) (song song 4 job + `ci-gate`: Backend PG16+Redis7/Alembic roundtrip, Frontend Quality, Frontend Chromium Mocked E2E & Responsive `--project=chromium-mocked`, Docker Buildx + Smoke Check), [security.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/security.yml) (TruffleHog, Bandit, `pip-audit`, Trivy fs/container), [vercel-deploy.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/vercel-deploy.yml) (Preview & Staged Production + `/health` smoke check + Promote), [cd.yml](file:///c:/Project/Adaptivelearn-AI/.github/workflows/cd.yml) (Pre-release gate, Trivy CRITICAL scan, GHCR, GitHub Release, Staging/Production SSH auto-rollback), [dependabot.yml](file:///c:/Project/Adaptivelearn-AI/.github/dependabot.yml) và [PULL_REQUEST_TEMPLATE.md](file:///c:/Project/Adaptivelearn-AI/.github/PULL_REQUEST_TEMPLATE.md). Log chạy GitHub Actions remote vẫn ở trạng thái `NOT VERIFIED` cho tới khi push; triển khai SSH staging/production ở trạng thái `BLOCKED` (thiếu host/SSH secrets). |

---

## 2. Cập nhật gần nhất — UX/UI Redesign 3 vai trò & Cải tiến Nghiệp vụ

### 2.1. Thành phần dùng chung & Điều hướng
- **Tái sử dụng & chuẩn hóa Design System** ([AdaptivePrimitives.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/DesignSystem/AdaptivePrimitives.tsx)):
  - Chuẩn hóa nhãn trung lập cho `AiBadge`: `"Hỗ trợ quan sát AI"`.
  - Đồng bộ hóa từ điển `StatusBadge` sang tiếng Việt cho toàn hệ thống (`REVIEW_SUGGESTED`, `NORMAL`, `NORMAL_OBSERVATION`, `OBSERVATION_REQUIRES_ATTENTION`, `STUDENT`, `TEACHER`, `ADMIN`).
  - Tái sử dụng nhất quán `PageHeader`, `SectionHeader`, `MetricTile`, `ErrorStateCard`, `EmptyState`, `LoadingState` trên các màn hình của cả 3 vai trò.
- **Điều hướng** ([TopNavbar.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Navigation/TopNavbar.tsx)):
  - Tách menu điều hướng rõ ràng theo từng role (`STUDENT`, `TEACHER`, `ADMIN`), không trùng lặp thanh điều hướng.
  - Ẩn badge role dài trên màn hình nhỏ (`< 640px`, dùng `hidden sm:inline-flex`) tránh chật header.
  - Bổ sung nhóm liên kết tài khoản nhanh (`Hồ sơ cá nhân`, `Cài đặt`, `Đăng xuất`) bên trong drawer mobile `#mobile-primary-nav`.

### 2.2. Giao diện theo từng vai trò

| Vai trò | Các trang / component đã redesign & cải tiến | Nội dung cải thiện chính |
| :--- | :--- | :--- |
| **STUDENT** | [index.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/index.tsx), [user.assessments.index.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/user.assessments.index.tsx), [user.assignments.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/user.assignments.tsx), [history.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/history.tsx), [analytics.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/analytics.tsx), [assessments.$assessmentId.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/assessments.$assessmentId.tsx), [settings.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/settings.tsx) | Dashboard Learning Pulse 3 thẻ trọng tâm; chỉ cho phép tham gia lớp bằng mã lớp; loại bỏ chuỗi thô (`"N/A"`, `"ASSIGNMENT"`, `"Bản nháp"`); thêm `ErrorStateCard` có nút thử lại, nút xóa nhanh ô tìm kiếm (`X`), tab cuộn ngang an toàn trên mobile (`overflow-x-auto`), breadcrumb quay về danh sách bài kiểm tra và định dạng ngày `vi-VN`. |
| **TEACHER** | [teacher.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/routes/_layout/teacher.tsx), [LiveExamProctoringTab.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/LiveExamProctoringTab.tsx), [AssessmentCreatorPanel.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/AssessmentCreatorPanel.tsx), [QuestionImportDialog.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Teacher/QuestionImportDialog.tsx), [teacherService.ts](file:///c:/Project/Adaptivelearn-AI/frontend/src/client/teacherService.ts) | Bổ sung `teacher-class-context-bar` chuyển lớp nhanh & sao chép mã lớp ở tab Giám sát thi và Đánh giá; đơn giản hóa quy trình tạo bài kiểm tra còn 2 chế độ (`Nhập câu hỏi & đáp án` và `Import từ file câu hỏi`, tự xuất bản không còn nút Nháp/Xuất bản rườm rà); bổ sung nhận diện đáp án đúng in đậm trong `.docx`/`.pdf`/`.txt`/`.md` ([question_import_service.py](file:///c:/Project/Adaptivelearn-AI/backend/app/services/question_import_service.py)); Việt hóa trạng thái (`INACTIVE` → `"Chưa hoạt động"`, `"Review Suggested"` → `"Cần giáo viên xem xét"`, hướng nhìn/camera); hiển thị thông báo nguyên tắc AI Attention Monitoring trung lập (`Tín hiệu quan sát ≠ Kết luận gian lận`). |
| **ADMIN** | [AdminSuite.tsx](file:///c:/Project/Adaptivelearn-AI/frontend/src/components/Admin/AdminSuite.tsx) | Phân tách Access Denied có điều hướng đúng theo role; bổ sung thống kê 3 role (`STUDENT`, `TEACHER`, `ADMIN`) trên Dashboard Tổng quan; sửa bộ lọc & modal chỉnh sửa tài khoản hỗ trợ đầy đủ 3 role (tránh ghi đè role `TEACHER`/`STUDENT` thành `USER`); cập nhật Ma trận phân quyền 3 role tương thích fallback dữ liệu cũ. |

---

## 3. Kết quả Kiểm thử Thực tế (Phiên gần nhất)

| Kiểm thử | Phạm vi thực thi thực tế | Kết quả |
| :--- | :--- | :--- |
| **Biome** (`biome check ./`) | Toàn bộ `121` file frontend (`0` lỗi lint/format) | `PASS` |
| **TypeScript** (`tsc -p tsconfig.build.json`) | Kiểm tra kiểu toàn bộ frontend (`0` lỗi) | `PASS` |
| **Vite Build** (`RAYON_NUM_THREADS=1 vite build`) | Build production bundle vào `backend/app/frontend/` (`811ms`) | `PASS` |
| **Playwright Unit** | Bộ unit test frontend (`35` tests) | `PASS` |
| **Playwright Chromium Mocked E2E & Responsive** | `11` spec files (bao gồm [ux-redesign-responsive.spec.ts](file:///c:/Project/Adaptivelearn-AI/frontend/tests/ux-redesign-responsive.spec.ts) kiểm tra 3 vai trò ở `375px`, `430px`, `768px`, `1366px`, `1920px`), `49` tests với API mocked | `PASS` |
| **Backend Lint & Format** (`ruff format --check`, `ruff check`) | `147` file Python (`0` lỗi) | `PASS` |
| **Backend Type Check** (`mypy backend/app`) | `98` file ứng dụng backend (`0` lỗi) | `PASS` |
| **Backend Targeted Pytest** | [test_question_import.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_question_import.py), [test_assessment_api.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_assessment_api.py), [test_exam_proctoring.py](file:///c:/Project/Adaptivelearn-AI/backend/tests/test_exam_proctoring.py) (`21 passed` trên SQLite async harness) | `PASS` |
| **Full Backend Pytest Suite** | Toàn bộ `backend/tests/` sau đợt redesign gần nhất (mới chạy có mục tiêu `21 tests`, chưa chạy lại toàn bộ suite) | `NOT VERIFIED` |
| **Live Full-Stack Playwright E2E** | Chạy Playwright thật kết nối live PostgreSQL + Backend (không mock API) sau đợt redesign gần nhất | `NOT VERIFIED` |
| **Physical Webcam & WAN WebRTC** | Kiểm thử phần cứng webcam vật lý & WebRTC qua mạng WAN thực tế | `NOT VERIFIED` |
| **Docker Compose Live Stack** | Build & chạy cụm 4 container trực tiếp sau các chỉnh sửa gần nhất | `NOT VERIFIED` |
| **Remote CI & SSH Deployment** | Kiểm tra log GitHub Actions remote (`NOT VERIFIED`) & deploy SSH staging/production (`BLOCKED` do thiếu secrets) | `NOT VERIFIED` / `BLOCKED` |

---

## 4. Vấn đề còn tồn tại & Nội dung chưa xác minh

1. **Tự động hóa Retention Purge (Phase 11):** Endpoint `POST /api/v1/admin/retention/purge` hoạt động ở chế độ kích hoạt thủ công, chưa có cron/worker định kỳ tự động dọn dữ liệu.
2. **Kiểm thử E2E không mock & Hạ tầng thật (Phase 09 / 12):** Sau đợt UX/UI redesign và cập nhật import đáp án in đậm, các kiểm thử frontend E2E chạy ở chế độ mocked Chromium (`49 passed`), chưa chạy lại full backend `pytest`, full-stack Playwright nối PostgreSQL/Redis thật, Docker live stack, webcam vật lý hoặc WebRTC qua WAN.
3. **Triển khai từ xa (Phase 12):** Quy trình CD qua SSH vào staging/production đang bị `BLOCKED` do chưa cấu hình host và SSH secrets trên môi trường chạy.

