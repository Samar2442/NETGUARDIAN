from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.engines.ai.ai_intelligence_engine import AINetworkIntelligenceEngine
from app.engines.blast_radius.blast_radius_engine import BlastRadiusEngine
from app.engines.remediation.remediation_engine import RemediationEngine
from app.engines.scoring.health_engine import HealthScoringEngine
from app.models import (
    AIInvestigationRecord,
    AuditLog,
    CampusService,
    ChangeRequest,
    ConfigDrift,
    Device,
    DeviceTelemetry,
    Diagnosis,
    Incident,
    RemediationProposal,
    SecurityDetection,
    User,
)
from app.services.ai_governance import (
    AIModelProvider,
    PromptInjectionError,
    detect_prompt_injection,
    redact_sensitive_data,
)
from app.services.telemetry_normalizer import TelemetryNormalizer


class ToolArgs(BaseModel):
    device_id: Optional[str] = Field(default=None, max_length=64)
    incident_id: Optional[str] = Field(default=None, max_length=64)
    department: Optional[str] = Field(default=None, max_length=64)
    query: Optional[str] = Field(default=None, max_length=120)
    limit: int = Field(default=10, ge=1, le=50)


class ToolPermissionError(PermissionError):
    """Raised when a user's role is not permitted to invoke a controlled NOC tool."""


