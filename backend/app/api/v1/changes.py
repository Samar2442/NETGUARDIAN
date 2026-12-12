from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import require_admin, require_engineer, require_viewer
from app.database.session import get_db
from app.engines.remediation.command_validator import RemediationSecurityError
from app.models import ChangeAuditTrail, ChangeRequest, Device, User
from app.services.change_management import (
    ApprovalValidationError,
    ChangeManagementError,
    ChangeManagementService,
    InvalidStateTransitionError,
    SelfApprovalError,
)

router = APIRouter(prefix="/changes", tags=["Change Management"])


class CreateChangeRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=3, max_length=2000)
    device_id: str = Field(..., min_length=1, max_length=100)
    target_environment: str = Field(default="SIMULATION")
    change_category: str = Field(default="Trunk Change")
    operation: str = Field(..., min_length=1, max_length=64)
    target_interface: Optional[str] = Field(default=None, max_length=50)
    parameters: Dict[str, Any] = Field(default_factory=dict)
    business_justification: str = Field(..., min_length=3, max_length=1000)
    rollback_plan: str = Field(..., min_length=3, max_length=1000)
    risk_level: str = Field(default="low")
    scheduled_window_start: Optional[datetime] = None
    scheduled_window_end: Optional[datetime] = None


class UpdateChangeRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    description: Optional[str] = Field(default=None, min_length=3, max_length=2000)
    operation: Optional[str] = Field(default=None, min_length=1, max_length=64)
    target_interface: Optional[str] = Field(default=None, max_length=50)
    parameters: Optional[Dict[str, Any]] = None
    business_justification: Optional[str] = Field(default=None, min_length=3, max_length=1000)
    rollback_plan: Optional[str] = Field(default=None, min_length=3, max_length=1000)
    risk_level: Optional[str] = None


class RejectChangeRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


def _serialize_change(c: ChangeRequest, hostname: Optional[str] = None) -> Dict[str, Any]:
    return {
        "id": c.id,
        "change_number": c.change_number,
        "title": c.title,
        "description": c.description,
        "requested_by": c.requested_by,
        "device_id": c.device_id,
        "hostname": hostname or c.device_id,
        "target_environment": c.target_environment,
        "change_category": c.change_category,
        "target_interface": c.target_interface,
        "operation": c.operation,
        "parameters": c.parameters or {},
        "proposed_commands": c.proposed_commands,
        "rollback_commands": c.rollback_commands,
        "business_justification": c.business_justification,
        "risk_level": c.risk_level,
        "risk_assessment": c.risk_assessment or {},
        "impact_analysis": c.impact_analysis or {},
        "rollback_plan": c.rollback_plan,
        "scheduled_window_start": c.scheduled_window_start.isoformat() if c.scheduled_window_start else None,
        "scheduled_window_end": c.scheduled_window_end.isoformat() if c.scheduled_window_end else None,
        "state": c.state,
        "approved_by": c.approved_by,
        "approved_at": c.approved_at.isoformat() if c.approved_at else None,
        "rejected_by": c.rejected_by,
        "rejection_reason": c.rejection_reason,
        "approval_digest": c.approval_digest,
        "config_revision": c.config_revision,
        "precheck_results": c.precheck_results or {},
        "postcheck_results": c.postcheck_results or {},
        "remediation_proposal_id": c.remediation_proposal_id,
        "execution_log": c.execution_log,
        "rollback_log": c.rollback_log,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _check_owner_or_admin(chg: ChangeRequest, user: User) -> None:
    if user.role != "admin" and chg.requested_by != user.username:
        raise HTTPException(
            status_code=403,
            detail="Forbidden: Only the requesting engineer or an administrator can modify this change request.",
        )


@router.get("/overview")
def get_changes_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_viewer),
) -> Dict[str, Any]:
    all_rows = db.query(ChangeRequest).all()
    return {
        "total": len(all_rows),
        "draft": sum(1 for c in all_rows if c.state == "DRAFT"),
        "pending_approvals": sum(1 for c in all_rows if c.state in {"SUBMITTED", "UNDER_REVIEW"}),
        "approved": sum(1 for c in all_rows if c.state in {"APPROVED", "PRECHECK", "READY_FOR_EXECUTION"}),
        "in_progress": sum(1 for c in all_rows if c.state in {"EXECUTING", "POSTCHECK", "ROLLBACK_IN_PROGRESS"}),
        "completed": sum(1 for c in all_rows if c.state == "COMPLETED"),
        "failed": sum(1 for c in all_rows if c.state in {"FAILED", "REJECTED", "ROLLBACK_REQUIRED"}),
        "rolled_back": sum(1 for c in all_rows if c.state == "ROLLED_BACK"),
    }


@router.get("")
def list_changes(
    state: Optional[str] = Query(default=None),
    environment: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_viewer),
) -> List[Dict[str, Any]]:
    q = db.query(ChangeRequest)
    if state:
        q = q.filter(ChangeRequest.state == state.strip().upper())
    if environment:
        q = q.filter(ChangeRequest.target_environment == environment.strip().upper())
    rows = q.order_by(ChangeRequest.created_at.desc()).limit(limit).all()
    dev_map = {d.id: d.hostname for d in db.query(Device.id, Device.hostname).all()}
    return [_serialize_change(c, dev_map.get(c.device_id)) for c in rows]


