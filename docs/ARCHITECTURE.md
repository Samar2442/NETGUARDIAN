# NETGUARDIAN Architecture

## System Overview

NETGUARDIAN uses a layered architecture separating presentation, API security, network intelligence engines, configuration/change governance, and persistence.

```mermaid
flowchart TB
    UI["React 18 + TypeScript + Tailwind + Three.js"] --> GW["FastAPI (/api/v1)"]
    GW --> SEC["JWT + Authoritative RBAC + Rate Limiting"]
    SEC --> SVC["Services Layer<br/>(Telemetry, SecOps, Config, Compliance, ChangeMgmt, EnterpriseTopology, Scenarios)"]
    SVC --> ENG["Core Engines<br/>(Correlation, RCA, DigitalTwin, BlastRadius, Remediation, Rollback, Verification)"]
    ENG --> DB[("SQLAlchemy ORM<br/>SQLite / PostgreSQL")]
    SVC --> LAB["Lab Connectors<br/>(Paramiko SSH, PySNMPv3, GNS3, EVE-NG)"]
```

## Environment Isolation
- **`SIMULATION`**: Seeded campus environment (274 devices, 3 academic VLANs, 250 students) and synthetic telemetry.
- **`HYPOTHETICAL_SIMULATION`**: Multi-tier enterprise architecture and 7-stage deterministic scenario demonstrations.
- **`LAB`**: Explicitly approved GNS3/EVE-NG or lab Cisco devices via `DeviceConnectionProfile` and `CredentialVault`.
- **`PRODUCTION`**: Disabled by default (`PRODUCTION_EXECUTION_ENABLED=False`).
