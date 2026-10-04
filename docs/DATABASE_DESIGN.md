# AdaptiveLearn AI — Database Design & Data Architecture

> **Document Type**: Relational Schema & Persistence Specification  
> **Status**: Living Architectural Standard  
> **Database Engine**: PostgreSQL 16 (Alpine) via AsyncPG Driver  
> **ORM & Migrations**: SQLAlchemy 2.0 (Async) + Alembic  
> **Reference**: [docs/architecture/ADR.md](file:///home/tandat/Desktop/Project/Adaptivelearn-AI/docs/architecture/ADR.md) (ADR-5)  

---

## 1. PERSISTENCE PARADIGM & GLOBAL STANDARDS

All relational entities in AdaptiveLearn AI inherit from standardized base mixins defined in `backend/app/db/base.py`:

1. **Primary Key Strategy**:
   - Every table uses a **UUID v4** primary key (`id: Mapped[uuid.UUID]`, server default `gen_random_uuid()`).
   - Completely eliminates auto-increment integer ID enumeration attacks and IDOR vulnerabilities.
2. **Timestamp Tracking**:
   - Standardized UTC timestamps with timezones (`created_at: Mapped[datetime]`, `updated_at: Mapped[datetime]`).
   - Server-side defaults ensure monotonic audit records.
3. **Naming Conventions**:
   - Table names are lowercased and pluralized (`users`, `courses`, `assessments`).
   - Foreign keys follow `<singular_parent>_id` pattern (e.g. `course_id`, `student_id`).
   - Constraints follow strict prefixes: `pk_*`, `fk_*`, `uq_*`, `ix_*`.

---

## 2. ENTITY RELATIONSHIP DIAGRAM (CORE DOMAINS)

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
```

---

## 3. DOMAIN SCHEMAS & ENTITY SPECIFICATIONS

### 3.1. Authentication & RBAC Domain (`backend/app/models/auth.py`)

#### `users` Table
- **Purpose**: Master account identity and credential storage.
- **Key Columns**:
  - `id`: `UUID` (PK)
  - `email`: `VARCHAR(255)` (Unique, Indexed, Case-Normalized)
  - `hashed_password`: `VARCHAR(255)` (Argon2id Hash)
  - `full_name`: `VARCHAR(255)`
  - `is_active`: `BOOLEAN` (Default: `True`)
  - `is_superuser`: `BOOLEAN` (Default: `False`)
- **Indexes**: `ix_users_email` (Unique)

#### `roles` & `permissions` Tables
- **Purpose**: Granular role-based authorization hierarchy.
- **Roles**: `admin`, `teacher`, `student`.
- **Permissions**: Resource actions (`course:read`, `course:write`, `assessment:grade`, etc.).
- **Junctions**: `user_roles` (Composite PK: `user_id`, `role_id`), `role_permissions` (Composite PK: `role_id`, `permission_id`).

---

### 3.2. Course & Learning Management Domain (`backend/app/models/course.py`)

#### `courses` Table
- **Purpose**: Top-level academic subject curriculum.
- **Key Columns**: `id`, `title`, `description`, `teacher_id` (FK -> `users.id`), `status` (`DRAFT`, `PUBLISHED`, `ARCHIVED`).
- **Indexes**: `ix_courses_teacher_id`, `ix_courses_status`.

#### `classes` Table
- **Purpose**: Cohort section or classroom of a course.
- **Key Columns**: `id`, `course_id` (FK -> `courses.id`), `name`, `code` (Unique invite token), `status` (`ACTIVE`, `INACTIVE`).
- **Indexes**: `ix_classes_code` (Unique), `ix_classes_course_id`.

#### `enrollments` Table
- **Purpose**: Student membership within a class.
- **Key Columns**: `id`, `student_id` (FK -> `users.id`), `class_id` (FK -> `classes.id`), `status` (`ACTIVE`, `COMPLETED`, `DROPPED`).
- **Constraints**: `uq_enrollments_student_class` (Unique composite: prevents duplicate enrollment).

#### `lessons`, `videos`, `documents` Tables
- **Purpose**: Educational content hierarchy.
- **Key Columns**:
  - `lessons`: `id`, `course_id` (FK), `title`, `order_index`, `status`.
  - `videos`: `id`, `lesson_id` (FK), `title`, `storage_path`, `duration_seconds`.
  - `documents`: `id`, `lesson_id` (FK), `title`, `storage_path`, `file_size_bytes`.

#### `lesson_progress` Table
- **Purpose**: Tracks student completion of individual lessons.
- **Key Columns**: `id`, `student_id` (FK -> `users.id`), `lesson_id` (FK -> `lessons.id`), `is_completed` (`BOOLEAN`), `progress_percent` (`FLOAT`), `completed_at` (`TIMESTAMPTZ`).
- **Constraints**: `uq_lesson_progress_student_lesson` (Unique composite: idempotent progress tracking).

---

### 3.3. Assessment System Domain (`backend/app/models/assessment.py`)

#### `questions` & `question_options` Tables
- **Purpose**: Authoritative question repository.
- **Key Columns**:
  - `questions`: `id`, `prompt`, `question_type` (`SINGLE_CHOICE`, `MULTIPLE_CHOICE`, `TRUE_FALSE`), `difficulty` (`EASY`, `MEDIUM`, `HARD`), `topic_id`, `points`.
  - `question_options`: `id`, `question_id` (FK), `option_text`, `is_correct`, `order_index`.

#### `assessments` & `assessment_questions` Tables
- **Purpose**: Exam definition and frozen question snapshots.
- **Immutability Invariant**: `assessment_questions` stores frozen snapshot JSON copies of questions at the moment of assessment publication so future question bank edits do not alter active exam history.

#### `assessment_attempts` & `attempt_answers` Tables
- **Purpose**: Student exam attempt runtime lifecycle.
- **Key Columns**:
  - `assessment_attempts`: `id`, `assessment_id` (FK), `student_id` (FK), `status` (`IN_PROGRESS`, `SUBMITTED`, `COMPLETED`, `EXPIRED`), `started_at`, `submitted_at`.
  - `attempt_answers`: `id`, `attempt_id` (FK), `question_id`, `selected_option_ids` (`JSONB`), `response_time_seconds`.

#### `assessment_results` Table
- **Purpose**: Official graded evaluation summary.
- **Key Columns**: `id`, `attempt_id` (FK, Unique), `total_score`, `max_score`, `accuracy_percent`, `passed` (`BOOLEAN`), `evaluated_at`.

---

### 3.4. Observational Monitoring Domain (`Planned`)

#### `monitoring_sessions` Table (`Planned`)
- **Purpose**: Links exam attempts with camera and browser telemetry sessions.
- **Key Columns**: `id`, `attempt_id` (FK -> `assessment_attempts.id`), `student_id` (FK -> `users.id`), `camera_enabled`, `session_start`, `session_end`.

#### `observation_signals` Table (`Planned`)
- **Purpose**: Records granular telemetry signals.
- **Key Columns**: `id`, `session_id` (FK), `signal_type` (`FACE_ABSENT`, `ATTENTION_DIVERTED`, `MULTIPLE_PERSONS`, `TAB_SWITCHED`), `confidence_score` (`FLOAT`), `duration_seconds`, `timestamp`.
- **Policy Invariant**: Observational telemetry only; no disciplinary or cheating conclusion fields.

---

## 4. DATABASE INTEGRITY & PERFORMANCE POLICIES

### 4.1. Prevention of N+1 Queries
Every repository loading entities with parent-child relationships must use SQLAlchemy 2.0 `selectinload`:
```python
# Mandated Repository Pattern
stmt = (
    select(Course)
    .where(Course.id == course_id)
    .options(selectinload(Course.lessons).selectinload(Lesson.videos))
)
```
Lazy loading in async contexts triggers `MissingGreenlet` errors or sequential N+1 query storms.

### 4.2. Transaction Boundaries
- All database mutations must occur within request-scoped transactions managed by `get_db_session()`.
- Unhandled exceptions automatically trigger transaction `rollback()` before session disposal.
- Successful executions commit at the end of the request boundary.

### 4.3. Indexing Strategy
- Foreign keys (`*_id`) are indexed to support rapid relational joins.
- Natural search keys (`classes.code`, `users.email`) enforce `UNIQUE` constraints with B-Tree indexes.
- Multi-column composite indexes are applied to high-frequency query filters:
  - `(student_id, class_id)` on `enrollments`
  - `(student_id, lesson_id)` on `lesson_progress`
  - `(assessment_id, student_id)` on `assessment_attempts`

### 4.4. Migration Strategy (Alembic)
1. Migrations are stored in `backend/app/db/migrations/versions/`.
2. Existing migrations (`0001` through `0005`) are immutable baseline records.
3. Every schema alteration requires a new migration created via `alembic revision --autogenerate` and verified using:
   ```bash
   uv run alembic upgrade head
   uv run alembic check
   ```
