from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models import (
    AIAnomalyFeedback,
    CampusService,
    ConfigDrift,
    ConfigSnapshot,
    Device,
    DeviceTelemetry,
    Diagnosis,
    Event,
    Incident,
    InterfaceTelemetry,
    NetworkInterface,
    NetworkLink,
    RemediationProposal,
    SecurityDetection,
)
from app.engines.blast_radius.blast_radius_engine import BlastRadiusEngine
from app.services.anomaly_detection import AnomalyDetectionService, compute_stats
from app.services.telemetry_normalizer import TelemetryNormalizer


class AINetworkIntelligenceEngine:
    """
    Milestone 14 Evidence-Based AI Network Intelligence Engine.
    All conclusions cite concrete database evidence IDs and preserve
    SIMULATION / LAB / PRODUCTION environment isolation.
    Never fabricates missing telemetry or overrides deterministic security controls.
    """

    MODEL_VERSION = "netguardian-ai-v1.0"
    ANOMALY_MODEL_VERSION = "stat-zscore-v1.0"

    @staticmethod
    def _collect_incident_evidence(db: Session, incident: Incident) -> Dict[str, Any]:
        related_events = (
            db.query(Event)
            .filter(
                (Event.correlation_id == incident.correlation_id)
                if incident.correlation_id
                else (Event.id == incident.root_event_id)
            )
            .order_by(Event.timestamp.asc())
            .limit(50)
            .all()
        )
        if not related_events and incident.source_device_id:
            related_events = (
                db.query(Event)
                .filter(Event.source_id == incident.source_device_id)
                .order_by(Event.timestamp.desc())
                .limit(20)
                .all()
            )

        dev_ids = set(incident.affected_device_ids or [])
        if incident.source_device_id:
            dev_ids.add(incident.source_device_id)
        for ev in related_events:
            if ev.device_id:
                dev_ids.add(ev.device_id)

        devices = db.query(Device).filter(Device.id.in_(list(dev_ids))).all() if dev_ids else []
        telemetry_rows = (
            db.query(DeviceTelemetry)
            .filter(DeviceTelemetry.device_id.in_(list(dev_ids)))
            .order_by(DeviceTelemetry.timestamp.desc())
            .limit(40)
            .all()
            if dev_ids
            else []
        )
        drifts = (
            db.query(ConfigDrift)
            .filter(ConfigDrift.device_id.in_(list(dev_ids)))
            .order_by(ConfigDrift.detected_at.desc())
            .limit(10)
            .all()
            if dev_ids
            else []
        )
        sec_dets = (
            db.query(SecurityDetection)
            .filter(SecurityDetection.source_device_id.in_(list(dev_ids)))
            .order_by(SecurityDetection.timestamp.desc())
            .limit(10)
            .all()
            if dev_ids
            else []
        )
        diagnoses = (
            db.query(Diagnosis)
            .filter(Diagnosis.incident_id == incident.id)
            .order_by(Diagnosis.created_at.desc())
            .limit(5)
            .all()
        )
        remediations = (
            db.query(RemediationProposal)
            .filter(RemediationProposal.incident_id == incident.id)
            .order_by(RemediationProposal.created_at.desc())
            .limit(10)
            .all()
        )
        links = (
            db.query(NetworkLink)
            .filter(
                NetworkLink.source_device_id.in_(list(dev_ids))
                | NetworkLink.target_device_id.in_(list(dev_ids))
            )
            .limit(30)
            .all()
            if dev_ids
            else []
        )
        return {
            "events": related_events,
            "devices": devices,
            "telemetry": telemetry_rows,
            "drifts": drifts,
            "security_detections": sec_dets,
            "diagnoses": diagnoses,
            "remediations": remediations,
            "links": links,
        }

    @staticmethod
    def analyze_incident(db: Session, incident_id: str) -> Optional[Dict[str, Any]]:
        incident = db.query(Incident).filter(Incident.id == incident_id).first()
        if not incident:
            return None

        ev_bundle = AINetworkIntelligenceEngine._collect_incident_evidence(db, incident)
        events: List[Event] = ev_bundle["events"]
        devices: List[Device] = ev_bundle["devices"]
        telemetry: List[DeviceTelemetry] = ev_bundle["telemetry"]
        drifts: List[ConfigDrift] = ev_bundle["drifts"]
        sec_dets: List[SecurityDetection] = ev_bundle["security_detections"]
        diagnoses: List[Diagnosis] = ev_bundle["diagnoses"]
        remediations: List[RemediationProposal] = ev_bundle["remediations"]
        links: List[NetworkLink] = ev_bundle["links"]

        evidence_ids: List[str] = [f"incident:{incident.id}"]
        supporting: List[Dict[str, Any]] = []
        contradicting: List[Dict[str, Any]] = []

        for e in events:
            eid = f"event:{e.id}"
            evidence_ids.append(eid)
            supporting.append({
                "evidence_id": eid,
                "classification": "CONFIRMED_OBSERVATION",
                "summary": f"[{e.severity.upper()}] {e.event_type} on {e.source_name}: {e.message}",
                "timestamp": e.timestamp.isoformat() if e.timestamp else None,
                "source": getattr(e, "source", None) or incident.source or "SIMULATION",
            })

        stale_count = 0
        for d in devices:
            latest_t = next((t for t in telemetry if t.device_id == d.id), None)
            freshness = TelemetryNormalizer.classify_freshness(
                latest_t.timestamp if latest_t else None, device_status=d.status
            )
            if freshness in {"STALE", "MISSING", "UNKNOWN"}:
                stale_count += 1
            if latest_t:
                tid = f"telemetry:{latest_t.id}"
                evidence_ids.append(tid)
                if latest_t.packet_loss_pct > 2.0 or latest_t.cpu_usage_pct > 85.0:
                    supporting.append({
                        "evidence_id": tid,
                        "classification": "CONFIRMED_OBSERVATION",
                        "summary": f"{d.hostname} CPU={latest_t.cpu_usage_pct}%, loss={latest_t.packet_loss_pct}% ({freshness})",
                        "source": latest_t.telemetry_source,
                    })
                else:
                    contradicting.append({
                        "evidence_id": tid,
                        "classification": "CONFIRMED_OBSERVATION",
                        "summary": f"{d.hostname} telemetry within normal bounds (CPU={latest_t.cpu_usage_pct}%, loss={latest_t.packet_loss_pct}%)",
                    })

        for dr in drifts:
            did = f"drift:{dr.id}"
            evidence_ids.append(did)
            supporting.append({
                "evidence_id": did,
                "classification": "CONFIRMED_OBSERVATION",
                "summary": f"Config drift ({dr.severity}) on device {dr.device_id}: {(dr.diff_text or '')[:120]}",
            })

        for sd in sec_dets:
            sid = f"security_detection:{sd.id}"
            evidence_ids.append(sid)
            supporting.append({
                "evidence_id": sid,
                "classification": "CONFIRMED_OBSERVATION",
                "summary": f"Security detection [{sd.severity}] {sd.detection_type} (rule {sd.rule_id})",
            })

        redundant_links = [l for l in links if l.is_redundant and l.status == "up"]
        if redundant_links:
            contradicting.append({
                "evidence_id": f"link:{redundant_links[0].id}",
                "classification": "CONFIRMED_OBSERVATION",
                "summary": f"{len(redundant_links)} redundant link(s) remain UP, mitigating full isolation.",
            })

        # Insufficient evidence check
        if not events and not telemetry and not diagnoses and not drifts and not sec_dets:
            return {
                "incident_id": incident.id,
                "incident_number": incident.incident_number,
                "status": "INSUFFICIENT_EVIDENCE",
                "environment": incident.source or "SIMULATION",
                "explanation": "Insufficient correlated events, telemetry, or RCA records to determine root cause.",
                "candidate_root_causes": [],
                "supporting_evidence": [],
                "contradicting_evidence": contradicting,
                "affected_devices": [d.hostname for d in devices],
                "affected_departments": sorted({d.department for d in devices if d.department}),
                "affected_services": incident.affected_services or [],
                "confidence_assessment": {"score": 0.0, "label": "INSUFFICIENT_EVIDENCE"},
                "recommended_investigation_steps": [
                    "Collect fresh device telemetry or run interface/VLAN verification.",
                    "Inspect device syslog and configuration snapshots.",
                ],
                "evidence_ids": evidence_ids,
                "model_version": AINetworkIntelligenceEngine.MODEL_VERSION,
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }

        # Historical incident comparison
        similar = AINetworkIntelligenceEngine.search_historical_incidents(
            db,
            query=incident.title.split(":")[0] if incident.title else None,
            device_id=incident.source_device_id,
            limit=5,
        )
        similar_filtered = [s for s in similar if s["incident_id"] != incident.id]

        # Candidate root causes
        candidates: List[Dict[str, Any]] = []
        for diag in diagnoses:
            evidence_ids.append(f"diagnosis:{diag.id}")
            raw_conf = float(diag.confidence_score or 0.5)
            calibrated = min(raw_conf, 0.75) if stale_count > 0 else raw_conf
            candidates.append({
                "hypothesis": diag.root_cause,
                "classification": "CANDIDATE_EXPLANATION" if diag.status != "CONFIRMED" else "CONFIRMED_OBSERVATION",
                "confidence": round(calibrated, 3),
                "explanation": diag.explanation,
                "supporting_evidence_ids": [f"diagnosis:{diag.id}"],
            })

        if not candidates and events:
            top_ev = events[0]
            candidates.append({
                "hypothesis": f"{top_ev.event_type} observed on {top_ev.source_name}",
                "classification": "CANDIDATE_EXPLANATION",
                "confidence": 0.55 if stale_count == 0 else 0.4,
                "explanation": top_ev.message,
                "supporting_evidence_ids": [f"event:{top_ev.id}"],
            })

        # Blast radius & affected services
        blast = {}
        if devices:
            blast = BlastRadiusEngine.calculate_blast_radius(db, "device", devices[0].hostname)

        affected_depts = sorted({d.department for d in devices if d.department})
        affected_services = list(incident.affected_services or [])
        if not affected_services and affected_depts:
            svcs = db.query(CampusService).filter(CampusService.department_scope.in_(affected_depts + ["All"])).all()
            affected_services = [s.name for s in svcs[:5]]

        top_conf = candidates[0]["confidence"] if candidates else 0.35
        steps = [
            f"Verify operational state and logs on {', '.join(d.hostname for d in devices[:3]) or 'target device'}.",
            "Check recent configuration drift and trunk/VLAN consistency.",
        ]
        if similar_filtered:
            steps.append(f"Review {len(similar_filtered)} similar historical incident(s) for proven recovery steps.")
        if stale_count > 0:
            steps.append(f"Warning: {stale_count} affected device(s) have STALE/MISSING telemetry; poll fresh metrics before acting.")

        return {
            "incident_id": incident.id,
            "incident_number": incident.incident_number,
            "status": "ANALYZED",
            "environment": incident.source or "SIMULATION",
            "explanation": candidates[0]["explanation"] if candidates else incident.description,
            "candidate_root_causes": candidates,
            "supporting_evidence": supporting,
            "contradicting_evidence": contradicting,
            "affected_devices": [d.hostname for d in devices],
            "affected_departments": affected_depts,
            "affected_services": affected_services,
            "blast_radius_summary": blast.get("summary") if isinstance(blast, dict) else None,
            "similar_historical_incidents": similar_filtered,
            "existing_remediations": [
                {"id": r.id, "operation": r.operation, "status": r.status, "execution_mode": r.execution_mode}
                for r in remediations
            ],
            "confidence_assessment": {
                "score": round(top_conf, 3),
                "label": "HIGH" if top_conf >= 0.8 else "MEDIUM" if top_conf >= 0.5 else "LOW",
                "stale_telemetry_devices": stale_count,
            },
            "recommended_investigation_steps": steps,
            "evidence_ids": sorted(set(evidence_ids)),
            "model_version": AINetworkIntelligenceEngine.MODEL_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def analyze_anomalies(db: Session, hours: int = 24, limit: int = 30) -> Dict[str, Any]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, min(hours, 168)))
        devices = db.query(Device).filter(Device.asset_category == "infrastructure").limit(30).all()
        feedback_rows = db.query(AIAnomalyFeedback).all()
        fp_counts: Dict[str, int] = {}
        for fb in feedback_rows:
            if fb.is_false_positive:
                key = f"{fb.entity_id}:{fb.metric_name}"
                fp_counts[key] = fp_counts.get(key, 0) + 1

        anomalies: List[Dict[str, Any]] = []
        for dev in devices:
            rows = (
                db.query(DeviceTelemetry)
                .filter(DeviceTelemetry.device_id == dev.id, DeviceTelemetry.timestamp >= cutoff)
                .order_by(DeviceTelemetry.timestamp.asc())
                .all()
            )
            if len(rows) < AnomalyDetectionService.MIN_SAMPLES:
                continue
            ts_list = [r.timestamp for r in rows]
            for metric_name, attr, anom_type, warn, crit in [
                ("cpu_usage_pct", "cpu_usage_pct", "CPU_SPIKE", 80.0, 92.0),
                ("memory_usage_pct", "memory_usage_pct", "MEMORY_PRESSURE", 82.0, 94.0),
                ("packet_loss_pct", "packet_loss_pct", "PACKET_LOSS", 2.0, 5.0),
            ]:
                vals = [float(getattr(r, attr) or 0.0) for r in rows]
                res = AnomalyDetectionService.evaluate_metric_series(
                    entity_type="device",
                    entity_id=dev.id,
                    entity_name=dev.hostname,
                    metric_name=metric_name,
                    anomaly_type=anom_type,
                    values=vals,
                    timestamps=ts_list,
                    hard_warning=warn,
                    hard_critical=crit,
                    analysis_period_hours=hours,
                )
                if res:
                    stats = compute_stats(vals)
                    fp = fp_counts.get(f"{dev.id}:{metric_name}", 0)
                    anomalies.append({
                        **res,
                        "anomaly_score": round(min(1.0, abs(res.get("z_score", 0.0)) / 4.0 + (0.3 if res.get("severity") == "CRITICAL" else 0.15)), 3),
                        "baseline_comparison": stats,
                        "evidence_window": f"last_{hours}h ({len(rows)} samples)",
                        "confidence": round(max(0.2, 0.85 - 0.1 * fp), 2),
                        "false_positive_reports": fp,
                        "model_version": AINetworkIntelligenceEngine.ANOMALY_MODEL_VERSION,
                        "telemetry_source": rows[-1].telemetry_source,
                    })

        return {
            "status": "OK" if anomalies or len(devices) > 0 else "INSUFFICIENT_DATA",
            "analysis_window_hours": hours,
            "model_version": AINetworkIntelligenceEngine.ANOMALY_MODEL_VERSION,
            "count": len(anomalies[:limit]),
            "anomalies": anomalies[:limit],
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def submit_anomaly_feedback(
        db: Session,
        entity_type: str,
        entity_id: str,
        metric_name: str,
        anomaly_type: str,
        is_false_positive: bool,
        notes: Optional[str],
        submitted_by: str,
    ) -> AIAnomalyFeedback:
        fb = AIAnomalyFeedback(
            entity_type=entity_type,
            entity_id=entity_id,
            metric_name=metric_name,
            anomaly_type=anomaly_type,
            is_false_positive=is_false_positive,
            notes=notes,
            model_version=AINetworkIntelligenceEngine.ANOMALY_MODEL_VERSION,
            submitted_by=submitted_by,
        )
        db.add(fb)
        db.commit()
        db.refresh(fb)
        return fb

    @staticmethod
    def search_historical_incidents(
        db: Session,
        query: Optional[str] = None,
        department: Optional[str] = None,
        device_id: Optional[str] = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        q = db.query(Incident)
        if query:
            term = f"%{query.strip()}%"
            q = q.filter(Incident.title.ilike(term) | Incident.description.ilike(term))
        if device_id:
            q = q.filter(Incident.source_device_id == device_id)
        rows = q.order_by(Incident.created_at.desc()).limit(min(max(limit, 1), 100)).all()

        results: List[Dict[str, Any]] = []
        for inc in rows:
            if department:
                depts = {
                    d.department
                    for d in db.query(Device).filter(Device.id.in_(inc.affected_device_ids or [])).all()
                    if d.department
                }
                if department.upper() not in {x.upper() for x in depts}:
                    continue
            rems = db.query(RemediationProposal).filter(RemediationProposal.incident_id == inc.id).all()
            results.append({
                "incident_id": inc.id,
                "incident_number": inc.incident_number,
                "title": inc.title,
                "severity": inc.severity,
                "status": inc.status,
                "lifecycle_state": inc.lifecycle_state,
                "source": inc.source or "SIMULATION",
                "created_at": inc.created_at.isoformat() if inc.created_at else None,
                "resolved_at": inc.resolved_at.isoformat() if inc.resolved_at else None,
                "remediation_outcomes": [
                    {"id": r.id, "operation": r.operation, "status": r.status} for r in rems
                ],
            })
        return results
