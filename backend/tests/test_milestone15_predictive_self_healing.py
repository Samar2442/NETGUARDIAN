import uuid
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

from app.core.security import get_password_hash
from app.models import (
    Device,
    DeviceTelemetry,
    Incident,
    NetworkLink,
    PredictiveFailureRecord,
    User,
)
from app.services.network_capacity_engine import NetworkCapacityEngine
from app.services.predictive_failure_engine import PredictiveFailureEngine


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


def test_predictive_failure_insufficient_and_controlled_trend(db):
    # Isolated device with < 3 samples -> INSUFFICIENT_DATA
    iso_dev = Device(
        id=f"M15-ISO-{uuid.uuid4().hex[:6]}",
        hostname=f"M15-ISO-{uuid.uuid4().hex[:6]}",
        device_type="access_switch",
        management_ip="10.99.99.10",
        status="online",
        environment="SIMULATION",
        asset_category="infrastructure",
    )
    db.add(iso_dev)
    db.commit()

    res_insuff = PredictiveFailureEngine.predict_device_risks(db, device_id=iso_dev.id, hours=24)
    assert res_insuff["status"] == "INSUFFICIENT_DATA"

    # Add rising CPU series -> WARNING / CRITICAL prediction (and never creates an Incident)
    inc_before = db.query(Incident).count()
    now = datetime.now(timezone.utc)
    for idx, cpu in enumerate([60.0, 72.0, 84.0, 95.0]):
        db.add(DeviceTelemetry(
            device_id=iso_dev.id,
            timestamp=now - timedelta(minutes=(3 - idx) * 10),
            cpu_usage_pct=cpu,
            memory_usage_pct=50.0,
            packet_loss_pct=0.0,
            telemetry_source="SIMULATION",
            collection_method="SIMULATION",
        ))
    db.commit()

    res_ok = PredictiveFailureEngine.predict_device_risks(db, device_id=iso_dev.id, hours=24, persist=True)
    assert res_ok["status"] == "OK"
    cpu_preds = [p for p in res_ok["predictions"] if p["prediction_type"] == "CPU_SATURATION"]
    assert cpu_preds and cpu_preds[0]["risk_level"] in {"WARNING", "CRITICAL"}
    assert db.query(Incident).count() == inc_before

    # Prediction accuracy tracking & model drift evaluation
    db.add(PredictiveFailureRecord(
        target_type="device",
        target_id=iso_dev.id,
        target_name=iso_dev.hostname,
        prediction_type="CPU_SATURATION",
        risk_level="CRITICAL",
        predicted_value=95.0,
        observed_value=94.0,
        actual_outcome="OCCURRED",
        evaluated_at=datetime.now(timezone.utc),
    ))
    db.commit()
    acc = PredictiveFailureEngine.evaluate_prediction_accuracy(db)
    assert acc["status"] == "OK"
    assert acc["precision"] is not None


def test_capacity_bottlenecks_and_forecast_windows(db):
    cap30 = NetworkCapacityEngine.analyze_capacity(db, forecast_days=30, environment="SIMULATION")
    assert cap30["forecast_window_days"] == 30
    assert len(cap30["department_capacity"]) >= 3

    cap180 = NetworkCapacityEngine.analyze_capacity(db, forecast_days=180, environment="SIMULATION")
    assert cap180["forecast_window_days"] == 180


