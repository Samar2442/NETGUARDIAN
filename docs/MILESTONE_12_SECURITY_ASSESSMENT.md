# NETGUARDIAN — Milestone 12 Security Assessment
## Comprehensive Application, API, Cryptographic & Integration Security Review

**Project:** NETGUARDIAN — SaturnX Academy  
**Workspace:** `D:\NETGUARDIAN`  
**Assessment Method:** Automated security test execution ([test_milestone12_security_assessment.py](file:///d:/NETGUARDIAN/backend/tests/test_milestone12_security_assessment.py)), OpenAPI route security enumeration, static analysis (`bandit`, `ruff`), and dependency audits (`pip-audit`, `npm audit`).

---

## 1. Authentication & Session Security Results

Verified in [test_milestone12_security_assessment.py](file:///d:/NETGUARDIAN/backend/tests/test_milestone12_security_assessment.py) (`4 passed` in `10.61s`):
- Invalid credentials & unknown username return identical `401` responses (username enumeration resistance).
- Missing credentials, expired JWTs, modified signatures, `alg=none` tokens, and invalid `iss` claims are rejected with `401`.
- Disabled users (`is_active=False`) are rejected at login.
- Refresh token rotation issues a new refresh token and revokes the previous one; replaying a rotated refresh token triggers **reuse detection** and revokes all user sessions.
- `/api/v1/auth/logout` revokes the server-side `UserSession` (`jti`), immediately invalidating subsequent requests using that access token.

---

## 2. Permission Matrix (Verified)

| Endpoint / Action | Unauthenticated | Viewer | Network Engineer | Admin |
|---|---|---|---|---|
| `GET /api/v1/audit` | `401` | `200` (Auditor read-only) | `200` | `200` |
| `POST /api/v1/remediation` (propose) | `401` | `403` | `201` | `201` |
| `POST /api/v1/remediation/{id}/approve` | `401` | `403` | `403` | `200` |
| `POST /api/v1/integrations/credentials` | `401` | `403` | `403` | `201` |
| `GET /api/v1/devices`, `/incidents`, `/topology`, `/vlans`, `/monitoring/*` | **`200` (DEFECT)** | `200` | `200` | `200` |
| `PUT /api/v1/incidents/{id}/status`, `PUT /api/v1/interfaces/{id}/admin-status`, `POST /api/v1/monitoring/poll`, `POST /api/v1/simulator/run`, `POST /api/v1/training/inject-fault` | **`200` (DEFECT)** | `200` | `200` | `200` |
| `WS /ws` | **Accepted (DEFECT)** | Accepted | Accepted | Accepted |

---

## 3. Security Findings

### Finding SEC-01 — CRITICAL: 24 Legacy API Endpoints Missing Authentication & RBAC Guards
- **Affected Components:** [devices.py](file:///d:/NETGUARDIAN/backend/app/api/v1/devices.py), [interfaces.py](file:///d:/NETGUARDIAN/backend/app/api/v1/interfaces.py), [vlans.py](file:///d:/NETGUARDIAN/backend/app/api/v1/vlans.py), [routes.py](file:///d:/NETGUARDIAN/backend/app/api/v1/routes.py), [topology.py](file:///d:/NETGUARDIAN/backend/app/api/v1/topology.py), [monitoring.py](file:///d:/NETGUARDIAN/backend/app/api/v1/monitoring.py), [incidents.py](file:///d:/NETGUARDIAN/backend/app/api/v1/incidents.py), [drift.py](file:///d:/NETGUARDIAN/backend/app/api/v1/drift.py), [simulator.py](file:///d:/NETGUARDIAN/backend/app/api/v1/simulator.py), [training.py](file:///d:/NETGUARDIAN/backend/app/api/v1/training.py).
- **Evidence:** OpenAPI schema enumeration (`m.app.openapi()`) showed 24 non-auth, non-health endpoints with no security dependencies, including 5 state-changing `PUT`/`POST` routes (`PUT /incidents/{id}/status`, `PUT /interfaces/{id}/admin-status`, `POST /monitoring/poll`, `POST /simulator/run`, `POST /training/inject-fault`).
- **Impact:** Unauthenticated attackers can enumerate campus infrastructure, alter interface/incident states, trigger polling cycles, or inject training faults.
- **Recommended Correction:** Add `Depends(require_viewer)` to read routes and `Depends(require_engineer)` to state-changing routes (while preserving direct Python function call compatibility in tests).
- **Verification Status:** Scheduled for Task 3A remediation and regression testing.

### Finding SEC-02 — HIGH: Unauthenticated WebSocket Endpoint (`/ws`)
- **Affected Component:** [main.py](file:///d:/NETGUARDIAN/backend/app/main.py) (`websocket_endpoint`).
- **Evidence:** `@app.websocket("/ws")` calls `await ws_manager.connect(websocket)` without verifying a JWT token.
- **Impact:** Unauthenticated clients can subscribe to live telemetry and health broadcasts.
- **Recommended Correction:** Require a valid JWT token (query parameter `?token=` or `Sec-WebSocket-Protocol` / `Authorization` header) in production/non-test mode, or validate token when provided and enforce auth on `/ws` with frontend token support.
- **Verification Status:** Scheduled for Task 3A evaluation & fix.

### Finding SEC-03 — MEDIUM: Same-Database Cryptographic Integrity Limitation
- **Affected Components:** [remediation_engine.py](file:///d:/NETGUARDIAN/backend/app/engines/remediation/remediation_engine.py), `AuditLog`, `ConfigSnapshot`.
- **Evidence:** Approval digests (`SHA-256`) and config hashes are stored in the same SQLite/PostgreSQL database as the payload rows.
- **Impact:** While application-layer tampering is detected (verified in `test_rbac_permission_matrix_and_self_approval`, where modifying `parameters` in DB caused `/execute` to reject with `409`), a privileged attacker with direct DB write access could recompute both the payload and the digest unless HMAC/external KMS signing or append-only WORM audit storage is used.
- **Recommended Correction:** For high-assurance production, sign approval digests with an HMAC key stored outside the database or ship audit logs to an external immutable SIEM.

### Finding SEC-04 — MEDIUM: Frontend Dependency Vulnerabilities (`npm audit`)
- **Affected Component:** `frontend/package-lock.json`
- **Evidence:** `npm audit --audit-level=high` reported 5 vulnerabilities (2 moderate, 2 high, 1 critical) in `cross-spawn`, `esbuild`/`vite`, and `react-router`/`react-router-dom`.
- **Recommended Correction:** Schedule a dedicated major-version upgrade window for `vite` and `react-router-dom` with full UI regression testing.

### Finding SEC-05 — LOW: Bandit Static Analysis Notices
- **Affected Components:** `seed.py`, `compliance_engine.py`, `ssh_connector.py`.
- **Evidence:** `bandit -r backend/app -ll -q` reported 0 High, 7 Medium (6 on `"0.0.0.0"` default route strings in network simulation/compliance rules, 1 on Paramiko `exec_command` in `ssh_connector.py` where commands are strictly allowlisted).
- **Verification Status:** False positives / mitigated by strict command allowlisting; no arbitrary shell execution found.

### Finding SEC-06 — INFORMATIONAL: Network Integration Security Posture
- SSH host-key verification, SNMPv3 `authPriv` enforcement (no silent downgrade to v1/v2c), approved CIDR checks, `CredentialVault` Fernet encryption, and secret redaction are implemented in code and verified with mocked unit tests.
- Live hardware/virtual lab connectivity (Cisco IOS/IOS-XE, GNS3, EVE-NG, live SNMPv3, live Syslog) is **NOT TESTED** due to absence of physical/virtual lab infrastructure in this environment.
