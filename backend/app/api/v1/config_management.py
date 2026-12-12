from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import require_engineer, require_viewer
from app.database.session import get_db
from app.models import ComplianceResult, ConfigDrift, ConfigSnapshot, Device, User
from app.services.compliance_engine import ComplianceEngine
from app.services.config_management import (
    ConfigManagementError,
    ConfigManagementService,
    EnvironmentIsolationError,
)

router = APIRouter(prefix="/config", tags=["Configuration & Compliance"])


class BackupRequest(BaseModel):
    device_id: str = Field(..., min_length=1, max_length=100)
    environment: str = Field(default="SIMULATION")
    config_type: str = Field(default="running-config")
    mark_as_baseline: bool = False


class CompareRequest(BaseModel):
    snapshot_a_id: str = Field(..., min_length=1, max_length=36)
    snapshot_b_id: str = Field(..., min_length=1, max_length=36)


class RestorePreviewRequest(BaseModel):
    device_id: str = Field(..., min_length=1, max_length=100)
    target_snapshot_id: str = Field(..., min_length=1, max_length=36)


@router.post("/backups")
def create_backup(
    payload: BackupRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    try:
        res = ConfigManagementService.backup_device_config(
            db=db,
            device_id=payload.device_id,
            actor=current_user.username,
            environment=payload.environment,
            config_type=payload.config_type,
            mark_as_baseline=payload.mark_as_baseline,
        )
        return {
            "unchanged": res["unchanged"],
            "version_number": res["version_number"],
            "message": res["message"],
            "snapshot": ConfigManagementService.serialize_snapshot(res["snapshot"], include_content=True),
        }
    except EnvironmentIsolationError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ConfigManagementError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/backups/{device_id}")
def list_device_backups(
    device_id: str,
    environment: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_viewer),
) -> List[Dict[str, Any]]:
    snaps = ConfigManagementService.get_device_versions(db, device_id, environment)
    return [ConfigManagementService.serialize_snapshot(s, include_content=False) for s in snaps]


@router.get("/versions/{snapshot_id}")
def get_version_detail(
    snapshot_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_viewer),
) -> Dict[str, Any]:
    snap = db.query(ConfigSnapshot).filter(ConfigSnapshot.id == snapshot_id).first()
    if not snap:
        raise HTTPException(status_code=404, detail="Configuration snapshot not found.")
    return ConfigManagementService.serialize_snapshot(snap, include_content=True)


@router.post("/compare")
def compare_versions(
    payload: CompareRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_viewer),
) -> Dict[str, Any]:
    try:
        return ConfigManagementService.compare_versions(db, payload.snapshot_a_id, payload.snapshot_b_id)
    except EnvironmentIsolationError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ConfigManagementError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/restore-preview")
