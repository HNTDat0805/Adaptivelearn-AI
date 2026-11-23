# Phase 09 — AI Monitoring Load & Performance Benchmark Report

## 1. Environment & Validity Classification

- **Executed At:** `2026-11-23 07:08:46 UTC`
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
| **Scenario A** (Normal Load (100 concurrent sessions @ 1 bundle/s)) | 100 | 2 | 400 | 400 | 0 | 0 | 95.29 | 21.83 | 63.63 | 89.92 | 385.42 | 0 | 0 | 0 | 16.0 | 11.03 | 293.64 | **PASS** |
| **Scenario B** (Burst Load (Ramp 50 -> 100 concurrent sessions)) | 100 | 2 | 400 | 400 | 0 | 0 | 94.14 | 16.8 | 118.08 | 181.82 | 608.57 | 0 | 0 | 0 | 12.9 | 8.54 | 293.1 | **PASS** |
| **Scenario C** (Stress Load (150 concurrent sessions)) | 150 | 2 | 600 | 600 | 0 | 0 | 140.69 | 13.63 | 30.39 | 44.54 | 168.49 | 0 | 0 | 0 | 17.2 | 12.48 | 301.7 | **PASS** |
| **Scenario D** (Network disconnect, multi-worker reconnect & duplicate retry) | 5 | 2 | 25 | 25 | 0 | 0 | 39.03 | 29.3 | 60.79 | 65.66 | 120.07 | 0 | 0 | 0 | 12.2 | 1.19 | 269.18 | **PASS** |
| **Scenario E** (Constrained client fallback (occlusion & visibility)) | 3 | 2 | 9 | 9 | 0 | 0 | 17.5 | 20.92 | 34.01 | 34.01 | 113.77 | 0 | 0 | 0 | 18.2 | 12.72 | 267.13 | **PASS** |
| **Scenario F** (Redis outage fallback to in-process buckets) | 3 | 2 | 9 | 9 | 0 | 0 | 9.88 | 50.45 | 67.85 | 67.85 | N/A (unmeasurable) | 0 | 0 | 0 | 12.0 | 12.2 | 267.53 | **PASS** |

## 3. DB/Redis Pool Utilization & Per-Stage Latency Breakdown

| Scenario | DB Pool (Out/Cap) | DB Sat (%) | Handshake Acq p95 (ms) | Ingest Acq p95 (ms) | Runtime Phys Conn (All/Ingest) | Pre-Ping (Cnt/p95 ms) | FOR UPDATE p95/Max (ms) | Temporal Q p95/Max (ms) | Persist p95/Max (ms) | Commit p95/Max (ms) | Tx p95/Max (ms) | Deadlocks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Scenario A** | 20/60 | 33.3 | 0.02 | 0.02 | 0/0 | 0/0.0 | 14.07/38.14 | 20.18/34.37 | 10.87/42.11 | 13.14/19.98 | 53.04/267.89 | 0 |
| **Scenario B** | 20/60 | 33.3 | 0.01 | 0.02 | 0/0 | 0/0.0 | 27.99/74.0 | 25.21/35.58 | 18.84/47.44 | 21.61/44.56 | 62.03/199.53 | 0 |
| **Scenario C** | 20/60 | 33.3 | 0.01 | 0.01 | 0/0 | 0/0.0 | 5.92/14.22 | 8.7/11.53 | 4.66/23.29 | 7.73/15.61 | 26.01/215.28 | 0 |
| **Scenario D** | 20/60 | 33.3 | 0.0 | 0.01 | 0/0 | 0/0.0 | 11.14/11.79 | 7.5/8.97 | 10.77/10.77 | 9.35/9.9 | 46.77/145.53 | 0 |
| **Scenario E** | 20/60 | 33.3 | 0.0 | 0.01 | 0/0 | 0/0.0 | 5.0/5.0 | 5.27/5.27 | 4.88/4.88 | 7.06/7.06 | 137.86/143.88 | 0 |
| **Scenario F** | 20/60 | 33.3 | 0.0 | 0.03 | 0/0 | 0/0.0 | 16.7/16.7 | 9.48/10.6 | 7.85/7.85 | 6.79/6.79 | 257.54/261.47 | 0 |

## 3B. Redis Headroom & Connection Telemetry

| Scenario | Redis Pool (InUse/Cap) | Redis Sat (%) | Wait p95 (ms) | Op p95 (ms) | Op p99 (ms) | Pool Timeouts | Connected Clients / Maxclients |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Scenario A** | 100/100 | 100.0 | 345.89 | 459.97 | 495.45 | 0 | 101/10000 |
| **Scenario B** | 100/100 | 100.0 | 219.42 | 308.39 | 336.31 | 0 | 101/10000 |
| **Scenario C** | 100/100 | 100.0 | 268.65 | 336.95 | 363.71 | 0 | 101/10000 |
| **Scenario D** | 3/100 | 3.0 | 10.48 | 145.42 | 149.17 | 0 | 6/10000 |
| **Scenario E** | 1/100 | 1.0 | 10.21 | 144.04 | 144.04 | 0 | 4/10000 |
| **Scenario F** | 2/100 | 2.0 | 19.84 | 273.8 | 273.8 | 0 | 4/10000 |

## 4. Failure Taxonomy & Event Observability Breakdown

| Scenario | HTTP 2xx | HTTP 4xx | HTTP 5xx | Conn Err | Timeouts | Evt DB-Created Unreturned | Evt Not Created | Evt Unmeasurable | Notes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **Scenario A** | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| **Scenario B** | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| **Scenario C** | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| **Scenario D** | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| **Scenario E** | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| **Scenario F** | 0 | 0 | 3 | 0 | 0 | 3 | 0 | 3 | WS rate-limit fallback 9/9; Security=PASS (REST 5xx=3/3, fail_open=0, new_WS_rejected=1/1, reject_p95=100.44ms); Recovery=PASS (post_REST_200=3/3, new_WS_ok=1/1, recovery_ms=195.17) |

## 5. How to Reproduce

```powershell
# Local SQLite WAL benchmark with 2 independent Uvicorn workers
.\.venv\Scripts\python.exe scripts/benchmark_monitoring_load.py --workers 2 --waves 4

# PostgreSQL 16 + External Redis benchmark
.\.venv\Scripts\python.exe scripts/benchmark_monitoring_load.py --database-url postgresql+asyncpg://postgres:postgres@127.0.0.1:55432/adaptivelearn_test --redis-url redis://127.0.0.1:56379/0 --workers 2 --waves 4
```
