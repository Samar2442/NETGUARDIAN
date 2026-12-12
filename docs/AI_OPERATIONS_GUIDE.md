# NETGUARDIAN — AI Operations Guide

**Project:** NETGUARDIAN — SaturnX Academy  
**Workspace:** `D:\NETGUARDIAN`  

---

## 1. Provider Configuration (Environment Variables)

| Variable | Default | Description |
|---|---|---|
| `AI_PROVIDER` | `LOCAL_EVIDENCE_ENGINE` | `LOCAL_EVIDENCE_ENGINE`, `OLLAMA`, or `OPENAI_COMPATIBLE`. No paid API required by default. |
| `AI_MODEL_NAME` | `netguardian-ai-v1.0` | Model identifier reported in audit and investigation records. |
| `AI_ENDPOINT_URL` | `None` | Optional URL for local Ollama (`http://localhost:11434`) or OpenAI-compatible endpoint. |
| `AI_API_KEY` | `None` | Optional API key (never hardcoded; set via environment secret). |
| `AI_TIMEOUT_SECONDS` | `10` | HTTP timeout before falling back to `LOCAL_EVIDENCE_ENGINE`. |
| `AI_RETENTION_DAYS` | `30` | Retention policy target for `AIInvestigationRecord`. |

## 2. Controlled Tool Inventory (14 Tools)
1. `get_network_health`
2. `get_device_status`
3. `get_device_telemetry`
4. `get_active_incidents`
5. `get_incident_details`
6. `get_root_cause_analysis`
7. `get_blast_radius`
8. `get_service_health`
9. `get_security_detections`
10. `get_configuration_drift`
11. `search_historical_incidents`
12. `get_pending_remediations`
13. `get_change_request_status` (`admin`, `network_engineer` only)
14. `get_sla_summary`
