# API Reference Summary

All endpoints are prefixed with `/api/v1` and protected by JWT authentication and RBAC. Full interactive schemas are served at `/docs`.

- **Auth**: `/auth/login`, `/auth/me`
- **Topology & Campus**: `/topology`, `/topology/links`, `/topology/campus-overview`, `/topology/validate`, `/vlans`, `/devices`, `/interfaces`, `/routes`
- **Campus Inventory**: `/campus/students`, `/campus/faculty`, `/campus/it-personnel`, `/campus/inventory/overview`
- **Telemetry & Monitoring**: `/telemetry/overview`, `/telemetry/devices`, `/telemetry/faults/inject`, `/monitoring/overview`
- **Incidents, RCA & Services**: `/incidents`, `/incidents/{id}/assign`, `/incidents/{id}/transition`, `/diagnostics/run`, `/services`, `/sla/overview`
- **Security Operations**: `/security/overview`, `/security/detections`, `/security/assessments/vlans`, `/security/incidents`
- **Integrations & Labs**: `/integrations/profiles`, `/integrations/telemetry/health`, `/integrations/labs/servers`, `/integrations/validation-report`
- **Config, Compliance & Drift**: `/config/backups`, `/config/compare`, `/config/restore-preview`, `/config/compliance/overview`, `/config/compliance/results`, `/config/drift/detect/{device_id}`, `/config/drift/history`
- **Change Management**: `/changes/overview`, `/changes`, `/changes/{id}/submit`, `/changes/{id}/approve`, `/changes/{id}/precheck`, `/changes/{id}/execute`, `/changes/{id}/verify`, `/changes/{id}/rollback`, `/changes/{id}/timeline`
- **Enterprise & Scenarios**: `/enterprise/topology`, `/enterprise/vlans-ip-plan`, `/enterprise/validate`, `/enterprise/path-trace`, `/enterprise/scenarios`, `/enterprise/scenarios/{key}/run`
