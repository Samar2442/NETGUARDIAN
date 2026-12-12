from app.models import VLAN, Student
from app.services.enterprise_topology import EnterpriseTopologyService
from app.services.scenario_engine import ScenarioEngine


def _auth_header(client, username, password):
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_enterprise_topology_and_validation_integrity():
    topo = EnterpriseTopologyService.get_topology()
    assert topo["environment"] == "HYPOTHETICAL_SIMULATION"
    assert topo["summary"]["total_devices"] >= 40
    assert topo["summary"]["total_links"] >= 45
    assert "CORE" in topo["summary"]["layers"]
    assert "DISTRIBUTION" in topo["summary"]["layers"]
    assert "ACCESS" in topo["summary"]["layers"]
    assert "DATACENTER" in topo["summary"]["layers"]
    assert "BRANCH" in topo["summary"]["layers"]
    assert "CLOUD" in topo["summary"]["layers"]

    val = EnterpriseTopologyService.validate_enterprise_topology()
    assert val["valid"] is True
    assert val["summary"]["critical_errors"] == 0
    assert val["redundancy_analysis"]["core_redundant_pair"] is True
    assert val["redundancy_analysis"]["ha_firewall_pair"] is True


def test_enterprise_vlan_ip_plan_preserves_academic_vlans(db):
    plan = EnterpriseTopologyService.get_vlan_ip_plan()
    assert plan["academic_vlans_preserved"] == [10, 20, 30]
    vids = {v["vlan_id"] for v in plan["vlans"]}
    assert {10, 20, 30, 100, 110, 120, 130, 140, 150, 160, 170, 180}.issubset(vids)

    # Confirm seeded academic VLANs in DB are untouched
    db_vids = {v.vlan_id for v in db.query(VLAN).all()}
    assert {10, 20, 30}.issubset(db_vids)


def test_conceptual_path_tracing():
    res = EnterpriseTopologyService.trace_conceptual_path("ENT-PC-CSE-01", "ENT-DC-DB-01")
    assert res["reachable"] is True
    assert res["classification"] == "CONCEPTUAL_SIMULATION"
    assert res["hop_count"] >= 3


def test_scenario_engine_determinism_and_catalog():
    catalog = ScenarioEngine.list_scenarios()
    assert len(catalog) >= 20

    r1 = ScenarioEngine.run_scenario("PRIMARY_CORE_FAILURE", seed=42)
    r2 = ScenarioEngine.run_scenario("PRIMARY_CORE_FAILURE", seed=42)
    assert r1 == r2
    assert r1["classification"] == "HYPOTHETICAL_SIMULATION"
    assert len(r1["stages"]) == 7
    assert r1["stages"][0]["stage_name"] == "NORMAL OPERATION"
    assert r1["stages"][6]["stage_name"] == "FINAL REPORT"


def test_enterprise_api_endpoints_and_rbac(client):
    # Unauthenticated blocked
    assert client.get("/api/v1/enterprise/topology").status_code == 401

    view_hdr = _auth_header(client, "auditor", "ViewerAuditor2026!")
    assert client.get("/api/v1/enterprise/topology", headers=view_hdr).status_code == 200
    assert client.get("/api/v1/enterprise/vlans-ip-plan", headers=view_hdr).status_code == 200
    assert client.get("/api/v1/enterprise/validate", headers=view_hdr).status_code == 200

    p = client.get("/api/v1/enterprise/path-trace?source_id=ENT-PC-CSE-01&target_id=ENT-CLOUD-APP-01", headers=view_hdr)
    assert p.status_code == 200
    assert p.json()["reachable"] is True

    sc = client.post("/api/v1/enterprise/scenarios/PRIMARY_ISP_OUTAGE/run?seed=99", headers=view_hdr)
    assert sc.status_code == 200
    assert sc.json()["classification"] == "HYPOTHETICAL_SIMULATION"
