# AdaptiveLearn AI — System Architecture

> **Document Type**: Authoritative Technical Architecture Specification  
> **Status**: Living Architectural Standard  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Backend Stack**: Python 3.12, FastAPI, SQLAlchemy 2.0 (Async), AsyncPG, Redis 7, Alembic  
> **Frontend Stack**: React 19, TypeScript, Vite, TanStack Router, TanStack Query, TailwindCSS  

---

## 1. SYSTEM OVERVIEW & ARCHITECTURAL PARADIGM

AdaptiveLearn AI is architected as an **async-first Modular Monolith** (ADR-2). This design provides a unified codebase with strict logical boundaries between domains, high cohesion, low external coupling, and high performance without the operational friction, network overhead, and distributed transaction complexity of premature microservices.

```mermaid
graph TB
    subgraph Client Layer
        WebClient["Web Browser Client (React 19 + Vite + TypeScript)"]
    end

    subgraph Edge & Transport Layer
        CORS["CORS Middleware"]
        Correlation["Request Correlation Middleware (X-Request-ID)"]
        APIRouter["FastAPI API Gateway (/api/v1)"]
    end

    subgraph Modular Monolith Core
        subgraph API Controllers
            AuthCtrl["Auth & RBAC Endpoints"]
            CourseCtrl["Course & Content Endpoints"]
            AssessCtrl["Assessment Endpoints"]
            StudentCtrl["Student Experience Endpoints"]
            AdaptiveCtrl["Adaptive Engine Endpoints"]
            MonitorCtrl["Monitoring Endpoints (/api/v1/monitoring)"]
        end

        subgraph Domain Services
            AuthSvc["Security & JWT Service"]
            CourseSvc["Course & Content Service"]
            GradingSvc["Grading Service"]
            AdaptiveSvc["Adaptive Learning Engine"]
            MonitorSvc["Monitoring Service & Detectors"]
        end

        subgraph Data Access Layer
            CourseRepo["Course Repository"]
            AssessRepo["Assessment Repository"]
            AdaptiveRepo["Student Activity Queries"]
            MonitorRepo["Monitoring Repository"]
        end
    end

    subgraph Infrastructure & State Layer
        PostgreSQL[("PostgreSQL 16 (Relational DB)")]
        RedisPool[("Redis 7 (Cache & Session)")]
        Storage[("Object Storage (Local Disk / S3)")]
    end

    WebClient -->|HTTP/REST & WebSockets| CORS
    CORS --> Correlation
    Correlation --> APIRouter
    APIRouter --> AuthCtrl & CourseCtrl & AssessCtrl & StudentCtrl & AdaptiveCtrl & MonitorCtrl
    
    AuthCtrl --> AuthSvc
    CourseCtrl --> CourseSvc
    AssessCtrl --> GradingSvc
    StudentCtrl --> CourseSvc & AdaptiveSvc
    AdaptiveCtrl --> AdaptiveSvc
    MonitorCtrl --> MonitorSvc

    CourseSvc --> CourseRepo
    GradingSvc --> AssessRepo
    AdaptiveSvc --> AdaptiveRepo
    MonitorSvc --> MonitorRepo

    AuthSvc --> RedisPool
    CourseSvc --> Storage
    CourseRepo & AssessRepo & AdaptiveRepo & MonitorRepo --> PostgreSQL
```

---

## 2. LAYERED RESPONSIBILITIES & DEPENDENCY DIRECTION

The codebase enforces a strict **inward dependency direction**:

```text
API Controllers (Transport Layer)
       ↓  (depends on)
Domain Services (Application Business Logic)
       ↓  (depends on)
Repositories & Infrastructure (Data Access & Persistence)
       ↓  (depends on)
Domain Models & Base Schemas (Pure Entities & Contracts)
```

1. **API / Transport Layer (`backend/app/api/`)**:
   - Manages HTTP/WebSocket protocol details, status codes, query/path parameters, request validation via Pydantic schemas, and response serialization.
   - Contains **no business logic**. All operations delegate directly to Domain Services.
2. **Domain Services Layer (`backend/app/services/`)**:
   - Contains pure business logic, calculations, workflow orchestrations, permission validations, and business invariants.
   - Decoupled from HTTP frameworks (FastAPI/Starlette) to permit reuse in background tasks, CLI utilities, and automated tests.
3. **Data Access Repositories (`backend/app/repositories/`)**:
   - Encapsulates database queries, aggregations, and ORM abstractions using SQLAlchemy 2.0.
   - Enforces query performance optimization, index utilization, and `selectinload` eager loading to prevent N+1 query traps.
