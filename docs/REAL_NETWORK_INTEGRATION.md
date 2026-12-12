# NETGUARDIAN — Real Network Integration Guide

**Project:** NETGUARDIAN — SaturnX Academy  
**Workspace:** `D:\NETGUARDIAN`  

---

## 1. Supported Protocols & Security Controls

| Protocol | Implementation | Security Enforcement |
|---|---|---|
| Cisco SSH | [ssh_connector.py](file:///d:/NETGUARDIAN/backend/app/services/ssh_connector.py) | Mandatory SHA-256 host-key fingerprint verification (`_StrictFingerprintPolicy`), private RFC1918 CIDR enforcement, read-only command allowlist (`show version`, `show interfaces`, `show ip interface brief`, `show vlan brief`, `show interfaces trunk`, `show ip route`, `show running-config`). |
| SNMPv3 | [snmpv3_collector.py](file:///d:/NETGUARDIAN/backend/app/services/snmpv3_collector.py) | `pysnmp` v3arch (`authPriv` enforced in `PRODUCTION`, no silent downgrade to v1/v2c), MIB-II interface counters & Cisco CPU/memory OIDs, credential redaction. |
| Counter Utilization | [telemetry_normalizer.py](file:///d:/NETGUARDIAN/backend/app/services/telemetry_normalizer.py) | `calculate_counter_utilization` computes bps and utilization % from octet deltas, handles 32-bit/64-bit wraparound and device restarts, and returns `None` for missing data. |
| Syslog | [syslog_collector.py](file:///d:/NETGUARDIAN/backend/app/services/syslog_collector.py) | Controlled HTTP ingestion with message size limits, input sanitization, severity/facility parsing, and deduplication. |
| GNS3 / EVE-NG | [gns3_connector.py](file:///d:/NETGUARDIAN/backend/app/services/gns3_connector.py), `virtual_lab_manager.py` | Discovers projects/labs, nodes, and links into `environment="LAB"`. EVE-NG counter polling and config push are explicitly marked unsupported. |

---

## 2. Validation Status Lifecycle

Reported by [integration_validator.py](file:///d:/NETGUARDIAN/backend/app/services/integration_validator.py) and displayed in [NetworkIntegrationPage.tsx](file:///d:/NETGUARDIAN/frontend/src/pages/NetworkIntegrationPage.tsx):
- `NOT_CONFIGURED`
- `NOT_CONNECTED`
- `CONNECTION_FAILED`
- `AUTHENTICATION_FAILED`
- `CONNECTED`
- `PARTIALLY_SUPPORTED`
- `VALIDATED` (never assigned from mocked tests)
