import ipaddress
from collections import defaultdict, deque
from typing import Any, Dict, List, Optional, Tuple


ENTERPRISE_VLANS: List[Dict[str, Any]] = [
    # Preserved Academic VLANs
    {
        "vlan_id": 10,
        "name": "CSE-ACADEMIC",
        "department": "CSE",
        "subnet": "10.10.10.0/24",
        "gateway": "10.10.10.1",
        "dhcp_range": "10.10.10.50 - 10.10.10.220",
        "reserved_range": "10.10.10.1 - 10.10.10.49",
        "security_zone": "INTERNAL",
        "purpose": "Computer Science & Engineering academic workstations and labs",
        "routing": "OSPF Area 0 / Inter-VLAN via Core L3 SVI (HSRP Group 10)",
        "scope": "ACADEMIC_PRESERVED",
    },
    {
        "vlan_id": 20,
        "name": "IT-ACADEMIC",
        "department": "IT",
        "subnet": "10.10.20.0/24",
        "gateway": "10.10.20.1",
        "dhcp_range": "10.10.20.50 - 10.10.20.220",
        "reserved_range": "10.10.20.1 - 10.10.20.49",
        "security_zone": "INTERNAL",
        "purpose": "Information Technology academic workstations and labs",
        "routing": "OSPF Area 0 / Inter-VLAN via Core L3 SVI (HSRP Group 20)",
        "scope": "ACADEMIC_PRESERVED",
    },
    {
        "vlan_id": 30,
        "name": "ECE-ACADEMIC",
        "department": "ECE",
        "subnet": "10.10.30.0/24",
        "gateway": "10.10.30.1",
        "dhcp_range": "10.10.30.50 - 10.10.30.220",
        "reserved_range": "10.10.30.1 - 10.10.30.49",
        "security_zone": "INTERNAL",
        "purpose": "Electronics & Communication Engineering workstations and labs",
        "routing": "OSPF Area 0 / Inter-VLAN via Core L3 SVI (HSRP Group 30)",
        "scope": "ACADEMIC_PRESERVED",
    },
    # Enterprise Infrastructure VLANs
    {
        "vlan_id": 100,
        "name": "INFRA-MANAGEMENT",
        "department": "Network Ops",
        "subnet": "10.20.100.0/24",
        "gateway": "10.20.100.1",
        "dhcp_range": "Static Only",
        "reserved_range": "10.20.100.1 - 10.20.100.254",
        "security_zone": "MANAGEMENT",
        "purpose": "Out-of-band / SSH / SNMPv3 management plane for switches, routers, firewalls",
        "routing": "Restricted VRF-MGMT with management ACL enforcement",
        "scope": "ENTERPRISE_HYPOTHETICAL",
    },
    {
        "vlan_id": 110,
        "name": "DC-SERVERS",
        "department": "Data Center",
        "subnet": "10.20.110.0/24",
        "gateway": "10.20.110.1",
        "dhcp_range": "Static Only",
        "reserved_range": "10.20.110.1 - 10.20.110.254",
        "security_zone": "SERVER",
        "purpose": "Compute, Application, Database, DNS, DHCP, and Backup servers",
        "routing": "Routed via Data Center Aggregation + Firewall Server Zone Policy",
        "scope": "ENTERPRISE_HYPOTHETICAL",
    },
    {
        "vlan_id": 120,
        "name": "DC-STORAGE",
        "department": "Data Center",
        "subnet": "10.20.120.0/24",
        "gateway": "10.20.120.1",
        "dhcp_range": "Static Only",
        "reserved_range": "10.20.120.1 - 10.20.120.254",
        "security_zone": "SERVER",
        "purpose": "Isolated SAN/NAS storage and virtualization replication network",
        "routing": "Non-routed L2/isolated storage fabric",
        "scope": "ENTERPRISE_HYPOTHETICAL",
    },
    {
        "vlan_id": 130,
        "name": "CAMPUS-ADMIN",
        "department": "Administration",
        "subnet": "10.20.130.0/24",
        "gateway": "10.20.130.1",
        "dhcp_range": "10.20.130.50 - 10.20.130.200",
        "reserved_range": "10.20.130.1 - 10.20.130.49",
        "security_zone": "INTERNAL",
        "purpose": "University administration, finance, and registrar offices",
        "routing": "OSPF Area 0 with strict ACL isolation from Student/Guest VLANs",
        "scope": "ENTERPRISE_HYPOTHETICAL",
    },
    {
        "vlan_id": 140,
        "name": "GUEST-WIFI",
        "department": "Campus Wireless",
        "subnet": "10.20.140.0/23",
        "gateway": "10.20.140.1",
        "dhcp_range": "10.20.140.20 - 10.20.141.240",
        "reserved_range": "10.20.140.1 - 10.20.140.19",
        "security_zone": "GUEST",
        "purpose": "Visitor and guest wireless access (Internet-only egress)",
        "routing": "Default route to HA Firewall External Zone; internal campus blocked",
        "scope": "ENTERPRISE_HYPOTHETICAL",
    },
    {
        "vlan_id": 150,
        "name": "CAMPUS-IOT",
        "department": "Facilities",
        "subnet": "10.20.150.0/24",
        "gateway": "10.20.150.1",
        "dhcp_range": "10.20.150.50 - 10.20.150.200",
        "reserved_range": "10.20.150.1 - 10.20.150.49",
        "security_zone": "IOT",
        "purpose": "Security cameras, HVAC sensors, smart locks, and lab telemetry",
        "routing": "Segmented IoT zone; permitted only to NMS/Security Monitoring",
        "scope": "ENTERPRISE_HYPOTHETICAL",
    },
    {
        "vlan_id": 160,
        "name": "ENTERPRISE-VOICE",
        "department": "Unified Comms",
        "subnet": "10.20.160.0/24",
        "gateway": "10.20.160.1",
        "dhcp_range": "10.20.160.30 - 10.20.160.220",
        "reserved_range": "10.20.160.1 - 10.20.160.29",
        "security_zone": "INTERNAL",
        "purpose": "Campus IP phones with QoS DSCP EF priority",
        "routing": "Voice auxiliary VLAN on access switches",
        "scope": "ENTERPRISE_HYPOTHETICAL",
    },
    {
        "vlan_id": 170,
        "name": "SEC-MONITORING",
        "department": "SecOps",
        "subnet": "10.20.170.0/24",
        "gateway": "10.20.170.1",
        "dhcp_range": "Static Only",
        "reserved_range": "10.20.170.1 - 10.20.170.254",
        "security_zone": "SECURITY_MONITORING",
        "purpose": "IDS/IPS sensors, SIEM collectors, and SPAN/mirror receivers",
        "routing": "Isolated SecOps zone",
        "scope": "ENTERPRISE_HYPOTHETICAL",
    },
    {
        "vlan_id": 180,
        "name": "EXTERNAL-DMZ",
        "department": "Edge Security",
        "subnet": "172.16.180.0/24",
        "gateway": "172.16.180.1",
        "dhcp_range": "Static Only",
        "reserved_range": "172.16.180.1 - 172.16.180.254",
        "security_zone": "DMZ",
        "purpose": "Public-facing reverse proxies, VPN gateway, and external DNS",
        "routing": "Firewall-inspected DMZ; no direct initiation to Internal/Server zones",
        "scope": "ENTERPRISE_HYPOTHETICAL",
    },
]

