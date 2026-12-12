import csv
import io
import json
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    CampusService,
    ChangeRequest,
    ComplianceResult,
    ConfigDrift,
    Device,
    GeneratedReport,
    Incident,
    ScheduledReport,
    SecurityDetection,
    VLAN,
)
from app.services.performance_analytics import PerformanceAnalyticsService
from app.services.security_incident_analytics import SecurityIncidentAnalyticsService
from app.services.service_intelligence import ServiceIntelligenceEngine

REPORT_CATALOG = [
    {"type": "network_health", "title": "Network Health Report", "description": "Overall device health, availability, and active incident summary."},
    {"type": "network_performance", "title": "Network Performance Report", "description": "CPU, memory, latency, jitter, packet loss, and bottleneck analysis."},
    {"type": "security_intelligence", "title": "Security Intelligence Report", "description": "Security detections, severity breakdown, and heuristic risk assessment."},
    {"type": "incident_management", "title": "Incident Management Report", "description": "MTTD, MTTA, MTTR, escalations, and incident queue details."},
    {"type": "sla", "title": "SLA Report", "description": "Campus service availability vs SLA targets and downtime."},
    {"type": "capacity_planning", "title": "Capacity Planning Report", "description": "Statistical utilization growth and threshold-crossing forecasts."},
    {"type": "configuration_compliance", "title": "Configuration Compliance Report", "description": "Rule compliance scores, critical findings, and drift history."},
    {"type": "change_management", "title": "Change Management Report", "description": "Change requests, approvals, pre/postchecks, and rollbacks."},
    {"type": "infrastructure_inventory", "title": "Infrastructure Inventory Report", "description": "Device inventory, management IPs, and departmental VLANs."},
    {"type": "executive_summary", "title": "Executive Summary Report", "description": "Management KPIs across health, SLA, security, compliance, and changes."},
]

VALID_REPORT_TYPES = {r["type"] for r in REPORT_CATALOG}
VALID_EXPORT_FORMATS = {"PDF", "CSV", "JSON", "XLSX"}


def _xml_escape(val: str) -> str:
    return (
        str(val)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def build_xlsx_bytes(title: str, columns: List[str], rows: List[Dict[str, Any]]) -> bytes:
    """Build a valid minimal OOXML .xlsx workbook using Python stdlib zipfile (no extra deps)."""
    buf = io.BytesIO()
    sheet_rows = [columns] + [[row.get(c, "") for c in columns] for row in rows[:2000]]

    row_xml_parts: List[str] = []
    for r_idx, r_vals in enumerate(sheet_rows, start=1):
        cells = []
        for c_idx, val in enumerate(r_vals, start=1):
            col_letter = chr(64 + c_idx) if c_idx <= 26 else f"A{chr(64 + c_idx - 26)}"
            ref = f"{col_letter}{r_idx}"
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                cells.append(f'<c r="{ref}"><v>{val}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{_xml_escape(val)}</t></is></c>')
        row_xml_parts.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        "</worksheet>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{_xml_escape(title[:28])}" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buf.getvalue()


def build_executive_pdf(report_payload: Dict[str, Any]) -> bytes:
    """Generate a structured multi-section PDF 1.4 report with cover metadata, summary, findings, and limitations."""
    lines: List[str] = [
        "NETGUARDIAN - SATURNX ACADEMY ENTERPRISE REPORT",
        "=" * 62,
        f"Title: {report_payload['title']}",
        f"Report ID: {report_payload['report_number']}",
        f"Environment: {report_payload['environment']} (STRICT SOURCE ISOLATION)",
        f"Generated At: {report_payload['generated_at']}",
        f"Period: {report_payload['period_start']} to {report_payload['period_end']}",
        "-" * 62,
        "EXECUTIVE SUMMARY:",
    ]
    for k, v in (report_payload.get("summary") or {}).items():
        lines.append(f"  * {k}: {v}")

    lines.append("-" * 62)
    lines.append(f"DATA TABLE ({len(report_payload.get('rows', []))} rows):")
    cols = report_payload.get("columns", [])
    if cols:
        lines.append("  " + " | ".join(cols[:5]))
    for r in (report_payload.get("rows") or [])[:16]:
        lines.append("  " + " | ".join(str(r.get(c, ""))[:18] for c in cols[:5]))

    lines.extend([
        "-" * 62,
        "METHODOLOGY & DATA LIMITATIONS:",
        f"  Data Sources: {', '.join(report_payload.get('data_sources', []))}",
        "  Note: Simulated data is strictly labeled and never mixed with production.",
    ])

    text_cmds = ["BT", "/F1 9 Tf", "40 760 Td", "12 TL"]
    for idx, ln in enumerate(lines[:54]):
        esc = ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")[:95]
        text_cmds.append(f"({esc}) Tj" if idx == 0 else f"T* ({esc}) Tj")
    text_cmds.append("ET")
    stream = "\n".join(text_cmds).encode("latin-1", errors="replace")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1") + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for o in objs:
        offsets.append(len(pdf))
        pdf.extend(o)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    pdf.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))
    return bytes(pdf)


