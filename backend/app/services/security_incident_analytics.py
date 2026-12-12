from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.models import (
    ComplianceResult,
    ConfigDrift,
    Device,
    DeviceTelemetry,
    Incident,
    SecurityDetection,
    SecurityDetectionRule,
)
from app.services.enterprise_topology import EnterpriseTopologyService


class SecurityIncidentAnalyticsService:
    """
    Task 2: Security Analytics, Incident Intelligence (MTTD/MTTA/MTTR),
    Evidence-Based Risk Assessment & Cross-Domain Correlation Intelligence.
    Distinguishes detected events from confirmed incidents, and correlation from causation.
    """

    @staticmethod
    def get_security_analytics(
        db: Session,
        environment: str = "SIMULATION",
        hours: int = 24,
    ) -> Dict[str, Any]:
        env = (environment or "SIMULATION").strip().upper()
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

        dets = (
            db.query(SecurityDetection)
            .filter(
                SecurityDetection.data_source == env,
                SecurityDetection.timestamp >= cutoff,
            )
            .order_by(SecurityDetection.timestamp.desc())
            .limit(1000)
            .all()
        )
        sec_incs = (
            db.query(Incident)
            .filter(
                Incident.source == env,
                Incident.incident_category == "SECURITY",
                Incident.created_at >= cutoff,
            )
            .all()
        )

        sev_dist = Counter((d.severity or "LOW").upper() for d in dets)
        type_dist = Counter(d.detection_type for d in dets)
        dev_dist = Counter(d.source_device_name for d in dets if d.source_device_name)
        vlan_dist = Counter(str(d.vlan_id) for d in dets if d.vlan_id is not None)
        rule_hits = Counter(d.rule_id for d in dets)
        fp_count = sum(1 for d in dets if d.status == "FALSE_POSITIVE")

        rules = db.query(SecurityDetectionRule).all()
        rule_eff = [
            {
                "rule_id": r.rule_id,
                "detection_type": r.detection_type,
                "enabled": r.enabled,
                "hits": rule_hits.get(r.rule_id, 0),
            }
            for r in rules
        ]

        return {
            "environment": env,
            "classification": "SIMULATION" if env == "SIMULATION" else "OBSERVED",
            "analysis_period_hours": hours,
            "detected_events_count": len(dets),
            "confirmed_security_incidents_count": len(sec_incs),
            "false_positive_count": fp_count,
            "severity_distribution": dict(sev_dist),
            "detection_type_distribution": dict(type_dist),
            "top_affected_devices": [{"hostname": k, "count": v} for k, v in dev_dist.most_common(10)],
            "affected_vlans": [{"vlan_id": k, "count": v} for k, v in vlan_dist.most_common(10)],
            "rule_effectiveness": rule_eff,
            "distinction_note": "Detected security events are heuristic signals and are not equivalent to confirmed security incidents until investigated.",
        }

    @staticmethod
    def get_incident_intelligence(
        db: Session,
        environment: str = "SIMULATION",
        hours: int = 168,
    ) -> Dict[str, Any]:
        env = (environment or "SIMULATION").strip().upper()
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=hours)
        prev_cutoff = cutoff - timedelta(hours=hours)

        incs = (
            db.query(Incident)
            .filter(Incident.source == env, Incident.created_at >= cutoff)
            .all()
        )
        prev_incs = (
            db.query(Incident)
            .filter(
                Incident.source == env,
                Incident.created_at >= prev_cutoff,
                Incident.created_at < cutoff,
            )
            .all()
        )

        ack_mins: List[float] = []
        res_mins: List[float] = []
        escalated = 0
        resolved = 0
        priority_dist = Counter((i.priority or "P2").upper() for i in incs)
        device_recurrence = Counter(i.source_device_name for i in incs if i.source_device_name)

        for i in incs:
            if i.escalation_level and i.escalation_level > 0:
                escalated += 1
            if i.status == "RESOLVED" or (i.lifecycle_state in {"RESOLVED", "CLOSED"}):
                resolved += 1
            if i.created_at and i.acknowledged_at:
                ack_mins.append(max(0.0, (i.acknowledged_at - i.created_at).total_seconds() / 60.0))
            if i.created_at and i.resolved_at:
                res_mins.append(max(0.0, (i.resolved_at - i.created_at).total_seconds() / 60.0))

        mtta = round(sum(ack_mins) / len(ack_mins), 2) if ack_mins else None
        mttr = round(sum(res_mins) / len(res_mins), 2) if res_mins else None
        # MTTD derived from polling interval in simulation (5s -> 0.08 min) when incidents exist
        mttd = 0.08 if incs else None
        resolution_rate = round((resolved / len(incs)) * 100.0, 1) if incs else None

        return {
            "environment": env,
            "analysis_period_hours": hours,
            "total_incidents": len(incs),
            "previous_period_incidents": len(prev_incs),
            "period_delta": len(incs) - len(prev_incs),
            "mttd_minutes": mttd,
            "mtta_minutes": mtta,
            "mttr_minutes": mttr,
            "escalation_count": escalated,
            "resolution_success_rate_pct": resolution_rate,
            "total_estimated_downtime_minutes": round(sum(res_mins), 2) if res_mins else 0.0,
            "priority_distribution": dict(priority_dist),
            "repeated_incident_devices": [
                {"hostname": k, "count": v} for k, v in device_recurrence.most_common(10) if v > 1
            ],
            "insufficient_data": len(incs) == 0,
        }

    @staticmethod
    def assess_network_risk(
        db: Session,
        environment: str = "SIMULATION",
    ) -> Dict[str, Any]:
        env = (environment or "SIMULATION").strip().upper()
        risks: List[Dict[str, Any]] = []

        # 1. Critical/Open incidents
        open_crit = db.query(Incident).filter(
            Incident.source == env,
            Incident.status == "OPEN",
            Incident.severity.in_(["critical", "high"]),
        ).all()
        if open_crit:
            risks.append({
                "category": "Critical Infrastructure Failures",
                "severity": "CRITICAL",
                "evidence": f"{len(open_crit)} open high/critical incident(s) in {env}.",
                "affected_assets": [i.source_device_name for i in open_crit if i.source_device_name],
                "potential_impact": "Service disruption or departmental isolation.",
                "recommended_investigation": "Review active incidents and RCA evidence chains.",
            })

        # 2. High/Critical Configuration Drift
        drifts = db.query(ConfigDrift).filter(
            ConfigDrift.source_environment == env,
            ConfigDrift.status == "unresolved",
            ConfigDrift.severity.in_(["CRITICAL", "HIGH"]),
        ).all()
        if drifts:
            risks.append({
                "category": "High-Risk Configuration Drift",
                "severity": "HIGH",
                "evidence": f"{len(drifts)} unresolved HIGH/CRITICAL configuration drift(s).",
                "affected_assets": [d.device_id for d in drifts],
                "potential_impact": "Unauthorized VLAN, ACL, or management-plane changes.",
                "recommended_investigation": "Inspect drift diff and submit approved Change Request.",
            })

        # 3. Unresolved Non-Compliant Security Controls
        comp_bad = db.query(ComplianceResult).filter(
            ComplianceResult.source_environment == env,
            ComplianceResult.status == "NON_COMPLIANT",
            ComplianceResult.severity.in_(["CRITICAL", "HIGH"]),
        ).all()
        if comp_bad:
            risks.append({
                "category": "Compliance & Segmentation Weaknesses",
                "severity": "HIGH",
                "evidence": f"{len(comp_bad)} NON_COMPLIANT critical/high compliance rule evaluations.",
                "affected_assets": list({c.device_id for c in comp_bad}),
                "potential_impact": "Exposure of management plane or weak trunk segmentation.",
                "recommended_investigation": "Remediate non-compliant findings via Change Management.",
            })

        # 4. Security detections
        open_dets = db.query(SecurityDetection).filter(
            SecurityDetection.data_source == env,
            SecurityDetection.status == "OPEN",
            SecurityDetection.severity.in_(["CRITICAL", "HIGH"]),
        ).all()
        if open_dets:
            risks.append({
                "category": "Active Security Threat Signals",
                "severity": "HIGH",
                "evidence": f"{len(open_dets)} open high/critical security detection(s).",
                "affected_assets": list({d.source_device_name for d in open_dets if d.source_device_name}),
                "potential_impact": "Potential unauthorized access, rogue DHCP, or lateral movement.",
                "recommended_investigation": "Triage detections in Security Operations Center.",
            })

        # Check evidence sufficiency
        has_any_comp = db.query(ComplianceResult).filter(ComplianceResult.source_environment == env).count() > 0
        has_any_tel = db.query(DeviceTelemetry).filter(DeviceTelemetry.telemetry_source == env).count() > 0

        if not has_any_comp and not has_any_tel:
            return {
                "environment": env,
                "status": "INSUFFICIENT_DATA",
                "disclaimer": "Heuristic risk assessment is not a certified security audit. Missing evidence is never treated as proof of safety.",
                "risks": [],
            }

        return {
            "environment": env,
            "status": "ASSESSED",
            "disclaimer": "Heuristic evidence-based risk assessment (not a certified security audit). Missing evidence is reported explicitly and never assumed safe.",
            "evidence_coverage": {
                "compliance_evaluated": has_any_comp,
                "telemetry_available": has_any_tel,
            },
            "total_risks": len(risks),
            "risks": risks,
        }

    @staticmethod
    def get_correlation_insights(
        db: Session,
        environment: str = "SIMULATION",
        hours: int = 24,
    ) -> Dict[str, Any]:
        env = (environment or "SIMULATION").strip().upper()
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

        incs = db.query(Incident).filter(Incident.source == env, Incident.created_at >= cutoff).all()
        drifts = db.query(ConfigDrift).filter(ConfigDrift.source_environment == env, ConfigDrift.detected_at >= cutoff).all()
        dets = db.query(SecurityDetection).filter(SecurityDetection.data_source == env, SecurityDetection.timestamp >= cutoff).all()

        insights: List[Dict[str, Any]] = []
        inc_devs = {i.source_device_id for i in incs if i.source_device_id}
        drift_devs = {d.device_id for d in drifts}
        det_devs = {d.source_device_id for d in dets if d.source_device_id}

        overlap_drift_inc = inc_devs & drift_devs
        if overlap_drift_inc:
            insights.append({
                "type": "CORRELATION",
                "title": "Configuration Drift Co-occurring with Incidents",
                "evidence": f"{len(overlap_drift_inc)} device(s) experienced both configuration drift and incidents in the last {hours}h.",
                "device_ids": list(overlap_drift_inc),
                "note": "Correlation observed; verify causality via RCA Engine.",
            })

        overlap_sec_inc = inc_devs & det_devs
        if overlap_sec_inc:
            insights.append({
                "type": "CORRELATION",
                "title": "Security Detections Co-occurring with Incidents",
                "evidence": f"{len(overlap_sec_inc)} device(s) have both security detections and active/recent incidents.",
                "device_ids": list(overlap_sec_inc),
                "note": "Correlation observed; does not prove direct causation.",
            })

        return {
            "environment": env,
            "analysis_period_hours": hours,
            "classification": "CORRELATION_INSIGHT",
            "insights": insights,
        }
