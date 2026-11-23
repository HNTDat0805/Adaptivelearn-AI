# Phase 09 — AI Monitoring Load & Performance Benchmark Report

## 1. Environment & Validity Classification

- **Executed At:** `2026-11-23 07:50:22 UTC` (Post-C4 single-checkout Lua rate-limit optimization; baseline pre-optimization run was `2026-11-23 07:08:46 UTC`)
- **Host OS / Python:** `Windows 11` / `Python 3.14.9`
- **Database Engine:** `PostgreSQL 16 (127.0.0.1:55432)`
- **Redis Store:** `External Redis (127.0.0.1:56379)`
- **DB Pool Settings (per worker):** `pool_size=10`, `max_overflow=20`, `pool_timeout=30.0s`, `pool_recycle=1800s`, `pool_pre_ping=True` (idle-gated `30.0s`)
- **PostgreSQL Connection Budget:** `60` app + `15` reserved = `75/100` (headroom=`25`)
- **Redis Pool Settings (per worker):** `BlockingConnectionPool`, `max_connections=50`, `pool_timeout=2.0s` (cluster budget `100/10000`)
- **Server Workers:** `2` dedicated Uvicorn OS worker process(es) (`Multi-Worker`)
- **Load Generator Process:** `1` separate client OS process (isolated event loop & memory space from server)
- **Persistence Driver:** Standard `asyncpg` / `aiosqlite` (NO monkey-patches)
- **Scenario Isolation:** Fresh independent database & flushed Redis/bucket state per scenario
- **Event Latency Measurement:** Independent HTTP end-to-end persistence check (`t_trigger_send` -> `GET /events` returns event)
- **Workload Waves (Scenarios A–C):** `4` waves (`1.0s` interval)

### Benchmark Scope Classification

- **A. SQLite Local:** `Executed separately`
- **B. PostgreSQL 16 Benchmark:** `VERIFIED (Live PostgreSQL 16)`
- **C. External Redis Benchmark:** `VERIFIED (Live External Redis)`
- **D. Multi-Worker (`WEB_CONCURRENCY>=2`):** `VERIFIED`
- **E. Production-Like Pool Configuration:** `Executed on PostgreSQL 16 + External Redis with 2 workers (pool_size=10, max_overflow=20, pool_timeout=30s)`

## 2. Benchmark Results Matrix (Scenarios A – F)

| Scenario | Sessions | Workers | Sent | Success | FailSess | FailMsg | Throughput (msg/s) | p50 (ms) | p95 (ms) | p99 (ms) | Event p95 (ms) | Dup Obs | Dup Evt | Leakage | Client CPU (%) | Client Mem (MB) | Server RSS (MB) | SLA |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| **Scenario A** (Normal Load (100 concurrent sessions @ 1 bundle/s)) | 100 | 2 | 400 | 400 | 0 | 0 | 97.89 | 11.72 | 24.14 | 30.47 | 126.29 | 0 | 0 | 0 | 10.7 | 11.02 | 293.4 | **PASS** |
| **Scenario B** (Burst Load (Ramp 50 -> 100 concurrent sessions)) | 100 | 2 | 400 | 400 | 0 | 0 | 95.74 | 10.43 | 13.47 | 24.5 | 94.58 | 0 | 0 | 0 | 9.3 | 8.47 | 293.15 | **PASS** |
| **Scenario C** (Stress Load (150 concurrent sessions)) | 150 | 2 | 600 | 600 | 0 | 0 | 140.87 | 10.78 | 17.0 | 31.06 | 138.12 | 0 | 0 | 0 | 18.0 | 12.48 | 301.68 | **PASS** |
| **Scenario D** (Network disconnect, multi-worker reconnect & duplicate retry) | 5 | 2 | 25 | 25 | 0 | 0 | 46.27 | 27.53 | 61.02 | 63.99 | 107.91 | 0 | 0 | 0 | 20.2 | 1.19 | 269.91 | **PASS** |
| **Scenario E** (Constrained client fallback (occlusion & visibility)) | 3 | 2 | 9 | 9 | 0 | 0 | 18.76 | 24.31 | 50.54 | 50.54 | 104.93 | 0 | 0 | 0 | 16.3 | 12.73 | 268.03 | **PASS** |
| **Scenario F** (Redis outage fallback to in-process buckets) | 3 | 2 | 9 | 9 | 0 | 0 | 21.74 | 22.92 | 51.9 | 51.9 | N/A (unmeasurable) | 0 | 0 | 0 | 11.3 | 12.2 | 267.89 | **PASS** |

