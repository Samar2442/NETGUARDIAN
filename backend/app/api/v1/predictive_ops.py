from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import require_admin, require_engineer, require_viewer
from app.database.session import get_db
from app.models import AuditLog, SelfHealingExecution, SelfHealingPolicy, User
from app.services.network_capacity_engine import NetworkCapacityEngine
from app.services.predictive_failure_engine import PredictiveFailureEngine
from app.services.self_healing_engine import SelfHealingEngine, SelfHealingPolicyError

router = APIRouter(tags=["Predictive Operations & Self-Healing"])


class TriggerPolicyRequest(BaseModel):
    device_id: str
    incident_id: str
    target_interface: Optional[str] = None
    parameters: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)


class PolicyToggleRequest(BaseModel):
    enabled: bool


class ControlActionRequest(BaseModel):
    action: str  # PAUSE, RESUME, EMERGENCY_STOP, RESET_BREAKER


@router.get("/predictive/failures")
def get_predictive_failures(
    device_id: Optional[str] = Query(default=None),
    hours: int = Query(default=24, ge=1, le=168),
    horizon_minutes: int = Query(default=120, ge=15, le=1440),
    persist: bool = Query(default=False),
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return PredictiveFailureEngine.predict_device_risks(
        db, device_id=device_id, hours=hours, horizon_minutes=horizon_minutes, persist=persist
    )


@router.get("/predictive/accuracy")
def get_prediction_accuracy(
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return PredictiveFailureEngine.evaluate_prediction_accuracy(db)


@router.get("/capacity/analysis")
def get_capacity_analysis(
    forecast_days: int = Query(default=30),
    environment: str = Query(default="SIMULATION"),
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return NetworkCapacityEngine.analyze_capacity(db, forecast_days=forecast_days, environment=environment)


@router.get("/self-healing/policies")
def list_self_healing_policies(
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    policies = SelfHealingEngine.ensure_default_policies(db)
    return [
        {
            "id": p.id,
            "policy_key": p.policy_key,
            "name": p.name,
            "description": p.description,
            "trigger_condition": p.trigger_condition,
            "operation": p.operation,
            "safety_level": p.safety_level,
            "allowed_environment": p.allowed_environment,
            "confidence_threshold": p.confidence_threshold,
            "cooldown_seconds": p.cooldown_seconds,
            "requires_approval": p.requires_approval,
            "enabled": p.enabled,
        }
        for p in policies
    ]


@router.post("/self-healing/policies/{policy_key}/toggle")
def toggle_policy(
    policy_key: str,
    payload: PolicyToggleRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    SelfHealingEngine.ensure_default_policies(db)
    p = db.query(SelfHealingPolicy).filter(SelfHealingPolicy.policy_key == policy_key).first()
    if not p:
        raise HTTPException(status_code=404, detail="Policy not found")
    p.enabled = payload.enabled
    db.add(AuditLog(
        username=current_user.username,
        action="SELF_HEALING_POLICY_TOGGLED",
        resource_type="SELF_HEALING",
        resource_id=policy_key,
        details={"enabled": payload.enabled},
        status="SUCCESS",
    ))
    db.commit()
    return {"policy_key": p.policy_key, "enabled": p.enabled}


@router.post("/self-healing/policies/{policy_key}/trigger")
def trigger_self_healing(
    policy_key: str,
    payload: TriggerPolicyRequest,
    current_user: User = Depends(require_engineer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    SelfHealingEngine.ensure_default_policies(db)
    try:
        rec = SelfHealingEngine.trigger_policy(
            db=db,
            policy_key=policy_key,
            device_id=payload.device_id,
            incident_id=payload.incident_id,
            target_interface=payload.target_interface,
            parameters=payload.parameters,
            confidence=payload.confidence,
            triggered_by=current_user.username,
        )
        return {
            "execution_id": rec.id,
            "policy_key": rec.policy_key,
            "device_id": rec.device_id,
            "environment": rec.environment,
            "safety_level": rec.safety_level,
            "status": rec.status,
            "proposal_id": rec.proposal_id,
            "twin_validation": rec.twin_validation,
            "recovery_evidence": rec.recovery_evidence,
            "error_reason": rec.error_reason,
        }
    except SelfHealingPolicyError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/self-healing/control")
def get_automation_control(
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    s = SelfHealingEngine.get_or_create_control_state(db)
    return {
        "global_paused": s.global_paused,
        "emergency_stopped": s.emergency_stopped,
        "circuit_breaker_open": s.circuit_breaker_open,
        "consecutive_failures": s.consecutive_failures,
        "max_consecutive_failures": s.max_consecutive_failures,
        "updated_by": s.updated_by,
    }


@router.post("/self-healing/control")
def update_automation_control(
    payload: ControlActionRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    s = SelfHealingEngine.get_or_create_control_state(db)
    act = payload.action.strip().upper()
    if act == "PAUSE":
        s.global_paused = True
    elif act == "RESUME":
        s.global_paused = False
        s.emergency_stopped = False
    elif act == "EMERGENCY_STOP":
        s.emergency_stopped = True
    elif act == "RESET_BREAKER":
        s.circuit_breaker_open = False
        s.consecutive_failures = 0
    else:
        raise HTTPException(status_code=400, detail="Unsupported control action.")
    s.updated_by = current_user.username
    s.updated_at = datetime.now(timezone.utc)
    db.add(AuditLog(
        username=current_user.username,
        action=f"AUTOMATION_CONTROL_{act}",
        resource_type="SELF_HEALING",
        resource_id="global",
        details={"action": act},
        status="SUCCESS",
    ))
    db.commit()
    return {
        "global_paused": s.global_paused,
        "emergency_stopped": s.emergency_stopped,
        "circuit_breaker_open": s.circuit_breaker_open,
        "consecutive_failures": s.consecutive_failures,
    }


@router.get("/self-healing/executions")
def list_self_healing_executions(
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    rows = db.query(SelfHealingExecution).order_by(SelfHealingExecution.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "policy_key": r.policy_key,
            "device_id": r.device_id,
            "environment": r.environment,
            "safety_level": r.safety_level,
            "status": r.status,
            "proposal_id": r.proposal_id,
            "error_reason": r.error_reason,
            "triggered_by": r.triggered_by,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