4. **Infrastructure Layer (`backend/app/infrastructure/` & `backend/app/db/`)**:
   - Adapters for secondary services: PostgreSQL database connection pool (`session.py`), Redis connection pool (`redis.py`), and Object Storage providers (`storage/`).
   - Implements health checks and graceful degradation (ADR-6, ADR-7).
5. **Cross-Cutting Core (`backend/app/core/`)**:
   - Centralized typed configuration (`config.py`), single authoritative 2-role RBAC and ownership policy (`authorization.py`), security primitives (`security.py`), error handling and exception shields (`errors.py`), structured logging (`logging.py`), and middleware (`middleware.py`).

---

## 3. SUBSYSTEM COMPONENTS & RUNTIME TOPOLOGY

| Subsystem | Technology Stack | Architectural Responsibility |
| :--- | :--- | :--- |
| **Frontend Web App** | React 19, TypeScript, Vite, TanStack Router, TanStack Query, TailwindCSS | Single Page Application (SPA) offering responsive student dashboard, lesson player, assessment runner, and analytics visualizations. |
| **Backend API Gateway** | Python 3.12, FastAPI, Uvicorn, Pydantic V2 | Asynchronous ASGI REST server orchestrating domain workflows, input validation, request correlation, and security barriers. |
| **Relational Database** | PostgreSQL 16, SQLAlchemy 2.0, AsyncPG | ACID relational persistence for users, RBAC roles, courses, classes, lessons, question banks, assessments, and learning logs. |
| **Schema Migrations** | Alembic | Version-controlled, async-compatible database schema migrations with automated upgrade/downgrade scripts. |
| **Cache & Ephemeral State** | Redis 7, `redis.asyncio` | High-throughput caching for JWT revocation blacklists, rate limits, ephemeral assessment state, and temporary pub/sub channels. |
| **Object Storage** | `LocalStorageService` / `S3StorageService` (Boto3 via threadpool) | Pluggable binary storage for lecture videos, lesson documents, student uploads, and media attachments with strict path traversal boundaries. |
| **Background Processing** | In-process asyncio tasks (`Current`); ARQ / Celery (`Candidate / Future Option`) | Asynchronous processing of heavy background workloads (video encoding, export reports, telemetry aggregation). |
| **Observational Telemetry** | WebSockets & REST batch ingestion (`Implemented`) | Low-latency stream ingestion of exam session monitoring signals from client browsers to the server with pre-handshake authorization. |

---

## 4. CORE REQUEST & DATA FLOWS

### 4.1. Request Correlation & Error Shielding Flow
```mermaid
sequenceDiagram
    participant Client
    participant Middleware as RequestCorrelationMiddleware
    participant API as FastAPI Router
    participant Svc as Domain Service
    
    Client->>Middleware: HTTP Request (Optional X-Request-ID)
    Middleware->>Middleware: Generates or sanitizes X-Request-ID
    Middleware->>Middleware: Attaches ID to logging context & request.state
    Middleware->>API: Dispatches Request
    API->>Svc: Invokes Business Service
    alt Success
        Svc-->>API: Returns domain result
        API-->>Middleware: 200 OK + Payload
    else Handled AppException
        Svc-->>API: Raises AppException(code, message, status)
        API-->>Middleware: Formats JSON Error Envelope
    else Unhandled Exception
        Svc-->>API: Unexpected Exception (500)
        API-->>Middleware: Logs traceback internally; shields client with generic 500 error envelope
    end
    Middleware-->>Client: HTTP Response + Headers (X-Request-ID, X-Process-Time)
```

### 4.2. Authentication & Authorization Flow
```mermaid
sequenceDiagram
    participant Client
    participant API as /auth/login
    participant Sec as Security Engine (Argon2id / JWT)
    participant Redis as Redis Cache
    participant DB as PostgreSQL
    
    Client->>API: POST /auth/login { username, password }
    API->>DB: Fetch user by email with eager-loaded roles & permissions
    API->>Sec: verify_password(plaintext, password_hash)
    Sec-->>API: Password Valid
    API->>Sec: JWTService.create_access_token & create_refresh_token
    API-->>Client: Returns { access_token, refresh_token, token_type: "bearer" }
    
    Note over Client, DB: Subsequent Authenticated Request
    Client->>API: GET /courses (Authorization: Bearer <token>)
    API->>Sec: JWTService.decode_token (validates HS256, exp, iss, aud, jti)
    API->>Redis: Check if jti is in revocation blacklist
    Redis-->>API: Not blacklisted
    API->>DB: Verify user is active
    API-->>Client: 200 OK (Authorized Response)
```

