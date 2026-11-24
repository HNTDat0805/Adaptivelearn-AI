# AdaptiveLearn AI — Operations & Reliability Runbook

> **Document Type**: Authoritative Operations, Reliability & Performance Runbook  
> **Status**: Living Operational Standard  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Reference**: [ARCHITECTURE.md](../architecture/ARCHITECTURE.md) (ADR-4, ADR-6)  

---

## 1. OBSERVABILITY, HEALTH PROBES & LOGGING

### 1.1. Health Probes
The platform exposes two distinct operational probes:
- **Liveness Probe (`GET /health`)**:
  - Validates that the Python async event loop, ASGI application, and Uvicorn workers are responsive.
  - Returns `200 OK` (`{"status": "healthy"}`). Used by container orchestrators to trigger process restart if unresponsive.
- **Readiness Probe (`GET /ready`)**:
  - Actively probes connectivity to backing infrastructure dependencies (PostgreSQL and Redis).
  - Both healthy: Returns `200 OK` (`{"status": "ready", "components": {"database": "healthy", "redis": "healthy"}}`).
  - Database healthy + Redis down: Returns `200 OK` (`{"status": "degraded", ...}`). The platform operates in degraded mode (ADR-6).
  - Database unreachable: Returns `503 Service Unavailable` (`{"status": "unhealthy", ...}`). Incoming traffic is halted.

### 1.2. Structured Logging, Request Correlation & Redaction
- All log records pass through a structured filter binding `request_id` (`req:<uuid>`).
- Client requests pass through `RequestCorrelationMiddleware`, which assigns or validates `X-Request-ID` and measures processing latency via `X-Process-Time`.
- **Slow Request Tracing**: Any request exceeding `SLOW_REQUEST_THRESHOLD_SECONDS` (default: 1.0s) triggers an operational `WARNING` log with the duration and path to immediately flag latency regressions.
- **Sensitive Data Masking**: All standard console and file log outputs pass through `SensitiveDataFilter`, which redacts passwords, Bearer tokens, authorization headers, and JWT strings with `[REDACTED]` and `[REDACTED_JWT]`.
- Internal stack traces are shielded from clients and logged internally with full context for operational triage.

### 1.3. Production Security & Payload Envelopes
- **Security Headers Middleware**: Injects `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `X-XSS-Protection: 0`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(self), microphone=(), geolocation=()`, and HSTS headers.
- **Request Size Limiting**: Enforces `MAX_REQUEST_BODY_SIZE_BYTES` (default 10MB) across standard endpoints with HTTP 413 `PAYLOAD_TOO_LARGE` envelopes, while exempting dedicated document upload streaming routes.

---

## 2. FAULT TOLERANCE & GRACEFUL DEGRADATION

AdaptiveLearn AI enforces graceful degradation across secondary dependencies so outages never trigger total application failure.

| Dependency | Outage Scenario | System Behavior | Recovery Action |
| :--- | :--- | :--- | :--- |
| **Redis Cache** | Process crash, network partition, or OOM. | App remains online. Cache reads return safe defaults (`None`, `False`, `0`); session blacklist lookups fail open with logged warnings; `/ready` returns `degraded` (HTTP 200). | Restart Redis container; app reconnects automatically via connection pool. |
| **Object Storage (S3)** | Network timeout or provider outage. | Assessment attempts and syllabus navigation continue normally; video/document streaming returns service unavailable; errors logged with correlation ID. | Automatic retry via client or switch to local storage provider in staging. |
| **Telemetry Ingestion** | High network latency during exam session. | Client buffers telemetry packets locally; assessment timer and answer submission are unimpeded. | Client flushes buffered telemetry when connection resumes. |
| **Gemini Attention Analyzer** | External API timeout, quota error, or open circuit. | Deterministic `EventAggregationService` still computes and stores session attention aggregates; assessment workflows remain unblocked. | Inspect `gemini_analyses` status/logs and verify `GEMINI_API_KEY` & circuit breaker cooldown. |

---

## 3. DATABASE OPERATIONS: BACKUP & RECOVERY

### 3.1. Core Principle: Replication != Backup
> [!IMPORTANT]
> **Replication is not a Backup**:
> Database replication protects against physical hardware failure, but **replicates human errors, accidental deletions, and corrupted data instantly** to all replicas.
> A resilient operational posture requires isolated, immutable, point-in-time snapshot archives stored independently of the active database instance.

### 3.2. Backup Strategy & Procedure
1. **Logical Backups (Point-in-Time Snapshots)**:
   Executed via automated cron or scheduled job:
   ```bash
   # Automated logical backup of PostgreSQL container using custom compressed format
   docker compose exec -T postgres pg_dump -U postgres -d adaptivelearn -F c -b -v -f /tmp/backup_$(date +%Y%m%d_%H%M%S).dump
   docker compose cp postgres:/tmp/backup_*.dump ./backups/
   ```
2. **Physical / WAL Archiving (`Candidate / Future Option`)**:
   Continuous WAL streaming (e.g. `pgBackRest` or managed cloud RDS automated snapshots) for production deployments when continuous point-in-time recovery is required.

### 3.3. Backup Retention Framework
- **Daily Snapshots**: Retained for 7 days.
- **Weekly Snapshots**: Retained for 4 weeks.
- **Monthly Snapshots**: Retained for 12 months.
- **Storage Boundary**: Encrypted object storage bucket with lifecycle expiration rules.