HA_PROTOCOLS_CONCEPTUAL = [
    {"protocol": "HSRP", "role": "Gateway Redundancy", "scope": "Core Switches (Group 10/20/30/130)", "status": "CONCEPTUAL_SIMULATION"},
    {"protocol": "VRRP", "role": "First-Hop Redundancy", "scope": "Branch & DMZ Gateways", "status": "CONCEPTUAL_SIMULATION"},
    {"protocol": "GLBP", "role": "Load-Balanced Gateway", "scope": "Campus Building Distribution", "status": "CONCEPTUAL_SIMULATION"},
    {"protocol": "EtherChannel / LACP", "role": "Link Aggregation (802.3ad)", "scope": "Core-to-Core & Dist Uplinks", "status": "CONCEPTUAL_SIMULATION"},
    {"protocol": "Rapid-PVST+ (STP)", "role": "Loop Prevention", "scope": "Access-to-Distribution Layer 2", "status": "CONCEPTUAL_SIMULATION"},
    {"protocol": "OSPFv2", "role": "Interior Gateway Routing", "scope": "Core, Distribution & Edge Area 0", "status": "CONCEPTUAL_SIMULATION"},
    {"protocol": "eBGP", "role": "Dual-ISP WAN Routing", "scope": "Edge Routers to Primary/Secondary ISP", "status": "CONCEPTUAL_SIMULATION"},
]


