# AdaptiveLearn AI — Deployment & Operations Runbook

> **Document Type**: Operational Infrastructure & Deployment Runbook  
> **Status**: Living Operational Standard  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Reference**: [docs/architecture/ADR.md](file:///home/tandat/Desktop/Project/Adaptivelearn-AI/docs/architecture/ADR.md)  

---

## 1. LOCAL DEVELOPMENT RUNBOOK

### 1.1. Prerequisites
- **Python**: Version `3.12+`
- **uv**: Fast Python package manager (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- **Bun**: Fast JavaScript runtime & package manager for frontend (`curl -fsSL https://bun.sh/install | bash`)
- **Docker & Docker Compose**: For containerized database, cache, and full-stack runtime.

### 1.2. Rapid Local Setup (Host-Native Development)
```bash
# 1. Clone repository
git clone https://github.com/HNTDat0805/Adaptivelearn-AI.git
cd Adaptivelearn-AI

# 2. Setup environment variables
cp .env.example .env

# 3. Synchronize Python virtual environment
uv sync

# 4. Start local infrastructure services in background
docker compose up -d postgres redis

# 5. Apply database migrations
uv run alembic upgrade head

# 6. Seed initial superuser (admin@gmail.com / 12345678)
uv run python -m backend.app.initial_data

# 7. Start backend API server
uv run uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000

# 8. Start frontend development server (in another terminal)
cd frontend
bun install
bun run dev
```

---

## 2. DOCKER & CONTAINERIZED ORCHESTRATION

AdaptiveLearn AI provides a complete multi-container development and production orchestration stack via [docker-compose.yml](file:///home/tandat/Desktop/Project/Adaptivelearn-AI/docker-compose.yml).

### 2.1. Container Architecture & Topology

```mermaid
graph TD
    subgraph Host Network
        Port5173["${FRONTEND_PORT:-5173}"]
        Port8000["${BACKEND_PORT:-8000}"]
        Port5432["${POSTGRES_PORT:-5432}"]
        Port6379["${REDIS_PORT:-6379}"]
    end

    subgraph Docker Bridge Network: adaptivelearn_network
        FrontendCont["adaptivelearn-frontend (Bun 1-alpine + Vite)"]
        BackendCont["adaptivelearn-backend (Python 3.12 + non-root appuser)"]
        PostgresCont["adaptivelearn-postgres (Postgres 16-alpine)"]
        RedisCont["adaptivelearn-redis (Redis 7-alpine)"]
    end

    subgraph Persistent Docker Volumes
        VolPostgres[("adaptivelearn_postgres_data")]
        VolRedis[("adaptivelearn_redis_data")]
        VolStorage[("adaptivelearn_storage_data")]
    end

    Port5173 --> FrontendCont
    Port8000 --> BackendCont
    Port5432 --> PostgresCont
    Port6379 --> RedisCont

    FrontendCont -->|VITE_API_URL| BackendCont
    BackendCont -->|postgres:5432| PostgresCont
    BackendCont -->|redis:6379| RedisCont

    PostgresCont --> VolPostgres
    RedisCont --> VolRedis
    BackendCont --> VolStorage
```

### 2.2. Service Specifications

| Service | Image / Build Context | Key Environment Settings | Volume Mounts | Health Check |
| :--- | :--- | :--- | :--- | :--- |
| **`postgres`** | `postgres:16-alpine` | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `postgres_data:/var/lib/postgresql/data` | `pg_isready -U postgres -d adaptivelearn` (10s interval) |
| **`redis`** | `redis:7-alpine` | Default Redis config | `redis_data:/data` | `redis-cli ping` (10s interval) |
| **`backend`** | `docker/Dockerfile` (Multi-stage) | `env_file: .env`, `HOST=0.0.0.0`, `PORT=8000` | `storage_data:/app/storage_data` | HTTP probe on `/health` (15s interval) |
| **`frontend`** | `frontend/Dockerfile` (`oven/bun:1-alpine`) | `VITE_API_URL`, `VITE_PORT=5173` | `./frontend:/app`, `/app/node_modules` | HTTP probe on `/` (30s interval) |

### 2.3. Container Bootstrapping & Automated Migrations
The backend container runs through [docker/entrypoint.sh](file:///home/tandat/Desktop/Project/Adaptivelearn-AI/docker/entrypoint.sh):
1. Waits for PostgreSQL to become healthy (`condition: service_healthy`).
2. Automatically executes `alembic upgrade head`.
3. Automatically executes `python -m backend.app.initial_data` to ensure initial superuser exists.
4. Starts Uvicorn ASGI workers under non-root system user `appuser:10001`.

### 2.4. Zero-Collision Host Port Overrides
If host ports 5432, 8000, or 5173 are already bound on the host machine (e.g. by a local PostgreSQL installation):
- **Never uninstall or kill host services**.
- Simply modify `.env`:
  ```dotenv
  POSTGRES_PORT=5433
  BACKEND_PORT=8001
  FRONTEND_PORT=5174
  ```
- Re-run `docker compose up -d`. Internal container communication remains completely unaffected.

---

## 3. RELIABILITY & FAULT TOLERANCE STANDARDS

### 3.1. Health Probes
- **Liveness (`/health`)**: Returns `200 OK` if the Python event loop and ASGI server are responsive. Used by Docker/Kubernetes for restart decisions.
- **Readiness (`/ready`)**: Verifies both database and cache pools:
  - Database healthy + Redis healthy -> `200 OK` (`status: "ready"`)
  - Database healthy + Redis down -> `200 OK` (`status: "degraded"` - Cache graceful degradation)
  - Database down -> `503 Service Unavailable` (`status: "unhealthy"`)

### 3.2. Graceful Degradation
- If Redis fails, user sessions, authentication, and database queries continue to function seamlessly; cache operations log structured warnings and return safe fallback defaults (ADR-6).
- If external AI services time out, students can still take assessments and proceed through the syllabus sequentially.

---

## 4. DATABASE OPERATIONS: BACKUP & RECOVERY

### 4.1. Backup Procedure (Snapshot Automation)
```bash
# Automated logical backup of PostgreSQL container
docker compose exec -T postgres pg_dump -U postgres -d adaptivelearn -F c -b -v -f /tmp/backup_$(date +%Y%m%d_%H%M%S).dump
docker compose cp postgres:/tmp/backup_*.dump ./backups/
```

### 4.2. Restore Verification Procedure
```bash
# Verify restore on isolated database target
docker compose exec -T postgres createdb -U postgres adaptivelearn_test_restore
docker compose exec -T postgres pg_restore -U postgres -d adaptivelearn_test_restore /tmp/backup_name.dump
```

---

## 5. PERFORMANCE & CAPACITY GUIDELINES

> [!NOTE]
> **Measure Before Guessing**: The platform is optimized for realistic educational workloads (schools, universities, learning centers) rather than hypothetical hyperscale.

1. **Avoid N+1 Queries**: Always use `selectinload` for related collections in repositories.
2. **Asynchronous I/O**: All database transactions and Redis lookups use non-blocking async drivers (`asyncpg`, `redis.asyncio`).
3. **Storage Offload**: Binary video files and documents are streamed directly through dedicated storage providers or presigned URLs, never loaded into database memory buffers.
4. **Benchmarking Standards**: Concurrency benchmarking should simulate 200–1000 simultaneous active students using tools like Locust or k6 before introducing premature architectural complexity.
