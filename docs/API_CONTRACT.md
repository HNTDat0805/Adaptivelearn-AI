# AdaptiveLearn AI — API Contract & Endpoint Specification

> **Document Type**: Authoritative REST API Contract  
> **Status**: Living Standard  
> **Base URL Path**: `/api/v1`  
> **Interactive Documentation**: Swagger UI at `/docs`, ReDoc at `/redoc`, OpenAPI schema at `/api/v1/openapi.json`  
> **Reference**: [docs/architecture/ADR.md](file:///home/tandat/Desktop/Project/Adaptivelearn-AI/docs/architecture/ADR.md) (ADR-4)  

---

## 1. GLOBAL API CONVENTIONS

### 1.1. Protocol & Transport
- **Protocol**: HTTP/1.1 and HTTP/2 over TLS.
- **Content Type**: `application/json` (except binary upload endpoints which accept `multipart/form-data`).
- **Date-Time Format**: ISO-8601 strings in UTC (`YYYY-MM-DDTHH:MM:SS.mmmmmmZ`).
- **Identifiers**: Canonical UUID v4 strings (e.g. `550e8400-e29b-41d4-a716-446655440000`).

### 1.2. Request Correlation & Observability Headers
Every request is intercepted by `RequestCorrelationMiddleware`:
- `X-Request-ID`: Client-provided or server-generated UUID v4 used to trace the async execution across all logs.
- `X-Process-Time`: Server response header indicating backend processing latency in seconds (e.g. `0.00412`).

### 1.3. Standard Error Envelope
All error responses (HTTP 4xx and 5xx) strictly follow the standardized JSON error envelope:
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

### 1.4. Standard HTTP Status Codes
- `200 OK`: Successful read or idempotent update.
- `201 Created`: Resource successfully created.
- `204 No Content`: Resource successfully deleted.
- `400 Bad Request`: Validation error or invalid request payload.
- `401 Unauthorized`: Missing, expired, or invalid authentication credentials.
- `403 Forbidden`: Authenticated user lacks necessary RBAC roles or permissions.
- `404 Not Found`: Target resource does not exist.
- `409 Conflict`: Uniqueness constraint violation (e.g. duplicate email or class enrollment).
- `422 Unprocessable Entity`: Schema format validation failure (Pydantic).
- `500 Internal Server Error`: Unhandled server exception (stack trace shielded).
- `503 Service Unavailable`: Core infrastructure (Database) unreachable.

---

## 2. AUTHENTICATION & RBAC CONTRACT

Clients authenticate by transmitting an HS256 JWT Bearer token in the `Authorization` header:
```text
Authorization: Bearer <access_token>
```

### Role Access Hierarchy
- `ADMIN`: Global system administration, user management, audit review.
- `TEACHER`: Authors courses, creates question banks, manages classes, grades assessments, reviews class telemetry.
- `STUDENT`: Enrolls in classes, consumes lesson materials, takes assessments, views personal progress and analytics.

---

## 3. DOMAIN API ENDPOINT CATALOG

### 3.1. System & Health Probes (`Current`)
| Method | Endpoint | Access | Purpose |
| :--- | :--- | :---: | :--- |
| `GET` | `/health` | Public | Liveness probe returning basic environment status. |
| `GET` | `/ready` | Public | Readiness probe checking PostgreSQL and Redis connectivity. |
| `GET` | `/api/v1/` | Public | API discovery and platform versioning metadata. |

---

### 3.2. Authentication & Identity (`Current`)
| Method | Endpoint | Access | Request / Response Contract |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/v1/auth/register` | Public | Body: `{ email, password, full_name }` -> Returns created `UserResponse`. |
| `POST` | `/api/v1/auth/login` | Public | Body: `OAuth2PasswordRequestForm` or JSON `{ username, password }` -> Returns `{ access_token, refresh_token, token_type }`. |
| `POST` | `/api/v1/auth/refresh` | Public | Body: `{ refresh_token }` -> Returns refreshed tokens. |
| `POST` | `/api/v1/auth/logout` | Authenticated | Revokes current token `jti` in Redis blacklist. |
| `GET` | `/api/v1/auth/me` | Authenticated | Returns current authenticated user profile, roles, and permissions. |

---

### 3.3. Course & Class Management (`Current`)
| Method | Endpoint | Access | Purpose |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/courses` | Authenticated | List published courses with pagination (`limit`, `offset`). |
| `POST` | `/api/v1/courses` | Teacher/Admin | Create a new curriculum course. |
| `GET` | `/api/v1/courses/{id}` | Authenticated | Fetch course syllabus, lessons, and metadata. |
| `PUT` | `/api/v1/courses/{id}` | Teacher/Admin | Update course details (Teacher must own course). |
| `POST` | `/api/v1/classes` | Teacher/Admin | Create class section with unique invite token code. |
| `POST` | `/api/v1/classes/{id}/enroll` | Student | Enroll current student into class via code. |
| `POST` | `/api/v1/lessons` | Teacher/Admin | Create new lesson within course hierarchy. |
| `POST` | `/api/v1/content/upload` | Teacher/Admin | Stream binary upload (Video/Document) to storage provider. |

---

### 3.4. Assessment System (`Current`)
| Method | Endpoint | Access | Purpose |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/questions` | Teacher/Admin | Query question bank with topic filters. |
| `POST` | `/api/v1/questions` | Teacher/Admin | Create single/multi-choice or true/false question. |
| `POST` | `/api/v1/assessments` | Teacher/Admin | Create assessment and attach questions from bank. |
| `POST` | `/api/v1/assessments/{id}/publish` | Teacher/Admin | Publishes exam and freezes immutable question snapshots. |
| `POST` | `/api/v1/assessments/{id}/launch` | Student | Initiates attempt, starts countdown, returns questions. |
| `POST` | `/api/v1/attempts/{id}/answers` | Student | Records student answer options (idempotent upsert). |
| `POST` | `/api/v1/attempts/{id}/submit` | Student | Finalizes attempt, triggers automated grading, yields scorecard. |
| `GET` | `/api/v1/attempts/{id}/result` | Student/Teacher | Retrieves final score, accuracy %, and question review. |

---

### 3.5. Student Experience & Analytics (`Current`)
| Method | Endpoint | Access | Purpose |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/student/dashboard` | Student | Summary stats, active enrollments, recent lessons, upcoming exams. |
| `GET` | `/api/v1/student/enrollments` | Student | List enrolled classes with overall completion progress. |
| `GET` | `/api/v1/student/courses/{cid}/lessons/{lid}` | Student | Fetch lesson content (verifies active class enrollment). |
| `POST` | `/api/v1/student/lessons/{id}/progress` | Student | Body: `{ is_completed: true, progress_percent: 100 }`. |
| `GET` | `/api/v1/student/history` | Student | Chronological timeline of learning activities & exam attempts. |
| `GET` | `/api/v1/student/analytics` | Student | Overall Score, Accuracy, Response Time, Mastery radar, Engagement trends. |
| `GET` | `/api/v1/student/analytics/{course_id}` | Student | Scoped analytics for a single enrolled course. |

---

### 3.6. AI Adaptive Learning Engine (`Current`)
| Method | Endpoint | Access | Purpose |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/v1/adaptive/evaluate` | Student | Evaluates mastery state, difficulty calibration, and pacing. |
| `GET` | `/api/v1/adaptive/recommendations` | Student | Returns next-best lesson and targeted remediation exercises. |
| `GET` | `/api/v1/adaptive/topics/{id}/status` | Student | Returns topic-level mastery percentage and status badge. |

---

### 3.7. Observational Monitoring Telemetry (`Planned`)
| Method | Endpoint | Access | Purpose |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/v1/monitoring/sessions` | Student | Registers active exam monitoring session with camera status. |
| `POST` | `/api/v1/monitoring/signals` | Student | Transmits telemetry signal packet (`FACE_ABSENT`, `ATTENTION_DIVERTED`). |
| `WS` | `/api/v1/monitoring/stream/{attempt_id}` | Student | WebSocket connection for continuous telemetry ingestion. |

---

### 3.8. Teacher Intelligence & Alerts (`Planned`)
| Method | Endpoint | Access | Purpose |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/teacher/classes/{id}/live` | Teacher | Live telemetry dashboard of students currently taking an assessment. |
| `GET` | `/api/v1/teacher/alerts` | Teacher | Filterable anomaly alert stream for assigned classes. |
| `POST` | `/api/v1/teacher/interventions` | Teacher | Dispatch academic guidance, assign remediation, or extend time. |
| `GET` | `/api/v1/teacher/classes/{id}/analytics` | Teacher | Class-level cohort mastery heatmaps and question bottleneck analysis. |
