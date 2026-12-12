from app.models import ConfigDrift, ConfigSnapshot, Device, Event, Incident
from app.services.compliance_engine import ComplianceEngine
from app.services.config_management import ConfigManagementService


def _auth_header(client, username, password):
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_missing_evidence_never_marked_compliant(db):
    dev = db.query(Device).filter(Device.device_type == "l2_switch").first()
    assert dev is not None

    # Evaluate in LAB where no snapshot exists
    res = ComplianceEngine.evaluate_device_compliance(db, dev.id, environment="LAB", persist=False)
    assert res["has_config"] is False
    statuses = {r["rule_id"]: r["status"] for r in res["results"]}
    assert statuses["NET-VLAN-001"] == "UNKNOWN"
    assert statuses["SEC-SSH-001"] == "UNKNOWN"


def test_unsupported_rules_on_endpoint(db):
    ep = db.query(Device).filter(Device.device_type == "endpoint").first()
    assert ep is not None
    res = ComplianceEngine.evaluate_device_compliance(db, ep.id, environment="SIMULATION", persist=False)
    statuses = {r["rule_id"]: r["status"] for r in res["results"]}
    assert statuses["NET-TRUNK-001"] == "NOT_SUPPORTED"
    assert statuses["SEC-PORTSEC-001"] == "NOT_SUPPORTED"
    assert statuses["REL-ROUTE-001"] == "NOT_SUPPORTED"


def test_compliance_detects_non_compliant_telnet_and_plaintext(db):
    sw = db.query(Device).filter(Device.device_type == "l3_switch").first()
    ConfigManagementService.backup_device_config(
        db,
        sw.id,
        actor="neteng",
        environment="SIMULATION",
        override_content=(
            f"hostname {sw.hostname}\n"
            "enable password WeakPlain123\n"
            "snmp-server community public RO\n"
            "line vty 0 4\n"
            " transport input telnet\n"
        ),
    )
    res = ComplianceEngine.evaluate_device_compliance(db, sw.id, environment="SIMULATION", persist=True)
    statuses = {r["rule_id"]: r["status"] for r in res["results"]}
    assert statuses["SEC-TELNET-001"] == "NON_COMPLIANT"
    assert statuses["SEC-SECRET-001"] == "NON_COMPLIANT"
    assert statuses["SEC-SNMP-001"] == "NON_COMPLIANT"


def test_drift_detection_deduplication_and_incident_creation(db):
    sw = db.query(Device).filter(Device.device_type == "access_switch").first()
    assert sw is not None

    # Clean up prior drifts for deterministic test
    db.query(ConfigDrift).filter(ConfigDrift.device_id == sw.id).delete()
    db.commit()

    # Create approved baseline
    ConfigManagementService.backup_device_config(
        db,
        sw.id,
        actor="admin",
        environment="SIMULATION",
        mark_as_baseline=True,
        override_content=f"hostname {sw.hostname}\nip ssh version 2\nline vty 0 4\n transport input ssh\n",
    )
    # Create critical drifted running config
    ConfigManagementService.backup_device_config(
        db,
        sw.id,
        actor="neteng",
        environment="SIMULATION",
        override_content=f"hostname {sw.hostname}\nline vty 0 4\n transport input telnet\n",
    )

    d1 = ComplianceEngine.detect_and_record_drift(db, sw.id, actor="neteng", environment="SIMULATION")
    assert d1["drift_detected"] is True
    assert d1["severity"] == "CRITICAL"
    assert d1["deduplicated"] is False
    assert d1["event_id"] is not None
    assert d1["incident_id"] is not None

    # Second run with identical drift must deduplicate
    d2 = ComplianceEngine.detect_and_record_drift(db, sw.id, actor="neteng", environment="SIMULATION")
    assert d2["drift_detected"] is True
    assert d2["deduplicated"] is True


def test_compliance_api_filters(client, db):
    sw = db.query(Device).filter(Device.device_type == "l3_switch").first()
    eng_hdr = _auth_header(client, "neteng", "CiscoEngineer2026!")
    view_hdr = _auth_header(client, "auditor", "ViewerAuditor2026!")

    r_eval = client.post(f"/api/v1/config/compliance/evaluate/{sw.id}?environment=SIMULATION", headers=eng_hdr)
    assert r_eval.status_code == 200

    r_ov = client.get("/api/v1/config/compliance/overview?environment=SIMULATION", headers=view_hdr)
    assert r_ov.status_code == 200
    assert "overall_compliance_score" in r_ov.json()

    r_res = client.get(f"/api/v1/config/compliance/results?device_id={sw.id}&environment=SIMULATION", headers=view_hdr)
    assert r_res.status_code == 200
    assert len(r_res.json()) > 0
