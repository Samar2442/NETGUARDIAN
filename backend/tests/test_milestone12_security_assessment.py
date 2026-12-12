import uuid
from datetime import datetime, timedelta, timezone
import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models import User, RemediationProposal, Incident, Device


@pytest.fixture
def sec_users(client: TestClient, db):
    for username, role in [
        ("m12_viewer", "viewer"),
        ("m12_engineer", "network_engineer"),
        ("m12_admin", "admin"),
        ("m12_admin2", "admin"),
        ("m12_disabled", "engineer"),
    ]:
        u = db.query(User).filter(User.username == username).first()
        if not u:
            u = User(
                id=str(uuid.uuid4()),
                username=username,
                email=f"{username}@example.invalid",
                hashed_password=get_password_hash("StrongPass!123"),
                role=role,
                is_active=(username != "m12_disabled"),
            )
            db.add(u)
    db.commit()
    return True


def _login(client: TestClient, username: str, password: str = "StrongPass!123"):
    return client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )


def test_authentication_hardening(client: TestClient, sec_users):
    # 1. Invalid credentials & username enumeration resistance
    r_bad_pass = _login(client, "m12_viewer", "WrongPass!")
    r_no_user = _login(client, "nonexistent_user_999", "WrongPass!")
    assert r_bad_pass.status_code == 401
    assert r_no_user.status_code == 401
    assert r_bad_pass.json().get("detail") == r_no_user.json().get("detail")

    # 2. Missing credentials
    assert client.get("/api/v1/audit").status_code == 401

    # 3. Expired JWT
    expired = create_access_token(
        subject="m12_viewer",
        role="viewer",
        expires_delta=timedelta(minutes=-5),
    )
    assert client.get("/api/v1/audit", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    # 4. Modified JWT / Invalid signature / alg=none
    valid_login = _login(client, "m12_admin")
    assert valid_login.status_code == 200
    tok = valid_login.json()["access_token"]
    parts = tok.split(".")
    tampered = f"{parts[0]}.{parts[1]}.invalidsig"
    assert client.get("/api/v1/audit", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401

    alg_none = jwt.encode(
        {
            "sub": "m12_admin",
            "role": "admin",
            "iat": int(datetime.now(timezone.utc).timestamp()),
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp()),
            "jti": str(uuid.uuid4()),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
        },
        "",
        algorithm="none",
    )
    assert client.get("/api/v1/audit", headers={"Authorization": f"Bearer {alg_none}"}).status_code == 401

    # 5. Incorrect issuer / audience
    bad_iss = jwt.encode(
        {
            "sub": "m12_admin",
            "role": "admin",
            "iat": int(datetime.now(timezone.utc).timestamp()),
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp()),
            "jti": str(uuid.uuid4()),
            "iss": "evil-issuer",
            "aud": settings.JWT_AUDIENCE,
        },
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    assert client.get("/api/v1/audit", headers={"Authorization": f"Bearer {bad_iss}"}).status_code == 401

    # 6. Disabled user rejected
    assert _login(client, "m12_disabled").status_code in (401, 403)


def test_session_revocation_and_refresh_reuse(client: TestClient, sec_users):
    r = _login(client, "m12_engineer")
    assert r.status_code == 200
    refresh1 = r.json()["refresh_token"]

    # Refresh rotates token
    r_ref = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert r_ref.status_code == 200
    access2 = r_ref.json()["access_token"]
    refresh2 = r_ref.json()["refresh_token"]
    assert refresh2 != refresh1

    # Reusing refresh1 triggers reuse detection and revokes sessions
    r_reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert r_reuse.status_code == 401

    # access2 should now be revoked as well
    assert client.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {access2}"}).status_code == 401

    # Fresh login + logout revokes current token
    r2 = _login(client, "m12_engineer")
    access3 = r2.json()["access_token"]
    assert client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {access3}"}).status_code == 200
    assert client.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {access3}"}).status_code == 401


def test_rbac_permission_matrix_and_self_approval(client: TestClient, db, sec_users):
    v_tok = _login(client, "m12_viewer").json()["access_token"]
    e_tok = _login(client, "m12_engineer").json()["access_token"]
    a2_tok = _login(client, "m12_admin2").json()["access_token"]

    dev = db.query(Device).first()
    inc = db.query(Incident).first()
    if not inc:
        inc = Incident(
            id=str(uuid.uuid4()),
            incident_number=f"INC-M12-{uuid.uuid4().hex[:6].upper()}",
            title="M12 Sec Test Incident",
            description="Test incident",
            severity="medium",
            status="open",
            source_device_id=dev.id if dev else None,
        )
        db.add(inc)
        db.commit()

    # Viewer cannot call admin-only endpoints or propose remediation (engineer+)
    assert client.post(
        "/api/v1/integrations/credentials",
        headers={"Authorization": f"Bearer {v_tok}"},
        json={"name": "test", "credential_type": "ssh", "username": "u", "secret": "s"},
    ).status_code == 403
    assert client.post(
        "/api/v1/remediation",
        headers={"Authorization": f"Bearer {v_tok}"},
        json={
            "incident_id": inc.id,
            "device_id": dev.id,
            "title": "Viewer Create VLAN",
            "operation": "CREATE_VLAN",
            "parameters": {"vlan_id": 10},
        },
    ).status_code == 403

    # Engineer can propose remediation
    prop = client.post(
        "/api/v1/remediation",
        headers={"Authorization": f"Bearer {e_tok}"},
        json={
            "incident_id": inc.id,
            "device_id": dev.id,
            "title": "Engineer Create VLAN",
            "operation": "CREATE_VLAN",
            "parameters": {"vlan_id": 10},
        },
    )
    assert prop.status_code in (200, 201), prop.text
    rem_id = prop.json()["id"]

    # Engineer cannot approve remediation (admin only)
    assert client.post(
        f"/api/v1/remediation/{rem_id}/approve",
        headers={"Authorization": f"Bearer {e_tok}"},
    ).status_code == 403

    # Admin can approve engineer's proposal
    assert client.post(
        f"/api/v1/remediation/{rem_id}/approve",
        headers={"Authorization": f"Bearer {a2_tok}"},
    ).status_code == 200

    # Tampering remediation parameters in DB invalidates approval digest on execution
    rem = db.query(RemediationProposal).filter(RemediationProposal.id == rem_id).first()
    rem.parameters = {"vlan_id": 999, "name": "TAMPERED"}
    db.commit()

    exec_tampered = client.post(
        f"/api/v1/remediation/{rem_id}/execute",
        headers={"Authorization": f"Bearer {a2_tok}"},
    )
    assert exec_tampered.status_code in (400, 409, 422)


def test_input_validation_and_security_headers(client: TestClient, db, sec_users):
    e_tok = _login(client, "m12_engineer").json()["access_token"]
    a_tok = _login(client, "m12_admin").json()["access_token"]
    dev = db.query(Device).first()
    inc = db.query(Incident).first()

    # Command injection attempt in remediation
    inj = client.post(
        "/api/v1/remediation",
        headers={"Authorization": f"Bearer {e_tok}"},
        json={
            "incident_id": inc.id,
            "device_id": dev.id,
            "title": "Injection Test",
            "operation": "ENABLE_INTERFACE",
            "target_interface": "GigabitEthernet0/1; rm -rf /",
            "parameters": {},
        },
    )
    assert inj.status_code in (400, 422)

    # SQL injection attempt in query
    sqli = client.get(
        "/api/v1/audit?actor=' OR '1'='1",
        headers={"Authorization": f"Bearer {a_tok}"},
    )
    assert sqli.status_code in (200, 400, 422)

    # Security headers present on responses
    resp = client.get("/health/live")
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert "Content-Security-Policy" in resp.headers


def test_legacy_endpoints_require_authentication(client: TestClient):
    """Regression test: all legacy operational & state-changing endpoints reject unauthenticated requests."""
    get_endpoints = [
        "/api/v1/devices",
        "/api/v1/interfaces",
        "/api/v1/vlans",
        "/api/v1/routes",
        "/api/v1/topology",
        "/api/v1/topology/links",
        "/api/v1/topology/dependencies",
        "/api/v1/monitoring/overview",
        "/api/v1/monitoring/metrics",
        "/api/v1/monitoring/events",
        "/api/v1/incidents",
        "/api/v1/drift/compare/SW-CORE-01",
        "/api/v1/simulator/topology",
        "/api/v1/simulator/blast-radius",
        "/api/v1/training/scenarios",
    ]
    for ep in get_endpoints:
        assert client.get(ep).status_code == 401, f"Expected 401 for unauthenticated GET {ep}"

    assert client.post("/api/v1/monitoring/poll").status_code == 401
    assert client.post("/api/v1/simulator/run", json={}).status_code == 401
    assert client.post("/api/v1/training/inject-fault", json={}).status_code == 401
    assert client.post("/api/v1/training/grade-diagnosis", json={}).status_code == 401
    assert client.put("/api/v1/incidents/fake/status?status=RESOLVED").status_code == 401
    assert client.put("/api/v1/interfaces/fake/admin-status?status=up").status_code == 401
