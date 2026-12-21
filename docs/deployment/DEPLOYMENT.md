# AdaptiveLearn AI — Deployment Specification & Release Runbook

> **Document Type**: Authoritative Deployment Specification & Release Runbook  
> **Status**: Living Operational Standard  
> **Repository**: `HNTDat0805/Adaptivelearn-AI`  
> **Runtime Stack**: Python 3.12, FastAPI, Uvicorn, Bun, Caddy 2.10, PostgreSQL 16, Redis 7, Docker & Docker Compose  

---

## 1. ARCHITECTURE & RELEASE TOPOLOGY

AdaptiveLearn AI operates two explicit orchestration topologies:
1. **Local Development Stack** (`docker-compose.yml`): Optimized for iterative development, hot reloading, exposed database/cache ports for local debugging, and host-mounted source trees.
2. **Release Stack — Staging & Production** (`deploy/docker-compose.release.yml`): Optimized for security, immutability, zero-trust network boundaries, read-only container filesystems, and automated release validation.

```mermaid
graph TD
    Internet([Public Internet / Clients]) -->|HTTPS :443 / HTTP :80| Gateway[Gateway: Caddy 2.10-alpine]
    
    subgraph Edge Network [Bridge: edge]
        Gateway -->|Reverse Proxy /api/*, /health, /ready| Backend[Backend API: FastAPI / Uvicorn]
        Gateway -->|Direct Static Serving /srv| SPA[Frontend SPA Assets]
    end

    subgraph Internal Network [Bridge: internal - Isolated / No Outbound]
        Backend -->|postgresql+asyncpg:5432| Postgres[(PostgreSQL 16-alpine)]
        Backend -->|redis:6379| Redis[(Redis 7-alpine)]
        Migrate[One-Shot Migrate: alembic upgrade head] -.->|Runs Before Backend Startup| Postgres
    end

    subgraph Persistent Named Volumes
        Postgres --- VolPG[(postgres_data)]
        Redis --- VolRedis[(redis_data)]
        Backend --- VolStorage[(storage_data)]
        Gateway --- VolCaddyData[(caddy_data - ACME Certs)]
        Gateway --- VolCaddyCfg[(caddy_config)]
    end
```

### 1.1. Core Invariants
* **Edge vs. Internal Network Isolation**: The PostgreSQL database and Redis cache live on a Docker bridge network marked `internal: true`. They have no host port bindings, cannot be reached from the public Internet, and cannot initiate outbound traffic. Only the `gateway` publishes host ports (:80, :443).
* **One-Shot Release Migrations**: Database schema migrations (`alembic upgrade head`) and baseline data seeding run in an isolated, dedicated `migrate` container. Migration execution is completely decoupled from backend replicas to eliminate concurrent migration race conditions. The backend service will not boot unless the `migrate` service completes with exit code 0 (`condition: service_completed_successfully`).
* **Immutable Artifacts**: Images are tagged by release version (`vX.Y.Z`) and Git commit SHA. The `latest` tag is prohibited in staging and production. Base images pin cryptographic sha256 digests.
* **Defense in Depth**: Container root filesystems are mounted `read_only: true` with temporary write access restricted to memory tmpfs (`/tmp`). Linux capabilities are dropped (`cap_drop: ALL`). Processes execute as non-root `appuser` (UID 10001).

---

## 2. ENVIRONMENT CONFIGURATION & SECURITY CONTRACT

### 2.1. Environment Separation
Configuration is managed per environment via dedicated environment files:
* Staging: `deploy/env/staging.env`
* Production: `deploy/env/production.env`
* Template: `deploy/env/release.env.example`

### 2.2. Production Security Validation Rules
When `APP_ENV` is set to `staging` or `production`, the backend `Settings` configuration engine (`backend/app/core/config.py`) enforces strict validation at process boot:
1. **Secret Entropy**: `SECRET_KEY` and `JWT_SECRET_KEY` must each be at least 32 characters long. Any presence of placeholder markers (`insecure`, `replace`, `changethis`, `change_me`, `changeme`) triggers an immediate fatal startup error.
2. **Debug Disabled**: `DEBUG=true` is rejected immediately.
3. **Explicit Infrastructure URLs**: `DATABASE_URL`, `REDIS_URL`, and `ALLOWED_ORIGINS` must be explicitly configured. Silently falling back to localhost developer defaults is blocked.
4. **Superuser Password Strength**: `FIRST_SUPERUSER_PASSWORD` must be a high-entropy string of at least 12 characters and must not contain template placeholders.
5. **Storage Configuration**: When `STORAGE_BACKEND="s3"`, `STORAGE_S3_BUCKET` is strictly required.

