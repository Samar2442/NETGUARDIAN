from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from typing import List, Dict, Any
from app.database.session import get_db
from app.models import TrainingScenario, TrainingSession, User
from app.engines.training.training_engine import TrainingEngine
from app.core.dependencies import require_viewer, require_engineer

router = APIRouter(prefix="/training", tags=["CCNA Training Lab"])

@router.get("/scenarios")
def get_scenarios(
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
):
    scenarios = db.query(TrainingScenario).all()
    return scenarios

@router.post("/inject-fault")
def inject_training_fault(
    payload: Dict[str, Any] = Body(...),
    current_user: User = Depends(require_engineer),
    db: Session = Depends(get_db),
):
    scenario_key = payload.get("scenario_key", "vlan_30_trunk_missing")
    username = current_user.username if isinstance(current_user, User) else payload.get("username", "admin")
    result = TrainingEngine.inject_fault(db, scenario_key, username)
    return result

@router.post("/grade-diagnosis")
def grade_diagnosis(
    payload: Dict[str, Any] = Body(...),
    current_user: User = Depends(require_engineer),
):
    expected = payload.get("expected_root_cause", "")
    student_text = payload.get("student_diagnosis", "")
    return TrainingEngine.grade_student_diagnosis(expected, student_text)
