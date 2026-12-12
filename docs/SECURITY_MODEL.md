# Security Model

1. **Authentication & RBAC**: JWT tokens verified against authoritative database `User.role` (`admin`, `network_engineer`, `viewer`). Role tampering in JWT claims triggers a `ROLE_ESCALATION_ATTEMPT` audit record and `401`.
2. **Credential Protection**: Lab credentials are encrypted with Fernet in `CredentialVault` and never returned in API responses or logs.
3. **Configuration Secret Redaction**: `redact_sensitive_config()` redacts passwords, secrets, SNMP communities, and private keys before returning configuration snapshots via API.
4. **Command Allowlisting & Approval Binding**:
   - Remediation and Change Management accept only structured operations (`RemediationOperation` enum).
   - Approvals are bound via SHA-256 `approval_digest`. Modifying a proposal or change request invalidates approval.
   - Self-approval on Change Requests is blocked (`SelfApprovalError`).
5. **Execution Locks & Environment Isolation**: Per-device locking prevents concurrent conflicting changes; `PRODUCTION` execution is disabled by default.
