# NETGUARDIAN — MILESTONE 11 PRE-IMPLEMENTATION AUDIT

## 1. Existing Architecture
- **Backend**: FastAPI (`backend/app/main.py`), SQLAlchemy ORM (`backend/app/models/base.py`), SQLite default (`netguardian.db`), JWT (`PyJWT` HS256) + Bcrypt + authoritative DB role verification (`backend/app/core/dependencies.py`).
- **Frontend**: React 18 + TypeScript + Vite (`frontend/`), Tailwind CSS dark/light theme, Three.js / React Three Fiber 3D scenes, ReactFlow topology, Recharts.
- **Engines & Services**: TelemetryEngine, TelemetryScheduler, FaultInjectionEngine, CorrelationEngine, RootCauseAnalysisEngine, DigitalTwinEngine, BlastRadiusEngine, RemediationEngine (Phase 5A allowlist + SHA-256 approval digest + per-device locks), RollbackEngine, ConfigManagementService, ComplianceEngine, ChangeManagementService, EnterpriseTopologyService, ScenarioEngine, PerformanceAnalyticsService, SecurityIncidentAnalyticsService, ExecutiveReportingService.

## 2. Completed & Incomplete Capabilities
- **Completed (Milestones 1–10)**: Campus 3-tier topology (274 devices, 3 academic VLANs), 250 student/16 faculty/6 IT records, simulated telemetry & fault injection, incident lifecycle & SLA, advanced RCA & Digital Twin, defensive SecOps, SNMPv3/SSH/GNS3/EVE-NG connectors (offline/mocked), enterprise UI + 3D scenes, Config Backup/Compliance/Change Management, Enterprise Hypothetical Topology & 21 Scenarios, Performance/Security Analytics & Executive Reporting.
- **Incomplete / Production-Readiness Gaps**:
  1. `LOGIN_RATE_LIMIT_BACKEND="redis"` is referenced in `rate_limit.py` and `config.py`, but no Redis rate limiter is implemented; only single-process `MemoryRateLimiter` exists.
  2. No server-side JWT session table, logout revocation, refresh-token rotation/reuse detection, or admin/password-change session invalidation.
  3. `docker-compose.yml` contains hardcoded `SECRET_KEY` and PostgreSQL password, exposes port `5432`, lacks Redis, background worker, reverse proxy, health checks, and non-root containers.
  4. `backend/Dockerfile` and `frontend/Dockerfile` run as `root` and lack multi-stage security hardening / nginx reverse proxy configuration.
  5. No structured JSON request logging with Request ID, secret redaction, `/health/ready`, `/metrics` (Prometheus), or deployment metadata endpoint.
  6. No distributed Redis-backed background task queue/worker with single-scheduler locking.
  7. No PowerShell database backup/restore scripts (`backup_database.ps1`, `restore_database.ps1`) or GitHub Actions CI/CD pipelines.

## 3. Security Weaknesses Identified
- Single-process in-memory rate limiting allows bypass across multiple backend workers.
- Issued JWTs remain valid until `exp` even after logout, password change, or admin revocation.
- `docker-compose.yml` embeds plaintext default secrets (`netguardian-production-secret-key-saturnx`, `netguardian_pass`).
- `devices.py` `get_devices` uses `Query(0)`/`Query(100)` defaults that fail when invoked directly in Python tests (`test_api_devices_and_topology`).

## 4. Infrastructure & Deployment Weaknesses
- Exposed PostgreSQL port `5432` in `docker-compose.yml`.
- No Redis service for shared rate limiting, session caching, or distributed worker queue.
- No TLS-ready reverse proxy with request-size limits, timeouts, and security headers.
- No automated CI/CD workflow for linting, SAST (`bandit`/`ruff`), dependency audit (`pip-audit`/`npm audit`), secret scanning, and Docker build checks.

## 5. Required Modifications & Backward Compatibility
- Preserve all existing `/api/v1/*` routes, SQLite dev/test compatibility, 19-step `demo_runner.py` workflow, and all existing `SIMULATION`/`LAB`/`PRODUCTION` isolation guards.
- Add idempotent table creation/migrations for `UserSession`, `RefreshToken`, `BackgroundTaskRecord`, and `BackupAuditRecord` without altering existing seeded data.
