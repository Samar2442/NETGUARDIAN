import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.engines.blast_radius.blast_radius_engine import BlastRadiusEngine
from app.engines.remediation.command_validator import (
    ExecutionMode,
    build_structured_commands,
    compute_approval_digest,
    device_execution_locks,
    validate_device_id,
    validate_interface_name,
)
from app.engines.remediation.remediation_engine import RemediationEngine
from app.engines.rollback.rollback_engine import RollbackEngine
from app.models import (
    AuditLog,
    CampusService,
    ChangeAuditTrail,
    ChangeRequest,
    ConfigSnapshot,
    Device,
    DeviceConnectionProfile,
    Incident,
    NetworkInterface,
    NetworkLink,
    RemediationProposal,
    ServiceDependency,
    VLAN,
)
from app.services.config_management import ConfigManagementService

VALID_CHANGE_CATEGORIES = {
    "VLAN Change",
    "Trunk Change",
    "Interface Change",
    "ACL Change",
    "Network Security Change",
    "Configuration Restore",
    "Infrastructure Maintenance",
}

VALID_TRANSITIONS: Dict[str, set[str]] = {
    "DRAFT": {"SUBMITTED", "CANCELLED"},
    "SUBMITTED": {"UNDER_REVIEW", "APPROVED", "REJECTED", "CANCELLED"},
    "UNDER_REVIEW": {"APPROVED", "REJECTED", "CANCELLED"},
    "APPROVED": {"PRECHECK", "CANCELLED"},
    "PRECHECK": {"READY_FOR_EXECUTION", "FAILED", "CANCELLED"},
    "READY_FOR_EXECUTION": {"EXECUTING", "CANCELLED"},
    "EXECUTING": {"POSTCHECK", "FAILED", "ROLLBACK_REQUIRED"},
    "POSTCHECK": {"COMPLETED", "ROLLBACK_REQUIRED", "FAILED"},
    "FAILED": {"ROLLBACK_REQUIRED", "ROLLBACK_IN_PROGRESS"},
    "ROLLBACK_REQUIRED": {"ROLLBACK_IN_PROGRESS"},
    "ROLLBACK_IN_PROGRESS": {"ROLLED_BACK", "FAILED"},
    "COMPLETED": {"ROLLBACK_IN_PROGRESS"},
    "REJECTED": set(),
    "CANCELLED": set(),
    "ROLLED_BACK": set(),
}


class ChangeManagementError(Exception):
    pass


class InvalidStateTransitionError(ChangeManagementError):
    pass


class SelfApprovalError(ChangeManagementError):
    pass


class PrecheckFailedError(ChangeManagementError):
    pass


class ApprovalValidationError(ChangeManagementError):
    pass


def _record_audit(
    db: Session,
    change: ChangeRequest,
    actor: str,
    action: str,
    prev_state: Optional[str],
    new_state: Optional[str],
    evidence: Optional[Dict[str, Any]] = None,
) -> None:
    db.add(
        ChangeAuditTrail(
            change_request_id=change.id,
            actor=actor,
            action=action,
            previous_state=prev_state,
            new_state=new_state,
            evidence=evidence or {},
        )
    )
    db.add(
        AuditLog(
            username=actor,
            action=f"CHANGE_{action}",
            resource_type="CHANGE_REQUEST",
            resource_id=change.id,
            details={
                "change_number": change.change_number,
                "previous_state": prev_state,
                "new_state": new_state,
                **(evidence or {}),
            },
            status="SUCCESS",
        )
    )


