import random
from typing import Any, Dict, List

from app.services.enterprise_topology import EnterpriseTopologyService

SCENARIO_CATALOG: List[Dict[str, Any]] = [
    {"key": "PRIMARY_CORE_FAILURE", "title": "Primary Core Switch Failure", "category": "HA / Core", "target_id": "ENT-CORE-SW-01", "alt_id": "ENT-CORE-SW-02", "severity": "CRITICAL", "has_failover": True, "rca_summary": "ENT-CORE-SW-01 chassis power failure; HSRP standby ENT-CORE-SW-02 assumed active forwarding."},
    {"key": "SECONDARY_CORE_FAILURE", "title": "Secondary Core Switch Failure", "category": "HA / Core", "target_id": "ENT-CORE-SW-02", "alt_id": "ENT-CORE-SW-01", "severity": "HIGH", "has_failover": True, "rca_summary": "ENT-CORE-SW-02 standby core offline; redundancy degraded while ENT-CORE-SW-01 carries full load."},
    {"key": "PRIMARY_ISP_OUTAGE", "title": "Primary ISP Outage", "category": "WAN / BGP", "target_id": "ENT-ISP-PRI", "alt_id": "ENT-ISP-SEC", "severity": "CRITICAL", "has_failover": True, "rca_summary": "Primary ISP BGP peer unreachable; eBGP failover shifted egress traffic to ENT-ISP-SEC."},
    {"key": "SECONDARY_ISP_FAILOVER", "title": "Secondary ISP Failover Test", "category": "WAN / BGP", "target_id": "ENT-ISP-SEC", "alt_id": "ENT-ISP-PRI", "severity": "MEDIUM", "has_failover": True, "rca_summary": "Secondary ISP circuit maintenance; primary ISP carries 100% WAN traffic."},
    {"key": "FIREWALL_FAILURE", "title": "Primary Firewall Failure", "category": "Security / HA", "target_id": "ENT-FW-HA-01", "alt_id": "ENT-FW-HA-02", "severity": "CRITICAL", "has_failover": True, "rca_summary": "ENT-FW-HA-01 active firewall interface failure; HA state sync failed over to ENT-FW-HA-02."},
    {"key": "FIREWALL_HA_FAILOVER", "title": "Firewall HA Failover Drill", "category": "Security / HA", "target_id": "ENT-FW-HA-02", "alt_id": "ENT-FW-HA-01", "severity": "HIGH", "has_failover": True, "rca_summary": "Planned HA failover verification between active and standby security appliances."},
    {"key": "DISTRIBUTION_SWITCH_FAILURE", "title": "Distribution Switch Failure (Multi-Layer)", "category": "Distribution", "target_id": "ENT-DIST-CSE-01", "alt_id": None, "severity": "CRITICAL", "has_failover": False, "rca_summary": "ENT-DIST-CSE-01 offline; CSE building isolated while IT/ECE/Admin remain operational."},
    {"key": "ACCESS_SWITCH_FAILURE", "title": "Access Switch Failure", "category": "Access", "target_id": "ENT-ACC-IT-01", "alt_id": None, "severity": "HIGH", "has_failover": False, "rca_summary": "ENT-ACC-IT-01 PoE/power fault; downstream IT lab workstations disconnected."},
    {"key": "NETWORK_LINK_FAILURE", "title": "Distribution Uplink Fiber Cut", "category": "Link", "target_id": "ENT-DIST-IT-01", "alt_id": "ENT-CORE-SW-02", "severity": "HIGH", "has_failover": True, "rca_summary": "Primary 10G uplink from ENT-CORE-SW-01 to ENT-DIST-IT-01 down; standby uplink via ENT-CORE-SW-02 active."},
    {"key": "CONGESTION", "title": "Core-to-DC Link Congestion", "category": "Performance", "target_id": "ENT-DIST-DC-01", "alt_id": "ENT-DC-AGG-02", "severity": "MEDIUM", "has_failover": True, "rca_summary": "Burst backup traffic saturated primary DC uplink (>92% utilization)."},
    {"key": "PACKET_LOSS", "title": "WAN Branch Tunnel Packet Loss", "category": "Performance", "target_id": "ENT-BR1-RTR-01", "alt_id": "ENT-VPN-GW-01", "severity": "HIGH", "has_failover": False, "rca_summary": "ISP transit degradation causing 14% packet loss on Branch 1 IPsec tunnel."},
    {"key": "HIGH_CPU", "title": "Edge Router High CPU Utilization", "category": "Performance", "target_id": "ENT-EDGE-RTR-01", "alt_id": "ENT-EDGE-RTR-02", "severity": "HIGH", "has_failover": True, "rca_summary": "BGP route-churn spiked ENT-EDGE-RTR-01 CPU above 94%."},
    {"key": "DHCP_OUTAGE", "title": "Campus DHCP Server Outage", "category": "Services", "target_id": "ENT-DC-DHCP-01", "alt_id": None, "severity": "CRITICAL", "has_failover": False, "rca_summary": "ENT-DC-DHCP-01 service unresponsive; new endpoint leases failing across academic VLANs."},
    {"key": "DNS_OUTAGE", "title": "Campus DNS Resolver Outage", "category": "Services", "target_id": "ENT-DC-DNS-01", "alt_id": None, "severity": "CRITICAL", "has_failover": False, "rca_summary": "ENT-DC-DNS-01 unreachable; internal and external name resolution failing."},
    {"key": "DATABASE_FAILURE", "title": "Data Center Database Server Failure", "category": "Data Center", "target_id": "ENT-DC-DB-01", "alt_id": None, "severity": "CRITICAL", "has_failover": False, "rca_summary": "ENT-DC-DB-01 storage I/O stall impacting Campus Application Server."},
    {"key": "APP_SERVER_OUTAGE", "title": "Application Server Outage", "category": "Data Center", "target_id": "ENT-DC-APP-01", "alt_id": None, "severity": "CRITICAL", "has_failover": False, "rca_summary": "ENT-DC-APP-01 crashed; student portal and LMS services degraded."},
    {"key": "ROGUE_DHCP_DETECTION", "title": "Rogue DHCP Server Security Incident", "category": "Security", "target_id": "ENT-ACC-LIB-01", "alt_id": "ENT-IDS-01", "severity": "CRITICAL", "has_failover": False, "rca_summary": "Unauthorized DHCP OFFER detected on Library Guest VLAN 140; containment proposal generated."},
    {"key": "UNEXPECTED_VLAN_CHANGE", "title": "Network Segmentation / Trunk Misconfiguration", "category": "Segmentation", "target_id": "ENT-ACC-ECE-01", "alt_id": None, "severity": "HIGH", "has_failover": False, "rca_summary": "VLAN 30 pruned or cross-zone trunk misconfigured on ENT-ACC-ECE-01."},
    {"key": "SUSPICIOUS_MGMT_ACCESS", "title": "Suspicious Management-Plane Access", "category": "Security", "target_id": "ENT-CORE-SW-01", "alt_id": "ENT-SIEM-01", "severity": "HIGH", "has_failover": False, "rca_summary": "Repeated SSH brute-force attempts against Management VLAN 100 flagged by SIEM."},
    {"key": "DDOS_TRAFFIC_SPIKE", "title": "DDoS-Like External Traffic Spike", "category": "Security", "target_id": "ENT-EDGE-RTR-01", "alt_id": "ENT-FW-HA-01", "severity": "CRITICAL", "has_failover": True, "rca_summary": "Volumetric ingress flood mitigated at Edge/DMZ rate-limiter and HA firewall."},
    {"key": "HYBRID_CLOUD_FAILURE", "title": "Hybrid Cloud Connectivity Failure", "category": "Hybrid Cloud", "target_id": "ENT-CLOUD-VPN-01", "alt_id": None, "severity": "HIGH", "has_failover": False, "rca_summary": "Cloud Direct/VPN tunnel down; Cloud App and Cloud DB services unreachable from campus."},
]


