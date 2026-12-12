from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import require_engineer, require_viewer
from app.database.session import get_db
from app.engines.ai.ai_intelligence_engine import AINetworkIntelligenceEngine
from app.engines.remediation.command_validator import CommandValidationError, ExecutionModeError
from app.models import AIInvestigationRecord, User
from app.services.ai_governance import PromptInjectionError
from app.services.ai_noc_assistant import AINocAssistant, ToolPermissionError

router = APIRouter(prefix="/ai", tags=["AI NOC Intelligence"])


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    incident_id: Optional[str] = Field(default=None, max_length=64)
    device_id: Optional[str] = Field(default=None, max_length=64)


class AnomalyFeedbackRequest(BaseModel):
    entity_type: str = Field(..., min_length=2, max_length=40)
    entity_id: str = Field(..., min_length=1, max_length=64)
    metric_name: str = Field(..., min_length=2, max_length=64)
    anomaly_type: str = Field(..., min_length=2, max_length=64)
    is_false_positive: bool = False
    notes: Optional[str] = Field(default=None, max_length=500)


class AIRecommendRequest(BaseModel):
    incident_id: str
    device_id: str
    operation: str
    target_interface: Optional[str] = None
    parameters: Dict[str, Any] = Field(default_factory=dict)
    justification: str = Field(default="AI-assisted remediation recommendation", max_length=500)
    execution_mode: str = "SIMULATION"


@router.get("/tools")
def list_ai_tools(current_user: User = Depends(require_viewer)) -> Dict[str, Any]:
    available = [
        {"name": name, "allowed_roles": roles, "authorized": current_user.role in roles}
        for name, roles in AINocAssistant.TOOL_RBAC.items()
    ]
    return {
        "provider": settings.AI_PROVIDER,
        "model_version": settings.AI_MODEL_NAME,
        "tools": available,
    }


@router.post("/tools/{tool_name}")
def invoke_ai_tool(
    tool_name: str,
    args: Dict[str, Any] = None,
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return AINocAssistant.execute_tool(db, current_user, tool_name, args or {})
    except ToolPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/assistant/ask")
def ask_noc_assistant(
    payload: AskRequest,
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return AINocAssistant.ask(
            db=db,
            user=current_user,
            question=payload.question,
            incident_id=payload.incident_id,
            device_id=payload.device_id,
        )
    except PromptInjectionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ToolPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/incidents/{incident_id}/analysis")
def get_ai_incident_analysis(
    incident_id: str,
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    res = AINetworkIntelligenceEngine.analyze_incident(db, incident_id)
    if not res:
        raise HTTPException(status_code=404, detail="Incident not found")
    return res


@router.get("/anomalies")
def get_ai_anomalies(
    hours: int = Query(default=24, ge=1, le=168),
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return AINetworkIntelligenceEngine.analyze_anomalies(db, hours=hours, limit=limit)


@router.post("/anomalies/feedback", status_code=201)
def submit_anomaly_feedback(
    payload: AnomalyFeedbackRequest,
    current_user: User = Depends(require_engineer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    fb = AINetworkIntelligenceEngine.submit_anomaly_feedback(
        db=db,
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        metric_name=payload.metric_name,
        anomaly_type=payload.anomaly_type,
        is_false_positive=payload.is_false_positive,
        notes=payload.notes,
        submitted_by=current_user.username,
    )
    return {"id": fb.id, "is_false_positive": fb.is_false_positive, "model_version": fb.model_version}


@router.get("/history/incidents")
def search_historical_incidents(
    query: Optional[str] = Query(default=None, max_length=120),
    department: Optional[str] = Query(default=None, max_length=64),
    device_id: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    return AINetworkIntelligenceEngine.search_historical_incidents(
        db, query=query, department=department, device_id=device_id, limit=limit
    )


@router.post("/recommendations/propose", status_code=201)
def propose_ai_remediation(
    payload: AIRecommendRequest,
    current_user: User = Depends(require_engineer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return AINocAssistant.recommend_remediation(
            db=db,
            user=current_user,
            incident_id=payload.incident_id,
            device_id=payload.device_id,
            operation=payload.operation,
            target_interface=payload.target_interface,
            parameters=payload.parameters,
            justification=payload.justification,
            execution_mode=payload.execution_mode,
        )
    except ExecutionModeError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except (CommandValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/investigations")
def list_ai_investigations(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    q = db.query(AIInvestigationRecord)
    if current_user.role != "admin":
        q = q.filter(AIInvestigationRecord.username == current_user.username)
    rows = q.order_by(AIInvestigationRecord.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "username": r.username,
            "question": r.question,
            "intent": r.intent,
            "tools_invoked": r.tools_invoked,
            "evidence_ids": r.evidence_ids,
            "provider": r.provider,
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