@router.post("")
def create_change(
    payload: CreateChangeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    try:
        chg = ChangeManagementService.create_change_request(
            db=db,
            actor=current_user.username,
            title=payload.title,
            description=payload.description,
            device_id=payload.device_id,
            target_environment=payload.target_environment,
            change_category=payload.change_category,
            operation=payload.operation,
            target_interface=payload.target_interface,
            parameters=payload.parameters,
            business_justification=payload.business_justification,
            rollback_plan=payload.rollback_plan,
            risk_level=payload.risk_level,
            scheduled_window_start=payload.scheduled_window_start,
            scheduled_window_end=payload.scheduled_window_end,
        )
        dev = db.query(Device).filter(Device.id == chg.device_id).first()
        return _serialize_change(chg, dev.hostname if dev else None)
    except (ChangeManagementError, RemediationSecurityError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{change_id}")
def get_change(
    change_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_viewer),
) -> Dict[str, Any]:
    chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
    if not chg:
        raise HTTPException(status_code=404, detail="Change request not found.")
    dev = db.query(Device).filter(Device.id == chg.device_id).first()
    return _serialize_change(chg, dev.hostname if dev else None)


@router.put("/{change_id}")
def update_change(
    change_id: str,
    payload: UpdateChangeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
    if not chg:
        raise HTTPException(status_code=404, detail="Change request not found.")
    _check_owner_or_admin(chg, current_user)
    try:
        updated = ChangeManagementService.update_change_request(
            db, change_id, current_user.username, payload.model_dump(exclude_unset=True)
        )
        dev = db.query(Device).filter(Device.id == updated.device_id).first()
        return _serialize_change(updated, dev.hostname if dev else None)
    except (ChangeManagementError, RemediationSecurityError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{change_id}/submit")
def submit_change(
    change_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
    if not chg:
        raise HTTPException(status_code=404, detail="Change request not found.")
    _check_owner_or_admin(chg, current_user)
    try:
        updated = ChangeManagementService.submit_change(db, change_id, current_user.username)
        return _serialize_change(updated)
    except InvalidStateTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{change_id}/review")
def review_change(
    change_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> Dict[str, Any]:
    try:
        updated = ChangeManagementService.review_change(db, change_id, current_user.username)
        return _serialize_change(updated)
    except ChangeManagementError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{change_id}/approve")
def approve_change(
    change_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> Dict[str, Any]:
    try:
        updated = ChangeManagementService.approve_change(db, change_id, current_user.username)
        return _serialize_change(updated)
    except SelfApprovalError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ChangeManagementError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{change_id}/reject")
def reject_change(
    change_id: str,
    payload: RejectChangeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> Dict[str, Any]:
    try:
        updated = ChangeManagementService.reject_change(db, change_id, current_user.username, payload.reason)
        return _serialize_change(updated)
    except ChangeManagementError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{change_id}/cancel")
def cancel_change(
    change_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
    if not chg:
        raise HTTPException(status_code=404, detail="Change request not found.")
    _check_owner_or_admin(chg, current_user)
    try:
        updated = ChangeManagementService.cancel_change(db, change_id, current_user.username)
        return _serialize_change(updated)
    except ChangeManagementError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{change_id}/precheck")
def precheck_change(
    change_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    try:
        updated = ChangeManagementService.run_prechecks(db, change_id, current_user.username)
        return _serialize_change(updated)
    except ChangeManagementError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{change_id}/execute")
def execute_change(
    change_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    try:
        updated = ChangeManagementService.execute_change(db, change_id, current_user.username)
        return _serialize_change(updated)
    except ApprovalValidationError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except (ChangeManagementError, RemediationSecurityError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{change_id}/verify")
def verify_change(
    change_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    try:
        updated = ChangeManagementService.verify_change(db, change_id, current_user.username)
        return _serialize_change(updated)
    except ChangeManagementError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{change_id}/rollback")
def rollback_change(
    change_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    try:
        updated = ChangeManagementService.rollback_change(db, change_id, current_user.username)
        return _serialize_change(updated)
    except (ChangeManagementError, RemediationSecurityError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{change_id}/timeline")
def get_change_timeline(
    change_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_viewer),
) -> List[Dict[str, Any]]:
    chg = db.query(ChangeRequest).filter(ChangeRequest.id == change_id).first()
    if not chg:
        raise HTTPException(status_code=404, detail="Change request not found.")
    entries = (
        db.query(ChangeAuditTrail)
        .filter(ChangeAuditTrail.change_request_id == change_id)
        .order_by(ChangeAuditTrail.timestamp.asc())
        .all()
    )
    return [
        {
            "id": e.id,
            "actor": e.actor,
            "action": e.action,
            "previous_state": e.previous_state,
            "new_state": e.new_state,
            "evidence": e.evidence or {},
            "timestamp": e.timestamp.isoformat() if e.timestamp else None,
        }
        for e in entries
    ]