---

## 3. CLEAN-MACHINE DEPLOYMENT RUNBOOK

Follow this procedure to deploy AdaptiveLearn AI onto a clean Linux host (Ubuntu 22.04 / Debian 12 / RHEL 9):

### 3.1. Host Prerequisites
* Docker Engine 24.0+ & Docker Compose v2.20+
* Bash, `curl`, `tar`, `gzip`
* Inbound ports `80` (HTTP) and `443` (HTTPS) open in firewall.

### 3.2. Step-by-Step Installation

```bash
# 1. Clone repository
git clone https://github.com/HNTDat0805/Adaptivelearn-AI.git /opt/adaptivelearn
cd /opt/adaptivelearn

# 2. Prepare environment configuration
cp deploy/env/release.env.example deploy/env/production.env
chmod 600 deploy/env/production.env

# 3. Configure production credentials in deploy/env/production.env:
#    - POSTGRES_PASSWORD
#    - REDIS_PASSWORD
#    - SECRET_KEY (generate via: openssl rand -hex 32)
#    - JWT_SECRET_KEY (generate via: openssl rand -hex 32)
#    - FIRST_SUPERUSER & FIRST_SUPERUSER_PASSWORD
#    - GATEWAY_SITE_ADDRESS (e.g. learn.yourdomain.com for automatic Let's Encrypt TLS)
#    - ALLOWED_ORIGINS (e.g. https://learn.yourdomain.com)

# 4. Deploy release
./deploy/deploy.sh production v0.1.0

# 5. Verify deployment status
./deploy/compose.sh production ps
```

---

## 4. OPERATIONAL AUTOMATION SCRIPTS

All release operations are driven through deterministic scripts located in `deploy/`:

| Script | Purpose | Usage Example |
| :--- | :--- | :--- |
| `deploy/deploy.sh` | Orchestrates zero-downtime release, migration, and smoke verification | `./deploy/deploy.sh staging v0.1.0 [--build]` |
| `deploy/smoke-test.sh` | Comprehensive post-deploy verification probe | `./deploy/smoke-test.sh http://localhost:80` |
| `deploy/rollback.sh` | Reverts containers to previous release tag, with optional schema downgrade | `./deploy/rollback.sh production [v0.0.9]` |
| `deploy/backup.sh` | Logical PostgreSQL snapshot & media archive with metadata | `./deploy/backup.sh production` |
| `deploy/restore.sh` | Restores backup into production or tests dump integrity non-destructively | `./deploy/restore.sh staging backups/file.dump --verify-only` |
| `deploy/compose.sh` | Day-2 operations wrapper with volume deletion protection | `./deploy/compose.sh production logs -f backend` |

---

## 5. HEALTH CHECKS & PROBING

The platform exposes two operational HTTP probes:

### 5.1. Liveness Probe (`GET /health`)
* Used by container runtimes to detect deadlocked or hung processes.
* Returns HTTP 200 with JSON payload:
  ```json
  {
    "status": "healthy",
    "version": "v0.1.0",
    "environment": "production"
  }
  ```

### 5.2. Readiness Probe (`GET /ready`)
* Used by the Gateway, load balancers, and deploy scripts to gate live user traffic.
* Verifies connectivity and query execution across PostgreSQL and Redis.
* Returns HTTP 200 when ready:
  ```json
  {
    "status": "ready",
    "version": "v0.1.0",
    "environment": "production",
    "components": {
      "application": { "status": "ready", "latency_ms": null },
      "database": { "status": "ready", "latency_ms": 1.2 },
      "redis": { "status": "ready", "latency_ms": 0.8 },
      "storage": { "status": "ready", "latency_ms": 0.4 }
    }
  }
  ```

---

## 6. BACKUP & RESTORE PROCEDURES

> **Operational Principle**: Replication is not backup. Backups must be tested regularly by verified restoration.