class ScenarioEngine:
    """
    Deterministic 7-Stage Animated Scenario Demonstration Engine.
    All outputs carry HYPOTHETICAL_SIMULATION classification and never claim real hardware changes.
    """

    @staticmethod
    def list_scenarios() -> List[Dict[str, Any]]:
        return SCENARIO_CATALOG

    @staticmethod
    def run_scenario(scenario_key: str, seed: int = 42) -> Dict[str, Any]:
        spec = next((s for s in SCENARIO_CATALOG if s["key"] == scenario_key), None)
        if not spec:
            raise ValueError(f"Unknown scenario '{scenario_key}'.")

        rng = random.Random(f"{scenario_key}:{seed}")
        topo = EnterpriseTopologyService.get_topology()
        nodes = topo["nodes"]
        links = topo["links"]

        target_id = spec["target_id"]
        alt_id = spec.get("alt_id")
        affected_links = [
            lk["id"] for lk in links
            if lk["source_device_id"] == target_id or lk["target_device_id"] == target_id
        ]
        connected_nodes = list({
            lk["target_device_id"] if lk["source_device_id"] == target_id else lk["source_device_id"]
            for lk in links
            if lk["source_device_id"] == target_id or lk["target_device_id"] == target_id
        })

        downtime_sec = rng.randint(2, 8) if spec["has_failover"] else rng.randint(45, 180)
        recovery_sec = rng.randint(15, 45)
        confidence = round(rng.uniform(89.0, 97.5), 1)

        stages = [
            {
                "stage_number": 1,
                "stage_name": "NORMAL OPERATION",
                "description": "All enterprise layers, security zones, and redundant paths operating normally.",
                "faulted_device_ids": [],
                "degraded_device_ids": [],
                "affected_link_ids": [],
                "alternate_device_ids": [],
                "simulated_health_pct": 98.4,
            },
            {
                "stage_number": 2,
                "stage_name": "FAILURE DETECTED",
                "description": f"Hypothetical fault injected on {target_id}: {spec['title']}.",
                "faulted_device_ids": [target_id],
                "degraded_device_ids": [],
                "affected_link_ids": affected_links,
                "alternate_device_ids": [],
                "simulated_health_pct": round(rng.uniform(62.0, 74.0), 1),
            },
            {
                "stage_number": 3,
                "stage_name": "NETWORK IMPACT",
                "description": f"{len(connected_nodes)} adjacent node(s) and {len(affected_links)} link(s) impacted.",
                "faulted_device_ids": [target_id],
                "degraded_device_ids": connected_nodes,
                "affected_link_ids": affected_links,
                "alternate_device_ids": [],
                "simulated_health_pct": round(rng.uniform(55.0, 68.0), 1),
            },
            {
                "stage_number": 4,
                "stage_name": "REDUNDANCY RESPONSE",
                "description": (
                    f"Redundant failover path activated via {alt_id}."
                    if spec["has_failover"] and alt_id
                    else "No automatic alternate path available for this single-homed segment."
                ),
                "faulted_device_ids": [target_id],
                "degraded_device_ids": [] if spec["has_failover"] else connected_nodes,
                "affected_link_ids": affected_links,
                "alternate_device_ids": [alt_id] if alt_id else [],
                "simulated_health_pct": round(rng.uniform(84.0, 91.0), 1) if spec["has_failover"] else round(rng.uniform(55.0, 66.0), 1),
            },
            {
                "stage_number": 5,
                "stage_name": "INCIDENT INTELLIGENCE",
                "description": f"Correlation & RCA completed (Confidence {confidence}%): {spec['rca_summary']}",
                "faulted_device_ids": [target_id],
                "degraded_device_ids": [] if spec["has_failover"] else connected_nodes,
                "affected_link_ids": affected_links,
                "alternate_device_ids": [alt_id] if alt_id else [],
                "simulated_health_pct": round(rng.uniform(84.0, 91.0), 1) if spec["has_failover"] else round(rng.uniform(58.0, 68.0), 1),
            },
            {
                "stage_number": 6,
                "stage_name": "RECOVERY",
                "description": f"Simulated recovery applied to {target_id} and telemetry baseline restored.",
                "faulted_device_ids": [],
                "degraded_device_ids": [],
                "affected_link_ids": [],
                "alternate_device_ids": [alt_id] if alt_id else [],
                "simulated_health_pct": 97.8,
            },
            {
                "stage_number": 7,
                "stage_name": "FINAL REPORT",
                "description": f"Scenario complete. Estimated simulated downtime: {downtime_sec}s; recovery: {recovery_sec}s.",
                "faulted_device_ids": [],
                "degraded_device_ids": [],
                "affected_link_ids": [],
                "alternate_device_ids": [],
                "simulated_health_pct": 98.4,
            },
        ]

        return {
            "scenario_key": spec["key"],
            "title": spec["title"],
            "category": spec["category"],
            "severity": spec["severity"],
            "seed": seed,
            "classification": "HYPOTHETICAL_SIMULATION",
            "disclaimer": "Deterministic hypothetical scenario demonstration; no real devices, firewalls, ISPs, or cloud services were modified.",
            "target_device_id": target_id,
            "alternate_device_id": alt_id,
            "has_failover": spec["has_failover"],
            "rca_summary": spec["rca_summary"],
            "confidence_pct": confidence,
            "metrics": {
                "estimated_downtime_seconds": downtime_sec,
                "recovery_time_seconds": recovery_sec,
                "affected_links_count": len(affected_links),
                "affected_adjacent_nodes": connected_nodes,
            },
            "stages": stages,
        }
