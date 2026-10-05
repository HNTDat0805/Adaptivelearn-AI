# AdaptiveLearn AI — Deployment Specification & Runbook

> **Document Type**: Authoritative Deployment Specification & Runbook  
> **Status**: Living Operational Standard  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Runtime Stack**: Python 3.12, FastAPI, Uvicorn, Bun, PostgreSQL 16, Redis 7, Docker  

---

## 1. LOCAL DEVELOPMENT RUNBOOK

### 1.1. Prerequisites
- **Python**: Version `3.12+`
- **uv**: Fast Python package manager (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- **Bun**: Fast JavaScript runtime & package manager for frontend (`curl -fsSL https://bun.sh/install | bash`)
- **Docker & Docker Compose**: For containerized database, cache, and full-stack orchestration.

### 1.2. Host-Native Quickstart
```bash
# 1. Clone repository
git clone https://github.com/HNTDat0805/Adaptivelearn-AI.git
cd Adaptivelearn-AI

# 2. Setup environment variables from template
cp .env.example .env

# 3. Synchronize Python virtual environment
uv sync

# 4. Start backing database and cache in background
docker compose up -d postgres redis

# 5. Apply database migrations
uv run alembic upgrade head

# 6. Seed initial superuser (credentials defined by FIRST_SUPERUSER in .env)
uv run python -m backend.app.initial_data

# 7. Start backend API server
uv run uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000

# 8. Start frontend development server (in another terminal)
cd frontend
bun install
bun run dev
```

---

## 2. CONTAINERIZED ORCHESTRATION (DOCKER COMPOSE)

AdaptiveLearn AI provides a complete multi-container development and production orchestration stack via [docker-compose.yml](../../docker-compose.yml).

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
The backend container executes via [docker/entrypoint.sh](../../docker/entrypoint.sh):
1. Waits for PostgreSQL to become healthy (`condition: service_healthy`).
2. Automatically executes `alembic upgrade head`.
3. Automatically executes `python -m backend.app.initial_data` to ensure initial superuser exists.
4. Starts Uvicorn ASGI workers under non-root system user `appuser:10001`.

### 2.4. Zero-Collision Host Port Overrides
If host ports 5432, 8000, or 5173 are already bound on the host machine by external services:
- **Never uninstall or kill host services**.
- Simply modify `.env`:
  ```dotenv
  POSTGRES_PORT=5433
  BACKEND_PORT=8001
  FRONTEND_PORT=5174
  ```
- Re-run `docker compose up -d`. Internal container communication remains unaffected.

---

## 3. DEPLOYMENT RULES & INVARIANTS

### 3.1. Ephemeral Containers & Persistent Volumes
- Application and infrastructure containers are stateless and completely replaceable.
- Durable state must reside exclusively in named Docker volumes (`postgres_data`, `redis_data`, `storage_data`).
- Containers must communicate using internal Docker network service names (`postgres:5432`, `redis:6379`, `backend:8000`), never host `localhost` or hardcoded IPs.

### 3.2. Secret Hygiene in Deployment
- `.env` must never be built into Docker images or committed to version control.
- Production deployments require strong secrets (`SECRET_KEY` $\ge 32$ chars, high-entropy `JWT_SECRET_KEY`).
- `.dockerignore` excludes `.env`, `__pycache__`, `.git`, `.venv`, and temporary test artifacts from image build contexts.

---

## 4. DEPLOYMENT VERIFICATION & ROLLBACK

### 4.1. Verification Checks
After container deployment, verify readiness:
```bash
# 1. Verify container process status
docker compose ps

# 2. Check application liveness probe (200 OK)
curl -f http://localhost:${BACKEND_PORT:-8000}/health

# 3. Check application readiness probe (PostgreSQL + Redis healthy)
curl -f http://localhost:${BACKEND_PORT:-8000}/ready
```

### 4.2. Rollback Procedure
If a deployment fails health checks:
1. Revert container image tag to the last known stable release in `docker-compose.yml`.
2. If database migrations were applied and require rollback:
   ```bash
   docker compose exec backend alembic downgrade <target_revision>
   ```
3. Restart containers with `docker compose up -d`.
4. Re-run verification probes (`/health` and `/ready`).
