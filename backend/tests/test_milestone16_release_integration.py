import uuid
from fastapi.testclient import TestClient

from app.core.security import get_password_hash
from app.models import AuditLog, Device, Event, Incident, User


def _ensure_user(db, username: str, role: str):
    u = db.query(User).filter(User.username == username).first()
    if not u:
        u = User(
            id=str(uuid.uuid4()),
            username=username,
            email=f"{username}@example.invalid",
            hashed_password=get_password_hash("StrongPass!123"),
            role=role,
            is_active=True,
        )
        db.add(u)
        db.commit()


def _login(client: TestClient, username: str) -> str:
    r = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "StrongPass!123"},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_unified_release10_incident_to_recovery_workflow(client: TestClient, db):
    """
    Validates end-to-end Release 1.0 integration across:
    Topology -> Monitoring -> Incident -> AI Investigation -> AI Recommendation ->
    Admin Approval -> Execution -> AuditLog -> Executive Report.
    """
    _ensure_user(db, "m16_eng", "network_engineer")
    _ensure_user(db, "m16_admin", "admin")
    e_tok = _login(client, "m16_eng")
    a_tok = _login(client, "m16_admin")
    eh = {"Authorization": f"Bearer {e_tok}"}
    ah = {"Authorization": f"Bearer {a_tok}"}

    # 1. Topology & Health
    assert client.get("/api/v1/topology", headers=eh).status_code == 200
    assert client.get("/api/v1/monitoring/overview", headers=eh).status_code == 200

    # 2. Seed correlated event & incident
    dev = db.query(Device).filter(Device.asset_category == "infrastructure").first()
    corr_id = f"CORR-M16-{uuid.uuid4().hex[:6]}"
    ev = Event(
        id=str(uuid.uuid4()),
        source_type="device",
        source_id=dev.id,
        device_id=dev.id,
        source_name=dev.hostname,
        event_type="VLAN_TRUNK_PRUNED",
        severity="high",
        message="VLAN 10 removed from trunk",
        correlation_id=corr_id,
    )
    inc = Incident(
        id=str(uuid.uuid4()),
        incident_number=f"INC-M16-{uuid.uuid4().hex[:6].upper()}",
        title="M16 Unified E2E Incident",
        description="Trunk VLAN 10 pruned",
        severity="high",
        status="open",
        source_device_id=dev.id,
        correlation_id=corr_id,
        affected_device_ids=[dev.id],
    )
    db.add_all([ev, inc])
    db.commit()

    # 3. Digital Twin & Blast Radius
    assert client.get(f"/api/v1/simulator/blast-radius?target_type=device&target_id={dev.hostname}", headers=eh).status_code == 200

    # 4. AI Investigation & AI Recommendation
    ai_q = client.post(
        "/api/v1/ai/assistant/ask",
        headers=eh,
        json={"question": "What caused this incident?", "incident_id": inc.id},
    )
    assert ai_q.status_code == 200
    assert f"event:{ev.id}" in ai_q.json()["evidence_ids"]

    rec = client.post(
        "/api/v1/ai/recommendations/propose",
        headers=eh,
        json={
            "incident_id": inc.id,
            "device_id": dev.id,
            "operation": "CREATE_VLAN",
            "parameters": {"vlan_id": 10},
            "justification": "Restore VLAN 10",
            "execution_mode": "SIMULATION",
        },
    )
    assert rec.status_code == 201
    prop_id = rec.json()["proposal_id"]

    # 5. Admin approves & executes in SIMULATION mode
    assert client.post(f"/api/v1/remediation/{prop_id}/approve", headers=ah).status_code == 200
    ex = client.post(f"/api/v1/remediation/{prop_id}/execute", headers=ah).status_code
    assert ex == 200

    # 6. Executive dashboard & AuditLog reflect activity
    assert client.get("/api/v1/reports/executive/dashboard?environment=SIMULATION", headers=ah).status_code == 200
    assert db.query(AuditLog).filter(AuditLog.resource_id == prop_id).count() >= 2
