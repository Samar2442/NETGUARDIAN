import pytest
from app.models import Device, NetworkInterface
from app.services.change_management import (
    ApprovalValidationError,
    ChangeManagementService,
    InvalidStateTransitionError,
    SelfApprovalError,
)


def _auth_header(client, username, password):
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _get_switch_and_trunk(db):
    sw = db.query(Device).filter(Device.device_type == "l3_switch").first()
    iface = db.query(NetworkInterface).filter(NetworkInterface.device_id == sw.id, NetworkInterface.mode == "trunk").first()
    if not iface:
        iface = db.query(NetworkInterface).filter(NetworkInterface.device_id == sw.id).first()
    return sw, iface


def test_change_lifecycle_self_approval_and_digest_invalidation(db):
    sw, iface = _get_switch_and_trunk(db)
    chg = ChangeManagementService.create_change_request(
        db=db,
        actor="neteng",
        title="Add VLAN 30 to trunk",
        description="Allow ECE VLAN 30 on distribution trunk",
        device_id=sw.id,
        target_environment="SIMULATION",
        change_category="Trunk Change",
        operation="ADD_VLAN_TO_TRUNK",
        target_interface=iface.name,
        parameters={"vlan_id": 30},
        business_justification="Enable ECE lab access",
        rollback_plan="Remove VLAN 30 from trunk",
    )
    assert chg.state == "DRAFT"
    assert chg.impact_analysis["status"] in {"ASSESSED", "INSUFFICIENT_EVIDENCE"}

    # Invalid direct jump from DRAFT to APPROVED
    with pytest.raises(InvalidStateTransitionError):
        ChangeManagementService.approve_change(db, chg.id, "admin")

    chg = ChangeManagementService.submit_change(db, chg.id, "neteng")
    assert chg.state == "SUBMITTED"

    # Self-approval must be blocked
    with pytest.raises(SelfApprovalError):
        ChangeManagementService.approve_change(db, chg.id, "neteng")

    # Admin approves
    chg = ChangeManagementService.approve_change(db, chg.id, "admin")
    assert chg.state == "APPROVED"
    assert chg.approval_digest is not None

    # Modifying after approval invalidates approval
    chg = ChangeManagementService.update_change_request(
        db, chg.id, "neteng", {"title": "Modified title after approval"}
    )
    assert chg.state == "DRAFT"
    assert chg.approval_digest is None
    assert chg.approved_by is None


def test_precheck_execute_verify_and_rollback(db):
    sw, iface = _get_switch_and_trunk(db)
    chg = ChangeManagementService.create_change_request(
        db=db,
        actor="neteng",
        title="Enable interface check",
        description="Ensure interface is enabled",
        device_id=sw.id,
        target_environment="SIMULATION",
        change_category="Interface Change",
        operation="ENABLE_INTERFACE",
        target_interface=iface.name,
        parameters={},
        business_justification="Restore link",
        rollback_plan="Disable interface",
    )
    ChangeManagementService.submit_change(db, chg.id, "neteng")
    ChangeManagementService.approve_change(db, chg.id, "admin")

    chg = ChangeManagementService.run_prechecks(db, chg.id, "neteng")
    assert chg.state == "READY_FOR_EXECUTION"
    assert chg.precheck_results["passed"] is True

    chg = ChangeManagementService.execute_change(db, chg.id, "neteng")
    assert chg.state == "POSTCHECK"

    chg = ChangeManagementService.verify_change(db, chg.id, "neteng")
    assert chg.state == "COMPLETED"
    assert chg.postcheck_results["verified"] is True

    chg = ChangeManagementService.rollback_change(db, chg.id, "admin")
    assert chg.state == "ROLLED_BACK"

    # Restore interface up so downstream session tests see clean campus baseline
    iface.admin_status = "up"
    iface.oper_status = "up"
    db.commit()


def test_production_change_blocked_by_default(db):
    sw, iface = _get_switch_and_trunk(db)
    chg = ChangeManagementService.create_change_request(
        db=db,
        actor="neteng",
        title="Prod change attempt",
        description="Attempt in PRODUCTION",
        device_id=sw.id,
        target_environment="PRODUCTION",
        change_category="Interface Change",
        operation="ENABLE_INTERFACE",
        target_interface=iface.name,
        parameters={},
        business_justification="Test prod guard",
        rollback_plan="Revert",
    )
    ChangeManagementService.submit_change(db, chg.id, "neteng")
    ChangeManagementService.approve_change(db, chg.id, "admin")
    chg = ChangeManagementService.run_prechecks(db, chg.id, "neteng")
    assert chg.state == "FAILED"
    assert chg.precheck_results["passed"] is False


def test_change_api_object_level_authorization_and_rbac(client, db):
    sw, iface = _get_switch_and_trunk(db)
    admin_hdr = _auth_header(client, "admin", "NetGuardianAdmin2026!")
    eng_hdr = _auth_header(client, "neteng", "CiscoEngineer2026!")
    view_hdr = _auth_header(client, "auditor", "ViewerAuditor2026!")

    # Viewer cannot create change
    r_v = client.post(
        "/api/v1/changes",
        json={
            "title": "Viewer attempt",
            "description": "Should fail",
            "device_id": sw.id,
            "target_environment": "SIMULATION",
            "change_category": "Interface Change",
            "operation": "ENABLE_INTERFACE",
            "target_interface": iface.name,
            "parameters": {},
            "business_justification": "None",
            "rollback_plan": "None",
        },
        headers=view_hdr,
    )
    assert r_v.status_code == 403

    # Admin creates a change; engineer cannot edit admin's change (object-level auth)
    r_c = client.post(
        "/api/v1/changes",
        json={
            "title": "Admin owned change",
            "description": "Owned by admin",
            "device_id": sw.id,
            "target_environment": "SIMULATION",
            "change_category": "Interface Change",
            "operation": "ENABLE_INTERFACE",
            "target_interface": iface.name,
            "parameters": {},
            "business_justification": "Maintenance",
            "rollback_plan": "Revert",
        },
        headers=admin_hdr,
    )
    assert r_c.status_code == 200
    cid = r_c.json()["id"]

    r_edit_denied = client.put(
        f"/api/v1/changes/{cid}",
        json={"title": "Hijacked by neteng"},
        headers=eng_hdr,
    )
    assert r_edit_denied.status_code == 403

    # Timeline visible to viewer
    r_tl = client.get(f"/api/v1/changes/{cid}/timeline", headers=view_hdr)
    assert r_tl.status_code == 200
    assert len(r_tl.json()) >= 1
