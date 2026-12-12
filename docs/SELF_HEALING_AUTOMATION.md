# NETGUARDIAN — Self-Healing Automation & Safety Guide

**Project:** NETGUARDIAN — SaturnX Academy  
**Workspace:** `D:\NETGUARDIAN`  

---

## 1. Four-Level Automation Safety Model
Implemented in [self_healing_engine.py](file:///d:/NETGUARDIAN/backend/app/services/self_healing_engine.py):
- **LEVEL_0_OBSERVE:** Detects condition and logs observation only.
- **LEVEL_1_RECOMMEND:** Drafts structured `RemediationProposal` (`PENDING_APPROVAL`).
- **LEVEL_2_HUMAN_APPROVED:** Requires explicit human administrator approval before execution.
- **LEVEL_3_RESTRICTED_AUTOMATION:** Permitted only for reversible, low-risk operations on authorized `LAB` (or `SIMULATION`) devices. Prohibited in `PRODUCTION`.

## 2. Circuit Breaker & Pre-Execution Validation
- **Global Controls:** `PAUSE`, `RESUME`, `EMERGENCY_STOP`, `RESET_BREAKER` (`admin` only via `/api/v1/self-healing/control`).
- **Stale Telemetry Rejection:** Blocks automation if device telemetry is `STALE`, `MISSING`, or `UNKNOWN`.
- **Cooldown & Duplicate-Trigger Protection:** Prevents repeated policy execution within `cooldown_seconds`.
- **Digital Twin Pre-Validation:** Evaluates blast radius and simulated impact prior to execution (explicitly advisory, not proof of hardware behavior).
- **Fresh Recovery Verification:** Marks `RECOVERY_VERIFIED` only when execution succeeds AND post-execution telemetry is `FRESH`.