def test_self_healing_safety_stale_rejection_cooldown_and_emergency_stop(client: TestClient, db):
    _ensure_user(db, "m15_viewer", "viewer")
    _ensure_user(db, "m15_eng", "network_engineer")
    _ensure_user(db, "m15_admin", "admin")
    v_tok = _login(client, "m15_viewer")
    e_tok = _login(client, "m15_eng")
    a_tok = _login(client, "m15_admin")

    # Viewer cannot toggle policies or emergency stop
    assert client.post(
        "/api/v1/self-healing/control",
        headers={"Authorization": f"Bearer {v_tok}"},
        json={"action": "PAUSE"},
    ).status_code == 403

    # Create isolated device with NO telemetry -> stale/missing telemetry blocks execution
    sh_dev = Device(
        id=f"M15-SH-{uuid.uuid4().hex[:6]}",
        hostname=f"M15-SH-{uuid.uuid4().hex[:6]}",
        device_type="access_switch",
        management_ip="10.99.99.20",
        status="online",
        environment="SIMULATION",
        asset_category="infrastructure",
    )
    inc = Incident(
        id=str(uuid.uuid4()),
        incident_number=f"INC-M15-{uuid.uuid4().hex[:6].upper()}",
        title="M15 Self Healing Test",
        description="Test",
        severity="medium",
        status="open",
        source_device_id=sh_dev.id,
    )
    db.add_all([sh_dev, inc])
    db.commit()

    # Missing telemetry -> BLOCKED
    r_stale = client.post(
        "/api/v1/self-healing/policies/reapply_lab_trunk_vlan/trigger",
        headers={"Authorization": f"Bearer {e_tok}"},
        json={
            "device_id": sh_dev.id,
            "incident_id": inc.id,
            "target_interface": "GigabitEthernet0/1",
            "parameters": {"vlan_id": 10},
            "confidence": 0.9,
        },
    )
    assert r_stale.status_code == 200
    assert r_stale.json()["status"] == "BLOCKED"
    assert "freshness" in (r_stale.json()["error_reason"] or "").lower()

    # Add fresh telemetry -> LEVEL_2_HUMAN_APPROVED creates PROPOSED (not auto-executed)
    db.add(DeviceTelemetry(
        device_id=sh_dev.id,
        timestamp=datetime.now(timezone.utc),
        cpu_usage_pct=20.0,
        memory_usage_pct=30.0,
        packet_loss_pct=0.0,
        telemetry_source="SIMULATION",
        collection_method="SIMULATION",
    ))
    db.commit()

    r_prop = client.post(
        "/api/v1/self-healing/policies/reapply_lab_trunk_vlan/trigger",
        headers={"Authorization": f"Bearer {e_tok}"},
        json={
            "device_id": sh_dev.id,
            "incident_id": inc.id,
            "target_interface": "GigabitEthernet0/1",
            "parameters": {"vlan_id": 10},
            "confidence": 0.9,
        },
    )
    assert r_prop.status_code == 200
    assert r_prop.json()["status"] == "PROPOSED"
    assert r_prop.json()["proposal_id"] is not None

    # Duplicate trigger within cooldown -> BLOCKED
    r_dup = client.post(
        "/api/v1/self-healing/policies/reapply_lab_trunk_vlan/trigger",
        headers={"Authorization": f"Bearer {e_tok}"},
        json={
            "device_id": sh_dev.id,
            "incident_id": inc.id,
            "target_interface": "GigabitEthernet0/1",
            "parameters": {"vlan_id": 10},
            "confidence": 0.9,
        },
    )
    assert r_dup.status_code == 200
    assert r_dup.json()["status"] == "BLOCKED"

    # Emergency stop blocks all triggers; resume restores normal state
    assert client.post(
        "/api/v1/self-healing/control",
        headers={"Authorization": f"Bearer {a_tok}"},
        json={"action": "EMERGENCY_STOP"},
    ).status_code == 200
    r_es = client.post(
        "/api/v1/self-healing/policies/reapply_lab_trunk_vlan/trigger",
        headers={"Authorization": f"Bearer {e_tok}"},
        json={
            "device_id": sh_dev.id,
            "incident_id": inc.id,
            "target_interface": "GigabitEthernet0/1",
            "parameters": {"vlan_id": 10},
            "confidence": 0.9,
        },
    )
    assert r_es.json()["status"] == "BLOCKED"
    assert client.post(
        "/api/v1/self-healing/control",
        headers={"Authorization": f"Bearer {a_tok}"},
        json={"action": "RESUME"},
    ).status_code == 200