### 6.1. Creating a Snapshot
```bash
./deploy/backup.sh production
```
Artifacts created in `backups/`:
1. `production_backup_<TIMESTAMP>.dump`: Custom compressed PostgreSQL pg_dump snapshot.
2. `production_backup_<TIMESTAMP>_media.tar.gz`: Archive of learning documents and video uploads.
3. `production_backup_<TIMESTAMP>_metadata.json`: Release version, database name, and table counts.

### 6.2. Non-Destructive Integrity Verification
Before trusting any backup, verify its integrity against an isolated temporary test database without altering production state:
```bash
./deploy/restore.sh production backups/production_backup_20261005_120000Z.dump --verify-only
```

### 6.3. Disaster Recovery Restoration
```bash
./deploy/restore.sh production backups/production_backup_20261005_120000Z.dump
```

---

## 7. ROLLBACK STRATEGY

When a deployment fails post-deploy smoke tests or reveals critical production regressions:

1. **Automated Rollback to Previous Release**:
   ```bash
   ./deploy/rollback.sh production
   ```
   This reads `deploy/state/production_previous_release.txt`, re-deploys the previous container tag, and verifies health.

2. **Rollback with Database Schema Downgrade**:
   If the new release introduced an incompatible database migration:
   ```bash
   ./deploy/rollback.sh production v0.1.0 --downgrade 0006_ai_monitoring_system
   ```

---

## 8. CI/CD WORKFLOWS

* **Continuous Integration (`.github/workflows/ci.yml`)**:
  - Validates formatting, ruff lint, mypy type checks.
  - Executes complete 321-test pytest suite.
  - Validates Alembic migration paths.
  - Verifies Docker Compose release syntax (`docker compose config`).
  - Verifies Docker builds for both Backend and Gateway.
* **Continuous Delivery (`.github/workflows/cd.yml`)**:
  - Triggers on version tag pushes (`v*.*.*`).
  - Builds and publishes immutable OCI images to GitHub Container Registry (`ghcr.io`).
  - Automated deployment to staging environment with smoke verification.
  - Gated manual approval before production deployment.

---

## 9. WEBRTC TURN CONFIGURATION (ONLINE CLASSROOM & EXAM PROCTORING)

STUN-only WebRTC fails across mobile 4G/5G CGNAT, symmetric NAT, and strict university/corporate firewalls. Both **Online Classroom** and **Exam Proctoring** automatically use `resolve_webrtc_ice_servers()` (`backend/app/services/webrtc_ice.py`) and support any of these 4 configurations via environment variables (Vercel Dashboard or `deploy/env/<env>.env`):

1. **Cloudflare Calls TURN (Recommended Free Tier — 1 TB/month)**:
   - Create a TURN Key in Cloudflare Dashboard -> *Calls -> TURN Keys*.
   - Set:
     - `CLOUDFLARE_TURN_TOKEN_ID=<turn-token-id>`
     - `CLOUDFLARE_TURN_API_TOKEN=<api-token>`
     - `CLOUDFLARE_TURN_TTL_SECONDS=86400` *(optional, default 86400)*
2. **Metered.ca / Generic TURN REST API (Free Tier — 50 GB/month)**:
   - Set:
     - `WEBRTC_TURN_API_URL=https://<app>.metered.live/api/v1/turn/credentials?apiKey=<apiKey>`
3. **Self-Hosted coturn with HMAC-SHA1 (`use-auth-secret`)**:
   - Set:
     - `WEBRTC_TURN_URLS=turn:turn.yourdomain.com:3478,turns:turn.yourdomain.com:5349`
     - `WEBRTC_TURN_SHARED_SECRET=<coturn-static-auth-secret>`
     - `WEBRTC_TURN_CREDENTIAL_TTL_SECONDS=3600` *(optional)*
4. **Static TURN Credentials**:
   - Set:
     - `WEBRTC_TURN_URLS=turn:turn.yourdomain.com:3478,turns:turn.yourdomain.com:5349`
     - `WEBRTC_TURN_USERNAME=<username>`
     - `WEBRTC_TURN_CREDENTIAL=<credential>`

After updating Vercel environment variables, redeploy Production so serverless functions pick up the new secrets. Dynamic provider responses are cached in-memory (`WEBRTC_TURN_CACHE_TTL_SECONDS`, default `300s`) and gracefully fall back to static STUN/TURN on transient provider errors.