### 4.3. Assessment Taking & Automated Grading Flow
```mermaid
sequenceDiagram
    participant Student
    participant API as /assessments & /attempts
    participant DB as PostgreSQL
    participant Grading as GradingService
    
    Student->>API: POST /assessments/{id}/launch
    API->>DB: Verify enrollment & time window; create AssessmentAttempt (Status: IN_PROGRESS)
    API-->>Student: Returns Attempt ID & Question Snapshots (without correct answer flags)
    
    loop During Assessment
        Student->>API: POST /attempts/{id}/answers (Selects options)
        API->>DB: Records StudentAnswer (idempotent upsert)
    end
    
    Student->>API: POST /attempts/{id}/submit
    API->>Grading: grade_attempt(attempt_id)
    Grading->>DB: Fetch frozen QuestionSnapshots & StudentAnswers
    Grading->>Grading: Calculates Score, Accuracy %, Elapsed Time
    Grading->>DB: Persists AssessmentResult & updates Attempt status to COMPLETED
    Grading-->>Student: Returns Immediate Feedback Scorecard
```

### 4.4. Adaptive Learning & Guidance Flow
```mermaid
sequenceDiagram
    participant Student
    participant API as /adaptive
    participant Engine as AdaptiveLearningEngine
    participant DB as PostgreSQL
    
    Student->>API: POST /adaptive/evaluate { course_id }
    API->>DB: Query completed lessons (LessonProgress) & assessment history (AssessmentResult)
    API->>Engine: evaluate_student_state(history, current_course)
    Engine->>Engine: Computes Topic Mastery, Accuracy %, and Response Latency
    Engine->>Engine: Applies Difficulty Rules (Beginner / Intermediate / Advanced)
    Engine->>Engine: Formulates Next-Best Lessons & Remediation Actions
    Engine-->>API: Returns Structured Evaluation & Action List
    API-->>Student: Delivers Realtime Adaptive Guidance Widget Data
```

### 4.5. Observational Monitoring Telemetry & Gemini Analysis Flow (`Implemented`)
```mermaid
sequenceDiagram
    participant Browser as Student Browser (MediaPipe WASM)
    participant API as FastAPI Monitoring Router
    participant Svc as MonitoringService
    participant Agg as Detectors & EventAggregationService
    participant Gemini as GeminiMonitoringAnalyzer
    participant DB as PostgreSQL (Sessions / Signals / Aggregates / Analyses / Audit)
    
    Browser->>API: POST /api/v1/monitoring/sessions { attempt_id, camera_state }
    API->>Svc: start_session(attempt_id, student_id)
    Svc->>DB: Persists MonitoringSession (Status: ACTIVE, retention_expires_at)
    API-->>Browser: 201 Created { session_id }
    
    Browser->>API: WS /api/v1/monitoring/ws/{session_id}?token=<jwt>
    API->>Svc: validate_session_ownership(session_id, student_id)
    alt Session Valid & Active
        API->>Browser: websocket.accept()
        loop During Exam (On-device MediaPipe + Focus)
            Browser->>API: Sends Batch { signals: [ { signal_type, client_event_id, confidence } ] }
            API->>Svc: ingest_batch(session_id, signals) [rate-limited & deduplicated]
            Svc->>Agg: Normalizes signals & synthesizes anomalies
            Svc->>DB: Inserts deduplicated ObservationSignal rows
            API-->>Browser: ACK { status: "acknowledged", ingested_count: N }
        end
    else Unauthorized or Foreign Session
        API->>Browser: websocket.close(code=1008 Policy Violation)
    end

    Note over Browser,DB: Teacher/Admin triggers or views post-session summary & AI report
    API->>Svc: compute_and_get_aggregate / analyze_session_with_gemini
    Svc->>Agg: Builds bounded MonitoringAggregate timeline & quality status
    Svc->>Gemini: Sends PII-free anonymized JSON (circuit-breaker + timeout guarded)
    Svc->>DB: Saves GeminiAnalysis + immutable MonitoringAuditLog
```

---

## 5. DATABASE & PERSISTENCE ARCHITECTURE

### 5.1. Persistence Standards & Conventions
All relational entities inherit from standardized base mixins defined in `backend/app/db/base.py`:
- **Primary Key Strategy**: UUID v4 primary keys (`id: Mapped[uuid.UUID]`, server default `gen_random_uuid()`), preventing auto-increment enumeration attacks.
- **Timestamp Tracking**: UTC timezone-aware timestamps (`created_at`, `updated_at`).
- **Naming Conventions**: Lowercased and pluralized table names (`users`, `courses`, `assessments`); foreign keys formatted as `<singular_parent>_id`.

### 5.2. Entity Relationship Model

