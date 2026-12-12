# Changelog

## [1.0.0] — 2026-12-12
### Added
- **Unified Enterprise NOC Experience (Milestone 16):** Consolidated 6-section navigation (`Overview`, `Infrastructure`, `Operations`, `Security`, `Intelligence`, `Management`), 12-pillar real-data NOC dashboard with Environment and Department filters, Release 1.0 documentation (`DEMO_GUIDE.md`, `RELEASE_1_0_CHECKLIST.md`, `FINAL_RELEASE_REPORT.md`).
- **Predictive Operations & Self-Healing (Milestone 15):** `PredictiveFailureEngine`, `NetworkCapacityEngine`, `SelfHealingEngine` with 4 safety levels (`LEVEL_0`–`LEVEL_3`), circuit breaker, Digital Twin pre-checks, and `PredictiveOperationsPage.tsx`.
- **AI NOC Intelligence & Copilot (Milestone 14):** `AINetworkIntelligenceEngine`, `AIGovernance` (redaction, prompt-injection blocking, `LOCAL_EVIDENCE_ENGINE` / optional `OLLAMA` & `OPENAI_COMPATIBLE`), 14 controlled read-only tools, and `AINocAssistantPage.tsx`.
- **Real-World Lab Integration Hardening (Milestone 13):** SNMPv3 counter-delta/wraparound math, remediation self-approval guard (`proposed_by != approved_by`), upgraded `NetworkIntegrationPage.tsx`.
- **Enterprise QA & Security Hardening (Milestones 11–12):** Redis distributed rate limiting with safe fallback, server-side JWT session & refresh-token reuse detection, authenticated `/ws` WebSocket, RBAC enforcement on all legacy endpoints, structured JSON logging, `/health/live`, `/health/ready`, `/metrics`, PostgreSQL pooling, and PowerShell backup/restore scripts.
- **Core Platform (Milestones 1–10):** Campus 3-tier topology (274 devices, 3 academic VLANs, 250 student endpoints/students, 16 faculty, 6 IT staff), Enterprise 3D topology & scenario engine, Incident Lifecycle, RCA, Digital Twin, Blast Radius, Security Operations, Config Compliance/Drift, Change Management, and Executive Reporting.