class AINocAssistant:
    """
    Controlled Tool-Based AI NOC Assistant.
    Enforces RBAC per tool, strict argument schemas, bounded queries,
    secret redaction, citation grounding, and human-approved remediation boundaries.
    """

    TOOL_RBAC: Dict[str, List[str]] = {
        "get_network_health": ["admin", "network_engineer", "viewer"],
        "get_device_status": ["admin", "network_engineer", "viewer"],
        "get_device_telemetry": ["admin", "network_engineer", "viewer"],
        "get_active_incidents": ["admin", "network_engineer", "viewer"],
        "get_incident_details": ["admin", "network_engineer", "viewer"],
        "get_root_cause_analysis": ["admin", "network_engineer", "viewer"],
        "get_blast_radius": ["admin", "network_engineer", "viewer"],
        "get_service_health": ["admin", "network_engineer", "viewer"],
        "get_security_detections": ["admin", "network_engineer", "viewer"],
        "get_configuration_drift": ["admin", "network_engineer", "viewer"],
        "search_historical_incidents": ["admin", "network_engineer", "viewer"],
        "get_pending_remediations": ["admin", "network_engineer", "viewer"],
        "get_change_request_status": ["admin", "network_engineer"],
        "get_sla_summary": ["admin", "network_engineer", "viewer"],
    }

    @staticmethod
    def execute_tool(
        db: Session,
        user: User,
        tool_name: str,
        raw_args: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if tool_name not in AINocAssistant.TOOL_RBAC:
            raise ValueError(f"Unknown or unsupported AI tool: '{tool_name}'.")
        allowed_roles = AINocAssistant.TOOL_RBAC[tool_name]
        if user.role not in allowed_roles:
            raise ToolPermissionError(f"Role '{user.role}' is not authorized for tool '{tool_name}'.")

        args = ToolArgs(**(raw_args or {}))
        handlers: Dict[str, Callable[[Session, ToolArgs], Dict[str, Any]]] = {
            "get_network_health": AINocAssistant._tool_network_health,
            "get_device_status": AINocAssistant._tool_device_status,
            "get_device_telemetry": AINocAssistant._tool_device_telemetry,
            "get_active_incidents": AINocAssistant._tool_active_incidents,
            "get_incident_details": AINocAssistant._tool_incident_details,
            "get_root_cause_analysis": AINocAssistant._tool_rca,
            "get_blast_radius": AINocAssistant._tool_blast_radius,
            "get_service_health": AINocAssistant._tool_service_health,
            "get_security_detections": AINocAssistant._tool_security_detections,
            "get_configuration_drift": AINocAssistant._tool_configuration_drift,
            "search_historical_incidents": AINocAssistant._tool_historical_incidents,
            "get_pending_remediations": AINocAssistant._tool_pending_remediations,
            "get_change_request_status": AINocAssistant._tool_change_requests,
            "get_sla_summary": AINocAssistant._tool_sla_summary,
        }
        result = handlers[tool_name](db, args)
        safe_result = redact_sensitive_data(result)

        db.add(AuditLog(
            username=user.username,
            action="AI_TOOL_EXECUTED",
            resource_type="AI_ASSISTANT",
            resource_id=tool_name,
            details={"args": args.model_dump(), "role": user.role},
            status="SUCCESS",
        ))
        db.commit()
        return safe_result

    @staticmethod
    def _tool_network_health(db: Session, args: ToolArgs) -> Dict[str, Any]:
        return HealthScoringEngine.calculate_health(db)

    @staticmethod
    def _tool_device_status(db: Session, args: ToolArgs) -> Dict[str, Any]:
        q = db.query(Device)
        if args.device_id:
            q = q.filter((Device.id == args.device_id) | (Device.hostname == args.device_id))
        elif args.department:
            q = q.filter(Device.department.ilike(f"%{args.department}%"))
        else:
            q = q.filter(Device.status != "online")
        devs = q.limit(args.limit).all()
        return {
            "count": len(devs),
            "devices": [
                {
                    "id": d.id,
                    "hostname": d.hostname,
                    "status": d.status,
                    "department": d.department,
                    "environment": d.environment,
                }
                for d in devs
            ],
        }

    @staticmethod
    def _tool_device_telemetry(db: Session, args: ToolArgs) -> Dict[str, Any]:
        q = db.query(DeviceTelemetry)
        if args.device_id:
            q = q.filter(DeviceTelemetry.device_id == args.device_id)
        rows = q.order_by(DeviceTelemetry.timestamp.desc()).limit(args.limit).all()
        if not rows:
            return {"status": "INSUFFICIENT_EVIDENCE", "samples": []}
        latest = rows[0]
        freshness = TelemetryNormalizer.classify_freshness(latest.timestamp)
        return {
            "status": "OK",
            "freshness": freshness,
            "telemetry_source": latest.telemetry_source,
            "samples": [
                {
                    "id": r.id,
                    "device_id": r.device_id,
                    "cpu_usage_pct": r.cpu_usage_pct,
                    "memory_usage_pct": r.memory_usage_pct,
                    "packet_loss_pct": r.packet_loss_pct,
                    "timestamp": r.timestamp.isoformat() if r.timestamp else None,
                }
                for r in rows
            ],
        }

    @staticmethod
    def _tool_active_incidents(db: Session, args: ToolArgs) -> Dict[str, Any]:
        rows = (
            db.query(Incident)
            .filter(Incident.lifecycle_state.notin_(["RESOLVED", "CLOSED"]))
            .order_by(Incident.created_at.desc())
            .limit(args.limit)
            .all()
        )
        return {
            "count": len(rows),
            "incidents": [
                {
                    "id": i.id,
                    "incident_number": i.incident_number,
                    "title": i.title,
                    "severity": i.severity,
                    "lifecycle_state": i.lifecycle_state,
                    "source": i.source,
                }
                for i in rows
            ],
        }

    @staticmethod
    def _tool_incident_details(db: Session, args: ToolArgs) -> Dict[str, Any]:
        if not args.incident_id:
            inc = db.query(Incident).order_by(Incident.created_at.desc()).first()
            if not inc:
                return {"status": "INSUFFICIENT_EVIDENCE", "detail": "No incidents found."}
            args.incident_id = inc.id
        res = AINetworkIntelligenceEngine.analyze_incident(db, args.incident_id)
        return res or {"status": "INSUFFICIENT_EVIDENCE", "detail": "Incident not found."}

    @staticmethod
    def _tool_rca(db: Session, args: ToolArgs) -> Dict[str, Any]:
        q = db.query(Diagnosis)
        if args.incident_id:
            q = q.filter(Diagnosis.incident_id == args.incident_id)
        rows = q.order_by(Diagnosis.created_at.desc()).limit(args.limit).all()
        return {
            "count": len(rows),
            "diagnoses": [
                {
                    "id": d.id,
                    "incident_id": d.incident_id,
                    "root_cause": d.root_cause,
                    "confidence_score": d.confidence_score,
                    "status": d.status,
                }
                for d in rows
            ],
        }

    @staticmethod
    def _tool_blast_radius(db: Session, args: ToolArgs) -> Dict[str, Any]:
        target = args.device_id or "SW-CORE-01"
        return BlastRadiusEngine.calculate_blast_radius(db, "device", target)

    @staticmethod
    def _tool_service_health(db: Session, args: ToolArgs) -> Dict[str, Any]:
        q = db.query(CampusService)
        if args.department:
            q = q.filter(CampusService.department_scope.ilike(f"%{args.department}%"))
        svcs = q.limit(args.limit).all()
        return {
            "count": len(svcs),
            "services": [
                {
                    "id": s.id,
                    "name": s.name,
                    "department_scope": s.department_scope,
                    "status": s.operational_status,
                    "sla_target": s.sla_target_pct,
                }
                for s in svcs
            ],
        }

    @staticmethod
    def _tool_security_detections(db: Session, args: ToolArgs) -> Dict[str, Any]:
        rows = db.query(SecurityDetection).order_by(SecurityDetection.timestamp.desc()).limit(args.limit).all()
        return {
            "count": len(rows),
            "detections": [
                {
                    "id": d.id,
                    "detection_type": d.detection_type,
                    "severity": d.severity,
                    "source_device_id": d.source_device_id,
                    "status": d.status,
                    "data_source": d.data_source,
                }
                for d in rows
            ],
        }

    @staticmethod
    def _tool_configuration_drift(db: Session, args: ToolArgs) -> Dict[str, Any]:
        q = db.query(ConfigDrift)
        if args.device_id:
            q = q.filter(ConfigDrift.device_id == args.device_id)
        rows = q.order_by(ConfigDrift.detected_at.desc()).limit(args.limit).all()
        return {
            "count": len(rows),
            "drifts": [
                {
                    "id": dr.id,
                    "device_id": dr.device_id,
                    "severity": dr.severity,
                    "summary": (dr.diff_text or "")[:120],
                    "source_environment": dr.source_environment,
                }
                for dr in rows
            ],
        }

    @staticmethod
    def _tool_historical_incidents(db: Session, args: ToolArgs) -> Dict[str, Any]:
        items = AINetworkIntelligenceEngine.search_historical_incidents(
            db, query=args.query, department=args.department, device_id=args.device_id, limit=args.limit
        )
        return {"count": len(items), "incidents": items}

    @staticmethod
    def _tool_pending_remediations(db: Session, args: ToolArgs) -> Dict[str, Any]:
        rows = (
            db.query(RemediationProposal)
            .filter(RemediationProposal.status == "PENDING_APPROVAL")
            .order_by(RemediationProposal.created_at.desc())
            .limit(args.limit)
            .all()
        )
        return {
            "count": len(rows),
            "proposals": [
                {
                    "id": r.id,
                    "title": r.title,
                    "device_id": r.device_id,
                    "operation": r.operation,
                    "execution_mode": r.execution_mode,
                    "status": r.status,
                }
                for r in rows
            ],
        }

    @staticmethod
    def _tool_change_requests(db: Session, args: ToolArgs) -> Dict[str, Any]:
        rows = db.query(ChangeRequest).order_by(ChangeRequest.created_at.desc()).limit(args.limit).all()
        return {
            "count": len(rows),
            "changes": [
                {
                    "id": c.id,
                    "title": c.title,
                    "state": c.state,
                    "risk_level": c.risk_level,
                }
                for c in rows
            ],
        }

    @staticmethod
    def _tool_sla_summary(db: Session, args: ToolArgs) -> Dict[str, Any]:
        svcs = db.query(CampusService).limit(args.limit).all()
        return {
            "count": len(svcs),
            "sla_services": [
                {
                    "name": s.name,
                    "target_pct": s.sla_target_pct,
                    "status": s.operational_status,
                }
                for s in svcs
            ],
        }

    @staticmethod
    def _classify_intent(question: str) -> str:
        ql = question.lower()
        if any(k in ql for k in ["remediation", "awaiting approval", "pending approval", "approve"]):
            return "PENDING_REMEDIATIONS"
        if any(k in ql for k in ["drift", "config change", "configuration"]):
            return "CONFIGURATION_DRIFT"
        if any(k in ql for k in ["similar", "past", "history", "historical"]):
            return "HISTORICAL_INCIDENTS"
        if any(k in ql for k in ["service", "sla", "degraded", "it department", "cse", "ece"]):
            return "SERVICE_AND_DEPARTMENT_HEALTH"
        if any(k in ql for k in ["cause", "rca", "root cause", "incident", "investigate"]):
            return "INCIDENT_ROOT_CAUSE"
        if any(k in ql for k in ["security", "threat", "attack", "detection"]):
            return "SECURITY_DETECTIONS"
        if any(k in ql for k in ["problem", "offline", "down", "device"]):
            return "DEVICE_PROBLEMS"
        return "NETWORK_HEALTH_SUMMARY"

    @staticmethod
    def ask(
        db: Session,
        user: User,
        question: str,
        incident_id: Optional[str] = None,
        device_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        inj_err = detect_prompt_injection(question)
        if inj_err:
            db.add(AuditLog(
                username=user.username,
                action="AI_PROMPT_INJECTION_BLOCKED",
                resource_type="AI_ASSISTANT",
                resource_id="copilot",
                details={"reason": inj_err},
                status="FAILED",
            ))
            db.commit()
            raise PromptInjectionError(inj_err)

        intent = AINocAssistant._classify_intent(question)
        tools_invoked: List[str] = []
        evidence_ids: List[str] = []
        context: Dict[str, Any] = {}

        if intent == "PENDING_REMEDIATIONS":
            tools_invoked.append("get_pending_remediations")
            res = AINocAssistant.execute_tool(db, user, "get_pending_remediations", {"limit": 10})
            context["pending_remediations"] = res
            evidence_ids.extend([f"remediation:{p['id']}" for p in res.get("proposals", [])])
            summary = f"There are {res.get('count', 0)} remediation proposal(s) awaiting human administrator approval."

        elif intent == "CONFIGURATION_DRIFT":
            tools_invoked.append("get_configuration_drift")
            res = AINocAssistant.execute_tool(db, user, "get_configuration_drift", {"device_id": device_id, "limit": 10})
            context["drift"] = res
            evidence_ids.extend([f"drift:{d['id']}" for d in res.get("drifts", [])])
            summary = (
                f"Found {res.get('count', 0)} configuration drift record(s)."
                if res.get("count", 0) > 0
                else "INSUFFICIENT_EVIDENCE: No configuration drift records found for the requested scope."
            )

        elif intent == "HISTORICAL_INCIDENTS":
            tools_invoked.append("search_historical_incidents")
            res = AINocAssistant.execute_tool(db, user, "search_historical_incidents", {"device_id": device_id, "limit": 10})
            context["historical_incidents"] = res
            evidence_ids.extend([f"incident:{i['incident_id']}" for i in res.get("incidents", [])])
            summary = f"Retrieved {res.get('count', 0)} historical incident record(s) from the knowledge base."

        elif intent == "SERVICE_AND_DEPARTMENT_HEALTH":
            tools_invoked.extend(["get_service_health", "get_active_incidents"])
            dept = "IT" if "it " in question.lower() else ("CSE" if "cse" in question.lower() else ("ECE" if "ece" in question.lower() else None))
            svc_res = AINocAssistant.execute_tool(db, user, "get_service_health", {"department": dept, "limit": 10})
            inc_res = AINocAssistant.execute_tool(db, user, "get_active_incidents", {"limit": 10})
            context["services"] = svc_res
            context["active_incidents"] = inc_res
            evidence_ids.extend([f"service:{s['id']}" for s in svc_res.get("services", [])])
            evidence_ids.extend([f"incident:{i['id']}" for i in inc_res.get("incidents", [])])
            summary = f"Evaluated {svc_res.get('count', 0)} service(s) and {inc_res.get('count', 0)} active incident(s)."

        elif intent == "INCIDENT_ROOT_CAUSE":
            tools_invoked.extend(["get_incident_details", "get_root_cause_analysis"])
            inc_res = AINocAssistant.execute_tool(db, user, "get_incident_details", {"incident_id": incident_id})
            rca_res = AINocAssistant.execute_tool(db, user, "get_root_cause_analysis", {"incident_id": incident_id, "limit": 5})
            context["incident_analysis"] = inc_res
            context["rca"] = rca_res
            evidence_ids.extend(inc_res.get("evidence_ids", []))
            if inc_res.get("status") == "INSUFFICIENT_EVIDENCE":
                summary = "INSUFFICIENT_EVIDENCE: Insufficient correlated events or telemetry to determine root cause."
            else:
                summary = inc_res.get("explanation") or "Incident evidence analyzed."

        elif intent == "SECURITY_DETECTIONS":
            tools_invoked.append("get_security_detections")
            sec_res = AINocAssistant.execute_tool(db, user, "get_security_detections", {"limit": 10})
            context["security_detections"] = sec_res
            evidence_ids.extend([f"security_detection:{d['id']}" for d in sec_res.get("detections", [])])
            summary = f"Retrieved {sec_res.get('count', 0)} security detection(s) (classified as simulation/observed per source)."

        elif intent == "DEVICE_PROBLEMS":
            tools_invoked.extend(["get_device_status", "get_network_health"])
            dev_res = AINocAssistant.execute_tool(db, user, "get_device_status", {"device_id": device_id, "limit": 15})
            health_res = AINocAssistant.execute_tool(db, user, "get_network_health", {})
            context["devices"] = dev_res
            context["network_health"] = health_res
            evidence_ids.extend([f"device:{d['id']}" for d in dev_res.get("devices", [])])
            summary = f"Found {dev_res.get('count', 0)} non-online device(s); overall health score is {health_res.get('health_score', 'N/A')}."

        else:
            tools_invoked.extend(["get_network_health", "get_active_incidents"])
            health_res = AINocAssistant.execute_tool(db, user, "get_network_health", {})
            inc_res = AINocAssistant.execute_tool(db, user, "get_active_incidents", {"limit": 5})
            context["network_health"] = health_res
            context["active_incidents"] = inc_res
            evidence_ids.extend([f"incident:{i['id']}" for i in inc_res.get("incidents", [])])
            summary = f"Network health score: {health_res.get('health_score', 'N/A')}/100 with {inc_res.get('count', 0)} active incident(s)."

        answer, provider_used, fallback_used = AIModelProvider.generate_explanation(
            question=question,
            intent=intent,
            grounded_context=context,
            deterministic_summary=summary,
        )

        status_label = "INSUFFICIENT_EVIDENCE" if not evidence_ids and "INSUFFICIENT_EVIDENCE" in answer else "GROUNDED"
        rec = AIInvestigationRecord(
            username=user.username,
            user_role=user.role,
            question=redact_sensitive_data(question),
            intent=intent,
            tools_invoked=tools_invoked,
            evidence_ids=sorted(set(evidence_ids)),
            provider=provider_used,
            model_version=settings.AI_MODEL_NAME,
            status=status_label,
        )
        db.add(rec)
        db.add(AuditLog(
            username=user.username,
            action="AI_ASSISTANT_QUERY",
            resource_type="AI_ASSISTANT",
            resource_id=rec.id,
            details={"intent": intent, "tools": tools_invoked, "provider": provider_used, "fallback": fallback_used},
            status="SUCCESS",
        ))
        db.commit()

        return {
            "investigation_id": rec.id,
            "question": rec.question,
            "intent": intent,
            "status": status_label,
            "answer": answer,
            "tools_invoked": tools_invoked,
            "evidence_ids": sorted(set(evidence_ids)),
            "evidence_context": redact_sensitive_data(context),
            "provider": provider_used,
            "fallback_used": fallback_used,
            "model_version": settings.AI_MODEL_NAME,
            "human_oversight_notice": "AI analysis is advisory only; human approval is required for any remediation.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def recommend_remediation(
        db: Session,
        user: User,
        incident_id: str,
        device_id: str,
        operation: str,
        target_interface: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
        justification: str = "AI-assisted remediation recommendation",
        execution_mode: str = "SIMULATION",
    ) -> Dict[str, Any]:
        """
        Drafts a structured remediation proposal using the authoritative RemediationEngine.
        Never approves or executes the proposal; always marked AI_RECOMMENDATION.
        """
        prop = RemediationEngine.create_structured_proposal(
            db=db,
            incident_id=incident_id,
            device_id=device_id,
            title=f"[AI_RECOMMENDATION] {operation} on {device_id}",
            operation=operation,
            target_interface=target_interface,
            parameters=parameters or {},
            risk_level="low",
            expected_result=justification,
            execution_mode=execution_mode,
            proposed_by=user.username,
        )
        db.add(AuditLog(
            username=user.username,
            action="AI_RECOMMENDATION_CREATED",
            resource_type="REMEDIATION",
            resource_id=prop.id,
            details={"classification": "AI_RECOMMENDATION", "operation": prop.operation, "device_id": prop.device_id},
            status="SUCCESS",
        ))
        db.commit()
        return {
            "classification": "AI_RECOMMENDATION",
            "proposal_id": prop.id,
            "status": prop.status,
            "operation": prop.operation,
            "device_id": prop.device_id,
            "execution_mode": prop.execution_mode,
            "proposed_commands": prop.proposed_commands,
            "rollback_commands": prop.rollback_commands,
            "justification": justification,
            "requires_human_approval": True,
        }
