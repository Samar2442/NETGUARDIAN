<div align="center">

# NETGUARDIAN — Release 1.0

### Enterprise Network Operations, Security Intelligence, Digital Twin, AI Copilot & Controlled Self-Healing Platform

**Detect · Understand · Predict · Recover**

*SaturnX Academy — Enterprise Networking & Cybersecurity Engineering Platform*

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)
![Three.js](https://img.shields.io/badge/Three.js-React%20Three%20Fiber-000000?logo=threedotjs&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00)
![Release](https://img.shields.io/badge/Release-1.0.0-10b981)

</div>

---

## 1. Project Overview

**NETGUARDIAN** is an enterprise-grade Network Operations Center (NOC) and Security Operations platform connecting campus/enterprise network topology, real-time/simulated telemetry, event correlation, root-cause analysis (RCA), Digital Twin simulation, AI investigation, predictive capacity planning, and approval-gated remediation into one unified system.

### Key Capabilities
- **Unified NOC Dashboard & 6-Section Navigation:** 12 real database-backed operational pillars with `SIMULATION`/`LAB`/`PRODUCTION` and department filters.
- **Campus & Enterprise Topology + 3D Visualization:** 274 campus devices (3 academic VLANs, 250 student endpoints/students, 16 faculty, 6 IT staff) plus multi-layer enterprise hypothetical architecture and interactive Three.js 3D scenarios.
- **Incident Lifecycle, RCA & Digital Twin:** 6-state incident workflow, dependency-aware RCA, blast-radius analysis, SLA monitoring, and `OBSERVED`/`SIMULATED`/`PREDICTED` state separation.
- **AI NOC Assistant & Predictive Self-Healing:** Evidence-grounded AI copilot (`LOCAL_EVIDENCE_ENGINE` default with optional `OLLAMA`/`OPENAI_COMPATIBLE`), 14 controlled read-only tools, failure forecasting, capacity planning (`7/30/90/180` days), and 4-level circuit-breaker-protected self-healing.
- **Enterprise Security & Controlled Remediation:** JWT + server-side session revocation + refresh-token reuse detection, RBAC (`viewer`, `network_engineer`, `admin`), Redis distributed rate limiting, SHA-256 approval-to-execution binding, non-self-approval (`proposed_by != approved_by`), and `PRODUCTION` execution disabled by default.
- **Device & Virtual Lab Integrations:** Paramiko SSH (mandatory SHA-256 host-key pinning), `pysnmp` SNMPv3 (`authPriv`), controlled Syslog ingestion, and GNS3/EVE-NG connectors.

---

## 2. System Architecture

```mermaid
flowchart LR
    UI["React + TypeScript + Three.js UI"] -->|"HTTPS / WSS (JWT)"| Proxy["Nginx Reverse Proxy"]
    Proxy --> API["FastAPI Backend (29 v1 Routers)"]
    API --> Auth["JWT Sessions + RBAC + Redis Rate Limiter"]
    API --> Engines["Correlation / RCA / Digital Twin / Blast Radius"]
    API --> AI["AI NOC Assistant & Predictive / Self-Healing"]
    API --> Rem["Allowlisted Remediation + Approval Binding"]
    API --> DB[("SQLite (Dev) / PostgreSQL (Prod)")]
    Worker["Background Worker (Redis Queue)"] --> DB
    Worker --> Redis[("Redis")]
    API -.->|"LAB Mode Only"| Lab["Cisco SSH / SNMPv3 / Syslog / GNS3 / EVE-NG"]
```

---

## 3. Quick Start (Local Development)

### Backend (Windows PowerShell)
```powershell
cd D:\NETGUARDIAN\backend
python -m venv venv
.\venv\Scripts\pip.exe install -r requirements.txt
$env:SECRET_KEY="replace-with-random-64-char-secret"
.\venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

### Frontend
```powershell
cd D:\NETGUARDIAN\frontend
npm install
npm run dev
```

### 19-Step Acceptance Demo & Tests
```powershell
cd D:\NETGUARDIAN
.\backend\venv\Scripts\python.exe scripts\demo_runner.py
cd D:\NETGUARDIAN\backend
.\venv\Scripts\pytest.exe -q tests
```

---

## 4. Docker Deployment & Operations

- Production Compose stack (`proxy`, `frontend`, `backend`, `worker`, `postgres`, `redis`): [docker-compose.yml](file:///d:/NETGUARDIAN/docker-compose.yml)
- Health & Observability: `/health/live`, `/health/ready`, `/metrics`, `/api/v1/system/deployment`
- Backup & Restore: [backup_database.ps1](file:///d:/NETGUARDIAN/scripts/backup_database.ps1) and [restore_database.ps1](file:///d:/NETGUARDIAN/scripts/restore_database.ps1)

---

## 5. Documentation & Governance

- [DEMO_GUIDE.md](file:///d:/NETGUARDIAN/docs/DEMO_GUIDE.md) — Step-by-step demonstration instructions
- [SECURITY.md](file:///d:/NETGUARDIAN/SECURITY.md) & [SECURITY_HARDENING.md](file:///d:/NETGUARDIAN/docs/SECURITY_HARDENING.md) — Security architecture & controls
- [PRODUCTION_DEPLOYMENT.md](file:///d:/NETGUARDIAN/docs/PRODUCTION_DEPLOYMENT.md) & [DISASTER_RECOVERY.md](file:///d:/NETGUARDIAN/docs/DISASTER_RECOVERY.md)
- [AI_SECURITY_GOVERNANCE.md](file:///d:/NETGUARDIAN/docs/AI_SECURITY_GOVERNANCE.md) & [SELF_HEALING_AUTOMATION.md](file:///d:/NETGUARDIAN/docs/SELF_HEALING_AUTOMATION.md)
- [CHANGELOG.md](file:///d:/NETGUARDIAN/CHANGELOG.md) & [CONTRIBUTING.md](file:///d:/NETGUARDIAN/CONTRIBUTING.md)
- [FINAL_RELEASE_REPORT.md](file:///d:/NETGUARDIAN/docs/FINAL_RELEASE_REPORT.md)

---

## 6. Known Limitations

- **Live Hardware / Virtual Lab Connectivity (`NOT TESTED`):** Physical Cisco IOS/IOS-XE switches, live SNMPv3 agents, GNS3, and EVE-NG servers were not reachable in the validation sandbox; live integration tests remain `NOT TESTED` pending lab hardware access.
- **Docker Container Runtime (`NOT TESTED`):** Docker Compose YAML syntax is validated, but live multi-container builds and PostgreSQL/Redis runtime execution require a host with Docker daemon access.
- **Frontend Dependencies:** `npm audit` reports 5 vulnerabilities in build/routing dependencies (`vite`, `esbuild`, `react-router-dom`, `cross-spawn`) scheduled for a dedicated major-version upgrade window.
