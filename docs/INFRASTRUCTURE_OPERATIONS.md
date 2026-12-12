# Infrastructure & Operations Guide

## 1. Production Container Stack (`docker-compose.yml`)
- `proxy`: Nginx reverse proxy (port 80/443), security headers, 10MB body limit, API & WebSocket routing.
- `frontend`: Multi-stage Vite build served by `nginx:alpine`.
- `backend`: FastAPI running as non-root `netguardian` user.
- `worker`: Separate background worker (`python -m app.worker`) consuming Redis-backed queue `ng:queue:tasks` with DB persistence (`BackgroundTaskRecord`), deduplication, and retries.
- `postgres`: PostgreSQL 16 on `internal` network only (no public port).
- `redis`: Redis 7 with AOF persistence on `internal` network only.

## 2. Health, Readiness & Prometheus Metrics
- `GET /health/live`: Application liveness probe.
- `GET /health/ready`: Checks PostgreSQL/SQLite connectivity, Redis connectivity, scheduler status, and worker queue depth (distinct from managed network-device health).
- `GET /metrics`: Prometheus exposition format (`netguardian_http_requests_total`, `netguardian_http_errors_total`, `netguardian_auth_failures_total`, `netguardian_rate_limit_events_total`, `netguardian_worker_queue_depth`, `netguardian_database_up`, `netguardian_redis_up`).
