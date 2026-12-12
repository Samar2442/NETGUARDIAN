import pytest
from app.models import Device, ConfigSnapshot
from app.services.config_management import (
    ConfigManagementService,
    EnvironmentIsolationError,
    compute_config_hash,
    redact_sensitive_config,
)


def _auth_header(client, username, password):
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_secret_redaction_preserves_structure():
    raw = (
        "hostname SW-CORE-01\n"
        "enable secret 5 $1$xyz$AbCdEf\n"
        "username admin secret SuperSecret123!\n"
        "snmp-server community private RO\n"
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "MIIEowIBAAKCAQE...\n"
        "-----END RSA PRIVATE KEY-----\n"
        "interface GigabitEthernet0/1\n"
        " no shutdown\n"
    )
    redacted = redact_sensitive_config(raw)
    assert "SuperSecret123!" not in redacted
    assert "$1$xyz$AbCdEf" not in redacted
    assert "private" not in redacted
    assert "MIIEowIBAAKCAQE" not in redacted
    assert "[REDACTED]" in redacted
    assert "[REDACTED PRIVATE KEY BLOCK]" in redacted
    assert "interface GigabitEthernet0/1" in redacted


def test_backup_versioning_and_duplicate_handling(db):
    dev = db.query(Device).filter(Device.device_type == "l3_switch").first()
    assert dev is not None

    r1 = ConfigManagementService.backup_device_config(
        db, dev.id, actor="neteng", environment="SIMULATION", override_content="hostname SW-TEST\ninterface Gi0/1\n no shutdown\n"
    )
    assert r1["unchanged"] is False
    v1 = r1["version_number"]

    # Identical config should NOT create a duplicate version
    r2 = ConfigManagementService.backup_device_config(
        db, dev.id, actor="neteng", environment="SIMULATION", override_content="hostname SW-TEST\ninterface Gi0/1\n no shutdown\n"
    )
    assert r2["unchanged"] is True
    assert r2["version_number"] == v1

    # Modified config creates new version with previous_version_id and hash
    r3 = ConfigManagementService.backup_device_config(
        db, dev.id, actor="neteng", environment="SIMULATION", override_content="hostname SW-TEST\ninterface Gi0/1\n shutdown\n"
    )
    assert r3["unchanged"] is False
    assert r3["version_number"] == v1 + 1
    assert r3["snapshot"].previous_version_id == r1["snapshot"].id
    assert r3["snapshot"].content_hash == compute_config_hash("hostname SW-TEST\ninterface Gi0/1\n shutdown\n")

    # Compare versions
    cmp = ConfigManagementService.compare_versions(db, r1["snapshot"].id, r3["snapshot"].id)
    assert cmp["unchanged"] is False
    assert "shutdown" in cmp["added_lines"]
    assert "no shutdown" in cmp["removed_lines"]
    assert "interface Gi0/1" in cmp["modified_sections"]


def test_environment_isolation_blocks_production_and_cross_env_compare(db):
    dev = db.query(Device).filter(Device.device_type == "l3_switch").first()
    with pytest.raises(EnvironmentIsolationError):
        ConfigManagementService.backup_device_config(db, dev.id, actor="admin", environment="PRODUCTION")

    s_sim = ConfigSnapshot(
        device_id=dev.id,
        config_type="running-config",
        version_number=1,
        content="hostname SIM",
        redacted_content="hostname SIM",
        content_hash=compute_config_hash("hostname SIM"),
        source_environment="SIMULATION",
    )
    s_lab = ConfigSnapshot(
        device_id=dev.id,
        config_type="running-config",
        version_number=1,
        content="hostname LAB",
        redacted_content="hostname LAB",
        content_hash=compute_config_hash("hostname LAB"),
        source_environment="LAB",
    )
    db.add_all([s_sim, s_lab])
    db.commit()

    with pytest.raises(EnvironmentIsolationError):
        ConfigManagementService.compare_versions(db, s_sim.id, s_lab.id)


def test_restore_preview_and_api_rbac(client, db):
    dev = db.query(Device).filter(Device.device_type == "l3_switch").first()
    eng_hdr = _auth_header(client, "neteng", "CiscoEngineer2026!")
    view_hdr = _auth_header(client, "auditor", "ViewerAuditor2026!")

    # Viewer cannot create backup
    resp_forbidden = client.post(
        "/api/v1/config/backups",
        json={"device_id": dev.id, "environment": "SIMULATION"},
        headers=view_hdr,
    )
    assert resp_forbidden.status_code == 403

    # Engineer creates backup
    resp_ok = client.post(
        "/api/v1/config/backups",
        json={"device_id": dev.id, "environment": "SIMULATION"},
        headers=eng_hdr,
    )
    assert resp_ok.status_code == 200
    snap_id = resp_ok.json()["snapshot"]["id"]

    # Restore preview requires approval
    prev_resp = client.post(
        "/api/v1/config/restore-preview",
        json={"device_id": dev.id, "target_snapshot_id": snap_id},
        headers=eng_hdr,
    )
    assert prev_resp.status_code == 200
    assert prev_resp.json()["requires_approval"] is True
    assert prev_resp.json()["recommended_operation"] == "RESTORE_CONFIG_SNAPSHOT"