```mermaid
erDiagram
    users ||--o{ user_roles : "assigned"
    roles ||--o{ user_roles : "contains"
    roles ||--o{ role_permissions : "grants"
    permissions ||--o{ role_permissions : "includes"

    users ||--o{ courses : "authors (teacher)"
    courses ||--o{ classes : "has"
    classes ||--o{ enrollments : "enrolled"
    users ||--o{ enrollments : "participates (student)"

    courses ||--o{ lessons : "contains"
    lessons ||--o{ videos : "includes"
    lessons ||--o{ documents : "attaches"
    lessons ||--o{ lesson_progress : "tracks"
    users ||--o{ lesson_progress : "progresses (student)"

    courses ||--o{ assessments : "assesses"
    assessments ||--o{ assessment_questions : "freezes snapshot"
    questions ||--o{ assessment_questions : "sources"
    questions ||--o{ question_options : "has"

    assessments ||--o{ assessment_attempts : "attempted"
    users ||--o{ assessment_attempts : "undertakes (student)"
    assessment_attempts ||--o{ attempt_answers : "records"
    assessment_attempts ||--|| assessment_results : "yields"

    assessment_attempts ||--o{ monitoring_sessions : "monitored"
    users ||--o{ monitoring_sessions : "undertakes (student)"
    monitoring_sessions ||--o{ observation_signals : "contains"
    monitoring_sessions ||--o{ monitoring_aggregates : "summarizes"
    monitoring_sessions ||--o{ gemini_analyses : "analyzes"
    monitoring_aggregates ||--o{ gemini_analyses : "informs"
    classes ||--o{ monitoring_configurations : "configures"
    monitoring_sessions ||--o{ monitoring_audit_logs : "audits"
```

### 5.3. Relational Schemas by Domain

#### Authentication & RBAC (`backend/app/models/auth.py`)
- `users`: `id` (PK, UUID), `email` (Unique), `password_hash` (Argon2id), `full_name`, `is_active`, `is_verified`.
- `roles` & `permissions`: Strictly two system roles (`USER`, `ADMIN`) and granular permissions (`course:read`, `course:create`, `course:update`, `assessment:grade`, `system:admin`, etc.). Teaching and learning business capabilities for `USER` are enforced via resource-level ownership (`Course.creator_id`, `Class.teacher_id`) and enrollment (`Enrollment.student_id`).
- Junction tables: `user_roles` and `role_permissions` with composite primary keys.

#### Course & Learning Management (`backend/app/models/course.py`)
- `courses`: `id`, `title`, `description`, `creator_id` (FK -> `users.id`), `status` (`DRAFT`, `PUBLISHED`, `ARCHIVED`).
- `classes`: `id`, `course_id` (FK), `teacher_id` (FK -> `users.id`), `name`, `code` (Unique invite token), `status`.
- `enrollments`: `id`, `student_id` (FK), `class_id` (FK), `status`. Unique constraint: `uq_enrollments_student_class`.
- `lessons`, `videos`, `documents`: Structured learning hierarchy.
- `lesson_progress`: `id`, `student_id` (FK), `lesson_id` (FK), `is_completed`, `progress_percent`, `completed_at`. Unique constraint: `uq_lesson_progress_student_lesson`.

#### Assessment System (`backend/app/models/assessment.py`)
- `questions` & `question_options`: Question repository supporting `SINGLE_CHOICE`, `MULTIPLE_CHOICE`, `TRUE_FALSE`.
- `assessments` & `assessment_questions`: Exam definitions with frozen question snapshot JSONs preserving exam state upon publication.
- `assessment_attempts` & `attempt_answers`: Student runtime attempt lifecycle and selected answers.
- `assessment_results`: Graded results (`total_score`, `max_score`, `accuracy_percent`, `passed`).

#### Observational Monitoring (`backend/app/models/monitoring.py`)
- `monitoring_sessions`: Tracks exam monitoring session lifecycle (`ACTIVE`, `PAUSED`, `STOPPED`, `EXPIRED`), `paused_at`, `resumed_at`, `total_paused_seconds`, `retention_expires_at`, `camera_state`, client metadata, and timestamps.
- `observation_signals`: Time-series observational events (`CAMERA_STATE_CHANGED`, `CAMERA_UNAVAILABLE`, `FACE_PRESENT`, `NO_FACE_DETECTED`, `MULTIPLE_FACES_DETECTED`, `HEAD_DIRECTION_CHANGED`, `POSSIBLE_OFF_SCREEN_GAZE`, `LOW_DETECTION_CONFIDENCE`, `TAB_SWITCH`, `WINDOW_BLUR`, `WINDOW_FOCUS`, `ANOMALY_*`) with unique `client_event_id` deduplication per session (`uq_obs_signals_session_client_event_id`).
- `monitoring_aggregates`: Deterministic windowed summary metrics (`total_monitoring_duration_seconds`, `face_presence_duration_seconds`, `no_face_duration_seconds`, `multiple_face_occurrences`, `head_direction_changes`, `possible_off_screen_gaze_duration_seconds`, `average_detection_confidence`, `camera_availability_ratio`, `observation_data_quality`, `observation_status`, `timeline_segments`).
- `gemini_analyses`: Persisted Gemini AI structured analyses (`status`, `model_name`, `prompt_version`, `input_payload_bytes`, PII-free `input_snapshot`, `analysis_summary`, `structured_output`, `observation_status`, `retry_count`, `latency_ms`).
- `monitoring_configurations`: Centralized `GLOBAL` and per-`CLASS` sampling/threshold configuration managed via Admin/Teacher APIs.
- `monitoring_audit_logs`: Immutable audit log recording view, config, Gemini trigger, pause/resume, and retention purge actions.
- Invariant: Non-biometric telemetry only. No raw video, frames, or facial templates.

