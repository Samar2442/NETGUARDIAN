from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List, Optional
from app.database.session import get_db
from app.models import Route, User
from app.schemas import RouteResponse
from app.core.dependencies import require_viewer

router = APIRouter(prefix="/routes", tags=["Routes"])

@router.get("", response_model=List[RouteResponse])
def get_routes(
    device_id: Optional[str] = None,
    current_user: User = Depends(require_viewer),
    db: Session = Depends(get_db),
):
    query = db.query(Route)
    if device_id:
        query = query.filter(Route.device_id == device_id)
    return query.all()
