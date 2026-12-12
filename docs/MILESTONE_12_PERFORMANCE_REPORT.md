# NETGUARDIAN — Milestone 12 Performance & Reliability Report

**Project:** NETGUARDIAN — SaturnX Academy  
**Workspace:** `D:\NETGUARDIAN`  
**Test Environment:** Single-process ASGI `TestClient` against scratch SQLite database (`m12_load_bench.db`, deleted after test), 274 seeded devices, 274 links, 250 students.  

---

## 1. Controlled Load Benchmark Results

Endpoints cycled: `/health/live`, `/api/v1/devices`, `/api/v1/topology`, `/api/v1/incidents` (40 requests per concurrency tier, 160 total requests).

| Concurrency | Requests | Total Time (s) | Throughput (req/s) | p50 Latency (ms) | p95 Latency (ms) | Max Latency (ms) | 5xx Errors |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 40 | 6.429 | 6.2 | 68.92 | 505.64 | 751.91 | 0 |
| 5 | 40 | 5.772 | 6.9 | 306.06 | 2435.81 | 2475.74 | 0 |
| 10 | 40 | 5.785 | 6.9 | 531.01 | 4301.50 | 4566.83 | 0 |
| 20 | 40 | 5.328 | 7.5 | 896.79 | 4838.65 | 5021.11 | 0 |

- **Python Traced Memory:** `13.93 MB` current, `32.18 MB` peak (`cpu_time_s = 29.78s`).
- **Error Rate:** `0.0%` (`0` HTTP 5xx errors across all 160 requests).

---

## 2. Endpoint & Frontend Bottlenecks Identified

1. **`GET /api/v1/devices` (Slowest Endpoint):**
   - Single-request duration: `352–429 ms` (vs `4.5–4.7 ms` for `/health/live` and `7.5–16.0 ms` for `/api/v1/incidents`).
   - Under `CONC=20` on single-process SQLite/ASGI `TestClient`, queued latency reached `4.0–4.9 s`.
   - **Cause:** Default `limit=500` serializes all 274 devices and nested ORM relationships per request.
2. **Frontend Bundle Size (`vite build`):**
   - `dist/assets/index-BH_AqtFr.js`: `2,023.77 kB` (`541.19 kB` gzip) across `2863` modules.
   - `EnterpriseNetworkScene.tsx` is both statically and dynamically imported in `EnterpriseArchitecturePage.tsx` and `ScenarioCenterPage.tsx`, preventing chunk splitting.
3. **Redis & Multi-Worker PostgreSQL Throughput:**
   - Live Redis and multi-worker Gunicorn/Uvicorn + PostgreSQL performance is **NOT TESTED** on host (Docker daemon/config inaccessible in sandbox).
