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

## 9. BACKBLAZE B2 OBJECT STORAGE (S3-COMPATIBLE, PHASE 11 PREP)

> **Status:** Code & unit tests implemented; no bucket or production routing has been created or switched yet.

When moving uploaded lesson documents off local disk / backend RAM, configure a private Backblaze B2 bucket via its S3-compatible endpoint:

```env
STORAGE_BACKEND=s3
STORAGE_S3_BUCKET=<your-private-b2-bucket>
STORAGE_S3_ENDPOINT_URL=https://s3.<region>.backblazeb2.com
STORAGE_S3_PUBLIC_ENDPOINT_URL=https://s3.<region>.backblazeb2.com
STORAGE_S3_ACCESS_KEY=<b2-application-key-id>
STORAGE_S3_SECRET_KEY=<b2-application-key>
STORAGE_S3_REGION=<region>
STORAGE_S3_ADDRESSING_STYLE=path
STORAGE_PRESIGNED_UPLOAD_EXPIRE_SECONDS=900
STORAGE_PRESIGNED_DOWNLOAD_EXPIRE_SECONDS=300
```

- **CORS rule (required for browser presigned `PUT` / `GET`):** allow your frontend origin (`https://<vercel-app>` / `http://localhost:5173`) with `s3_put`, `s3_get`, `s3_head` operations, `allowedHeaders: ["content-type"]`, and `exposeHeaders: ["etag", "content-disposition"]`.
- **Application key scope:** restrict the B2 application key to the single private bucket with read/write/delete permissions (never use a master key).
- **Lifecycle rule:** configure an automated rule to delete orphaned objects not referenced by PostgreSQL or incomplete multipart uploads (e.g. after 1–7 days).
- **Security invariant:** the frontend uses `credentials: "omit"` and never sends `Authorization: Bearer <jwt>` to Backblaze B2 presigned URLs. Server-side `complete_document_upload` verifies object existence and size via `head_object` using a single-use Redis upload intent.

---

## 10. WEBRTC P2P MESH & STUN/TURN REQUIREMENTS

Online classrooms keep the existing **WebRTC P2P Mesh** architecture (no SFU). For WAN/NAT traversal across school networks or mobile 4G, set `WEBRTC_ICE_SERVERS` as a JSON array in runtime environment variables (never hardcoded in source code):

```env
WEBRTC_ICE_SERVERS=[{"urls":"stun:stun.l.google.com:19302"},{"urls":"turn:<turn-host>:3478","username":"<user>","credential":"<secret>"}]
```

Empty `WEBRTC_ICE_SERVERS=[]` works only for localhost/LAN testing.

---

## 11. FREE-TIER DEPLOYMENT ARCHITECTURE & STAGING RUNBOOK (PHASE 12)

> **Status:** Templates, fail-fast checks, and graceful degradation are implemented in the repository. **No external cloud account, database, Redis instance, Backblaze B2 bucket, DNS change, or production cutover has been executed yet.**

### 11.1. Recommended Free-Tier Topology

```text
Users
  |
  v
Vercel Hobby (Static React + TypeScript SPA, non-commercial use only)
  |  HTTPS / WSS
  v
Render Free Web Service (FastAPI + WebSocket, docker/Dockerfile, 512 MB RAM)
  |  (WEB_CONCURRENCY=1, APP_EXPECTED_WORKERS=1, REDIS_PUBSUB_ENABLED=false)
  +---- Neon Free PostgreSQL (pooled URL `-pooler` + TLS `?sslmode=require`)
  +---- Redis Cloud Free (30 MB RAM, 30 max connections, TLS `rediss://`)
  +---- Backblaze B2 Free (10 GB private S3-compatible bucket, 3x egress)
  +---- Provider logs + optional Sentry Developer / Grafana Cloud Free
