import uuid
from fastapi.testclient import TestClient

from app.core.security import get_password_hash
from app.models import User, Device, Incident
from app.services.telemetry_normalizer import TelemetryNormalizer
from app.services.integration_validator import IntegrationValidator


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


def test_snmp_counter_delta_wraparound_and_missing_data():
    # Normal 1 Gbps interface: 125_000_000 bytes in 10s = 100_000_000 bps = 10%
    res = TelemetryNormalizer.calculate_counter_utilization(
        prev_octets=1_000_000,
        curr_octets=126_000_000,
        elapsed_seconds=10.0,
        speed_bps=1_000_000_000,
    )
    assert res is not None
    assert res["bps"] == 100_000_000.0
    assert res["utilization_pct"] == 10.0

    # 32-bit wraparound: prev near 2^32, curr wrapped past 0
    wrap = TelemetryNormalizer.calculate_counter_utilization(
        prev_octets=(1 << 32) - 500_000,
        curr_octets=500_000,
        elapsed_seconds=10.0,
        speed_bps=1_000_000_000,
        counter_bits=32,
        device_restarted=False,
    )
    assert wrap is not None
    assert wrap["bps"] == 800_000.0

    # Device restart resets counter -> must return None (cannot fabricate utilization)
    assert TelemetryNormalizer.calculate_counter_utilization(
        prev_octets=5_000_000,
        curr_octets=100_000,
        elapsed_seconds=10.0,
        speed_bps=1_000_000_000,
        device_restarted=True,
    ) is None

    # Missing telemetry -> None (never zero)
    assert TelemetryNormalizer.calculate_counter_utilization(None, 100, 10.0, 1_000_000) is None
    assert TelemetryNormalizer.calculate_counter_utilization(100, 200, 0.0, 1_000_000) is None
    assert TelemetryNormalizer.calculate_counter_utilization(100, 200, 10.0, 0) is None


def test_remediation_self_approval_and_lab_mode_boundaries(client: TestClient, db):
    _ensure_user(db, "m13_admin_a", "admin")
    _ensure_user(db, "m13_admin_b", "admin")
    tok_a = _login(client, "m13_admin_a")
    tok_b = _login(client, "m13_admin_b")

    dev = db.query(Device).first()
    inc = Incident(
        id=str(uuid.uuid4()),
        incident_number=f"INC-M13-{uuid.uuid4().hex[:6].upper()}",
        title="M13 Lab Test Incident",
        description="Test incident",
        severity="medium",
        status="open",
        source_device_id=dev.id,
    )
    db.add(inc)
    db.commit()

    # Admin A proposes remediation
    prop = client.post(
        "/api/v1/remediation",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={
            "incident_id": inc.id,
            "device_id": dev.id,
            "title": "M13 Self-Approval Guard Test",
            "operation": "CREATE_VLAN",
            "parameters": {"vlan_id": 10},
            "execution_mode": "LAB",
        },
    )
    assert prop.status_code == 201, prop.text
    rem_id = prop.json()["id"]

    # Admin A cannot self-approve
    self_app = client.post(
        f"/api/v1/remediation/{rem_id}/approve",
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    assert self_app.status_code == 409

    # Admin B can approve
    ok_app = client.post(
        f"/api/v1/remediation/{rem_id}/approve",
        headers={"Authorization": f"Bearer {tok_b}"},
    )
    assert ok_app.status_code == 200

    # Executing LAB mode on an unauthorized device is rejected with 403
    exec_lab = client.post(
        f"/api/v1/remediation/{rem_id}/execute",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"execution_mode": "LAB"},
    )
    assert exec_lab.status_code == 403

    # PRODUCTION mode is disabled by default
    prop_prod = client.post(
        "/api/v1/remediation",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={
            "incident_id": inc.id,
            "device_id": dev.id,
            "title": "M13 Prod Disabled Test",
            "operation": "CREATE_VLAN",
            "parameters": {"vlan_id": 10},
            "execution_mode": "PRODUCTION",
        },
    )
    assert prop_prod.status_code == 201
    prod_id = prop_prod.json()["id"]
    assert client.post(
        f"/api/v1/remediation/{prod_id}/approve",
        headers={"Authorization": f"Bearer {tok_b}"},
    ).status_code == 200
    assert client.post(
        f"/api/v1/remediation/{prod_id}/execute",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"execution_mode": "PRODUCTION"},
    ).status_code == 403


def test_integration_validator_never_claims_validated_without_real_devices(db):
    report = IntegrationValidator.build_validation_report(db)
    for name, info in report["integrations"].items():
        assert info["status"] != "VALIDATED"
