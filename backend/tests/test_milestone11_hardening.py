import pytest
from app.core.rate_limit import RedisRateLimiter
from app.middleware.observability import sanitize_log_message
from app.models import BackgroundTaskRecord, RefreshToken, User, UserSession
from app.services.task_queue import DistributedTaskQueue


def _login(client, username, password):
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200
    return r.json()


def test_jwt_session_logout_refresh_rotation_and_reuse_detection(client, db):
    tok1 = _login(client, "neteng", "CiscoEngineer2026!")
    hdr1 = {"Authorization": f"Bearer {tok1['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=hdr1).status_code == 200

    # Concurrent session visible
    sess_list = client.get("/api/v1/auth/sessions", headers=hdr1)
    assert sess_list.status_code == 200
    assert len(sess_list.json()) >= 1

    # Refresh token rotation
    ref1 = tok1["refresh_token"]
    r_rot = client.post("/api/v1/auth/refresh", json={"refresh_token": ref1})
    assert r_rot.status_code == 200
    tok2 = r_rot.json()
    hdr2 = {"Authorization": f"Bearer {tok2['access_token']}"}

    # Old access token was revoked on rotation
    assert client.get("/api/v1/auth/me", headers=hdr1).status_code == 401
    # New access token works
    assert client.get("/api/v1/auth/me", headers=hdr2).status_code == 200

    # Refresh token reuse detection: reusing ref1 revokes entire family including tok2!
    r_reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": ref1})
    assert r_reuse.status_code == 401
    assert client.get("/api/v1/auth/me", headers=hdr2).status_code == 401

    # Login again & test explicit logout revocation
    tok3 = _login(client, "neteng", "CiscoEngineer2026!")
    hdr3 = {"Authorization": f"Bearer {tok3['access_token']}"}
    assert client.post("/api/v1/auth/logout", headers=hdr3).status_code == 200
    assert client.get("/api/v1/auth/me", headers=hdr3).status_code == 401


def test_admin_session_revocation_and_object_level_auth(client):
    admin_tok = _login(client, "admin", "NetGuardianAdmin2026!")
    eng_tok = _login(client, "neteng", "CiscoEngineer2026!")
    aud_tok = _login(client, "auditor", "ViewerAuditor2026!")

    admin_hdr = {"Authorization": f"Bearer {admin_tok['access_token']}"}
    eng_hdr = {"Authorization": f"Bearer {eng_tok['access_token']}"}
    aud_hdr = {"Authorization": f"Bearer {aud_tok['access_token']}"}

    # Remediation GET now requires auth
    assert client.get("/api/v1/remediation").status_code == 401
    assert client.get("/api/v1/remediation", headers=aud_hdr).status_code == 200

    # Object-level auth: auditor cannot revoke neteng's session
    eng_sessions = client.get("/api/v1/auth/sessions", headers=eng_hdr).json()
    assert len(eng_sessions) >= 1
    sid = eng_sessions[0]["id"]
    assert client.post(f"/api/v1/auth/sessions/{sid}/revoke", headers=aud_hdr).status_code == 403

    # Admin can revoke neteng's session
    assert client.post(f"/api/v1/auth/sessions/{sid}/revoke", headers=admin_hdr).status_code == 200
    assert client.get("/api/v1/auth/me", headers=eng_hdr).status_code == 401


def test_redis_rate_limiter_atomic_and_safe_failure_fallback():
    class _BrokenRedis:
        def ttl(self, *a, **kw):
            raise ConnectionError("Redis unreachable")
        def get(self, *a, **kw):
            raise ConnectionError("Redis unreachable")
        def pipeline(self):
            raise ConnectionError("Redis unreachable")

    rl = RedisRateLimiter(
        namespace="test",
        max_attempts=3,
        window_seconds=60,
        cooldown_seconds=120,
        redis_client=_BrokenRedis(),
    )
    # Must NOT allow unlimited attempts when Redis is down
    for _ in range(3):
        rl.record_failure("ip:10.0.0.5")
    blocked, retry = rl.is_blocked("ip:10.0.0.5")
    assert blocked is True
    assert retry > 0


def test_background_task_queue_dedupe_and_retry(db):
    t1 = DistributedTaskQueue.enqueue(
        db, "telemetry.collect_once", dedupe_key="dedupe-m11-1", created_by="admin"
    )
    t2 = DistributedTaskQueue.enqueue(
        db, "telemetry.collect_once", dedupe_key="dedupe-m11-1", created_by="admin"
    )
    assert t1.id == t2.id

    done = DistributedTaskQueue.process_task(db, t1.id)
    assert done.status == "SUCCEEDED"

    # Unknown task handler marks FAILED cleanly
    bad = BackgroundTaskRecord(task_name="nonexistent.task", status="QUEUED", max_retries=1)
    db.add(bad)
    db.commit()
    res = DistributedTaskQueue.process_task(db, bad.id)
    assert res.status == "FAILED"


def test_logging_sanitization_and_observability_endpoints(client):
    dirty = "login failed password=MySecret123 token=eyJhbGciOiJIUzI1NiJ9 snmp_auth=PrivPass99"
    cleaned = sanitize_log_message(dirty)
    assert "MySecret123" not in cleaned
    assert "eyJhbGciOiJIUzI1NiJ9" not in cleaned
    assert "PrivPass99" not in cleaned
    assert "[REDACTED]" in cleaned

    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200
    m = client.get("/metrics")
    assert m.status_code == 200
    assert "netguardian_http_requests_total" in m.text

    # Deployment info requires auth and exposes no secrets
    assert client.get("/api/v1/system/deployment").status_code == 401
    tok = _login(client, "auditor", "ViewerAuditor2026!")
    dep = client.get("/api/v1/system/deployment", headers={"Authorization": f"Bearer {tok['access_token']}"})
    assert dep.status_code == 200
    assert "SECRET_KEY" not in dep.text
    assert dep.json()["production_execution_enabled"] is False
