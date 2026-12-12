<div align="center">

# NETGUARDIAN

### Enterprise Network Operations, Security Intelligence, Digital Twin & Controlled Change Management Platform

**Detect · Understand · Predict · Recover**

*SaturnX Academy — Enterprise Networking & Cybersecurity Engineering Platform*

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)
![Three.js](https://img.shields.io/badge/Three.js-React%20Three%20Fiber-000000?logo=threedotjs&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00)
![Status](https://img.shields.io/badge/Status-Active%20Simulation%20Platform-0ea5e9)

</div>

---

## 1. Project Overview

**NETGUARDIAN** is an enterprise-grade Network Operations Center (NOC) and Security Operations platform designed around Cisco campus architecture, approval-gated network automation, and deterministic fault simulation.

### What Problems It Addresses
- **Disconnected Monitoring & Remediation**: Connects topology, telemetry, event correlation, root-cause analysis (RCA), blast-radius impact, and approval-bound remediation in a single coherent workflow.
- **Unsafe Network Automation**: Eliminates arbitrary CLI execution by enforcing structured remediation operations, strict allowlisting, cryptographic approval-to-execution digests, per-device execution locks, and automated post-change verification/rollback.
- **Opaque Alerting**: Uses explainable, evidence-backed diagnostic rules and statistical anomaly detection rather than unverified black-box scores.
- **Architecture & Failure Visualization**: Provides interactive 3D topology exploration and deterministic 7-stage failure/recovery scenario playback without risking production hardware.

### Who Can Use It
- Network Operations Center (NOC) Engineers & Administrators
- Security Operations Center (SOC) Analysts
- Campus IT Infrastructure Teams
- Networking & Cybersecurity Students (CCNA / Enterprise Architecture Labs)

---

## 2. Key Capabilities & Implementation Status

| Capability | Status | Environment Classification | Notes |
|---|---|---|---|
| **Network Monitoring & Telemetry** | Implemented | `SIMULATION` (Live polling) / `LAB` (SNMPv3/Syslog) | 5s simulated telemetry scheduler; SNMPv3 (`pysnmp`) & Syslog collectors implemented |
| **Campus Infrastructure (3 Academic VLANs)** | Implemented | `SIMULATION` | 274 seeded devices, 250 student endpoints, 250 students, 16 faculty, 6 IT staff |
| **Enterprise Hypothetical Topology** | Implemented | `HYPOTHETICAL_SIMULATION` | Multi-layer Core, Distribution, Access, WAN, Branches, Data Center, Security Zones, Cloud |
| **3D Network & Scenario Engine** | Implemented | `HYPOTHETICAL_SIMULATION` | Lazy-loaded Three.js / React Three Fiber scenes + WebGL 2D SVG fallback |
| **Incident Management & SLA** | Implemented | `SIMULATION` / `LAB` | 6-state lifecycle, escalations, notes, timeline, 7 campus services & SLA metrics |
| **Root-Cause Analysis & Digital Twin** | Implemented | `SIMULATION` | Multi-event correlation, confidence scoring, `OBSERVED`/`SIMULATED`/`PREDICTED` states |
| **Security Operations & Compliance** | Implemented | `SIMULATION` | Rule-based threat detection, posture scoring, evidence vault, config compliance & drift |
| **Controlled Remediation & Change Mgmt** | Implemented | `SIMULATION` (`PRODUCTION` disabled) | Structured ops, self-approval block, SHA-256 approval digest, pre/postchecks, rollback |
| **Cisco SSH / GNS3 / EVE-NG** | Implemented (Offline) | `LAB` (Requires live lab) | Paramiko strict host-key verification, CredentialVault, GNS3/EVE-NG API connectors |

---

## 3. Platform Architecture

```mermaid
flowchart LR
    FE["React 18 + TypeScript + Vite<br/>(3D Three.js / ReactFlow / Dark & Light UI)"] --> API["FastAPI REST + WebSocket API<br/>(/api/v1/* & /ws)"]
    API --> AUTH["JWT Auth + Authoritative RBAC<br/>+ Rate Limiting + Security Headers"]
    AUTH --> INTEL["Intelligence Engines<br/>(Correlation, RCA, Analytics, SecOps)"]
    AUTH --> MON["Telemetry & Monitoring<br/>(Simulated Engine, SNMPv3, Syslog)"]
    AUTH --> INC["Incident & SLA Engine<br/>(Lifecycle, Escalations, Services)"]
    AUTH --> TWIN["Digital Twin & 3D Scenarios<br/>(Blast Radius, Enterprise Sim)"]
    AUTH --> CHG["Change & Remediation Engine<br/>(Allowlist, Approval Digest, Rollback)"]
    INTEL & MON & INC & TWIN & CHG --> DB[("SQLite / PostgreSQL<br/>(SQLAlchemy ORM + AuditLog)")]
    CHG --> EXT["External Integrations (Read-Only / Lab)<br/>Cisco SSH · SNMPv3 · GNS3 · EVE-NG"]
```

---

## 4. Advanced Network Architecture

NETGUARDIAN maintains **two strictly isolated simulation environments**:
1. **Seeded Campus Environment (`SIMULATION`)**: 3 academic VLANs (`10` CSE, `20` IT, `30` ECE), 250 synthetic student endpoints, 250 student records, 16 faculty, 6 IT staff, and 274 topology assets.
2. **Hypothetical Enterprise Environment (`HYPOTHETICAL_SIMULATION`)**:
   - **Core Layer**: Dual redundant L3 core switches (`ENT-CORE-SW-01` / `ENT-CORE-SW-02`) with conceptual HSRP and 40G LACP EtherChannel.
   - **Distribution Layer**: 7 building distribution switches (CSE, IT, ECE, Admin, Library, Research, Data Center) dual-homed to both cores.
   - **Access Layer**: Building access switches, wireless APs, endpoints, IP phones, printers, cameras, IoT sensors, and lab equipment.
   - **WAN & Branches**: Dual-ISP edge routers (`ENT-EDGE-RTR-01/02`), conceptual eBGP, and 2 branch offices connected via Site-to-Site IPsec VPN.
   - **Data Center**: Redundant aggregation (`ENT-DC-AGG-01/02`), compute, database, app, DNS, DHCP, NMS, backup, SAN storage, and hypervisor nodes.
   - **Security Zones**: `EXTERNAL`, `DMZ`, `INTERNAL`, `MANAGEMENT`, `SERVER`, `GUEST`, `IOT`, `SECURITY_MONITORING` with HA Firewall pair, IDS/IPS, NAC, VPN Gateway, and SIEM.
   - **Hybrid Cloud (Conceptual)**: Public/Private Cloud VPCs and Cloud App/DB services via Cloud Direct/VPN.
   - **12 Non-Overlapping VLANs**: Preserves VLANs `10`, `20`, `30` and adds Management (`100`), Servers (`110`), Storage (`120`), Admin (`130`), Guest Wi-Fi (`140`), IoT (`150`), Voice (`160`), SecOps (`170`), and DMZ (`180`).

---

## 5. 3D Simulation & Scenario Engine

- **Interactive Multi-Layer 3D Topology**: Built with `@react-three/fiber` and `@react-three/drei`, featuring zoom, pan, rotate, layer filtering, device inspection, camera reset, and fullscreen presentation mode.
- **Conceptual Packet Flow Animation**: Visualizes simulated traffic paths between any two enterprise nodes, highlighting intermediate hops, security zones crossed, and firewall inspection boundaries *(conceptual simulation, not live packet capture)*.
- **21 Deterministic 7-Stage Failure Scenarios**: Covers Core failure, ISP outage/failover, Firewall HA failover, Distribution/Access/Link failures, Congestion, Packet Loss, High CPU, DHCP/DNS/DB/App outages, Rogue DHCP, VLAN/Trunk misconfiguration, Suspicious Management Access, DDoS spike, and Hybrid Cloud failure.
- **Performance & Accessibility**: All 3D scenes are lazy-loaded, honor `prefers-reduced-motion`, and provide an automatic 2D SVG fallback when WebGL is unavailable.

---

## 6. Technology Stack

| Layer | Technologies (from `package.json` & `requirements.txt`) |
|---|---|
| **Frontend** | React 18.3, TypeScript 5.6, Vite 5.4, Tailwind CSS 3.4, Zustand 5, TanStack Query 5, React Router 6, Lucide React |
| **3D & Visualization** | Three.js, `@react-three/fiber` v8, `@react-three/drei` v9, `@xyflow/react` 12, Recharts 2.13 |
| **Backend** | Python 3.12+, FastAPI 0.115+, Uvicorn, Pydantic v2, SQLAlchemy 2.0, Alembic, NetworkX, APScheduler |
| **Database** | SQLite (local development & testing) / PostgreSQL (via `docker-compose.yml`) |
| **Network Integration** | Paramiko 3.5+ (Cisco SSH), PySNMP 7.1+ (SNMPv3), Syslog UDP/API, GNS3 & EVE-NG REST connectors |
| **Security** | PyJWT, Passlib + Bcrypt, Cryptography (Fernet CredentialVault), Security Headers Middleware, Rate Limiter |

---

## 7. Project Structure

```text
D:\NETGUARDIAN\
├── backend/
│   ├── app/
│   │   ├── api/v1/              # Versioned FastAPI routers (auth, devices, config, changes, enterprise, ...)
│   │   ├── core/                # Config, JWT/password security, RBAC dependencies, rate limiter
│   │   ├── database/            # Session, seeders, idempotent SQLite migrations
│   │   ├── engines/             # BlastRadius, Correlation, RCA, DigitalTwin, Drift, Remediation, Rollback, Verification
│   │   ├── middleware/          # HTTP security headers
│   │   ├── models/              # SQLAlchemy ORM models (base.py, __init__.py)
│   │   ├── schemas/             # Pydantic request/response schemas
│   │   ├── services/            # ConfigManagement, Compliance, ChangeManagement, EnterpriseTopology, ScenarioEngine, Telemetry, SecOps, Integrations
│   │   └── main.py              # FastAPI application entrypoint
│   ├── tests/                   # Pytest unit, security, integration, and API test suites
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/          # 3D scenes, design-system, layout (Navbar, Sidebar), topology nodes
│   │   ├── context/             # ThemeContext (dark/light/system)
│   │   ├── hooks/               # use3D (WebGL & reduced-motion detection)
│   │   ├── pages/               # 24 React pages including Landing, Compliance, ChangeMgmt, Enterprise, Scenarios
│   │   ├── services/            # Typed API client (api.ts)
│   │   └── store/               # Zustand auth/environment state
│   └── package.json
├── docs/                        # Architecture, Topology, 3D, Scenarios, Security, Installation, API Reference
├── scripts/
│   └── demo_runner.py           # 19-step end-to-end acceptance workflow runner
├── .env.example
├── docker-compose.yml
└── README.md
```

---

## 8. Installation & Setup (Windows PowerShell)

See [`docs/INSTALLATION.md`](docs/INSTALLATION.md) for full details.

```powershell
# 1. Backend setup
cd D:\NETGUARDIAN\backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt

# 2. Seed database & start API
$env:PYTHONPATH = "D:\NETGUARDIAN\backend"
python -m app.database.seed
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# 3. Frontend setup (new terminal)
cd D:\NETGUARDIAN\frontend
npm install
npm run dev
```

Or via Docker Compose:
```powershell
docker-compose up --build -d
```

---

## 9. Environment Configuration

Copy `.env.example` to `.env` and configure values securely. **Never commit real secrets or passwords.**
Key variables include `ENVIRONMENT` (`DEV`/`PROD`), `SECRET_KEY`, `INTEGRATION_ENCRYPTION_KEY`, `ADMIN_PASSWORD`, `ENGINEER_PASSWORD`, `VIEWER_PASSWORD`, `BACKEND_CORS_ORIGINS`, `ALLOW_REAL_SSH`, and `PRODUCTION_EXECUTION_ENABLED` (disabled by default).

---

## 10. API Documentation & Testing

Interactive OpenAPI / Swagger documentation is available at `http://127.0.0.1:8000/docs` when the backend is running. See [`docs/API_REFERENCE.md`](docs/API_REFERENCE.md).

```powershell
# Run full backend test suite
$env:PYTHONPATH = "backend"; $env:TESTING = "true"
.\backend\venv\Scripts\python.exe -m pytest -v backend/tests

# Run 19-step end-to-end demo runner
$env:PYTHONPATH = "backend"; $env:TESTING = "true"
.\backend\venv\Scripts\python.exe scripts/demo_runner.py

# Frontend TypeScript check & production build
cd D:\NETGUARDIAN\frontend
npx tsc --noEmit
npm run build
```

---

## 11. Security Model, Roadmap & Limitations

- **Security Model** ([`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md)): Authoritative DB-backed RBAC (`admin`, `network_engineer`, `viewer`), Fernet-encrypted `CredentialVault`, strict SSH host-key fingerprint verification, allowlisted remediation commands, SHA-256 approval digests, self-approval prevention, and immutable-style audit logging.
- **Limitations**:
  - Live Cisco SSH, SNMPv3 polling, and GNS3/EVE-NG synchronization are implemented in code and tested with mocks, but **require live lab hardware/servers for physical validation**.
  - NETCONF/RESTCONF capabilities are reported as unsupported unless explicitly available on target devices.
  - `PRODUCTION` change/remediation execution is disabled by default.
  - Simulated telemetry, conceptual packet flows, and hypothetical routing concepts (OSPF/BGP/HSRP) do not execute real routing protocols on hardware.
- **License**: No `LICENSE` file is currently present in the repository. Contact the SaturnX Academy project maintainers regarding usage and distribution rights.