```

### 11.2. Free-Tier Limits, Sleep Behavior & Rationale

| Component | Recommended Free Tier | Key Limits & Caveats |
| :--- | :--- | :--- |
| **Frontend** | Vercel Hobby | Static SPA + CDN; **strictly non-commercial**; Serverless Functions have 300s max duration on Hobby (unsuitable for long-lived exam WebSockets without client reconnects). |
| **Backend (API + WS)** | Render Free Web Service | **512 MB RAM, < 1 shared CPU, 750 free hrs/mo**; sleeps after **15 min idle (~60s cold start)**; supports WebSockets (inbound messages reset idle timer). Do **not** use artificial keep-alive pings. |
| **Backend (Alt)** | Koyeb Free / Railway Free | Koyeb Free: 1 service (0.1 vCPU, 512 MB RAM, 2 GB SSD, sleeps after 1 hr idle, card verification hold). Railway Free: \$5/mo usage credit (1 project / 3 services, 0.5 GB RAM, sleeps after 5–10 min outbound idle; stops when credit runs out). |
| **PostgreSQL** | Neon Free | **1 GB/project, 100 CU-hrs/mo, ~105 direct / 10,000 pooled connections**, scales to zero after **5 min idle**, 6-hour Instant Restore WAL history (capped at 1 GB). *(Avoid Render Free Postgres: expires after 30 days.)* |
| **Redis** | Redis Cloud Free | **30 MB RAM, 30 max connections, 100 ops/sec, 5 GB/mo bandwidth**, native TCP Pub/Sub, no command metering. *(Upstash Free: 500k commands/mo, REST-first — persistent `PSUBSCRIBE` is awkward and risks burning quota.)* |
| **Object Storage** | Backblaze B2 Free *(selected)* | **10 GB free storage, free egress up to 3x average stored volume/mo** (free partner egress via Cloudflare), overage \$0.005/GB-mo storage & \$0.01/GB egress. |
| **Observability** | Sentry Dev / Grafana Cloud Free | Sentry Developer: 1 user, 5k errors/mo, 30d retention. Grafana Cloud Free: 3 users, 10k active metric series, 50 GB logs/traces/profiles per month, 14d retention. |

### 11.3. Single-Worker Mode vs. Multi-Worker Upgrade Path

- **Free-tier single-worker (`WEB_CONCURRENCY=1`, `APP_EXPECTED_WORKERS=1`, `APP_EXPECTED_INSTANCES=1`):**
  - Fits safely inside 512 MB RAM.
  - Allows `REDIS_PUBSUB_ENABLED=false` without split-brain realtime state, keeping Redis Cloud connection usage minimal (`REDIS_MAX_CONNECTIONS=10` out of `30`).
- **Fail-fast guardrails enforced in `staging` / `production`:**
  - `SQLite` URLs and Vercel SQLite fallback are rejected at startup.
  - Vercel in-memory Redis fallback is rejected at startup and in `get_redis_service()`.
  - `APP_EXPECTED_WORKERS > 1` or `APP_EXPECTED_INSTANCES > 1` with `REDIS_PUBSUB_ENABLED=false` is rejected at startup.
- **Upgrade path:** When running `WEB_CONCURRENCY >= 2` or multiple replicas, upgrade backend RAM (> 512 MB) and set `REDIS_PUBSUB_ENABLED=true` on a Redis tier with sufficient persistent TCP connection capacity.

### 11.4. Optional Cloudflare Free Proxy & WebSocket Caveats

- Cloudflare Free supports DNS, TLS, CDN, and basic DDoS protection.
- **WebSocket proxy caveats:** Cloudflare enables WebSockets on Free zones with a **"low" concurrent connection allowance** and standard ~**100-second idle timeout** (keep-alive ping every 25s is already implemented in `useClassroomWebRTC.ts` and `useCameraMonitoring.ts`).
- Do **not** change existing DNS records or proxy backend WebSockets through Cloudflare unless verified on staging with real client load.

### 11.5. Monitoring & PII Scrubbing Rules

- Backend `SensitiveDataFilter` (`backend/app/core/logging.py`) redacts `password`, `secret`, `token`, `authorization`, `access_token`, `refresh_token`, `api_key`, `private_key`, `x-goog-api-key`, `x-amz-signature`, `x-amz-credential`, `x-amz-security-token`, `aws_secret_access_key`, `storage_s3_secret_key`, `signature`, opaque `Bearer` tokens, JWTs, and URL credentials.
- If Sentry or Grafana Cloud is later enabled, configure `send_default_pii=False`, strip query strings (`?token=...`), headers (`Authorization`), cookies, presigned URLs, and student biometric/monitoring payloads before transmission.

### 11.6. Encrypted PostgreSQL Backup & Restore Strategy (Free Tier)

Because Neon Free retains only **6 hours** of WAL Instant Restore history (and Supabase Free has no automated backups), supplement it with scheduled off-provider encrypted dumps:

- **Backup script:** `deploy/free-tier/backup_managed_pg.sh` (uses `BACKUP_DATABASE_URL` = **direct** non-pooler URL, encrypts with AES-256-CBC PBKDF2 200k iterations, writes `.sha256` + metadata JSON, optionally uploads to a separate private Backblaze B2 backup bucket).
- **Restore/verify script:** `deploy/free-tier/restore_managed_pg.sh` (`--verify-only` checks SHA-256 + `pg_restore -l`, and restores into `VERIFY_DATABASE_URL` when provided; `--live-restore-confirmed` requires explicit flag).
- **Target RPO / RTO:**
  - **RPO:** 6 hours (via Neon Instant Restore WAL window) / 24 hours (with daily scheduled `backup_managed_pg.sh`).
  - **RTO:** ~30–60 minutes (manual decrypt + `pg_restore` + Render env switch + `/ready` check).
- **3-2-1 honesty note:** A single free Neon DB + optional B2 backup bucket gives **2 copies across 2 providers** — not full immutable 3-2-1 compliance unless a third offline/air-gapped copy is maintained manually.

### 11.7. Free-Tier Staging Deployment & Rollback Steps (Manual Approval Required)

1. Provision Neon Free (region closest to users), Redis Cloud Free (TLS enabled), and private Backblaze B2 bucket with CORS (`s3_put`, `s3_get`, `s3_head`) and bucket-scoped application key.
2. Fill secrets from `deploy/env/free-tier.env.example` directly into the Render Dashboard (never commit secrets to Git).
3. Create the Render Free Web Service from `deploy/free-tier/render.yaml` (`autoDeploy: false`).
4. Verify `GET /health`, `GET /ready` (confirm `database=ready`, `redis=ready`, `storage=ready`), auth login/refresh, classroom WS reconnect, monitoring delayed-REST fallback, and B2 presigned PUT/GET.
5. Set Vercel Preview/Production `VITE_API_URL` to the Render HTTPS URL and redeploy frontend.
6. **Rollback:** Revert `VITE_API_URL` on Vercel and/or roll back the Render deploy to the previous Docker image digest; run `restore_managed_pg.sh` only if a schema/data regression occurred.

> [!NOTE]
> Connection drops, WS outages, or sleeping-backend `503` responses are displayed explicitly as delayed/offline transport states (`Đồng bộ trễ (REST)` / `Ngoại tuyến · lưu tạm cục bộ`). They **never** trigger camera violations, cheating verdicts, score deductions, or account locks.