def prepare_restore_preview(
    payload: RestorePreviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    try:
        return ConfigManagementService.prepare_restore_preview(
            db=db,
            device_id=payload.device_id,
            target_snapshot_id=payload.target_snapshot_id,
            actor=current_user.username,
        )
    except ConfigManagementError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/compliance/evaluate/{device_id}")
def evaluate_device_compliance(
    device_id: str,
    environment: str = Query(default="SIMULATION"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    try:
        return ComplianceEngine.evaluate_device_compliance(db, device_id, environment=environment, persist=True)
    except EnvironmentIsolationError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/compliance/evaluate-all")
def evaluate_campus_compliance(
    environment: str = Query(default="SIMULATION"),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    infra_devs = (
        db.query(Device)
        .filter(Device.device_type.in_(["router", "l3_switch", "l2_switch", "access_switch", "firewall", "server"]))
        .limit(limit)
        .all()
    )
    evaluated = []
    for d in infra_devs:
        ConfigManagementService.backup_device_config(db, d.id, actor=current_user.username, environment=environment)
        res = ComplianceEngine.evaluate_device_compliance(db, d.id, environment=environment, persist=True)
        evaluated.append({
            "device_id": d.id,
            "hostname": d.hostname,
            "compliance_score": res["compliance_score"],
            "summary": res["summary"],
        })
    return {"environment": environment, "evaluated_count": len(evaluated), "devices": evaluated}


@router.get("/compliance/overview")
def get_compliance_overview(
    environment: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_viewer),
) -> Dict[str, Any]:
    q = db.query(ComplianceResult)
    if environment:
        q = q.filter(ComplianceResult.source_environment == environment.strip().upper())
    rows = q.all()

    total = len(rows)
    compliant = sum(1 for r in rows if r.status == "COMPLIANT")
    non_compliant = sum(1 for r in rows if r.status == "NON_COMPLIANT")
    warning = sum(1 for r in rows if r.status == "WARNING")
    unknown = sum(1 for r in rows if r.status == "UNKNOWN")
    not_supported = sum(1 for r in rows if r.status == "NOT_SUPPORTED")
    assessed = compliant + non_compliant + warning
    score = round((compliant / assessed) * 100, 1) if assessed else 0.0

    critical_findings = sum(
        1 for r in rows if r.status == "NON_COMPLIANT" and r.severity in {"CRITICAL", "HIGH"}
    )
    drift_q = db.query(ConfigDrift).filter(ConfigDrift.status == "unresolved")
    if environment:
        drift_q = drift_q.filter(ConfigDrift.source_environment == environment.strip().upper())

    return {
        "overall_compliance_score": score,
        "total_evaluations": total,
        "compliant": compliant,
        "non_compliant": non_compliant,
        "warning": warning,
        "unknown": unknown,
        "not_supported": not_supported,
        "critical_findings": critical_findings,
        "unresolved_drifts": drift_q.count(),
    }


@router.get("/compliance/results")
def list_compliance_results(
    environment: Optional[str] = Query(default=None),
    device_id: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_viewer),
) -> List[Dict[str, Any]]:
    q = db.query(ComplianceResult)
    if environment:
        q = q.filter(ComplianceResult.source_environment == environment.strip().upper())
    if device_id:
        q = q.filter(ComplianceResult.device_id == device_id)
    if severity:
        q = q.filter(ComplianceResult.severity == severity.strip().upper())
    if status:
        q = q.filter(ComplianceResult.status == status.strip().upper())

    rows = q.order_by(ComplianceResult.evaluated_at.desc()).limit(limit).all()
    dev_map = {d.id: d.hostname for d in db.query(Device.id, Device.hostname).all()}
    return [
        {
            "id": r.id,
            "rule_id": r.rule_id,
            "category": r.category,
            "title": r.title,
            "device_id": r.device_id,
            "hostname": dev_map.get(r.device_id, r.device_id),
            "status": r.status,
            "severity": r.severity,
            "evidence": r.evidence,
            "config_version": r.config_version,
            "source_environment": r.source_environment,
            "recommended_action": r.recommended_action,
            "evaluated_at": r.evaluated_at.isoformat() if r.evaluated_at else None,
        }
        for r in rows
    ]


@router.post("/drift/detect/{device_id}")
def detect_drift(
    device_id: str,
    environment: str = Query(default="SIMULATION"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_engineer),
) -> Dict[str, Any]:
    try:
        return ComplianceEngine.detect_and_record_drift(
            db=db, device_id=device_id, actor=current_user.username, environment=environment
        )
    except EnvironmentIsolationError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/drift/history")
def list_drift_history(
    environment: Optional[str] = Query(default=None),
    device_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_viewer),
) -> List[Dict[str, Any]]:
    q = db.query(ConfigDrift)
    if environment:
        q = q.filter(ConfigDrift.source_environment == environment.strip().upper())
    if device_id:
        q = q.filter(ConfigDrift.device_id == device_id)
    rows = q.order_by(ConfigDrift.detected_at.desc()).limit(limit).all()
    dev_map = {d.id: d.hostname for d in db.query(Device.id, Device.hostname).all()}
    return [
        {
            "id": d.id,
            "device_id": d.device_id,
            "hostname": dev_map.get(d.device_id, d.device_id),
            "baseline_id": d.baseline_id,
            "current_id": d.current_id,
            "source_environment": d.source_environment or "SIMULATION",
            "drift_detected": d.drift_detected,
            "severity": d.severity,
            "status": d.status,
            "diff_text": d.diff_text,
            "drift_details": d.drift_details,
            "detected_at": d.detected_at.isoformat() if d.detected_at else None,
        }
        for d in rows
    ]