### 5.4. Database Migration History (Alembic)
Baseline migrations in `backend/app/db/migrations/versions/`:
- `0001_initial_baseline.py`: Initial schema foundation.
- `0002_auth_rbac_schema.py`: Identity, roles, permissions.
- `0003_course_learning_management.py`: Courses, classes, enrollments, lessons, content.
- `0004_assessment_system.py`: Question bank, assessments, snapshots, attempts, grading.
- `0005_student_learning_experience.py`: Lesson progress tracking.
- `0006_ai_monitoring_system.py`: Monitoring sessions and observation signals.
- `0007_teacher_intelligence.py`: Teacher alerts and intervention audit logs.
- `0008_refactor_rbac_two_roles.py`: Refactors RBAC to strictly `ADMIN` and `USER` roles, migrating legacy `STUDENT` and `TEACHER` assignments to `USER` with full deduplication.
- `0009_mediapipe_gemini_monitoring.py`: Adds pause/resume/retention columns on `monitoring_sessions`, `client_event_id` deduplication on `observation_signals`, and creates `monitoring_aggregates`, `gemini_analyses`, `monitoring_configurations`, and `monitoring_audit_logs`.

---

## 6. COMMUNICATION & API INTERFACE

### 6.1. Conventions & Standards
- **Base Path**: `/api/v1`
- **Protocol**: HTTP/1.1 and HTTP/2 over TLS; WebSockets for realtime streams.
- **Payload Format**: `application/json` (UTF-8); binary uploads accept `multipart/form-data`.
- **Date-Time**: ISO-8601 UTC strings (`YYYY-MM-DDTHH:MM:SS.mmmmmmZ`).
- **Identifiers**: Canonical UUID v4 strings.
- **Correlation Headers**:
  - `X-Request-ID`: Trace identifier propagating through server logs.
  - `X-Process-Time`: Response processing duration in seconds.

### 6.2. Standard Error Envelope
All error responses (4xx and 5xx) strictly follow:
```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "The requested course could not be found or access is denied.",
    "request_id": "9f5d75d5-291e-4d80-894f-c0f772ab901e",
    "details": []
  }
}
```

### 6.3. API Endpoint Catalog

