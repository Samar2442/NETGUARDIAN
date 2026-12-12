# NETGUARDIAN — Lab Failure & Controlled Remediation Validation

**Project:** NETGUARDIAN — SaturnX Academy  
**Workspace:** `D:\NETGUARDIAN`  

---

## 1. Controlled Remediation & Self-Approval Guardrails

Verified in [remediation_engine.py](file:///d:/NETGUARDIAN/backend/app/engines/remediation/remediation_engine.py) and [test_milestone13_lab_validation.py](file:///d:/NETGUARDIAN/backend/tests/test_milestone13_lab_validation.py):
- **Separation of Duties:** `RemediationProposal.proposed_by` is recorded on creation; `approve_proposal()` raises `ApprovalBindingError` (`409 Conflict`) if `proposed_by == approved_by`.
- **LAB Mode Boundary:** `execution_mode="LAB"` is restricted to `settings.AUTHORIZED_LAB_DEVICES` (`403` otherwise).
- **PRODUCTION Disabled:** `execution_mode="PRODUCTION"` is disabled by default (`403`).
- **Approval Digest & Locking:** SHA-256 canonical approval digest is recomputed before execution; per-device locks prevent concurrent conflicting changes; pre-execution `ConfigSnapshot` is captured.

---

## 2. Live Lab Failure Scenarios (`NOT TESTED` Without Hardware)

Because no physical Cisco IOS/IOS-XE switches, GNS3 server, or EVE-NG server are reachable in this environment, live execution of the 12 physical/virtual lab failure scenarios (access interface shutdown, distribution uplink failure, VLAN mismatch, trunk pruning, high CPU, congestion, packet loss, router/firewall reachability loss, DNS/DHCP outage, redundant path failover) is classified **`NOT TESTED`**.

Mocked unit and simulation-mode pipeline tests pass (`235 passed` in backend suite; `19-step demo_runner.py` 100% pass).
