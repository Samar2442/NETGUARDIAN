# NETGUARDIAN — Network Capacity Planning Guide

**Project:** NETGUARDIAN — SaturnX Academy  
**Workspace:** `D:\NETGUARDIAN`  

---

## 1. Capacity Intelligence (`NetworkCapacityEngine`)
Implemented in [network_capacity_engine.py](file:///d:/NETGUARDIAN/backend/app/services/network_capacity_engine.py):
- **Forecast Windows:** Supports `7`, `30`, `90`, and `180` day linear-regression projections over observed `InterfaceTelemetry` (requires >= 3 real samples; never fabricates historical observations).
- **Department & Infrastructure Analysis:** Aggregates VLAN-scoped device counts and infrastructure CPU averages without mixing `SIMULATION`, `LAB`, and `PRODUCTION` telemetry.
- **Bottleneck Detection:** Flags congested uplinks (`utilization >= 75%`), high-latency paths (`latency >= 80ms`), and non-redundant core/distribution/edge/firewall links (`SINGLE_POINT_OF_FAILURE`).
- **Structured Optimization Recommendations:** Every recommendation includes problem statement, supporting evidence IDs, expected benefit, risk, estimated impact, complexity, validation procedure, and rollback considerations — without modifying configurations automatically.