| Domain | Method | Endpoint | Access | Purpose |
| :--- | :--- | :--- | :---: | :--- |
| **System** | `GET` | `/health` | Public | Liveness probe returning process status. |
| **System** | `GET` | `/ready` | Public | Readiness probe checking PostgreSQL and Redis connectivity. |
| **System** | `GET` | `/api/v1/` | Public | Platform version and endpoint discovery metadata. |
| **Auth** | `POST` | `/api/v1/auth/register` | Public | User account registration (assigns `USER` role). |
| **Auth** | `POST` | `/api/v1/auth/login` | Public | Authenticate credentials; return access and refresh tokens. |
| **Auth** | `POST` | `/api/v1/auth/refresh` | Public | Refresh expired access token using refresh token. |
| **Auth** | `POST` | `/api/v1/auth/logout` | Authenticated | Revoke current token `jti` in Redis blacklist. |
| **Auth** | `GET` | `/api/v1/auth/me` | Authenticated | Return profile, roles (`USER`, `ADMIN`), and permissions of current user. |
| **Admin** | `GET` | `/api/v1/admin/users` | `ADMIN` | List platform users with search, strict `USER`/`ADMIN` role filtering, and pagination. |
| **Admin** | `PATCH` | `/api/v1/admin/users/{user_id}` | `ADMIN` | Update target user's `USER`/`ADMIN` role assignment or active status (with self-lockout protection). |
| **Admin** | `GET` | `/api/v1/admin/roles` | `ADMIN` | Inspect active system roles (`USER`, `ADMIN`) and their assigned permissions. |
| **Admin** | `PUT` | `/api/v1/admin/roles/{role_name}/permissions` | `ADMIN` | Update permissions granted to `USER` or `ADMIN` (retaining `system:admin` on `ADMIN`). |
| **Admin** | `GET` | `/api/v1/admin/ai/config` | `ADMIN` | Inspect active startup-configured AI adaptive and monitoring policies. |
| **Courses** | `GET` | `/api/v1/courses` | Authenticated | List published courses with pagination (`page`, `page_size`). |
| **Courses** | `POST` | `/api/v1/courses` | `USER` / `ADMIN` | Create new course curriculum (sets caller as `creator_id`). |
| **Courses** | `GET` | `/api/v1/courses/{course_id}` | Authenticated | Fetch course syllabus and content. |
| **Courses** | `PATCH` | `/api/v1/courses/{course_id}` | Course Owner / `ADMIN` | Update owned course details or publication status. |
| **Courses** | `DELETE` | `/api/v1/courses/{course_id}` | Course Owner / `ADMIN` | Delete owned course and cascaded resources. |
| **Classes** | `GET` | `/api/v1/classes` | Authenticated | List open published classes available for enrollment. |
| **Classes** | `POST` | `/api/v1/courses/{course_id}/classes` | Course Owner / `ADMIN` | Create class cohort with invite code for an owned course. |
| **Classes** | `POST` | `/api/v1/classes/{class_id}/enrollments` | `USER` / `ADMIN` | Enroll learner into class (self via code or instructor/admin). |
| **Content** | `POST` | `/api/v1/courses/{course_id}/lessons` | Course Owner / `ADMIN` | Add lesson module to owned course syllabus. |
| **Content** | `POST` | `/api/v1/lessons/{lesson_id}/documents/upload` | Course Owner / `ADMIN` | Upload binary document asset with size and extension validation. |
| **Assessment**| `GET` | `/api/v1/questions/course/{course_id}` | Course Owner / `ADMIN` | Query question bank for an owned course. |
| **Assessment**| `POST` | `/api/v1/questions` | Course Owner / `ADMIN` | Author new question with answer options. |
| **Assessment**| `POST` | `/api/v1/assessments` | Course Owner / `ADMIN` | Create assessment configuration for owned course/class. |
| **Assessment**| `PATCH` | `/api/v1/assessments/{assessment_id}` | Course Owner / `ADMIN` | Update assessment configuration and publication status. |
| **Assessment**| `POST` | `/api/v1/assessments/{assessment_id}/attempts` | Enrolled `USER` / `ADMIN` | Start assessment attempt and freeze sanitized question snapshot. |
| **Assessment**| `POST` | `/api/v1/attempts/{attempt_id}/submit` | Attempt Owner | Submit completed attempt answers; triggers automated grading. |
| **Assessment**| `GET` | `/api/v1/attempts/{attempt_id}/result` | Attempt Owner / Instructor / `ADMIN` | Retrieve attempt scorecard and question review. |
| **Student** | `GET` | `/api/v1/student/dashboard` | `USER` / `ADMIN` | Enrolled courses, completed metrics, and recent learning activity. |
| **Student** | `GET` | `/api/v1/classes/enrollments/me` | `USER` / `ADMIN` | Enrolled classes for authenticated user. |
| **Student** | `GET` | `/api/v1/lessons/{lesson_id}` | Enrolled `USER` / Owner / `ADMIN` | Fetch lesson detail and media (verifies enrollment or course ownership). |
| **Student** | `POST` | `/api/v1/lessons/{lesson_id}/progress` | Enrolled `USER` / `ADMIN` | Record or toggle lesson completion status. |
| **Student** | `GET` | `/api/v1/student/history` | `USER` / `ADMIN` | Chronological learning and assessment event timeline. |
| **Analytics** | `GET` | `/api/v1/student/analytics` | `USER` / `ADMIN` | Performance metrics (Score, Accuracy, Response Time, Mastery). |
| **Analytics** | `GET` | `/api/v1/student/courses/{course_id}/analytics` | Enrolled `USER` / Instructor / `ADMIN` | Scoped course performance analytics. |
| **Adaptive** | `POST` | `/api/v1/adaptive/me/evaluate` | `USER` / `ADMIN` | Evaluate learner mastery, difficulty calibration, pacing. |
| **Adaptive** | `GET` | `/api/v1/adaptive/me/recommendations` | `USER` / `ADMIN` | Returns next-best lesson and targeted remediation exercises. |
| **Adaptive** | `GET` | `/api/v1/adaptive/me/topics/{topic_id}` | `USER` / `ADMIN` | Topic-level mastery percentage and adaptive status badge. |
| **Monitoring**| `POST` | `/api/v1/monitoring/sessions` | Attempt Owner / `ADMIN` | Register active exam monitoring session with camera status. |
| **Monitoring**| `GET` | `/api/v1/monitoring/sessions/{session_id}` | Session Owner / Instructor / `ADMIN` | Query session status, duration, telemetry counts. |
| **Monitoring**| `POST` | `/api/v1/monitoring/sessions/{session_id}/pause` | Session Owner | Pause active monitoring session cleanly. |
| **Monitoring**| `POST` | `/api/v1/monitoring/sessions/{session_id}/resume` | Session Owner | Resume paused monitoring session. |
| **Monitoring**| `POST` | `/api/v1/monitoring/sessions/{session_id}/stop` | Session Owner | Conclude monitoring session. |
| **Monitoring**| `POST` | `/api/v1/monitoring/sessions/{session_id}/signals` | Session Owner | Batch ingest telemetry signals. |
| **Monitoring**| `GET` | `/api/v1/monitoring/sessions/{session_id}/aggregate` | Session Owner / Instructor / `ADMIN` | Compute and retrieve session observational aggregate metrics. |
| **Monitoring**| `POST` | `/api/v1/monitoring/sessions/{session_id}/analyze` | Session Owner / Instructor / `ADMIN` | Trigger Gemini observational summary analysis. |
| **Monitoring**| `GET` | `/api/v1/monitoring/sessions/{session_id}/analyses` | Session Owner / Instructor / `ADMIN` | List Gemini observational analyses for session. |
| **Monitoring**| `GET` / `PUT` | `/api/v1/monitoring/config` | Authenticated / `ADMIN` (`PUT`) | Retrieve effective monitoring config or update global/class thresholds. |
| **Monitoring**| `POST` | `/api/v1/monitoring/retention/purge` | `ADMIN` | Purge expired non-active monitoring telemetry records. |
| **Monitoring**| `GET` | `/api/v1/monitoring/audit-logs` | `ADMIN` | List immutable monitoring access and governance audit logs. |
| **Monitoring**| `WS` | `/api/v1/monitoring/ws/{session_id}?token={jwt}` | Session Owner | Realtime WebSocket telemetry streaming (Pre-handshake auth). |
| **Teacher** | `GET` | `/api/v1/teacher/classes` | Class Instructor / `ADMIN` | List classes taught by current user (or all classes for `ADMIN`). |
| **Teacher** | `GET` | `/api/v1/teacher/classes/{class_id}/live` | Class Instructor / `ADMIN` | Real-time session telemetry monitor for class cohort. |
| **Teacher** | `GET` | `/api/v1/teacher/alerts` | Class Instructor / `ADMIN` | Filterable anomaly alert feed for owned classes. |
| **Teacher** | `POST` | `/api/v1/teacher/interventions` | Class Instructor / `ADMIN` | Dispatch guidance, remediation, or extensions. |
| **Teacher** | `GET` | `/api/v1/teacher/classes/{class_id}/analytics` | Class Instructor / `ADMIN` | Class cohort mastery heatmaps and performance metrics. |