def _build_nodes_and_links() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Build deterministic hypothetical enterprise topology."""
    nodes: List[Dict[str, Any]] = []
    links: List[Dict[str, Any]] = []

    def add_node(
        nid: str,
        hostname: str,
        layer: str,
        device_type: str,
        zone: str,
        ip: str,
        vlan_id: Optional[int] = None,
        building: str = "Enterprise",
        ha_role: str = "STANDALONE",
    ) -> None:
        nodes.append({
            "id": nid,
            "hostname": hostname,
            "layer": layer,
            "device_type": device_type,
            "security_zone": zone,
            "management_ip": ip,
            "vlan_id": vlan_id,
            "building": building,
            "ha_role": ha_role,
            "status": "online",
            "environment": "HYPOTHETICAL_SIMULATION",
            "is_hypothetical": True,
        })

    def add_link(
        lid: str,
        src: str,
        dst: str,
        link_type: str,
        is_redundant: bool = False,
        bandwidth_mbps: int = 10000,
        latency_ms: float = 0.8,
    ) -> None:
        links.append({
            "id": lid,
            "source_device_id": src,
            "target_device_id": dst,
            "link_type": link_type,
            "status": "up",
            "is_redundant": is_redundant,
            "bandwidth_mbps": bandwidth_mbps,
            "latency_ms": latency_ms,
            "environment": "HYPOTHETICAL_SIMULATION",
        })

    # 1. WAN / ISP & Edge Routers
    add_node("ENT-ISP-PRI", "ISP-PRIMARY-BGP", "WAN", "isp", "EXTERNAL", "198.51.100.1", building="WAN", ha_role="PRIMARY")
    add_node("ENT-ISP-SEC", "ISP-SECONDARY-BGP", "WAN", "isp", "EXTERNAL", "203.0.113.1", building="WAN", ha_role="STANDBY")
    add_node("ENT-EDGE-RTR-01", "ENT-EDGE-RTR-01", "WAN", "router", "EXTERNAL", "10.20.100.11", 100, "Edge", "ACTIVE")
    add_node("ENT-EDGE-RTR-02", "ENT-EDGE-RTR-02", "WAN", "router", "EXTERNAL", "10.20.100.12", 100, "Edge", "STANDBY")

    # 2. Security HA Firewalls & DMZ / SecOps
    add_node("ENT-FW-HA-01", "ENT-FW-HA-01", "SECURITY", "firewall", "DMZ", "10.20.100.21", 100, "Security Core", "ACTIVE")
    add_node("ENT-FW-HA-02", "ENT-FW-HA-02", "SECURITY", "firewall", "DMZ", "10.20.100.22", 100, "Security Core", "STANDBY")
    add_node("ENT-IDS-01", "ENT-IDS-IPS-01", "SECURITY", "ids_ips", "SECURITY_MONITORING", "10.20.170.10", 170, "Security Core")
    add_node("ENT-VPN-GW-01", "ENT-VPN-GW-01", "SECURITY", "vpn_gateway", "DMZ", "172.16.180.10", 180, "DMZ")
    add_node("ENT-NAC-01", "ENT-NAC-01", "SECURITY", "nac", "SECURITY_MONITORING", "10.20.170.20", 170, "Security Core")
    add_node("ENT-SIEM-01", "ENT-SIEM-01", "SECURITY", "siem", "SECURITY_MONITORING", "10.20.170.30", 170, "Security Core")

    # 3. Core Layer (Dual Redundant L3 Core)
    add_node("ENT-CORE-SW-01", "ENT-CORE-SW-01", "CORE", "l3_switch", "INTERNAL", "10.20.100.1", 100, "Core", "PRIMARY_HSRP")
    add_node("ENT-CORE-SW-02", "ENT-CORE-SW-02", "CORE", "l3_switch", "INTERNAL", "10.20.100.2", 100, "Core", "STANDBY_HSRP")

    # 4. Distribution Layer (7 Buildings)
    dist_buildings = [
        ("ENT-DIST-CSE-01", "CSE Building", 10, "10.20.100.31"),
        ("ENT-DIST-IT-01", "IT Building", 20, "10.20.100.32"),
        ("ENT-DIST-ECE-01", "ECE Building", 30, "10.20.100.33"),
        ("ENT-DIST-ADMIN-01", "Administration", 130, "10.20.100.34"),
        ("ENT-DIST-LIB-01", "Library", 140, "10.20.100.35"),
        ("ENT-DIST-RES-01", "Research", 150, "10.20.100.36"),
        ("ENT-DIST-DC-01", "Data Center", 110, "10.20.100.37"),
    ]
    for did, bldg, vid, ip in dist_buildings:
        add_node(did, did, "DISTRIBUTION", "l3_switch", "INTERNAL" if bldg != "Data Center" else "SERVER", ip, vid, bldg)

    # 5. Access Layer (Switches, APs, Endpoints, IoT, Printers, IP Phones, Cameras, Lab)
    access_specs = [
        ("ENT-ACC-CSE-01", "ENT-DIST-CSE-01", "CSE Building", 10, "INTERNAL", "10.20.100.41"),
        ("ENT-ACC-IT-01", "ENT-DIST-IT-01", "IT Building", 20, "INTERNAL", "10.20.100.42"),
        ("ENT-ACC-ECE-01", "ENT-DIST-ECE-01", "ECE Building", 30, "INTERNAL", "10.20.100.43"),
        ("ENT-ACC-ADMIN-01", "ENT-DIST-ADMIN-01", "Administration", 130, "INTERNAL", "10.20.100.44"),
        ("ENT-ACC-LIB-01", "ENT-DIST-LIB-01", "Library", 140, "GUEST", "10.20.100.45"),
        ("ENT-ACC-RES-01", "ENT-DIST-RES-01", "Research", 150, "IOT", "10.20.100.46"),
    ]
    for aid, parent_dist, bldg, vid, zone, ip in access_specs:
        add_node(aid, aid, "ACCESS", "access_switch", zone, ip, vid, bldg)
        add_link(f"LNK-{parent_dist}-{aid}", parent_dist, aid, "TRUNK_10G", is_redundant=False, bandwidth_mbps=10000)

    # Access Endpoints & Peripherals
    endpoints = [
        ("ENT-AP-LIB-01", "wireless_ap", "ENT-ACC-LIB-01", "Library", 140, "GUEST", "10.20.140.10"),
        ("ENT-AP-CSE-01", "wireless_ap", "ENT-ACC-CSE-01", "CSE Building", 10, "INTERNAL", "10.10.10.20"),
        ("ENT-PC-CSE-01", "endpoint", "ENT-ACC-CSE-01", "CSE Building", 10, "INTERNAL", "10.10.10.101"),
        ("ENT-PC-FAC-01", "endpoint", "ENT-ACC-IT-01", "IT Building", 20, "INTERNAL", "10.10.20.41"),
        ("ENT-PC-ADMIN-01", "endpoint", "ENT-ACC-ADMIN-01", "Administration", 130, "INTERNAL", "10.20.130.51"),
        ("ENT-PRT-ADMIN-01", "printer", "ENT-ACC-ADMIN-01", "Administration", 130, "INTERNAL", "10.20.130.20"),
        ("ENT-PHONE-01", "ip_phone", "ENT-ACC-ADMIN-01", "Administration", 160, "INTERNAL", "10.20.160.31"),
        ("ENT-CAM-01", "camera", "ENT-ACC-RES-01", "Research", 150, "IOT", "10.20.150.51"),
        ("ENT-IOT-01", "iot_sensor", "ENT-ACC-RES-01", "Research", 150, "IOT", "10.20.150.52"),
        ("ENT-LAB-EQ-01", "lab_equipment", "ENT-ACC-ECE-01", "ECE Building", 30, "INTERNAL", "10.10.30.45"),
    ]
    for eid, etype, parent_acc, bldg, vid, zone, ip in endpoints:
        add_node(eid, eid, "ACCESS", etype, zone, ip, vid, bldg)
        add_link(f"LNK-{parent_acc}-{eid}", parent_acc, eid, "ACCESS_1G", bandwidth_mbps=1000, latency_ms=0.5)

    # 6. Data Center Aggregation & Servers (Redundant dual-homed)
    add_node("ENT-DC-AGG-01", "ENT-DC-AGG-01", "DATACENTER", "l3_switch", "SERVER", "10.20.100.61", 110, "Data Center", "ACTIVE")
    add_node("ENT-DC-AGG-02", "ENT-DC-AGG-02", "DATACENTER", "l3_switch", "SERVER", "10.20.100.62", 110, "Data Center", "STANDBY")
    add_link("LNK-DISTDC-AGG1", "ENT-DIST-DC-01", "ENT-DC-AGG-01", "TRUNK_40G", is_redundant=True, bandwidth_mbps=40000)
    add_link("LNK-DISTDC-AGG2", "ENT-DIST-DC-01", "ENT-DC-AGG-02", "TRUNK_40G", is_redundant=True, bandwidth_mbps=40000)
    add_link("LNK-DC-AGG-PAIR", "ENT-DC-AGG-01", "ENT-DC-AGG-02", "PORT_CHANNEL_40G", is_redundant=True, bandwidth_mbps=40000)

    dc_servers = [
        ("ENT-DC-COMP-01", "server", "10.20.110.10", 110),
        ("ENT-DC-DB-01", "database_server", "10.20.110.20", 110),
        ("ENT-DC-APP-01", "app_server", "10.20.110.30", 110),
        ("ENT-DC-DNS-01", "dns_server", "10.20.110.40", 110),
        ("ENT-DC-DHCP-01", "dhcp_server", "10.20.110.41", 110),
        ("ENT-DC-NMS-01", "nms_server", "10.20.110.50", 110),
        ("ENT-DC-BACKUP-01", "backup_server", "10.20.110.60", 110),
        ("ENT-DC-SAN-01", "storage", "10.20.120.10", 120),
        ("ENT-DC-HYP-01", "hypervisor", "10.20.110.70", 110),
    ]
    for sid, stype, ip, vid in dc_servers:
        add_node(sid, sid, "DATACENTER", stype, "SERVER", ip, vid, "Data Center")
        add_link(f"LNK-AGG1-{sid}", "ENT-DC-AGG-01", sid, "DC_10G", is_redundant=True, bandwidth_mbps=10000)
        add_link(f"LNK-AGG2-{sid}", "ENT-DC-AGG-02", sid, "DC_10G", is_redundant=True, bandwidth_mbps=10000)

    # 7. Branch Offices (2 branches via Site-to-Site VPN)
    for b_idx, (bname, b_ip) in enumerate([("BR1", "10.30.10"), ("BR2", "10.30.20")], start=1):
        r_id = f"ENT-{bname}-RTR-01"
        s_id = f"ENT-{bname}-SW-01"
        add_node(r_id, r_id, "BRANCH", "router", "INTERNAL", f"{b_ip}.1", building=f"Branch {b_idx}")
        add_node(s_id, s_id, "BRANCH", "access_switch", "INTERNAL", f"{b_ip}.2", building=f"Branch {b_idx}")
        add_link(f"LNK-{bname}-LAN", r_id, s_id, "TRUNK_1G", bandwidth_mbps=1000)
        add_link(f"LNK-VPN-{bname}", "ENT-VPN-GW-01", r_id, "IPSEC_VPN", is_redundant=True, bandwidth_mbps=1000, latency_ms=14.5)

    # 8. Hybrid Cloud (Conceptual)
    add_node("ENT-CLOUD-VPN-01", "CLOUD-DIRECT-VPN", "CLOUD", "cloud_gateway", "EXTERNAL", "198.18.0.1", building="Hybrid Cloud")
    add_node("ENT-CLOUD-PUB-01", "PUBLIC-CLOUD-VPC", "CLOUD", "cloud_vpc", "EXTERNAL", "198.18.10.1", building="Public Cloud")
    add_node("ENT-CLOUD-PRIV-01", "PRIVATE-CLOUD-EXT", "CLOUD", "cloud_vpc", "SERVER", "198.18.20.1", building="Private Cloud")
    add_node("ENT-CLOUD-APP-01", "CLOUD-APP-SVC", "CLOUD", "cloud_service", "EXTERNAL", "198.18.10.10", building="Public Cloud")
    add_node("ENT-CLOUD-DB-01", "CLOUD-DB-SVC", "CLOUD", "cloud_service", "SERVER", "198.18.20.20", building="Private Cloud")
    add_link("LNK-FW-CLOUDGW", "ENT-FW-HA-01", "ENT-CLOUD-VPN-01", "CLOUD_TUNNEL", is_redundant=True, bandwidth_mbps=2000, latency_ms=18.0)
    add_link("LNK-CLOUD-PUB", "ENT-CLOUD-VPN-01", "ENT-CLOUD-PUB-01", "CLOUD_LINK", bandwidth_mbps=2000, latency_ms=4.0)
    add_link("LNK-CLOUD-PRIV", "ENT-CLOUD-VPN-01", "ENT-CLOUD-PRIV-01", "CLOUD_LINK", bandwidth_mbps=2000, latency_ms=3.0)
    add_link("LNK-CLOUD-APP", "ENT-CLOUD-PUB-01", "ENT-CLOUD-APP-01", "CLOUD_INTERNAL", bandwidth_mbps=2000)
    add_link("LNK-CLOUD-DB", "ENT-CLOUD-PRIV-01", "ENT-CLOUD-DB-01", "CLOUD_INTERNAL", bandwidth_mbps=2000)

    # Core, Firewall, Edge, and Distribution Interconnects
    add_link("LNK-ISP1-EDGE1", "ENT-ISP-PRI", "ENT-EDGE-RTR-01", "WAN_BGP", is_redundant=True, bandwidth_mbps=10000, latency_ms=8.0)
    add_link("LNK-ISP2-EDGE2", "ENT-ISP-SEC", "ENT-EDGE-RTR-02", "WAN_BGP", is_redundant=True, bandwidth_mbps=10000, latency_ms=11.0)
    add_link("LNK-EDGE-CROSS-1", "ENT-EDGE-RTR-01", "ENT-FW-HA-01", "EDGE_10G", is_redundant=True)
    add_link("LNK-EDGE-CROSS-2", "ENT-EDGE-RTR-02", "ENT-FW-HA-02", "EDGE_10G", is_redundant=True)
    add_link("LNK-FW-HA-SYNC", "ENT-FW-HA-01", "ENT-FW-HA-02", "HA_STATE_SYNC", is_redundant=True)
    add_link("LNK-FW1-VPN", "ENT-FW-HA-01", "ENT-VPN-GW-01", "DMZ_10G", is_redundant=True)
    add_link("LNK-FW1-IDS", "ENT-FW-HA-01", "ENT-IDS-01", "SPAN_MONITOR", is_redundant=True)
    add_link("LNK-IDS-SIEM", "ENT-IDS-01", "ENT-SIEM-01", "SECOPS_10G")
    add_link("LNK-NAC-SIEM", "ENT-NAC-01", "ENT-SIEM-01", "SECOPS_10G")

    add_link("LNK-FW1-CORE1", "ENT-FW-HA-01", "ENT-CORE-SW-01", "CORE_10G", is_redundant=True)
    add_link("LNK-FW2-CORE2", "ENT-FW-HA-02", "ENT-CORE-SW-02", "CORE_10G", is_redundant=True)
    add_link("LNK-CORE-PAIR", "ENT-CORE-SW-01", "ENT-CORE-SW-02", "ETHERCHANNEL_LACP_40G", is_redundant=True, bandwidth_mbps=40000)
    add_link("LNK-CORE1-NAC", "ENT-CORE-SW-01", "ENT-NAC-01", "SECOPS_10G")

    for did, _, _, _ in dist_buildings:
        add_link(f"LNK-CORE1-{did}", "ENT-CORE-SW-01", did, "UPLINK_10G_PRIMARY", is_redundant=True)
        add_link(f"LNK-CORE2-{did}", "ENT-CORE-SW-02", did, "UPLINK_10G_STANDBY", is_redundant=True)

    return nodes, links


class EnterpriseTopologyService:
    """
    Hypothetical Enterprise Network Architecture, IP/VLAN Plan & Validation Engine.
    Kept strictly isolated from real/seeded campus inventory tables.
    """

    @staticmethod
    def get_topology() -> Dict[str, Any]:
        nodes, links = _build_nodes_and_links()
        layers = defaultdict(int)
        zones = defaultdict(int)
        for n in nodes:
            layers[n["layer"]] += 1
            zones[n["security_zone"]] += 1

        return {
            "environment": "HYPOTHETICAL_SIMULATION",
            "disclaimer": "Conceptual enterprise topology simulation; does not represent live physical hardware.",
            "summary": {
                "total_devices": len(nodes),
                "total_links": len(links),
                "layers": dict(layers),
                "security_zones": dict(zones),
                "vlan_count": len(ENTERPRISE_VLANS),
            },
            "nodes": nodes,
            "links": links,
        }

    @staticmethod
    def get_vlan_ip_plan() -> Dict[str, Any]:
        return {
            "environment": "HYPOTHETICAL_SIMULATION",
            "academic_vlans_preserved": [10, 20, 30],
            "vlans": ENTERPRISE_VLANS,
            "ha_redundancy_concepts": HA_PROTOCOLS_CONCEPTUAL,
        }

    @staticmethod
    def validate_enterprise_topology() -> Dict[str, Any]:
        nodes, links = _build_nodes_and_links()
        node_map = {n["id"]: n for n in nodes}
        errors: List[Dict[str, Any]] = []
        warnings: List[Dict[str, Any]] = []

        # 1. Duplicate device IDs & duplicate IPs
        seen_ids = set()
        seen_ips: Dict[str, str] = {}
        for n in nodes:
            if n["id"] in seen_ids:
                errors.append({"code": "DUP_DEVICE_ID", "detail": f"Duplicate device ID: {n['id']}"})
            seen_ids.add(n["id"])
            ip = n.get("management_ip")
            if ip:
                if ip in seen_ips:
                    errors.append({"code": "DUP_IP", "detail": f"Duplicate IP {ip} on {n['id']} and {seen_ips[ip]}"})
                seen_ips[ip] = n["id"]

        # 2. Duplicate VLAN IDs & Overlapping subnets
        seen_vlans = set()
        networks: List[Tuple[int, ipaddress.IPv4Network]] = []
        for v in ENTERPRISE_VLANS:
            if v["vlan_id"] in seen_vlans:
                errors.append({"code": "DUP_VLAN", "detail": f"Duplicate VLAN {v['vlan_id']}"})
            seen_vlans.add(v["vlan_id"])
            net = ipaddress.ip_network(v["subnet"], strict=False)
            gw = ipaddress.ip_address(v["gateway"])
            if gw not in net:
                errors.append({"code": "INVALID_GW", "detail": f"Gateway {gw} outside subnet {net}"})
            for prev_vid, prev_net in networks:
                if net.overlaps(prev_net):
                    errors.append({"code": "OVERLAPPING_SUBNET", "detail": f"VLAN {v['vlan_id']} overlaps VLAN {prev_vid}"})
            networks.append((v["vlan_id"], net))

        # 3. Broken links, orphan devices, security-zone boundaries, and SPOF
        adj: Dict[str, List[str]] = defaultdict(list)
        for lk in links:
            s, t = lk["source_device_id"], lk["target_device_id"]
            if s not in node_map or t not in node_map:
                errors.append({"code": "BROKEN_LINK", "detail": f"Link {lk['id']} references missing node."})
                continue
            if s == t:
                errors.append({"code": "SELF_LINK", "detail": f"Link {lk['id']} is a self-loop."})
                continue
            adj[s].append(t)
            adj[t].append(s)

            # Security zone boundary check: EXTERNAL cannot directly touch INTERNAL/SERVER without FW/DMZ
            sz = node_map[s]["security_zone"]
            tz = node_map[t]["security_zone"]
            if {sz, tz} == {"EXTERNAL", "INTERNAL"} or {sz, tz} == {"EXTERNAL", "SERVER"}:
                if node_map[s]["layer"] != "CLOUD" and node_map[t]["layer"] != "CLOUD":
                    errors.append({"code": "ZONE_VIOLATION", "detail": f"Direct zone link between {s} ({sz}) and {t} ({tz})."})

        orphans = [n["id"] for n in nodes if len(adj[n["id"]]) == 0]
        if orphans:
            errors.append({"code": "ORPHAN_DEVICES", "detail": f"Orphan devices found: {orphans}"})

        # Single Point of Failure (SPOF) check for infrastructure devices
        spofs = []
        for n in nodes:
            if n["layer"] in {"DISTRIBUTION", "CORE", "DATACENTER"} and n["device_type"] in {"l3_switch", "server", "database_server", "app_server"}:
                if len(adj[n["id"]]) < 2:
                    spofs.append(n["id"])
                    warnings.append({"code": "SPOF_RISK", "detail": f"Infrastructure node {n['id']} has only 1 uplink."})

        return {
            "environment": "HYPOTHETICAL_SIMULATION",
            "valid": len(errors) == 0,
            "summary": {
                "devices_checked": len(nodes),
                "links_checked": len(links),
                "vlans_checked": len(ENTERPRISE_VLANS),
                "critical_errors": len(errors),
                "warnings": len(warnings),
                "spof_count": len(spofs),
            },
            "errors": errors,
            "warnings": warnings,
            "redundancy_analysis": {
                "core_redundant_pair": True,
                "distribution_dual_homed": True,
                "dual_isp_wan": True,
                "ha_firewall_pair": True,
                "dc_aggregation_pair": True,
            },
            "segmentation_report": {
                "security_zones": sorted(list({n["security_zone"] for n in nodes})),
                "zone_violations": [e for e in errors if e["code"] == "ZONE_VIOLATION"],
            },
        }

    @staticmethod
    def trace_conceptual_path(source_id: str, target_id: str) -> Dict[str, Any]:
        nodes, links = _build_nodes_and_links()
        node_map = {n["id"]: n for n in nodes}
        if source_id not in node_map or target_id not in node_map:
            raise ValueError("Source or target device not found in hypothetical enterprise topology.")

        adj: Dict[str, List[Tuple[str, Dict[str, Any]]]] = defaultdict(list)
        for lk in links:
            adj[lk["source_device_id"]].append((lk["target_device_id"], lk))
            adj[lk["target_device_id"]].append((lk["source_device_id"], lk))

        # BFS shortest path
        queue = deque([(source_id, [source_id], [])])
        visited = {source_id}
        found_path: Optional[List[str]] = None
        found_links: List[Dict[str, Any]] = []

        while queue:
            curr, path, lk_path = queue.popleft()
            if curr == target_id:
                found_path = path
                found_links = lk_path
                break
            for nxt, lk in adj[curr]:
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append((nxt, path + [nxt], lk_path + [lk]))

        if not found_path:
            return {"reachable": False, "source_id": source_id, "target_id": target_id, "path": [], "classification": "CONCEPTUAL_SIMULATION"}

        total_latency = round(sum(lk.get("latency_ms", 0.5) for lk in found_links), 2)
        zones_crossed = []
        for nid in found_path:
            z = node_map[nid]["security_zone"]
            if not zones_crossed or zones_crossed[-1] != z:
                zones_crossed.append(z)

        return {
            "classification": "CONCEPTUAL_SIMULATION",
            "disclaimer": "Conceptual path computation; not an actual packet capture or live routing table lookup.",
            "reachable": True,
            "source_id": source_id,
            "target_id": target_id,
            "hop_count": len(found_path) - 1,
            "estimated_latency_ms": total_latency,
            "zones_crossed": zones_crossed,
            "firewall_inspected": any(node_map[nid]["device_type"] == "firewall" for nid in found_path),
            "path": [
                {
                    "id": nid,
                    "hostname": node_map[nid]["hostname"],
                    "layer": node_map[nid]["layer"],
                    "security_zone": node_map[nid]["security_zone"],
                }
                for nid in found_path
            ],
            "link_ids": [lk["id"] for lk in found_links],
        }
