# AdaptiveLearn AI — System Architecture

> **Document Type**: Technical Architecture Specification  
> **Status**: Living Architectural Standard  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Reference**: [docs/architecture/ADR.md](file:///home/tandat/Desktop/Project/Adaptivelearn-AI/docs/architecture/ADR.md)  

---

## 1. SYSTEM CONTEXT & ARCHITECTURAL PARADIGM

AdaptiveLearn AI is architected as an **async-first Modular Monolith** (ADR-2). This design provides a unified, cohesive codebase with strict logical boundaries between domains, high internal cohesion, low external coupling, and exceptional execution performance without the operational friction, network overhead, and distributed transaction complexity of premature microservices.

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
            MonitorCtrl["Monitoring Endpoints (Planned)"]
        end

        subgraph Domain Services
            AuthSvc["Security & JWT Service"]
            CourseSvc["Course & Content Service"]
            GradingSvc["Grading Service"]
            AdaptiveSvc["Adaptive Learning Engine"]
            MonitorSvc["Monitoring Signal Engine (Planned)"]
        end

        subgraph Data Access Layer
            CourseRepo["Course Repository"]
            AssessRepo["Assessment Repository"]
            AdaptiveRepo["Student Activity Queries"]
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
    MonitorCtrl -.-> MonitorSvc

    CourseSvc --> CourseRepo
    GradingSvc --> AssessRepo
    AdaptiveSvc --> AdaptiveRepo

    AuthSvc --> RedisPool
    CourseSvc --> Storage
    CourseRepo & AssessRepo & AdaptiveRepo --> PostgreSQL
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
   - Manages HTTP protocol details, status codes, query/path parameters, request validation via Pydantic schemas, and response serialization.
   - Strictly contains **no business logic**. All operations delegate directly to Domain Services.
2. **Domain Services Layer (`backend/app/services/`)**:
   - Contains pure business logic, calculations, workflow orchestrations, permission validations, and business invariants.
   - Completely decoupled from HTTP frameworks (FastAPI/Starlette) to permit reuse in background tasks, CLI utilities, or automated tests.
3. **Data Access Repositories (`backend/app/repositories/`)**:
   - Encapsulates database queries, aggregations, and ORM abstractions using SQLAlchemy 2.0.
   - Enforces query performance optimization, index utilization, and `selectinload` eager loading to prevent N+1 query traps.
4. **Infrastructure Layer (`backend/app/infrastructure/` & `backend/app/db/`)**:
   - Adapters for secondary services: PostgreSQL database connection pool (`session.py`), Redis connection pool (`redis.py`), and Object Storage providers (`storage/`).
   - Implements strict health checks and graceful degradation (ADR-6, ADR-7).
5. **Cross-Cutting Core (`backend/app/core/`)**:
   - Centralized typed configuration (`config.py`), security primitives (`security.py`), error handling and exception shields (`errors.py`), structured logging (`logging.py`), and middleware (`middleware.py`).

---

## 3. SUBSYSTEM COMPONENTS & RUNTIME TOPOLOGY

| Subsystem | Technology Stack | Architectural Responsibility |
| :--- | :--- | :--- |
| **Frontend Web App** | React 19, TypeScript, Vite 8, TanStack Router, TanStack Query, TailwindCSS v4 | Single Page Application (SPA) offering responsive student dashboard, lesson player, assessment runner, and analytics visualizations. |
| **Backend API Gateway** | Python 3.12, FastAPI, Uvicorn, Pydantic V2 | Asynchronous ASGI REST server orchestrating domain workflows, input validation, request correlation, and security barriers. |
| **Relational Database** | PostgreSQL 16 (Alpine), SQLAlchemy 2.0, AsyncPG | ACID relational persistence for users, RBAC roles, courses, classes, lessons, question banks, assessments, and learning logs. |
| **Schema Migrations** | Alembic | Version-controlled, async-compatible database schema migrations with automated upgrade/downgrade scripts. |
| **Cache & Ephemeral State** | Redis 7 (Alpine), `redis.asyncio` | High-throughput caching for JWT revocation blacklists, rate limits, ephemeral assessment state, and temporary pub/sub channels. |
| **Object Storage** | `LocalStorageService` / `S3StorageService` (Boto3 via threadpool) | Pluggable binary storage for lecture videos, lesson documents, student uploads, and media attachments with strict path traversal boundaries. |
| **Background Processing** | In-process asyncio tasks (`Current`); ARQ / Celery (`Planned`) | Asynchronous processing of heavy background workloads (video encoding, export reports, telemetry aggregation). |
| **Observational Telemetry** | WebSockets / Server-Sent Events (`Planned`) | Low-latency stream ingestion of exam session monitoring signals from client browsers to the server. |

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

### 4.5. Observational Monitoring Telemetry Flow (`Planned`)
```mermaid
sequenceDiagram
    participant Browser as Student Web Browser
    participant Gateway as WebSocket / SSE Gateway
    participant Stream as Ingestion Worker
    participant Redis as Redis Pub/Sub
    participant TeacherUI as Teacher Realtime Monitor
    
    Browser->>Gateway: Connects to /monitoring/session/{attempt_id}
    loop Every 1-2 Seconds during Exam
        Browser->>Browser: Evaluates client-side facial/presence signals
        Browser->>Gateway: Transmits telemetry packet { signal: "ATTENTION_DIVERTED", confidence: 0.85 }
        Gateway->>Stream: Pushes to ingestion queue
        Stream->>Redis: Publishes signal event to class channel
        Redis->>TeacherUI: Live alert stream displays anomaly marker
    end
    Note over Stream, TeacherUI: Signals recorded for human review; no auto-cheating verdict
```

---

## 5. ARCHITECTURAL INVARIANTS & POLICIES

1. **Single Source of Truth for Relational State**: PostgreSQL 16 is the sole authoritative store for user identity, academic records, course structures, and grades.
2. **Resilience to Secondary Failure**: If Redis or Object Storage becomes unavailable, core database queries and read paths continue to function with graceful degradation (ADR-6).
3. **Immutability of Historical Evaluations**: When an assessment is published or an attempt is submitted, the underlying questions and grading outcomes are frozen. Future modifications to master question banks never corrupt past exam records.
4. **Ephemerality of Containers**: Application and infrastructure containers are stateless and easily replaceable; all durable data resides in named Docker volumes (`postgres_data`, `redis_data`, `storage_data`).