### 3.4. Restore Verification Procedure
A backup that has never been restored is an unverified assumption. Verify backups regularly in an isolated target:
```bash
# 1. Create an isolated target database in postgres
docker compose exec -T postgres createdb -U postgres adaptivelearn_test_restore

# 2. Execute restoration into the target database
docker compose exec -T postgres pg_restore -U postgres -d adaptivelearn_test_restore /tmp/backup_name.dump

# 3. Validate row counts and table integrity
docker compose exec -T postgres psql -U postgres -d adaptivelearn_test_restore -c "SELECT count(*) FROM users;"
docker compose exec -T postgres psql -U postgres -d adaptivelearn_test_restore -c "SELECT count(*) FROM courses;"

# 4. Clean up test database
docker compose exec -T postgres dropdb -U postgres adaptivelearn_test_restore
```

### 3.5. Recovery Objectives Framework
- **RPO (Recovery Point Objective)**: Target framework: $\le 24$ hours for daily logical backups; $\le 15$ minutes if WAL streaming is enabled in production.
- **RTO (Recovery Time Objective)**: Target framework: $\le 2$ hours to provision target instance and complete logical restore.

---

## 4. PERFORMANCE & SCALABILITY DISCIPLINES

### 4.1. Core Performance Disciplines
1. **Avoid N+1 Queries**: Repositories must utilize SQLAlchemy 2.0 `selectinload` for related child collections (e.g., Course with Lessons, Assessment with Questions) to load relational trees in a single round-trip.
2. **Asynchronous Non-Blocking I/O**: All database transactions and Redis operations use async drivers (`asyncpg`, `redis.asyncio`).
3. **Database Indexing**: Enforce B-Tree indexes on all foreign keys (`*_id`), unique keys (`classes.code`, `users.email`), and high-frequency composite query filters (`(student_id, class_id)`, `(student_id, lesson_id)`).
4. **Mandatory Pagination**: All list endpoints (`/courses`, `/questions`, `/student/history`) mandate `limit` (max 100) and `offset` query parameters.
5. **Payload Minimization**: Pydantic response models serialize only required client fields, omitting internal password hashes and sensitive operational metadata.
6. **Resilient Caching**: Cache expensive computations (course syllabi, topic catalogs) in Redis with explicit TTLs and graceful fallback (ADR-6).
7. **Latency Tracing**: Requests output `X-Process-Time` to trace execution bottlenecks.

### 4.2. Example Latency Benchmarks (Internal Targets)
> [!NOTE]
> The following figures represent internal developer targets for local/staging benchmarking, not legally binding production SLAs:
> - Read Endpoints (`GET /api/v1/courses`, `/student/dashboard`): Target: $\text{p95} < 150\text{ms}$.
> - Assessment Submission (`POST /api/v1/attempts/{id}/submit`): Target: $\text{p95} < 400\text{ms}$ (including automated grading).
> - Monitoring Telemetry Ingestion (`POST /api/v1/monitoring/sessions/{id}/signals`): Target: $\text{p95} < 50\text{ms}$.

### 4.3. Realistic Capacity & Scalability Path
- **Current Architecture**: Single containerized FastAPI application with Uvicorn ASGI workers, single PostgreSQL 16 database with connection pooling, and single Redis 7 instance. Designed and verified for cohorts of **200–1,000 active students**.
- **Future Scalability Path (`Candidate / Future Option`)**:
  - Horizontal application scaling: Multiple Uvicorn replicas behind an Nginx or Traefik reverse proxy.
  - Database scaling: Read-replica routing for student analytics queries.
  - Storage scaling: CDN edge distribution for video streaming assets.
  - Task queue scaling: Dedicated worker processes (ARQ / Celery) for background processing.

---

## 5. INCIDENT RESPONSE WORKFLOW

```text
Alert / Failure Detected
        ↓
1. Inspect /health and /ready endpoints
        ↓
2. Query structured logs filtered by req:<request_id>
        ↓
3. Check PostgreSQL connection pool and disk space
        ↓
4. If Redis down: verify graceful degradation, restart Redis
        ↓
5. If Database corrupt: initiate verified restore procedure from snapshot
```

---

## 6. DATA RETENTION & PRIVACY GOVERNANCE

AdaptiveLearn AI enforces explicit data retention windows governed via environment configuration:

| Data Domain | Configuration Setting | Default Retention | Operational Description |
| :--- | :--- | :--- | :--- |
| **Exam Monitoring & Telemetry** | `MONITORING_RETENTION_DAYS` | 90 days | Attention, gaze, and webcam absence telemetry signals. Archived / purged after retention window. |
| **Learning Analytics** | `DATA_RETENTION_ANALYTICS_DAYS` | 180 days | High-volume granular student interaction and activity logs. |
| **Student Profiles & Records** | `DATA_RETENTION_STUDENT_DATA_DAYS` | 365 days | Academic records, grades, and enrollments. |
| **Security Audit Logs** | `DATA_RETENTION_AUDIT_LOGS_DAYS` | 730 days (2 yrs) | Authentication events, RBAC modifications, and security-relevant administrative actions. |

> [!IMPORTANT]
> **Ethical AI & Signal Integrity**:
> Monitoring telemetry signals (`FACE_ABSENT`, `GAZE_AWAY`, `AUDIO_ANOMALY`) are purely observational inputs intended for teacher review and intervention. The platform **never generates automatic cheating verdicts**.

