# NETGUARDIAN — AI Security & Governance Policy

**Project:** NETGUARDIAN — SaturnX Academy  
**Workspace:** `D:\NETGUARDIAN`  

---

## 1. Human Oversight & Execution Boundaries
- **Advisory Only:** AI (`AINetworkIntelligenceEngine`, `AINocAssistant`) can explain, analyze, compare historical incidents, and draft `AI_RECOMMENDATION` proposals.
- **Prohibited Autonomous Actions:** AI cannot approve remediations, execute `LAB` or `PRODUCTION` changes, disable security controls, alter RBAC roles, or run arbitrary SQL/CLI commands.
- **Authoritative Validator:** Every `AI_RECOMMENDATION` proposal passes through `RemediationEngine.create_structured_proposal()` and `command_validator`, requires a distinct human administrator's approval (`proposed_by != approved_by`), and binds to a SHA-256 canonical approval digest.

## 2. Privacy, Redaction & Prompt Injection Controls
- **Secret Redaction:** `redact_sensitive_data()` in [ai_governance.py](file:///d:/NETGUARDIAN/backend/app/services/ai_governance.py) strips `password`, `hashed_password`, `encrypted_password`, `encrypted_secret`, `secret`, `secret_key`, `api_key`, `access_token`, `refresh_token`, `private_key`, `snmp_auth_key`, `snmp_priv_key`, and `Bearer <token>` before model calls and responses.
- **Prompt Injection Defense:** `detect_prompt_injection()` blocks instruction-override, secret-exfiltration, and SQL/shell injection attempts (`400`) and logs `AI_PROMPT_INJECTION_BLOCKED` in `AuditLog`.
- **Per-Tool RBAC & Bounded Queries:** `AINocAssistant.TOOL_RBAC` enforces role permissions on every tool and caps `limit <= 50`.
