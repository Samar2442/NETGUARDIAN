# NETGUARDIAN — Milestone 12 System Audit (Phase 0)
## Independent System Discovery & Architecture Assessment

**Project:** NETGUARDIAN — SaturnX Academy  
**Workspace:** `D:\NETGUARDIAN`  
**Audit Method:** Direct code inspection, OpenAPI route security enumeration, and test execution.

---

## 1. System Inventory (Verified)

- **Backend:** FastAPI application in [main.py](file:///d:/NETGUARDIAN/backend/app/main.py) mounting **27 v1 API routers** (`auth`, `devices`, `interfaces`, `vlans`, `routes`, `topology`, `monitoring`, `incidents`, `diagnostics`, `simulator`, `remediation`, `training`, `drift`, `audit`, `campus_inventory`, `telemetry`, `events`, `simulation`, `services`, `reports`, `analytics`, `security`, `integrations`, `config_management`, `changes`, `enterprise`, `system`) totaling **191 OpenAPI path entries** and **1 WebSocket endpoint (`/ws`)**.
- **Frontend:** React + TypeScript + Vite SPA in [App.tsx](file:///d:/NETGUARDIAN/frontend/src/App.tsx) with **28 page components** under `frontend/src/pages/`, theme system, Zustand state store, and 3D topology/scenario visualization.
- **Database:** SQLAlchemy ORM with SQLite (`PRAGMA foreign_keys=ON` enabled) and PostgreSQL pooling configuration in [session.py](file:///d:/NETGUARDIAN/backend/app/database/session.py).
- **Infrastructure & CI/CD:** 6-service [docker-compose.yml](file:///d:/NETGUARDIAN/docker-compose.yml), [backend/Dockerfile](file:///d:/NETGUARDIAN/backend/Dockerfile), [frontend/Dockerfile](file:///d:/NETGUARDIAN/frontend/Dockerfile), [nginx.conf](file:///d:/NETGUARDIAN/infra/nginx/nginx.conf), [.github/workflows/ci.yml](file:///d:/NETGUARDIAN/.github/workflows/ci.yml), and PowerShell backup/restore scripts.
- **Test Suites:** 33 test modules in `backend/tests/` plus [demo_runner.py](file:///d:/NETGUARDIAN/scripts/demo_runner.py).

---

## 2. Implementation Status Matrix

| Capability | Status | Evidence / Notes |
|---|---|---|
| Authentication, JWT & RBAC | **Implemented** | bcrypt (12 rounds), HS256 JWT with `iss`/`aud`/`jti`/`exp`, `UserSession` + `RefreshToken` rotation/reuse detection in [auth.py](file:///d:/NETGUARDIAN/backend/app/api/v1/auth.py) and [security.py](file:///d:/NETGUARDIAN/backend/app/core/security.py). |
| Campus Topology & Inventory | **Implemented** | 3 academic VLANs (10, 20, 30), 250 student endpoints, 250 students, 16 faculty, 6 IT staff, 274 devices/links. |
| Telemetry & Fault Simulation | **Implemented (Simulated)** | Time-varying simulated telemetry, fault injection, and strict `SIMULATION`/`LAB`/`PRODUCTION` labeling. |
| Event Correlation, RCA, Digital Twin & Blast Radius | **Implemented** | Multi-event correlation, dependency-aware RCA, Digital Twin state classification, blast-radius graph analysis. |
| Remediation & Approval Binding | **Implemented** | Allowlisted structured operations, SHA-256 canonical approval digest, per-device locking, rollback support. |
| Security Operations & Intelligence | **Implemented** | Rule-based defensive detection engine, posture scoring, security incident evidence management. |
| Configuration & Change Management | **Implemented** | Snapshot versioning, secret redaction, compliance/drift engine, multi-role change approvals. |
| Analytics & Executive Reporting | **Implemented** | Statistical trends, capacity forecasts, MTTD/MTTA/MTTR, risk scoring, executive reports. |
| Enterprise Hypothetical Architecture & 3D | **Implemented (Simulated)** | Multi-layer enterprise simulation topology and 3D visualization. |
| Network Integrations (SSH, SNMPv3, Syslog, GNS3, EVE-NG) | **Implemented with Mocks / Unverified Live** | Code and mocked unit tests exist; live physical Cisco/GNS3/EVE-NG connectivity is **NOT TESTED** without lab hardware. |
| Containerized Runtime (Docker / Postgres / Redis) | **Implemented in Config / Unverified Runtime** | Dockerfiles, Compose, and CI YAML exist; live container builds and Postgres/Redis runtime were **NOT TESTED** on host due to Docker sandbox access restrictions. |

---

## 3. Verified Weaknesses & Defects Discovered in Phase 0

1. **CRITICAL / HIGH — 24 Unauthenticated API Operations & Unauthenticated WebSocket (`/ws`):**
   - OpenAPI inspection revealed **24 endpoints** in legacy routers (`devices.py`, `interfaces.py`, `vlans.py`, `routes.py`, `topology.py`, `monitoring.py`, `incidents.py`, `drift.py`, `simulator.py`, `training.py`) missing `Depends(require_viewer)` / `require_engineer`, including **5 state-changing `PUT`/`POST` endpoints**:
     - `PUT /api/v1/incidents/{incident_id}/status`
     - `PUT /api/v1/interfaces/{interface_id}/admin-status`
     - `POST /api/v1/monitoring/poll`
     - `POST /api/v1/simulator/run`
     - `POST /api/v1/training/inject-fault`
   - `@app.websocket("/ws")` in [main.py](file:///d:/NETGUARDIAN/backend/app/main.py) accepts unauthenticated WebSocket connections.
2. **MEDIUM — Pre-existing Failing Backend Test (`test_api_devices_and_topology`):**
   - Calling `get_devices(db=db)` directly in Python fails with `TypeError: int() argument must be a string, a bytes-like object or a real number, not 'Query'` because `offset` and `limit` in [devices.py](file:///d:/NETGUARDIAN/backend/app/api/v1/devices.py) use `Query(0, ...)` as bare parameter defaults instead of `Annotated[int, Query(...)] = 0`.
3. **MEDIUM — SQLite-Only In-Place Schema Migration:**
   - [migrations.py](file:///d:/NETGUARDIAN/backend/app/database/migrations.py) returns early for non-SQLite engines (`if not str(engine.url).startswith("sqlite"): return`). Fresh PostgreSQL deployments work via `Base.metadata.create_all()`, but future PostgreSQL schema evolution lacks Alembic migrations.
4. **LOW — WebSocket Reconnection:**
   - [App.tsx](file:///d:/NETGUARDIAN/frontend/src/App.tsx) opens `/ws` once on mount without exponential backoff reconnection on disconnect.
5. **LOW — Frontend `npm audit` Findings & Bandit Medium Notices:**
   - `npm audit` flags 5 vulnerabilities (`cross-spawn`, `esbuild`/`vite`, `react-router`/`react-router-dom`); Bandit flags 7 medium notices (6 `"0.0.0.0"` route checks, 1 Paramiko `exec_command` in `ssh_connector.py`).
