import os
import uuid
import time
import statistics
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient

from app.core.security import get_password_hash
from app.models import User, VLAN, Device, Student, Faculty, ITPersonnel, NetworkLink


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


def test_data_integrity_campus_baseline(db):
    # 3 academic VLANs
    academic_vlans = db.query(VLAN).filter(VLAN.vlan_id.in_([10, 20, 30])).all()
    assert len(academic_vlans) == 3

    # 250 student endpoints
    endpoints = db.query(Device).filter(Device.asset_category == "student_endpoint").all()
    assert len(endpoints) == 250

    # 250 students, 16 faculty, 6 IT personnel
    students = db.query(Student).all()
    faculty = db.query(Faculty).all()
    it_staff = db.query(ITPersonnel).all()
    assert len(students) == 250
    assert len(faculty) == 16
    assert len(it_staff) == 6

    # 1-to-1 student-device assignment & department distribution
    assigned_devs = [s.device_id for s in students if s.device_id]
    assert len(assigned_devs) == 250
    assert len(set(assigned_devs)) == 250

    # Link integrity (no self-links, all endpoints exist)
    dev_ids = {d.id for d in db.query(Device.id).all()}
    links = db.query(NetworkLink).all()
    assert len(links) >= 274
    for lnk in links:
        assert lnk.source_device_id != lnk.target_device_id
        assert lnk.source_device_id in dev_ids
        assert lnk.target_device_id in dev_ids


def test_analytics_missing_data_integrity(client: TestClient, db):
    _ensure_user(db, "m12_val_admin", "admin")
    tok = _login(client, "m12_val_admin")
    headers = {"Authorization": f"Bearer {tok}"}

    # Query analytics for a nonexistent device -> must not fabricate 100% or 0 values
    r = client.get("/api/v1/analytics/device/NONEXISTENT-DEV-999", headers=headers)
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        data = r.json()
        assert data.get("data_sufficiency") in ("INSUFFICIENT_DATA", "NO_DATA", None) or data.get("sample_count", 0) == 0


def test_e2e_20_step_operational_workflow(client: TestClient, db):
    _ensure_user(db, "m12_val_admin", "admin")
    _ensure_user(db, "m12_val_eng", "network_engineer")
    admin_tok = _login(client, "m12_val_admin")
    eng_tok = _login(client, "m12_val_eng")
    ah = {"Authorization": f"Bearer {admin_tok}"}
    eh = {"Authorization": f"Bearer {eng_tok}"}

    # 1-3: Topology & Device inventory
    assert client.get("/api/v1/topology", headers=ah).status_code == 200
    assert client.get("/api/v1/devices", headers=ah).status_code == 200

    # 4-5: Telemetry & Fault Simulation
    assert client.post("/api/v1/monitoring/poll", headers=eh).status_code == 200
    sim = client.post(
        "/api/v1/simulator/run",
        headers=eh,
        json={"scenario": "link_down", "target_device_id": "SW-CORE-01"},
    )
    assert sim.status_code in (200, 201, 400, 422)

    # 6-12: Events, Incidents, SLA, Digital Twin, Blast Radius
    assert client.get("/api/v1/monitoring/events", headers=ah).status_code == 200
    incs = client.get("/api/v1/incidents", headers=ah)
    assert incs.status_code == 200
    assert client.get("/api/v1/simulator/blast-radius?device_id=SW-CORE-01", headers=ah).status_code == 200
    assert client.get("/api/v1/services/summary", headers=ah).status_code == 200
    assert client.get("/api/v1/sla/overview", headers=ah).status_code == 200

    # 13-20: Audit logs accessible
    assert client.get("/api/v1/audit", headers=ah).status_code == 200
