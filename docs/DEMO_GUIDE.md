# NETGUARDIAN — Enterprise Demonstration Guide

**Project:** NETGUARDIAN — SaturnX Academy  
**Workspace:** `D:\NETGUARDIAN`  

---

## 1. Prerequisites & Demo Credentials Setup
Set non-default environment credentials before starting the backend (never commit `.env` or production secrets):
```powershell
$env:SECRET_KEY="replace-with-random-64-char-secret"
$env:ADMIN_PASSWORD="ChangeMeAdmin!2026"
$env:ENGINEER_PASSWORD="ChangeMeEngineer!2026"
$env:VIEWER_PASSWORD="ChangeMeViewer!2026"
```

## 2. Starting the Platform (Local Development)
**Backend:**
```powershell
cd D:\NETGUARDIAN\backend
.\venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```
**Frontend:**
```powershell
cd D:\NETGUARDIAN\frontend
npm run dev
```

## 3. Running the Deterministic 19-Step Acceptance Demo
```powershell
cd D:\NETGUARDIAN
.\backend\venv\Scripts\python.exe scripts\demo_runner.py
```
Expected result: `NETGUARDIAN ACCEPTANCE CRITERIA: 100% SUCCESS` (exit `0`), demonstrating fault injection, syslog/telemetry ingestion, correlation, RCA, Digital Twin, remediation proposal, human approval, `SIMULATION` execution, verification, incident resolution, and `AuditLog` entries.

## 4. Interactive UI Walkthrough (All Simulated Operations Clearly Labeled)
1. **Unified NOC Dashboard (`/`):** View all 12 NOC pillars with Environment (`SIMULATION`/`LAB`) and Department (`CSE`/`IT`/`ECE`) filters.
2. **Campus & Enterprise Topology (`/topology`, `/enterprise`, `/scenarios`):** Explore 274 campus nodes and 3D enterprise layers.
3. **AI NOC Assistant (`/ai-assistant`):** Ask operational questions; inspect grounded `evidence_ids` and advisory `AI_RECOMMENDATION` controls.
4. **Predictive & Self-Healing (`/predictive-ops`):** Review failure forecasts (`PREDICTED`), capacity horizons, policy safety levels, and circuit-breaker controls.

## 5. Recovery / Reset
To reset the local SQLite development database cleanly, stop the backend, remove `netguardian.db`, and restart `uvicorn` (which runs `Base.metadata.create_all`, `run_safe_migrations`, and idempotent seeding).
