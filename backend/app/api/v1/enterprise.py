from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.dependencies import require_viewer
from app.models import User
from app.services.enterprise_topology import EnterpriseTopologyService
from app.services.scenario_engine import ScenarioEngine

router = APIRouter(prefix="/enterprise", tags=["Enterprise Architecture & Scenarios"])


@router.get("/topology")
def get_enterprise_topology(
    current_user: User = Depends(require_viewer),
) -> Dict[str, Any]:
    return EnterpriseTopologyService.get_topology()


@router.get("/vlans-ip-plan")
def get_enterprise_vlans_ip_plan(
    current_user: User = Depends(require_viewer),
) -> Dict[str, Any]:
    return EnterpriseTopologyService.get_vlan_ip_plan()


@router.get("/validate")
def validate_enterprise_topology(
    current_user: User = Depends(require_viewer),
) -> Dict[str, Any]:
    return EnterpriseTopologyService.validate_enterprise_topology()


@router.get("/path-trace")
def trace_enterprise_path(
    source_id: str = Query(..., min_length=1, max_length=100),
    target_id: str = Query(..., min_length=1, max_length=100),
    current_user: User = Depends(require_viewer),
) -> Dict[str, Any]:
    try:
        return EnterpriseTopologyService.trace_conceptual_path(source_id, target_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/scenarios")
def list_scenarios(
    current_user: User = Depends(require_viewer),
) -> List[Dict[str, Any]]:
    return ScenarioEngine.list_scenarios()


@router.post("/scenarios/{scenario_key}/run")
def run_scenario(
    scenario_key: str,
    seed: int = Query(default=42, ge=0, le=999999),
    current_user: User = Depends(require_viewer),
) -> Dict[str, Any]:
    try:
        return ScenarioEngine.run_scenario(scenario_key, seed=seed)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
