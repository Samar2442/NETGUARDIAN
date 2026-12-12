# NETGUARDIAN — Milestone 14 AI Architecture & Pre-Implementation Audit

**Project:** NETGUARDIAN — SaturnX Academy  
**Workspace:** `D:\NETGUARDIAN`  
**Milestone:** 14 — AI-Powered Network Intelligence & Autonomous NOC Assistant  

---

## 1. Pre-Implementation Audit of Reusable Components

| Existing Component | Location | Reuse Strategy in Milestone 14 |
|---|---|---|
| `RootCauseAnalysisEngine` | [rca_engine.py](file:///d:/NETGUARDIAN/backend/app/engines/diagnosis/rca_engine.py) | Extended (not replaced) by `AINetworkIntelligenceEngine` to add historical incident comparison, contradicting evidence, and confidence calibration. |
| `CorrelationEngine` | [correlation_engine.py](file:///d:/NETGUARDIAN/backend/app/engines/correlation/correlation_engine.py) | Provides correlated events and incident links as grounded evidence. |
| `AnomalyDetectionService` & `PredictiveAnalyticsService` | [anomaly_detection.py](file:///d:/NETGUARDIAN/backend/app/services/anomaly_detection.py), [predictive_analytics.py](file:///d:/NETGUARDIAN/backend/app/services/predictive_analytics.py) | Reused for statistical z-score, rolling baseline, and trend analysis; extended with `AIAnomalyFeedback` false-positive tracking and model versioning. |
| `BlastRadiusEngine` & `DigitalTwinEngine` | `backend/app/engines/` | Invoked read-only by AI tools (`get_blast_radius`) to assess service/VLAN impact. |
| `SecurityDetectionEngine` & `ServiceIntelligenceService` | `backend/app/services/` | Queried read-only by AI tools (`get_security_detections`, `get_service_health`, `get_sla_summary`). |
| `RemediationEngine` & `command_validator` | [remediation_engine.py](file:///d:/NETGUARDIAN/backend/app/engines/remediation/remediation_engine.py) | Authoritative for any `AI_RECOMMENDATION` structured proposal; AI can draft proposals only using allowlisted operations and cannot approve or execute them. |
| `httpx` | [requirements.txt](file:///d:/NETGUARDIAN/backend/requirements.txt) | Used for optional external `OLLAMA` / `OPENAI_COMPATIBLE` provider calls without adding heavyweight ML frameworks. |

---

## 2. AI Architecture & Security Boundaries

```
User Question (Authenticated JWT + RBAC)
  -> Prompt Injection & Input Guard
  -> Intent Classifier + Controlled Tool Dispatcher (14 Read-Only Tools, Bounded Queries)
  -> AINetworkIntelligenceEngine (Incident, Telemetry, RCA, Topology, Drift, History)
  -> Secret Redactor (filters passwords, tokens, SNMP keys, private keys)
  -> Model Provider Abstraction (LOCAL_EVIDENCE_ENGINE default | optional OLLAMA | optional OPENAI_COMPATIBLE)
  -> Output Validator & Citation Grounding (rejects ungrounded claims, labels INSUFFICIENT_EVIDENCE / STALE)
  -> AuditLog (AI_ASSISTANT_QUERY / AI_TOOL_EXECUTION / AI_RECOMMENDATION_CREATED)
```

### Non-Negotiable Safety Boundaries
1. **Zero Autonomous Execution:** AI cannot approve changes, execute remediation, modify production devices, alter user roles, or bypass `command_validator`.
2. **No Paid External API Required:** Default `LOCAL_EVIDENCE_ENGINE` operates 100% deterministically on local database evidence when no external LLM is configured.
3. **Environment Isolation:** All AI analyses and tool outputs preserve `SIMULATION`, `LAB`, and `PRODUCTION` source tags and surface telemetry freshness warnings.
4. **Evidence Grounding:** Every conclusion cites actual database IDs (`incident_id`, `event_id`, `device_id`, `diagnosis_id`). Missing evidence returns `INSUFFICIENT_EVIDENCE`.
