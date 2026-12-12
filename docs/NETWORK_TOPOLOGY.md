# Enterprise & Campus Network Topology

## Preserved Academic Campus VLANs
| VLAN ID | Name | Department | Subnet | Gateway |
|---:|---|---|---|---|
| 10 | CSE-ACADEMIC | CSE | `10.10.10.0/24` | `10.10.10.1` |
| 20 | IT-ACADEMIC | IT | `10.10.20.0/24` | `10.10.20.1` |
| 30 | ECE-ACADEMIC | ECE | `10.10.30.0/24` | `10.10.30.1` |

## Hypothetical Enterprise Infrastructure VLANs
| VLAN ID | Name | Subnet | Gateway | Security Zone |
|---:|---|---|---|---|
| 100 | INFRA-MANAGEMENT | `10.20.100.0/24` | `10.20.100.1` | `MANAGEMENT` |
| 110 | DC-SERVERS | `10.20.110.0/24` | `10.20.110.1` | `SERVER` |
| 120 | DC-STORAGE | `10.20.120.0/24` | `10.20.120.1` | `SERVER` |
| 130 | CAMPUS-ADMIN | `10.20.130.0/24` | `10.20.130.1` | `INTERNAL` |
| 140 | GUEST-WIFI | `10.20.140.0/23` | `10.20.140.1` | `GUEST` |
| 150 | CAMPUS-IOT | `10.20.150.0/24` | `10.20.150.1` | `IOT` |
| 160 | ENTERPRISE-VOICE | `10.20.160.0/24` | `10.20.160.1` | `INTERNAL` |
| 170 | SEC-MONITORING | `10.20.170.0/24` | `10.20.170.1` | `SECURITY_MONITORING` |
| 180 | EXTERNAL-DMZ | `172.16.180.0/24` | `172.16.180.1` | `DMZ` |

## Conceptual High-Availability & Routing Protocols
HSRP, VRRP, GLBP, EtherChannel/LACP, Rapid-PVST+, OSPFv2, and eBGP are modeled as conceptual architecture specifications within the `HYPOTHETICAL_SIMULATION` environment.