class ExecutiveReportingService:
    """Task 3: Executive Dashboard, 10-Report Generator, Integrity Metadata & Scheduled Reports."""

    @staticmethod
    def get_executive_dashboard(db: Session, environment: str = "SIMULATION") -> Dict[str, Any]:
        env = (environment or "SIMULATION").strip().upper()
        devs = db.query(Device).filter(Device.environment == env).all()
        total_devs = len(devs)
        online_devs = sum(1 for d in devs if d.status != "offline")
        avail_pct = round((online_devs / total_devs) * 100.0, 2) if total_devs else None

        active_crit_incs = db.query(Incident).filter(
            Incident.source == env,
            Incident.status == "OPEN",
            Incident.severity.in_(["critical", "high"]),
        ).count()

        comp_rows = db.query(ComplianceResult).filter(ComplianceResult.source_environment == env).all()
        assessed = [r for r in comp_rows if r.status in {"COMPLIANT", "NON_COMPLIANT", "WARNING"}]
        comp_score = round((sum(1 for r in assessed if r.status == "COMPLIANT") / len(assessed)) * 100.0, 1) if assessed else None

        changes = db.query(ChangeRequest).filter(ChangeRequest.target_environment == env).all()
        open_dets = db.query(SecurityDetection).filter(SecurityDetection.data_source == env, SecurityDetection.status == "OPEN").count()

        perf = PerformanceAnalyticsService.get_historical_performance(db, environment=env, hours=24)

        return {
            "environment": env,
            "data_classification": "SIMULATION" if env == "SIMULATION" else env,
            "kpis": {
                "total_devices": total_devs,
                "online_devices": online_devs,
                "infrastructure_availability_pct": avail_pct,
                "active_critical_high_incidents": active_crit_incs,
                "open_security_detections": open_dets,
                "compliance_score_pct": comp_score,
                "total_change_requests": len(changes),
                "completed_changes": sum(1 for c in changes if c.state == "COMPLETED"),
                "avg_cpu_pct": perf.get("metrics", {}).get("cpu_usage_pct", {}).get("avg") if perf.get("status") == "OK" else None,
            },
        }

    @staticmethod
    def build_report(
        db: Session,
        report_type: str,
        environment: str = "SIMULATION",
        hours: int = 24,
        actor: str = "system",
        export_format: str = "JSON",
        scheduled_report_id: Optional[str] = None,
        persist_record: bool = True,
    ) -> Dict[str, Any]:
        rtype = report_type.strip().lower()
        if rtype not in VALID_REPORT_TYPES:
            raise ValueError(f"Unsupported report_type '{report_type}'.")

        fmt = export_format.strip().upper()
        if fmt not in VALID_EXPORT_FORMATS:
            raise ValueError(f"Unsupported export_format '{export_format}'.")

        env = (environment or "SIMULATION").strip().upper()
        now = datetime.now(timezone.utc)
        start = now - timedelta(hours=hours)
        report_number = f"RPT-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

        columns: List[str] = []
        rows: List[Dict[str, Any]] = []
        summary: Dict[str, Any] = {}
        data_sources = [f"Device({env})", f"Telemetry({env})"]
        included_metrics: List[str] = []
        excluded_data: List[str] = []

        if rtype == "network_health":
            devs = db.query(Device).filter(Device.environment == env).limit(500).all()
            columns = ["hostname", "device_type", "management_ip", "status", "cpu_percent", "memory_percent"]
            rows = [{"hostname": d.hostname, "device_type": d.device_type, "management_ip": d.management_ip, "status": d.status, "cpu_percent": d.cpu_percent, "memory_percent": d.memory_percent} for d in devs]
            summary = {"total_devices": len(devs), "online": sum(1 for d in devs if d.status != "offline")}
            included_metrics = ["status", "cpu_percent", "memory_percent"]

        elif rtype == "network_performance":
            perf = PerformanceAnalyticsService.get_historical_performance(db, environment=env, hours=hours)
            bn = PerformanceAnalyticsService.detect_bottlenecks(db, environment=env, hours=hours)
            columns = ["type", "severity", "asset_name", "evidence", "classification"]
            rows = bn["bottlenecks"]
            summary = {"sample_count": perf.get("sample_count", 0), "bottleneck_count": bn["total_count"], "trend": perf.get("utilization_trend", "UNKNOWN")}
            included_metrics = ["cpu_usage_pct", "memory_usage_pct", "latency_ms", "packet_loss_pct"]

        elif rtype == "security_intelligence":
            sec = SecurityIncidentAnalyticsService.get_security_analytics(db, environment=env, hours=hours)
            risk = SecurityIncidentAnalyticsService.assess_network_risk(db, environment=env)
            columns = ["category", "severity", "evidence", "potential_impact"]
            rows = risk.get("risks", [])
            summary = {"detected_events": sec["detected_events_count"], "confirmed_incidents": sec["confirmed_security_incidents_count"], "risk_count": risk.get("total_risks", 0)}
            data_sources.append(f"SecurityDetection({env})")
            included_metrics = ["detected_events_count", "confirmed_security_incidents_count", "risk_items"]

        elif rtype == "incident_management":
            intel = SecurityIncidentAnalyticsService.get_incident_intelligence(db, environment=env, hours=hours)
            incs = db.query(Incident).filter(Incident.source == env, Incident.created_at >= start).limit(300).all()
            columns = ["incident_number", "title", "severity", "priority", "lifecycle_state", "assigned_to"]
            rows = [{"incident_number": i.incident_number, "title": i.title, "severity": i.severity, "priority": i.priority, "lifecycle_state": i.lifecycle_state, "assigned_to": i.assigned_to or "Unassigned"} for i in incs]
            summary = {"total_incidents": intel["total_incidents"], "mtta_minutes": intel["mtta_minutes"], "mttr_minutes": intel["mttr_minutes"]}
            data_sources.append(f"Incident({env})")
            included_metrics = ["mttd", "mtta", "mttr", "resolution_rate"]

        elif rtype == "sla":
            services = db.query(CampusService).all()
            if not services:
                ServiceIntelligenceEngine.seed_campus_services(db)
                services = db.query(CampusService).all()
            slas = [ServiceIntelligenceEngine.calculate_service_sla(db, s, window_hours=hours) for s in services]
            columns = ["name", "current_status", "sla_target_pct", "availability_pct", "sla_compliant"]
            rows = [{k: s[k] for k in columns} for s in slas]
            summary = {"services_count": len(slas), "compliant_count": sum(1 for s in slas if s["sla_compliant"])}
            included_metrics = ["availability_pct", "sla_compliant"]

        elif rtype == "capacity_planning":
            cap = PerformanceAnalyticsService.get_capacity_planning(db, environment=env, hours=hours)
            columns = ["entity_name", "metric_name", "status", "current_value", "predicted_value", "confidence"]
            rows = [{k: item.get(k) for k in columns} for item in cap["items"]]
            summary = {"forecast_items": len(rows), "horizon_minutes": cap["forecast_horizon_minutes"]}
            included_metrics = ["predicted_value", "confidence", "minutes_to_threshold"]

        elif rtype == "configuration_compliance":
            comp = db.query(ComplianceResult).filter(ComplianceResult.source_environment == env).limit(500).all()
            columns = ["rule_id", "category", "device_id", "status", "severity", "evidence"]
            rows = [{"rule_id": c.rule_id, "category": c.category, "device_id": c.device_id, "status": c.status, "severity": c.severity, "evidence": c.evidence} for c in comp]
            summary = {"total_evaluations": len(comp), "non_compliant": sum(1 for c in comp if c.status == "NON_COMPLIANT")}
            data_sources.append(f"ComplianceResult({env})")
            included_metrics = ["compliance_score", "non_compliant_count"]

        elif rtype == "change_management":
            chgs = db.query(ChangeRequest).filter(ChangeRequest.target_environment == env).limit(300).all()
            columns = ["change_number", "title", "operation", "state", "requested_by", "approved_by"]
            rows = [{"change_number": c.change_number, "title": c.title, "operation": c.operation, "state": c.state, "requested_by": c.requested_by, "approved_by": c.approved_by or "Pending"} for c in chgs]
            summary = {"total_changes": len(chgs), "completed": sum(1 for c in chgs if c.state == "COMPLETED")}
            data_sources.append(f"ChangeRequest({env})")
            included_metrics = ["total_changes", "completed_changes"]

        elif rtype == "infrastructure_inventory":
            devs = db.query(Device).filter(Device.environment == env).limit(500).all()
            columns = ["hostname", "device_type", "management_ip", "vlan_id", "department", "status"]
            rows = [{"hostname": d.hostname, "device_type": d.device_type, "management_ip": d.management_ip, "vlan_id": d.vlan_id, "department": d.department or "", "status": d.status} for d in devs]
            summary = {"total_devices": len(devs)}
            included_metrics = ["device_inventory"]

        elif rtype == "executive_summary":
            dash = ExecutiveReportingService.get_executive_dashboard(db, environment=env)
            kpis = dash["kpis"]
            columns = ["metric", "value"]
            rows = [{"metric": k, "value": v} for k, v in kpis.items()]
            summary = kpis
            included_metrics = list(kpis.keys())

        if not rows:
            excluded_data.append(f"No records found in {env} for period.")

        title = next(r["title"] for r in REPORT_CATALOG if r["type"] == rtype)
        payload = {
            "report_number": report_number,
            "report_type": rtype,
            "title": f"{title} ({env})",
            "export_format": fmt,
            "environment": env,
            "period_start": start.isoformat(),
            "period_end": now.isoformat(),
            "generated_at": now.isoformat(),
            "data_sources": data_sources,
            "included_metrics": included_metrics,
            "excluded_data": excluded_data,
            "generation_status": "SUCCESS",
            "summary": summary,
            "columns": columns,
            "rows": rows,
        }

        if persist_record:
            rec = GeneratedReport(
                report_number=report_number,
                scheduled_report_id=scheduled_report_id,
                report_type=rtype,
                title=payload["title"],
                export_format=fmt,
                environment=env,
                period_start=start,
                period_end=now,
                data_sources=data_sources,
                included_metrics=included_metrics,
                excluded_data=excluded_data,
                generation_status="SUCCESS",
                row_count=len(rows),
                generated_by=actor,
            )
            db.add(rec)
            db.add(AuditLog(
                username=actor,
                action="REPORT_GENERATED",
                resource_type="REPORT",
                resource_id=report_number,
                details={"report_type": rtype, "format": fmt, "environment": env, "rows": len(rows)},
                status="SUCCESS",
            ))
            db.commit()

        return payload

    @staticmethod
    def render_export_bytes(payload: Dict[str, Any]) -> tuple[bytes, str, str]:
        fmt = payload["export_format"]
        rnum = payload["report_number"]
        if fmt == "PDF":
            return build_executive_pdf(payload), "application/pdf", f"{rnum}.pdf"
        if fmt == "XLSX":
            return build_xlsx_bytes(payload["title"], payload["columns"], payload["rows"]), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{rnum}.xlsx"
        if fmt == "CSV":
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=payload["columns"] or ["metric", "value"])
            writer.writeheader()
            for r in payload["rows"]:
                writer.writerow({c: r.get(c, "") for c in (payload["columns"] or ["metric", "value"])})
            return buf.getvalue().encode("utf-8"), "text/csv", f"{rnum}.csv"
        return json.dumps(payload, indent=2).encode("utf-8"), "application/json", f"{rnum}.json"

    @staticmethod
    def create_schedule(
        db: Session,
        name: str,
        report_type: str,
        export_format: str,
        schedule_frequency: str,
        interval_hours: int,
        environment: str,
        actor: str,
        max_retries: int = 3,
        retention_days: int = 30,
    ) -> ScheduledReport:
        if report_type not in VALID_REPORT_TYPES:
            raise ValueError(f"Unsupported report_type '{report_type}'.")
        if export_format.upper() not in VALID_EXPORT_FORMATS:
            raise ValueError(f"Unsupported export_format '{export_format}'.")

        now = datetime.now(timezone.utc)
        freq = schedule_frequency.upper()
        hrs = 24 if freq == "DAILY" else 168 if freq == "WEEKLY" else 720 if freq == "MONTHLY" else max(1, interval_hours)

        sched = ScheduledReport(
            name=name.strip()[:120],
            report_type=report_type,
            export_format=export_format.upper(),
            schedule_frequency=freq,
            interval_hours=hrs,
            environment=environment.upper(),
            created_by=actor,
            is_active=True,
            max_retries=max_retries,
            retention_days=retention_days,
            next_run_at=now + timedelta(hours=hrs),
        )
        db.add(sched)
        db.add(AuditLog(
            username=actor,
            action="REPORT_SCHEDULE_CREATED",
            resource_type="SCHEDULED_REPORT",
            resource_id=sched.name,
            details={"report_type": report_type, "frequency": freq, "environment": sched.environment},
            status="SUCCESS",
        ))
        db.commit()
        db.refresh(sched)
        return sched

    @staticmethod
    def execute_schedule(db: Session, schedule: ScheduledReport, actor: str = "scheduler") -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        try:
            payload = ExecutiveReportingService.build_report(
                db=db,
                report_type=schedule.report_type,
                environment=schedule.environment,
                hours=schedule.interval_hours,
                actor=actor,
                export_format=schedule.export_format,
                scheduled_report_id=schedule.id,
                persist_record=True,
            )
            schedule.last_run_at = now
            schedule.next_run_at = now + timedelta(hours=schedule.interval_hours)
            schedule.last_status = "SUCCESS"
            schedule.retry_count = 0
            schedule.last_error = None
            db.commit()
            return {"status": "SUCCESS", "report_number": payload["report_number"]}
        except Exception as exc:
            schedule.retry_count = (schedule.retry_count or 0) + 1
            schedule.last_run_at = now
            schedule.last_status = "FAILED"
            schedule.last_error = str(exc)[:250]
            if schedule.retry_count >= schedule.max_retries:
                schedule.is_active = False
            else:
                schedule.next_run_at = now + timedelta(minutes=15)
            db.add(AuditLog(
                username=actor,
                action="REPORT_SCHEDULE_FAILED",
                resource_type="SCHEDULED_REPORT",
                resource_id=schedule.id,
                details={"retry_count": schedule.retry_count, "error": schedule.last_error},
                status="FAILED",
            ))
            db.commit()
            return {"status": "FAILED", "error": schedule.last_error, "retry_count": schedule.retry_count}

    @staticmethod
    def evaluate_due_schedules(db: Session) -> int:
        now = datetime.now(timezone.utc)
        due = (
            db.query(ScheduledReport)
            .filter(ScheduledReport.is_active == True, ScheduledReport.next_run_at <= now)
            .all()
        )
        executed = 0
        for s in due:
            ExecutiveReportingService.execute_schedule(db, s, actor="scheduler")
            executed += 1
        return executed