---

## 7. ARCHITECTURE DECISION RECORDS (ADR)

### ADR-1: Standardized Python Dependency Management with `uv` and `pyproject.toml`
- **Status**: Accepted
- **Context**: Python dependency management historically suffered from fragmentation (`requirements.txt`, `pip`, `setup.py`, `poetry`, `pipenv`). AdaptiveLearn AI requires deterministic builds, reproducible CI/CD environments, fast resolution, and strict lockfile discipline across development, containerization, and production.
- **Decision**: Manage all project dependencies exclusively through `pyproject.toml` and `uv.lock` using `uv`. Prohibit `pip install`, `pip freeze`, and untracked global package installations.
- **Consequences**: Deterministic environments across developer machines and production containers. Single source of truth for dependencies and tool configurations (`ruff`, `mypy`, `pytest`).

### ADR-2: Modular Monolith Architecture
- **Status**: Accepted
- **Context**: Premature microservices introduce high operational overhead, distributed transaction complexity, and deployment friction.
- **Decision**: Adopt a modular monolith architecture with strict layer and domain boundaries (`core/`, `api/`, `schemas/`, `models/`, `services/`, `repositories/`, `infrastructure/`).
- **Consequences**: Rapid feature development with unified codebase maintenance and testability. Future microservice extraction without rewriting domain business logic.

### ADR-3: Centralized Typed Configuration via Pydantic Settings
- **Status**: Accepted
- **Context**: Environment configuration and secrets must be safe, validated, and externalized without hardcoded fallback credentials.
- **Decision**: Implement a typed `Settings` class powered by `pydantic-settings`. Enforce strict production validators that reject weak or default secrets on startup. Provide `.env.example` as a template and disallow committing `.env`.
- **Consequences**: Type-safe configuration access and fail-fast startup protection against insecure credentials.