## 3. DB/Redis Pool Utilization & Per-Stage Latency Breakdown

| Scenario | DB Pool (Out/Cap) | DB Sat (%) | Handshake Acq p95 (ms) | Ingest Acq p95 (ms) | Runtime Phys Conn (All/Ingest) | Pre-Ping (Cnt/p95 ms) | FOR UPDATE p95/Max (ms) | Temporal Q p95/Max (ms) | Persist p95/Max (ms) | Commit p95/Max (ms) | Tx p95/Max (ms) | Deadlocks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Scenario A** | 20/60 | 33.3 | 0.01 | 0.01 | 0/0 | 0/0.0 | 4.82/12.04 | 8.11/12.41 | 3.16/11.26 | 6.89/11.6 | 18.53/154.36 | 0 |
| **Scenario B** | 20/60 | 33.3 | 0.01 | 0.01 | 0/0 | 0/0.0 | 2.56/7.36 | 4.93/10.9 | 1.78/11.7 | 4.7/8.26 | 17.26/149.25 | 0 |
| **Scenario C** | 20/60 | 33.3 | 0.01 | 0.01 | 0/0 | 0/0.0 | 3.67/10.23 | 6.38/10.76 | 2.25/15.53 | 5.98/10.53 | 15.62/164.02 | 0 |
| **Scenario D** | 20/60 | 33.3 | 0.0 | 0.01 | 0/0 | 0/0.0 | 8.3/8.31 | 7.99/11.91 | 6.63/6.63 | 9.45/12.28 | 49.18/132.62 | 0 |
| **Scenario E** | 20/60 | 33.3 | 0.0 | 0.01 | 0/0 | 0/0.0 | 7.07/7.07 | 7.07/7.07 | 9.73/9.73 | 8.65/8.65 | 117.93/144.33 | 0 |
| **Scenario F** | 20/60 | 33.3 | 0.0 | 0.01 | 0/0 | 0/0.0 | 4.83/4.83 | 5.88/8.09 | 7.93/7.93 | 6.16/6.16 | 77.83/79.08 | 0 |

## 3B. Redis Headroom & Connection Telemetry

| Scenario | Redis Pool (InUse/Cap) | Redis Sat (%) | Wait p95 (ms) | Op p95 (ms) | Op p99 (ms) | Pool Timeouts | Connected Clients / Maxclients |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Scenario A** | 99/100 | 99.0 | 184.07 | 274.26 | 292.93 | 0 | 101/10000 |
| **Scenario B** | 100/100 | 100.0 | 195.35 | 268.84 | 290.27 | 0 | 101/10000 |
| **Scenario C** | 100/100 | 100.0 | 215.02 | 268.93 | 310.2 | 0 | 101/10000 |
| **Scenario D** | 3/100 | 3.0 | 7.25 | 104.24 | 133.45 | 0 | 6/10000 |
| **Scenario E** | 1/100 | 1.0 | 7.74 | 115.67 | 115.67 | 0 | 4/10000 |
| **Scenario F** | 1/100 | 1.0 | 77.92 | 79.65 | 79.65 | 0 | 4/10000 |

## 4. Failure Taxonomy & Event Observability Breakdown

| Scenario | HTTP 2xx | HTTP 4xx | HTTP 5xx | Conn Err | Timeouts | Evt DB-Created Unreturned | Evt Not Created | Evt Unmeasurable | Notes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **Scenario A** | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| **Scenario B** | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| **Scenario C** | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| **Scenario D** | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| **Scenario E** | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| **Scenario F** | 0 | 0 | 3 | 0 | 0 | 3 | 0 | 3 | WS rate-limit fallback 9/9; Security=PASS (REST 5xx=3/3, fail_open=0, new_WS_rejected=1/1, reject_p95=41.22ms); Recovery=PASS (post_REST_200=3/3, new_WS_ok=1/1, recovery_ms=96.19) |

## 5. How to Reproduce

```powershell
# Local SQLite WAL benchmark with 2 independent Uvicorn workers
.\.venv\Scripts\python.exe scripts/benchmark_monitoring_load.py --workers 2 --waves 4

# PostgreSQL 16 + External Redis benchmark
.\.venv\Scripts\python.exe scripts/benchmark_monitoring_load.py --database-url postgresql+asyncpg://postgres:postgres@127.0.0.1:55432/adaptivelearn_test --redis-url redis://127.0.0.1:56379/0 --workers 2 --waves 4
```
