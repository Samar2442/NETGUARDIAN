from datetime import datetime, timedelta, timezone
from app.models import Device, DeviceTelemetry, ScheduledReport
from app.services.executive_reporting import ExecutiveReportingService, REPORT_CATALOG
from app.services.performance_analytics import PerformanceAnalyticsService
from app.services.security_incident_analytics import SecurityIncidentAnalyticsService


def _auth_header(client, username, password):
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_performance_historical_missing_telemetry_and_source_isolation(db):
    dev = db.query(Device).filter(Device.environment == "SIMULATION", Device.device_type == "l3_switch").first()
    assert dev is not None

    # LAB has no telemetry -> must return INSUFFICIENT_DATA and never fabricate
    res_lab = PerformanceAnalyticsService.get_historical_performance(db, environment="LAB", hours=24)
    assert res_lab["status"] == "INSUFFICIENT_DATA"

    # Seed 4 deterministic telemetry rows for dev
    now = datetime.now(timezone.utc)
    for idx, (cpu, lat) in enumerate([(20.0, 2.0), (40.0, 4.0), (85.0, 6.0), (92.0, 8.0)]):
        db.add(DeviceTelemetry(
            device_id=dev.id,
            timestamp=now - timedelta(seconds=30 - idx * 5),
            cpu_usage_pct=cpu,
            memory_usage_pct=55.0,
            latency_ms=lat,
            packet_loss_pct=2.5 if idx == 3 else 0.0,
            availability_pct=100.0,
            status="online",
            telemetry_source="SIMULATION",
            collection_method="SIMULATION",
            data_quality="VALID",
        ))
    db.commit()

    res_sim = PerformanceAnalyticsService.get_historical_performance(
        db, environment="SIMULATION", scope_type="device", scope_id=dev.id, hours=1
    )
    assert res_sim["status"] == "OK"
    assert res_sim["classification"] == "SIMULATED"
    assert res_sim["metrics"]["cpu_usage_pct"]["max"] >= 92.0
    assert res_sim["metrics"]["cpu_usage_pct"]["p95"] is not None
    assert res_sim["jitter_ms"] is not None

    # Bottleneck detection flags overloaded device & packet loss
    bn = PerformanceAnalyticsService.detect_bottlenecks(db, environment="SIMULATION", hours=1)
    assert bn["total_count"] >= 1

    # Capacity planning labels PREDICTED
    cap = PerformanceAnalyticsService.get_capacity_planning(db, environment="SIMULATION", hours=1, horizon_minutes=60)
    assert cap["classification"] == "PREDICTED"


def test_security_incident_risk_and_correlation_analytics(db):
    sec = SecurityIncidentAnalyticsService.get_security_analytics(db, environment="SIMULATION", hours=24)
    assert "detected_events_count" in sec
    assert "confirmed_security_incidents_count" in sec

    inc = SecurityIncidentAnalyticsService.get_incident_intelligence(db, environment="SIMULATION", hours=168)
    assert "mtta_minutes" in inc
    assert "mttr_minutes" in inc

    risk = SecurityIncidentAnalyticsService.assess_network_risk(db, environment="SIMULATION")
    assert "disclaimer" in risk
    # LAB has no evidence -> INSUFFICIENT_DATA (never treated as safe)
    risk_lab = SecurityIncidentAnalyticsService.assess_network_risk(db, environment="LAB")
    assert risk_lab["status"] == "INSUFFICIENT_DATA"

    corr = SecurityIncidentAnalyticsService.get_correlation_insights(db, environment="SIMULATION", hours=24)
    assert corr["classification"] == "CORRELATION_INSIGHT"


def test_executive_reporting_formats_and_schedules(client, db):
    assert len(REPORT_CATALOG) == 10

    eng_hdr = _auth_header(client, "neteng", "CiscoEngineer2026!")
    view_hdr = _auth_header(client, "auditor", "ViewerAuditor2026!")

    # Viewer cannot generate persisted report or schedule
    assert client.post(
        "/api/v1/reports/generate",
        json={"report_type": "executive_summary", "environment": "SIMULATION", "export_format": "JSON"},
        headers=view_hdr,
    ).status_code == 403

    # Test JSON, CSV, PDF, XLSX generation
    for fmt, prefix in [("JSON", None), ("CSV", b""), ("PDF", b"%PDF-1.4"), ("XLSX", b"PK")]:
        r = client.post(
            "/api/v1/reports/generate",
            json={"report_type": "executive_summary", "environment": "SIMULATION", "hours": 24, "export_format": fmt},
            headers=eng_hdr,
        )
        assert r.status_code == 200
        if fmt == "JSON":
            body = r.json()
            assert body["environment"] == "SIMULATION"
            assert body["generation_status"] == "SUCCESS"
        else:
            assert r.content.startswith(prefix)

    # Scheduled report creation & execution
    sr = client.post(
        "/api/v1/reports/schedules",
        json={
            "name": "Daily Exec Summary",
            "report_type": "executive_summary",
            "export_format": "PDF",
            "schedule_frequency": "DAILY",
            "environment": "SIMULATION",
        },
        headers=eng_hdr,
    )
    assert sr.status_code == 200
    sid = sr.json()["id"]

    run_res = client.post(f"/api/v1/reports/schedules/{sid}/run", headers=eng_hdr)
    assert run_res.status_code == 200
    assert run_res.json()["status"] == "SUCCESS"

    # Failure & retry handling when invalid report_type forced on schedule
    bad_sched = ScheduledReport(
        name="Broken Schedule",
        report_type="nonexistent_type",
        export_format="PDF",
        schedule_frequency="DAILY",
        interval_hours=24,
        environment="SIMULATION",
        created_by="neteng",
        max_retries=2,
    )
    db.add(bad_sched)
    db.commit()
    f1 = ExecutiveReportingService.execute_schedule(db, bad_sched, actor="scheduler")
    assert f1["status"] == "FAILED"
    assert f1["retry_count"] == 1
    assert bad_sched.is_active is True

    f2 = ExecutiveReportingService.execute_schedule(db, bad_sched, actor="scheduler")
    assert f2["status"] == "FAILED"
    assert f2["retry_count"] == 2
    assert bad_sched.is_active is False

    # Analytics & Executive Dashboard APIs
    assert client.get("/api/v1/analytics/performance/historical?environment=SIMULATION&hours=24", headers=view_hdr).status_code == 200
    assert client.get("/api/v1/analytics/performance/bottlenecks?environment=SIMULATION", headers=view_hdr).status_code == 200
    assert client.get("/api/v1/analytics/security/summary?environment=SIMULATION", headers=view_hdr).status_code == 200
    assert client.get("/api/v1/analytics/risk/assessment?environment=SIMULATION", headers=view_hdr).status_code == 200
    assert client.get("/api/v1/reports/executive/dashboard?environment=SIMULATION", headers=view_hdr).status_code == 200