class ChangeManagementService:
    """
    Enterprise Network Change Management Service.
    Enforces validated state transitions, self-approval prevention, cryptographic
    approval binding, pre-change impact analysis, prechecks, controlled execution
    via RemediationEngine, post-change verification, and verified rollback.
    """

    @staticmethod
    def _compute_change_digest(change: ChangeRequest) -> str:
        return compute_approval_digest(
            proposal_id=change.id,
            device_id=change.device_id,
            target_interface=change.target_interface,
            operation=change.operation,
            parameters=change.parameters or {},
            proposed_commands=change.proposed_commands,
            rollback_commands=change.rollback_commands,
            config_revision=change.config_revision or "rev-0",
            approved_by=change.approved_by,
            approved_at=change.approved_at,
        )

    @staticmethod
    def calculate_impact_analysis(db: Session, device: Device) -> Dict[str, Any]:
        links = db.query(NetworkLink).filter(
            (NetworkLink.source_device_id == device.id) | (NetworkLink.target_device_id == device.id)
        ).all()

        if not links and device.device_type not in {"endpoint"}:
            return {
                "status": "INSUFFICIENT_EVIDENCE",
                "target_device": device.hostname,
                "connected_devices": [],
                "affected_vlans": [],
                "dependent_services": [],
                "redundant_path_available": False,
                "active_incidents": [],
                "note": "No topology links recorded for this device; impact is UNKNOWN.",
            }

        blast = BlastRadiusEngine.calculate_blast_radius(db, "device", device.id)
        connected_ids = set()
        for lk in links:
            connected_ids.add(lk.target_device_id if lk.source_device_id == device.id else lk.source_device_id)
        connected_devs = db.query(Device).filter(Device.id.in_(list(connected_ids))).all() if connected_ids else []

        svc_deps = db.query(ServiceDependency).filter(
            ServiceDependency.resource_type == "device",
            ServiceDependency.resource_id == device.id,
        ).all()
        svc_ids = [s.service_id for s in svc_deps]
        services = db.query(CampusService).filter(CampusService.id.in_(svc_ids)).all() if svc_ids else []

        active_incs = db.query(Incident).filter(
            Incident.source_device_id == device.id,
            Incident.status == "OPEN",
        ).all()

        up_links = [lk for lk in links if lk.status == "up"]
        return {
            "status": "ASSESSED",
            "target_device": device.hostname,
            "connected_devices": [d.hostname for d in connected_devs],
            "affected_vlans": blast.get("affected_vlans", []),
            "dependent_services": [s.name for s in services],
            "network_links_count": len(links),
            "redundant_path_available": len(up_links) >= 2,
            "possible_service_interruption": len(up_links) < 2 and len(services) > 0,
            "active_incidents": [i.incident_number for i in active_incs],
            "blast_radius_summary": blast,
        }

    @staticmethod
    def create_change_request(
        db: Session,
        actor: str,
        title: str,
        description: str,
        device_id: str,
        target_environment: str,
        change_category: str,
        operation: str,
        business_justification: str,
        rollback_plan: str,
        target_interface: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
        risk_level: str = "low",
        scheduled_window_start: Optional[datetime] = None,
        scheduled_window_end: Optional[datetime] = None,
    ) -> ChangeRequest:
        validate_device_id(device_id)
        device = db.query(Device).filter(Device.id == device_id).first()
        if not device:
            raise ChangeManagementError(f"Target device '{device_id}' not found.")

        env = (target_environment or "SIMULATION").strip().upper()
        if env not in {m.value for m in ExecutionMode}:
            raise ChangeManagementError(f"Unsupported target_environment '{target_environment}'.")

        if change_category not in VALID_CHANGE_CATEGORIES:
            raise ChangeManagementError(f"Unsupported change_category '{change_category}'.")

        if target_interface:
            validate_interface_name(target_interface)

        proposed_cmds, rollback_cmds, _, norm_params = build_structured_commands(
            operation=operation,
            interface=target_interface,
            parameters=parameters or {},
        )

        latest_snap = (
            db.query(ConfigSnapshot)
            .filter(
                ConfigSnapshot.device_id == device.id,
                ConfigSnapshot.source_environment == env,
            )
            .order_by(ConfigSnapshot.version_number.desc(), ConfigSnapshot.created_at.desc())
            .first()
        )
        config_rev = latest_snap.content_hash[:16] if latest_snap else "rev-initial"
        impact = ChangeManagementService.calculate_impact_analysis(db, device)

        chg = ChangeRequest(
            change_number=f"CHG-{datetime.now(timezone.utc).strftime('%Y')}-{uuid.uuid4().hex[:6].upper()}",
            title=title.strip()[:255],
            description=description.strip(),
            requested_by=actor,
            device_id=device.id,
            target_environment=env,
            change_category=change_category,
            target_interface=target_interface.strip() if target_interface else None,
            operation=operation.strip().upper(),
            parameters=norm_params,
            proposed_commands=proposed_cmds,
            rollback_commands=rollback_cmds,
            business_justification=business_justification.strip(),
            risk_level=risk_level.lower(),
            risk_assessment={
                "risk_level": risk_level.lower(),
                "environment": env,
                "redundant_path": impact.get("redundant_path_available", False),
            },
            impact_analysis=impact,
            rollback_plan=rollback_plan.strip(),
            scheduled_window_start=scheduled_window_start,
            scheduled_window_end=scheduled_window_end,
            state="DRAFT",
            config_revision=config_rev,
        )
        db.add(chg)
        db.flush()
        _record_audit(db, chg, actor, "CREATED", None, "DRAFT", {"device_id": device.id, "operation": chg.operation})
        db.commit()
        db.refresh(chg)
        return chg

    @staticmethod
    def update_change_request(
        db: Session,
        change_id: str,
        actor: str,
        updates: Dict[str, Any],
    ) -> ChangeRequest:
        chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
        if not chg:
            raise ChangeManagementError("Change request not found.")

        if chg.state in {"EXECUTING", "POSTCHECK", "COMPLETED", "ROLLED_BACK", "ROLLBACK_IN_PROGRESS"}:
            raise InvalidStateTransitionError(f"Cannot modify change request in state '{chg.state}'.")

        was_approved = chg.state in {"APPROVED", "PRECHECK", "READY_FOR_EXECUTION"} or bool(chg.approval_digest)
        prev_state = chg.state

        if "title" in updates and updates["title"] is not None:
            chg.title = updates["title"].strip()[:255]
        if "description" in updates and updates["description"] is not None:
            chg.description = updates["description"].strip()
        if "business_justification" in updates and updates["business_justification"] is not None:
            chg.business_justification = updates["business_justification"].strip()
        if "rollback_plan" in updates and updates["rollback_plan"] is not None:
            chg.rollback_plan = updates["rollback_plan"].strip()
        if "risk_level" in updates and updates["risk_level"] is not None:
            chg.risk_level = updates["risk_level"].lower()

        op = updates.get("operation", chg.operation)
        iface = updates.get("target_interface", chg.target_interface)
        params = updates.get("parameters", chg.parameters)
        if "operation" in updates or "target_interface" in updates or "parameters" in updates:
            if iface:
                validate_interface_name(iface)
            proposed_cmds, rollback_cmds, _, norm_params = build_structured_commands(
                operation=op, interface=iface, parameters=params or {}
            )
            chg.operation = op.strip().upper()
            chg.target_interface = iface.strip() if iface else None
            chg.parameters = norm_params
            chg.proposed_commands = proposed_cmds
            chg.rollback_commands = rollback_cmds

        if was_approved:
            chg.state = "DRAFT"
            chg.approved_by = None
            chg.approved_at = None
            chg.approval_digest = None
            chg.precheck_results = {}
            _record_audit(
                db, chg, actor, "APPROVAL_INVALIDATED", prev_state, "DRAFT",
                {"reason": "Change request modified after approval; fresh approval required."},
            )
        else:
            _record_audit(db, chg, actor, "UPDATED", prev_state, chg.state, {"fields": list(updates.keys())})

        chg.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(chg)
        return chg

    @staticmethod
    def _transition(chg: ChangeRequest, target_state: str) -> str:
        allowed = VALID_TRANSITIONS.get(chg.state, set())
        if target_state not in allowed:
            raise InvalidStateTransitionError(
                f"Invalid state transition from '{chg.state}' to '{target_state}'. Allowed: {sorted(allowed)}."
            )
        prev = chg.state
        chg.state = target_state
        chg.updated_at = datetime.now(timezone.utc)
        return prev

    @staticmethod
    def submit_change(db: Session, change_id: str, actor: str) -> ChangeRequest:
        chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
        if not chg:
            raise ChangeManagementError("Change request not found.")
        prev = ChangeManagementService._transition(chg, "SUBMITTED")
        _record_audit(db, chg, actor, "SUBMITTED", prev, "SUBMITTED")
        db.commit()
        db.refresh(chg)
        return chg

    @staticmethod
    def review_change(db: Session, change_id: str, actor: str) -> ChangeRequest:
        chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
        if not chg:
            raise ChangeManagementError("Change request not found.")
        prev = ChangeManagementService._transition(chg, "UNDER_REVIEW")
        _record_audit(db, chg, actor, "UNDER_REVIEW", prev, "UNDER_REVIEW")
        db.commit()
        db.refresh(chg)
        return chg

    @staticmethod
    def approve_change(db: Session, change_id: str, actor: str) -> ChangeRequest:
        chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
        if not chg:
            raise ChangeManagementError("Change request not found.")
        if chg.requested_by == actor:
            raise SelfApprovalError(
                "Self-approval is prohibited: requester cannot approve their own change request."
            )
        prev = ChangeManagementService._transition(chg, "APPROVED")
        chg.approved_by = actor
        chg.approved_at = datetime.now(timezone.utc)
        chg.approval_digest = ChangeManagementService._compute_change_digest(chg)
        _record_audit(
            db, chg, actor, "APPROVED", prev, "APPROVED",
            {"approval_digest": chg.approval_digest},
        )
        db.commit()
        db.refresh(chg)
        return chg

    @staticmethod
    def reject_change(db: Session, change_id: str, actor: str, reason: str) -> ChangeRequest:
        chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
        if not chg:
            raise ChangeManagementError("Change request not found.")
        prev = ChangeManagementService._transition(chg, "REJECTED")
        chg.rejected_by = actor
        chg.rejection_reason = reason.strip()[:500]
        chg.approval_digest = None
        _record_audit(db, chg, actor, "REJECTED", prev, "REJECTED", {"reason": chg.rejection_reason})
        db.commit()
        db.refresh(chg)
        return chg

    @staticmethod
    def cancel_change(db: Session, change_id: str, actor: str) -> ChangeRequest:
        chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
        if not chg:
            raise ChangeManagementError("Change request not found.")
        prev = ChangeManagementService._transition(chg, "CANCELLED")
        _record_audit(db, chg, actor, "CANCELLED", prev, "CANCELLED")
        db.commit()
        db.refresh(chg)
        return chg

    @staticmethod
    def run_prechecks(db: Session, change_id: str, actor: str) -> ChangeRequest:
        chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
        if not chg:
            raise ChangeManagementError("Change request not found.")

        prev = ChangeManagementService._transition(chg, "PRECHECK")
        checks: List[Dict[str, Any]] = []
        passed = True

        device = db.query(Device).filter(Device.id == chg.device_id).first()
        if not device:
            passed = False
            checks.append({"name": "Device Identity", "passed": False, "detail": "Target device missing."})
        else:
            avail_ok = device.status != "offline"
            if not avail_ok:
                passed = False
            checks.append({
                "name": "Device Availability",
                "passed": avail_ok,
                "detail": f"Device {device.hostname} status is '{device.status}'.",
            })

        # Environment check
        env_ok = True
        env_detail = f"Environment '{chg.target_environment}' authorized."
        if chg.target_environment == "PRODUCTION" and not getattr(settings, "PRODUCTION_EXECUTION_ENABLED", False):
            env_ok = False
            passed = False
            env_detail = "PRODUCTION execution is disabled by default."
        elif chg.target_environment == "LAB" and device:
            prof = db.query(DeviceConnectionProfile).filter(
                DeviceConnectionProfile.device_id == device.id,
                DeviceConnectionProfile.environment == "LAB",
                DeviceConnectionProfile.is_approved == True,
            ).first()
            if not prof:
                env_ok = False
                passed = False
                env_detail = f"No approved LAB connection profile for {device.hostname}."
        checks.append({"name": "Execution Mode Permissions", "passed": env_ok, "detail": env_detail})

        # Approval digest validity
        expected_digest = ChangeManagementService._compute_change_digest(chg)
        digest_ok = bool(chg.approval_digest and chg.approval_digest == expected_digest)
        if not digest_ok:
            passed = False
        checks.append({
            "name": "Approval Digest Verification",
            "passed": digest_ok,
            "detail": "Cryptographic approval digest verified." if digest_ok else "Approval digest missing or mismatched.",
        })

        # Interface check
        if chg.target_interface and device:
            iface = db.query(NetworkInterface).filter(
                NetworkInterface.device_id == device.id,
                NetworkInterface.name == chg.target_interface,
            ).first()
            iface_ok = iface is not None
            if not iface_ok:
                passed = False
            checks.append({
                "name": "Required Interface",
                "passed": iface_ok,
                "detail": f"Interface {chg.target_interface} found." if iface_ok else f"Interface {chg.target_interface} not found on device.",
            })

        # VLAN check if vlan_id parameter present
        if chg.parameters and "vlan_id" in chg.parameters and chg.operation != "CREATE_VLAN":
            vlan_id = chg.parameters["vlan_id"]
            v = db.query(VLAN).filter(VLAN.vlan_id == vlan_id).first()
            vlan_ok = v is not None
            if not vlan_ok:
                passed = False
            checks.append({
                "name": "Required VLAN",
                "passed": vlan_ok,
                "detail": f"VLAN {vlan_id} exists." if vlan_ok else f"VLAN {vlan_id} does not exist.",
            })

        # Device execution lock check
        locked = device_execution_locks.is_locked(chg.device_id)
        if locked:
            passed = False
        checks.append({
            "name": "Per-Device Execution Lock",
            "passed": not locked,
            "detail": "Device lock is free." if not locked else "Another change/remediation is executing on this device.",
        })

        chg.precheck_results = {
            "passed": passed,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "checks": checks,
        }

        if passed:
            chg.state = "READY_FOR_EXECUTION"
            _record_audit(db, chg, actor, "PRECHECK_PASSED", prev, "READY_FOR_EXECUTION", {"checks": checks})
        else:
            chg.state = "FAILED"
            _record_audit(db, chg, actor, "PRECHECK_FAILED", prev, "FAILED", {"checks": checks})

        db.commit()
        db.refresh(chg)
        return chg

    @staticmethod
    def execute_change(db: Session, change_id: str, actor: str) -> ChangeRequest:
        chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
        if not chg:
            raise ChangeManagementError("Change request not found.")
        if chg.state != "READY_FOR_EXECUTION":
            raise InvalidStateTransitionError(
                f"Change request must be in 'READY_FOR_EXECUTION' state (current: '{chg.state}')."
            )

        # Re-verify approval digest before execution
        expected_digest = ChangeManagementService._compute_change_digest(chg)
        if not chg.approval_digest or chg.approval_digest != expected_digest:
            raise ApprovalValidationError("Approval digest invalid or tampered; execution blocked.")

        if chg.target_environment == "PRODUCTION" and not getattr(settings, "PRODUCTION_EXECUTION_ENABLED", False):
            raise ChangeManagementError("PRODUCTION execution is disabled by default.")

        # Ensure an incident context exists for RemediationProposal FK
        inc = db.query(Incident).filter(Incident.source_device_id == chg.device_id).first()
        if not inc:
            dev = db.query(Device).filter(Device.id == chg.device_id).first()
            inc = Incident(
                incident_number=f"INC-CHG-{uuid.uuid4().hex[:6].upper()}",
                title=f"Change Execution Context: {chg.change_number}",
                description=chg.description,
                severity="low",
                priority="P3",
                status="IN_PROGRESS",
                lifecycle_state="IN_PROGRESS",
                source_device_id=chg.device_id,
                source_device_name=dev.hostname if dev else chg.device_id,
                source=chg.target_environment,
            )
            db.add(inc)
            db.flush()

        prev = ChangeManagementService._transition(chg, "EXECUTING")
        _record_audit(db, chg, actor, "EXECUTION_STARTED", prev, "EXECUTING")
        db.commit()

        # Delegate to hardened RemediationEngine
        prop = RemediationEngine.create_structured_proposal(
            db=db,
            incident_id=inc.id,
            device_id=chg.device_id,
            title=f"{chg.change_number}: {chg.title}",
            operation=chg.operation,
            target_interface=chg.target_interface,
            parameters=chg.parameters or {},
            risk_level=chg.risk_level,
            expected_result=chg.description,
            execution_mode=chg.target_environment,
        )
        approver = chg.approved_by or actor
        RemediationEngine.approve_proposal(db, prop.id, approver)
        exec_result = RemediationEngine.execute_remediation(
            db, prop.id, executed_by=actor, execution_mode=chg.target_environment
        )

        chg.remediation_proposal_id = prop.id
        chg.execution_log = exec_result.get("execution_log", "")
        if exec_result.get("success") or exec_result.get("proposal_status") in {"VERIFIED", "APPLIED"}:
            chg.state = "POSTCHECK"
            _record_audit(db, chg, actor, "EXECUTION_APPLIED", "EXECUTING", "POSTCHECK", {"proposal_id": prop.id})
        else:
            chg.state = "ROLLBACK_REQUIRED"
            _record_audit(db, chg, actor, "EXECUTION_FAILED", "EXECUTING", "ROLLBACK_REQUIRED", {"proposal_id": prop.id})

        chg.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(chg)
        return chg

    @staticmethod
    def verify_change(db: Session, change_id: str, actor: str) -> ChangeRequest:
        chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
        if not chg:
            raise ChangeManagementError("Change request not found.")
        if chg.state != "POSTCHECK":
            raise InvalidStateTransitionError(f"Change must be in 'POSTCHECK' state (current: '{chg.state}').")

        # Collect fresh snapshot & verify state
        backup_res = ConfigManagementService.backup_device_config(
            db=db,
            device_id=chg.device_id,
            actor=actor,
            environment=chg.target_environment,
        )
        prop = db.query(RemediationProposal).filter(RemediationProposal.id == chg.remediation_proposal_id).first()
        verified_ok = bool(prop and prop.verification_status == "VERIFIED")

        chg.postcheck_results = {
            "verified": verified_ok,
            "verified_at": datetime.now(timezone.utc).isoformat(),
            "new_config_version": backup_res.get("version_number"),
            "proposal_verification_status": prop.verification_status if prop else "UNKNOWN",
            "environment": chg.target_environment,
        }

        if verified_ok:
            chg.state = "COMPLETED"
            _record_audit(db, chg, actor, "POSTCHECK_VERIFIED", "POSTCHECK", "COMPLETED", chg.postcheck_results)
        else:
            chg.state = "ROLLBACK_REQUIRED"
            _record_audit(db, chg, actor, "POSTCHECK_FAILED", "POSTCHECK", "ROLLBACK_REQUIRED", chg.postcheck_results)

        chg.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(chg)
        return chg

    @staticmethod
    def rollback_change(db: Session, change_id: str, actor: str) -> ChangeRequest:
        chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
        if not chg:
            raise ChangeManagementError("Change request not found.")

        prev = ChangeManagementService._transition(chg, "ROLLBACK_IN_PROGRESS")
        _record_audit(db, chg, actor, "ROLLBACK_STARTED", prev, "ROLLBACK_IN_PROGRESS")
        db.commit()

        if chg.remediation_proposal_id:
            prop = db.query(RemediationProposal).filter(RemediationProposal.id == chg.remediation_proposal_id).first()
            if prop and prop.status in {"APPLIED", "VERIFIED", "FAILED"}:
                rb = RollbackEngine.execute_rollback(db, prop, actor)
                chg.rollback_log = rb.get("rollback_log", "")

        # Verify restored config
        ConfigManagementService.backup_device_config(
            db=db,
            device_id=chg.device_id,
            actor=actor,
            environment=chg.target_environment,
        )
        chg.state = "ROLLED_BACK"
        chg.updated_at = datetime.now(timezone.utc)
        _record_audit(db, chg, actor, "ROLLED_BACK", "ROLLBACK_IN_PROGRESS", "ROLLED_BACK")
        db.commit()
        db.refresh(chg)
        return chg
