from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.core.config import settings
from app.engines.blast_radius.blast_radius_engine import BlastRadiusEngine
from app.engines.digital_twin.digital_twin_engine import DigitalTwinEngine
from app.engines.remediation.remediation_engine import RemediationEngine
from app.models import (
    AuditLog,
    AutomationControlState,
    ConfigDrift,
    Device,
    DeviceTelemetry,
    Incident,
    SelfHealingExecution,
    SelfHealingPolicy,
)
from app.services.telemetry_normalizer import TelemetryNormalizer


SAFETY_LEVELS = {
    "LEVEL_0_OBSERVE",
    "LEVEL_1_RECOMMEND",
    "LEVEL_2_HUMAN_APPROVED",
    "LEVEL_3_RESTRICTED_AUTOMATION",
}


class SelfHealingPolicyError(ValueError):
    """Raised when self-healing policy validation or safety gate fails."""


class SelfHealingEngine:
    """
    Milestone 15 Controlled Self-Healing & Automation Orchestration Engine.
    Enforces 4-level safety model, circuit breaker, Digital Twin pre-validation,
    fresh telemetry requirement, and mandatory human approval for PRODUCTION.
    """

    @staticmethod
    def get_or_create_control_state(db: Session) -> AutomationControlState:
        state = db.query(AutomationControlState).first()
        if not state:
            state = AutomationControlState(
                global_paused=False,
                emergency_stopped=False,
                circuit_breaker_open=False,
                consecutive_failures=0,
                max_consecutive_failures=3,
                updated_by="system",
            )
            db.add(state)
            db.commit()
            db.refresh(state)
        return state

    @staticmethod
    def ensure_default_policies(db: Session) -> List[SelfHealingPolicy]:
        defaults = [
            {
                "policy_key": "recover_lab_disabled_interface",
                "name": "Recover Administratively Disabled Lab Interface",
                "description": "Re-enables a reversible disabled interface on an authorized LAB device.",
                "trigger_condition": "INTERFACE_ADMIN_DOWN",
                "operation": "ENABLE_INTERFACE",
                "safety_level": "LEVEL_3_RESTRICTED_AUTOMATION",
                "allowed_environment": "LAB",
                "confidence_threshold": 0.80,
                "max_attempts": 2,
                "cooldown_seconds": 300,
                "requires_approval": False,
            },
            {
                "policy_key": "reapply_lab_trunk_vlan",
                "name": "Restore Approved Lab Trunk VLAN",
                "description": "Restores missing VLAN to trunk allowed list after human approval.",
                "trigger_condition": "VLAN_TRUNK_PRUNED",
                "operation": "ADD_VLAN_TO_TRUNK",
                "safety_level": "LEVEL_2_HUMAN_APPROVED",
                "allowed_environment": "LAB",
                "confidence_threshold": 0.75,
                "max_attempts": 2,
                "cooldown_seconds": 300,
                "requires_approval": True,
            },
            {
                "policy_key": "restore_lab_access_vlan",
                "name": "Restore Approved Lab Access VLAN",
                "description": "Proposes access VLAN restoration for human review.",
                "trigger_condition": "ACCESS_VLAN_MISMATCH",
                "operation": "CONFIGURE_ACCESS_VLAN",
                "safety_level": "LEVEL_1_RECOMMEND",
                "allowed_environment": "LAB",
                "confidence_threshold": 0.75,
                "max_attempts": 1,
                "cooldown_seconds": 600,
                "requires_approval": True,
            },
        ]
        for d in defaults:
            existing = db.query(SelfHealingPolicy).filter(SelfHealingPolicy.policy_key == d["policy_key"]).first()
            if not existing:
                db.add(SelfHealingPolicy(**d, created_by="system", enabled=True))
        db.commit()
        return db.query(SelfHealingPolicy).order_by(SelfHealingPolicy.policy_key.asc()).all()

    @staticmethod
    def trigger_policy(
        db: Session,
        policy_key: str,
        device_id: str,
        incident_id: str,
        target_interface: Optional[str],
        parameters: Dict[str, Any],
        confidence: float,
        triggered_by: str,
    ) -> SelfHealingExecution:
        ctrl = SelfHealingEngine.get_or_create_control_state(db)
        if ctrl.emergency_stopped or ctrl.global_paused or ctrl.circuit_breaker_open:
            reason = (
                "Emergency stop active" if ctrl.emergency_stopped
                else "Global automation paused" if ctrl.global_paused
                else "Circuit breaker OPEN due to consecutive failures"
            )
            rec = SelfHealingExecution(
                policy_key=policy_key,
                device_id=device_id,
                environment="UNKNOWN",
                safety_level="BLOCKED",
                status="BLOCKED",
                error_reason=reason,
                triggered_by=triggered_by,
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            return rec

        policy = db.query(SelfHealingPolicy).filter(SelfHealingPolicy.policy_key == policy_key).first()
        if not policy or not policy.enabled:
            raise SelfHealingPolicyError(f"Policy '{policy_key}' is missing or disabled.")

        dev = db.query(Device).filter((Device.id == device_id) | (Device.hostname == device_id)).first()
        if not dev:
            raise SelfHealingPolicyError(f"Target device '{device_id}' not found.")

        env = (dev.environment or "SIMULATION").upper()
        if env == "PRODUCTION" and policy.safety_level == "LEVEL_3_RESTRICTED_AUTOMATION":
            raise SelfHealingPolicyError("LEVEL_3 autonomous execution is prohibited in PRODUCTION.")
        if env != policy.allowed_environment and not (env == "SIMULATION" and policy.allowed_environment == "LAB"):
            raise SelfHealingPolicyError(
                f"Environment mismatch: device is '{env}', policy allows '{policy.allowed_environment}'."
            )
        if confidence < policy.confidence_threshold:
            raise SelfHealingPolicyError(
                f"Confidence {confidence} below policy threshold {policy.confidence_threshold}."
            )

        # Duplicate-trigger & cooldown check
        cooldown_cutoff = datetime.now(timezone.utc) - timedelta(seconds=policy.cooldown_seconds)
        recent = (
            db.query(SelfHealingExecution)
            .filter(
                SelfHealingExecution.policy_key == policy_key,
                SelfHealingExecution.device_id == dev.id,
                SelfHealingExecution.created_at >= cooldown_cutoff,
                SelfHealingExecution.status.in_(["PROPOSED", "EXECUTED", "RECOVERY_VERIFIED"]),
            )
            .first()
        )
        if recent:
            rec = SelfHealingExecution(
                policy_key=policy_key,
                device_id=dev.id,
                environment=env,
                safety_level=policy.safety_level,
                status="BLOCKED",
                error_reason="Cooldown / duplicate-trigger protection active.",
                triggered_by=triggered_by,
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            return rec

        # Fresh telemetry check (stale/missing telemetry rejected)
        latest_t = (
            db.query(DeviceTelemetry)
            .filter(DeviceTelemetry.device_id == dev.id)
            .order_by(DeviceTelemetry.timestamp.desc())
            .first()
        )
        freshness = TelemetryNormalizer.classify_freshness(
            latest_t.timestamp if latest_t else None, device_status=dev.status
        )
        if freshness in {"STALE", "MISSING", "UNKNOWN"}:
            rec = SelfHealingExecution(
                policy_key=policy_key,
                device_id=dev.id,
                environment=env,
                safety_level=policy.safety_level,
                status="BLOCKED",
                error_reason=f"Telemetry freshness check failed: {freshness}.",
                triggered_by=triggered_by,
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            return rec

        # Digital Twin pre-execution validation
        blast = BlastRadiusEngine.calculate_blast_radius(db, "device", dev.hostname)
        twin_sim = DigitalTwinEngine.simulate_failure(
            db=db,
            scenario_type="precheck_validation",
            target_name=dev.hostname,
            parameters={"operation": policy.operation},
        )
        twin_validation = {
            "blast_radius_count": len(blast.get("affected_devices", [])) if isinstance(blast, dict) else 0,
            "twin_severity": twin_sim.get("severity") if isinstance(twin_sim, dict) else "unknown",
            "note": "Digital Twin simulation is advisory and not proof of physical device behavior.",
        }

        # LEVEL 0: Observe only
        if policy.safety_level == "LEVEL_0_OBSERVE":
            rec = SelfHealingExecution(
                policy_key=policy_key,
                device_id=dev.id,
                environment=env,
                safety_level=policy.safety_level,
                status="PROPOSED",
                twin_validation=twin_validation,
                triggered_by=triggered_by,
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            return rec

        # Create structured proposal via authoritative RemediationEngine
        exec_mode = "SIMULATION" if env == "SIMULATION" else env
        prop = RemediationEngine.create_structured_proposal(
            db=db,
            incident_id=incident_id,
            device_id=dev.id,
            title=f"[SELF-HEALING:{policy.policy_key}] {policy.operation}",
            operation=policy.operation,
            target_interface=target_interface,
            parameters=parameters,
            risk_level="low",
            expected_result=f"Automated self-healing policy {policy.policy_key}",
            execution_mode=exec_mode,
            proposed_by=triggered_by,
        )

        # LEVEL 1 / LEVEL 2 require human approval -> stop at PROPOSED
        if policy.safety_level in {"LEVEL_1_RECOMMEND", "LEVEL_2_HUMAN_APPROVED"} or policy.requires_approval:
            rec = SelfHealingExecution(
                policy_key=policy_key,
                device_id=dev.id,
                environment=env,
                safety_level=policy.safety_level,
                status="PROPOSED",
                twin_validation=twin_validation,
                proposal_id=prop.id,
                triggered_by=triggered_by,
            )
            db.add(rec)
            db.add(AuditLog(
                username=triggered_by,
                action="SELF_HEALING_PROPOSED",
                resource_type="SELF_HEALING",
                resource_id=prop.id,
                details={"policy_key": policy_key, "safety_level": policy.safety_level},
                status="SUCCESS",
            ))
            db.commit()
            db.refresh(rec)
            return rec

        # LEVEL 3: Restricted LAB/SIMULATION automation (only on authorized devices)
        if env == "LAB" and dev.hostname not in settings.AUTHORIZED_LAB_DEVICES and dev.id not in settings.AUTHORIZED_LAB_DEVICES:
            ctrl.consecutive_failures += 1
            if ctrl.consecutive_failures >= ctrl.max_consecutive_failures:
                ctrl.circuit_breaker_open = True
            rec = SelfHealingExecution(
                policy_key=policy_key,
                device_id=dev.id,
                environment=env,
                safety_level=policy.safety_level,
                status="BLOCKED",
                twin_validation=twin_validation,
                proposal_id=prop.id,
                error_reason=f"Device '{dev.hostname}' not in AUTHORIZED_LAB_DEVICES.",
                triggered_by=triggered_by,
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            return rec

        # Approve under system policy identity (distinct from triggered_by) & execute
        RemediationEngine.approve_proposal(db, prop.id, approved_by=f"policy:{policy.policy_key}")
        exec_res = RemediationEngine.execute_remediation(db, prop.id, executed_by=f"policy:{policy.policy_key}", execution_mode=exec_mode)

        # Fresh recovery verification
        post_t = (
            db.query(DeviceTelemetry)
            .filter(DeviceTelemetry.device_id == dev.id)
            .order_by(DeviceTelemetry.timestamp.desc())
            .first()
        )
        post_fresh = TelemetryNormalizer.classify_freshness(post_t.timestamp if post_t else None, device_status=dev.status)
        verified = bool(exec_res.get("status") in {"RESOLVED", "VERIFIED", "SUCCESS"} and post_fresh == "FRESH")
        if verified:
            ctrl.consecutive_failures = 0
            final_status = "RECOVERY_VERIFIED"
        else:
            ctrl.consecutive_failures += 1
            if ctrl.consecutive_failures >= ctrl.max_consecutive_failures:
                ctrl.circuit_breaker_open = True
            final_status = "FAILED"

        rec = SelfHealingExecution(
            policy_key=policy_key,
            device_id=dev.id,
            environment=env,
            safety_level=policy.safety_level,
            status=final_status,
            twin_validation=twin_validation,
            recovery_evidence={"post_telemetry_freshness": post_fresh, "remediation_status": exec_res.get("status")},
            proposal_id=prop.id,
            triggered_by=triggered_by,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return rec
