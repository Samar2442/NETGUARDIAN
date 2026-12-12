# NETGUARDIAN — Milestone 13 Lab Readiness & Pre-Implementation Audit

**Project:** NETGUARDIAN — SaturnX Academy  
**Workspace:** `D:\NETGUARDIAN`  
**Audit Date:** 2026-12-12  

---

## 1. Inspected Integration & Remediation Architecture

| Component | File | Verified Capabilities |
|---|---|---|
| API Router | [integrations.py](file:///d:/NETGUARDIAN/backend/app/api/v1/integrations.py) | Admin-only credential vault, profile CRUD, connection test, capability discovery, SNMPv3 poll, Syslog ingest, GNS3/EVE-NG server registration & discovery, validation report. |
| SSH Connector | [ssh_connector.py](file:///d:/NETGUARDIAN/backend/app/services/ssh_connector.py) | Paramiko `_StrictFingerprintPolicy` (mandatory SHA-256 host-key pinning), read-only command allowlist (`show version`, `show ip interface brief`, `show vlan brief`, etc.), structured output parsers. |
| SNMPv3 Collector | [snmpv3_collector.py](file:///d:/NETGUARDIAN/backend/app/services/snmpv3_collector.py) | `pysnmp` v3arch (`authPriv` / `authNoPriv` in LAB, `authPriv` enforced in PRODUCTION, no v1/v2c downgrade), MIB-II interface table & Cisco enterprise CPU/memory OIDs. |
| Syslog Collector | [syslog_collector.py](file:///d:/NETGUARDIAN/backend/app/services/syslog_collector.py) | Controlled HTTP Syslog ingestion, message size limits, sanitization, severity/facility parsing, deduplication. |
| GNS3 / EVE-NG Connectors | [gns3_connector.py](file:///d:/NETGUARDIAN/backend/app/services/gns3_connector.py), `virtual_lab_manager.py` | GNS3 project/node/link discovery (`environment="LAB"`), EVE-NG lab/node discovery (explicitly marks counter polling & config push unsupported). |
| Integration Validator | [integration_validator.py](file:///d:/NETGUARDIAN/backend/app/services/integration_validator.py) | Honest status reporting (`NOT_CONFIGURED`, `NOT_CONNECTED`, `CONNECTION_FAILED`, `AUTHENTICATION_FAILED`, `CONNECTED`, `PARTIALLY_SUPPORTED`, `VALIDATED`). |
| Telemetry Normalizer | [telemetry_normalizer.py](file:///d:/NETGUARDIAN/backend/app/services/telemetry_normalizer.py) | `SIMULATION`/`LAB`/`PRODUCTION` source isolation, `FRESH`/`STALE`/`MISSING`/`UNKNOWN` freshness classification. |
| Remediation & Rollback | [remediation_engine.py](file:///d:/NETGUARDIAN/backend/app/engines/remediation/remediation_engine.py), [rollback_engine.py](file:///d:/NETGUARDIAN/backend/app/engines/rollback/rollback_engine.py) | Allowlisted structured operations, SHA-256 approval binding, per-device locks, `LAB` allowlist (`AUTHORIZED_LAB_DEVICES`), `PRODUCTION` disabled by default. |
| Frontend Dashboard | [NetworkIntegrationPage.tsx](file:///d:/NETGUARDIAN/frontend/src/pages/NetworkIntegrationPage.tsx) | Displays integration validation report, connection profiles, virtual lab servers, and syslog feed. |

---

## 2. Gaps Identified for Milestone 13

1. **Live Lab Infrastructure Unavailable Locally:** Port probe on `127.0.0.1:3080` (GNS3) returned `TcpTestSucceeded: False`; no `.env` lab servers or physical Cisco IOS/IOS-XE devices are reachable in this sandboxed environment. All live hardware/virtual lab tests must be classified **`NOT TESTED`** until run against authorized lab hardware.
2. **SNMP Counter Delta & Wraparound Calculation:** [telemetry_normalizer.py](file:///d:/NETGUARDIAN/backend/app/services/telemetry_normalizer.py) lacked an explicit counter-delta utilization helper handling 32-bit/64-bit wraparound and device uptime restarts without converting missing data to zero.
3. **Self-Approval Enforcement on Remediation:** [remediation_engine.py](file:///d:/NETGUARDIAN/backend/app/engines/remediation/remediation_engine.py) did not track `proposed_by` on `RemediationProposal` to block an administrator from approving their own proposal.
4. **Integration Validation Dashboard Detail:** [NetworkIntegrationPage.tsx](file:///d:/NETGUARDIAN/frontend/src/pages/NetworkIntegrationPage.tsx) did not render per-profile capabilities, host-key verification status, last successful poll timestamp, or failure reason directly in the profiles table.

---

## 3. Prerequisites for Live Lab Validation

- **Infrastructure:** Authorized GNS3 (`>= 2.2`) or EVE-NG server, or physical/virtual Cisco IOS/IOS-XE lab devices on private RFC1918 management subnets (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`).
- **Security:** Dedicated non-default `CredentialVault` entries, SHA-256 SSH host-key fingerprints, SNMPv3 `authPriv` (SHA/SHA256 + AES128), `AUTHORIZED_LAB_DEVICES` allowlist, and `ALLOW_PRODUCTION_EXECUTION=false`.
- **Expected Validation Scenarios:** Access interface shutdown, distribution uplink failure, VLAN/trunk mismatch, high CPU/congestion/packet loss, router/firewall reachability loss, and redundant path failover.