### ADR-4: Request Correlation and Standardized API Error Envelope
- **Status**: Accepted
- **Context**: Clients require predictable error responses; operators require traceable logs without exposing internal system details or stack traces to clients.
- **Decision**:
  1. Implement `RequestCorrelationMiddleware` attaching `X-Request-ID` and `X-Process-Time`.
  2. Implement structured logging with a custom filter binding `request_id` to all records.
  3. Standardize error responses into a uniform JSON error envelope (`error.code`, `error.message`, `error.request_id`, `error.details`).
- **Consequences**: Immediate traceability of issues from client error reports to server logs; complete prevention of stack trace leakage in production.

### ADR-5: Asynchronous Database Access with SQLAlchemy 2.0 and Alembic
- **Status**: Accepted
- **Context**: High-throughput persistence requires connection pooling, ACID transactions, async interoperability with FastAPI, and automated version-controlled schema evolution.
- **Decision**: Adopt SQLAlchemy 2.0 with the `asyncpg` driver, standardized entity mixins (`UUIDPrimaryKeyMixin`, `TimestampMixin`), and Alembic migrations driven by centralized application settings. Request-scoped `AsyncSession` with guaranteed rollback on exception.
- **Consequences**: Non-blocking database I/O preventing event loop starvation. Reproducible schema evolution.

### ADR-6: Redis Caching and State Management with Graceful Degradation
- **Status**: Accepted
- **Context**: Caching and ephemeral realtime state require low-latency in-memory storage, but secondary dependency outages must never crash the platform.
- **Decision**: Integrate `redis.asyncio` with application connection pooling and high-level `RedisService`. Implement strict socket timeouts and graceful fallback: when Redis is unreachable, log structured warnings and return safe defaults (`None`, `False`, `0`). Reflect Redis status as `degraded` (HTTP 200) in `/ready` probes.
- **Consequences**: High-performance caching with resilient fallback mechanisms during cache interruptions.

### ADR-7: Pluggable Object Storage Abstraction
- **Status**: Accepted
- **Context**: Binary assets (lecture videos, notes, uploads) bloat relational databases and require different backends across environments (local filesystem for offline development; S3/MinIO for cloud deployment).
- **Decision**: Define an abstract `StorageService` interface (`upload`, `download`, `delete`, `exists`, `generate_access_url`, `health_check`). Implement `LocalStorageService` with strict path traversal protections (`..` rejection and root boundary resolution) and `S3StorageService` using Boto3 on worker threads. Factory selects backend via `STORAGE_BACKEND`.
- **Consequences**: Business logic is isolated from storage providers. Zero path traversal vulnerability risk. Frictionless local development.

---

## 8. ARCHITECTURAL INVARIANTS

1. **Single Source of Truth for Relational State**: PostgreSQL 16 is the sole authoritative store for user identity, academic records, course structures, and grades.
2. **Resilience to Secondary Failure**: If Redis or Object Storage becomes unavailable, core database queries and read paths continue to function with graceful degradation (ADR-6).
3. **Immutability of Historical Evaluations**: When an assessment is published or an attempt is submitted, the underlying questions and grading outcomes are frozen. Future modifications to master question banks never corrupt past exam records.
4. **Ephemerality of Containers**: Application and infrastructure containers are stateless and easily replaceable; all durable data resides in named Docker volumes (`postgres_data`, `redis_data`, `storage_data`).
5. **Observational Separation**: Monitoring signals are purely empirical observations. Automated cheating accusations, sanctions, or exam cancellations are technically forbidden.

---

## 9. CURRENT ARCHITECTURE VS. FUTURE SCALABILITY PATH

| Dimension | Current Architecture (`Implemented`) | Future Scalability Path (`Candidate / Future Option`) |
| :--- | :--- | :--- |
| **Application Runtime** | Single FastAPI async process with Uvicorn ASGI workers. | Horizontal application replicas behind a Reverse Proxy / Load Balancer (Nginx / Traefik). |
| **Database Topology** | Single PostgreSQL 16 instance with connection pooling (`asyncpg`). | PostgreSQL Primary-Replica topology with read-replica routing for analytics. |
| **Caching Layer** | Single Redis 7 instance with resilient fallback. | Redis Sentinel or Redis Cluster for high-availability cache topologies. |
| **Object Storage** | Local filesystem storage / direct S3 provider via Boto3. | Cloud CDN (CloudFront / Cloudflare) in front of S3 storage for video streaming. |
| **Background Processing** | In-process asyncio task execution. | Distributed task queue (ARQ / Celery) with dedicated worker processes. |
| **Target Scale** | Designed & tested for cohorts of 200–1,000 active students. | Horizontal scale to tens of thousands of concurrent users if required. |
