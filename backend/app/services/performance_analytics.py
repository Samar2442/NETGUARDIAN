import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import (
    CampusService,
    Device,
    DeviceTelemetry,
    InterfaceTelemetry,
    NetworkInterface,
    NetworkLink,
    VLAN,
)
from app.services.capacity_forecasting import CapacityForecastingService
from app.services.enterprise_topology import EnterpriseTopologyService


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 3)
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 3)
    return round(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f), 3)


def _metric_stats(vals: List[float]) -> Dict[str, Any]:
    if not vals:
        return {"count": 0, "avg": None, "min": None, "max": None, "p50": None, "p95": None, "p99": None, "std_dev": None}
    s = sorted(vals)
    n = len(s)
    mean = sum(s) / n
    var = sum((x - mean) ** 2 for x in s) / n
    return {
        "count": n,
        "avg": round(mean, 2),
        "min": round(s[0], 2),
        "max": round(s[-1], 2),
        "p50": round(_percentile(s, 50), 2),
        "p95": round(_percentile(s, 95), 2),
        "p99": round(_percentile(s, 99), 2),
        "std_dev": round(math.sqrt(var), 2),
    }


def _compute_jitter(latencies: List[float]) -> Optional[float]:
    if len(latencies) < 2:
        return None
    diffs = [abs(latencies[i] - latencies[i - 1]) for i in range(1, len(latencies))]
    return round(sum(diffs) / len(diffs), 3)


class PerformanceAnalyticsService:
    """
    Task 1: Advanced Network Performance, Historical Analytics,
    Capacity Forecasting & Bottleneck Detection Engine.
    Strictly enforces environment source isolation and never fabricates missing telemetry.
    """

    @staticmethod
    def _resolve_window(
        hours: int,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> tuple[datetime, datetime, int]:
        now = datetime.now(timezone.utc)
        end = end_date or now
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        start = start_date or (end - timedelta(hours=hours))
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        eff_hours = max(1, int((end - start).total_seconds() / 3600))
        return start, end, eff_hours

    @staticmethod
    def get_historical_performance(
        db: Session,
        environment: str = "SIMULATION",
        scope_type: str = "enterprise",
        scope_id: Optional[str] = None,
        hours: int = 24,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        env = (environment or "SIMULATION").strip().upper()
        start, end, eff_hours = PerformanceAnalyticsService._resolve_window(hours, start_date, end_date)

        # Resolve device filter by scope
        dev_q = db.query(Device).filter(Device.environment == env)
        if scope_type == "device" and scope_id:
            dev_q = dev_q.filter((Device.id == scope_id) | (Device.hostname == scope_id))
        elif scope_type == "vlan" and scope_id and scope_id.isdigit():
            dev_q = dev_q.filter(Device.vlan_id == int(scope_id))
        elif scope_type in {"department", "building"} and scope_id:
            dev_q = dev_q.filter((Device.department == scope_id) | (Device.location.ilike(f"%{scope_id}%")))
        elif scope_type == "datacenter":
            dev_q = dev_q.filter(Device.device_type.in_(["server", "l3_switch"]))

        devices = dev_q.all()
        device_ids = [d.id for d in devices]

        if not device_ids:
            return {
                "status": "INSUFFICIENT_DATA",
                "classification": "INSUFFICIENT_DATA",
                "environment": env,
                "scope_type": scope_type,
                "scope_id": scope_id,
                "period_start": start.isoformat(),
                "period_end": end.isoformat(),
                "sample_count": 0,
                "message": "No devices found matching scope and environment.",
            }

        tel_rows = (
            db.query(DeviceTelemetry)
            .filter(
                DeviceTelemetry.device_id.in_(device_ids),
                DeviceTelemetry.telemetry_source == env,
                DeviceTelemetry.timestamp >= start,
                DeviceTelemetry.timestamp <= end,
            )
            .order_by(DeviceTelemetry.timestamp.asc())
            .limit(2000)
            .all()
        )

        iface_q = db.query(InterfaceTelemetry).filter(
            InterfaceTelemetry.device_id.in_(device_ids),
            InterfaceTelemetry.telemetry_source == env,
            InterfaceTelemetry.timestamp >= start,
            InterfaceTelemetry.timestamp <= end,
        )
        if scope_type == "interface" and scope_id:
            iface_q = iface_q.filter(InterfaceTelemetry.interface_id == scope_id)
        iface_rows = iface_q.order_by(InterfaceTelemetry.timestamp.asc()).limit(2000).all()

        if not tel_rows and not iface_rows:
            return {
                "status": "INSUFFICIENT_DATA",
                "classification": "INSUFFICIENT_DATA",
                "environment": env,
                "scope_type": scope_type,
                "scope_id": scope_id,
                "device_count": len(device_ids),
                "period_start": start.isoformat(),
                "period_end": end.isoformat(),
                "sample_count": 0,
                "message": "No telemetry observations recorded in the selected window.",
            }

        cpus = [float(r.cpu_usage_pct or 0.0) for r in tel_rows]
        mems = [float(r.memory_usage_pct or 0.0) for r in tel_rows]
        losses = [float(r.packet_loss_pct or 0.0) for r in tel_rows]
        lats = [float(r.latency_ms or 0.0) for r in tel_rows]
        avails = [float(r.availability_pct or 0.0) for r in tel_rows]

        utils = [float(r.utilization_pct or 0.0) for r in iface_rows]
        in_bps = [float(r.inbound_bps or 0.0) for r in iface_rows]
        out_bps = [float(r.outbound_bps or 0.0) for r in iface_rows]
        errs = [int((r.input_errors or 0) + (r.output_errors or 0)) for r in iface_rows]

        # Peak traffic period
        peak_ts = None
        if iface_rows:
            peak_row = max(iface_rows, key=lambda r: float(r.utilization_pct or 0.0))
            peak_ts = peak_row.timestamp.isoformat() if peak_row.timestamp else None
        elif tel_rows:
            peak_row = max(tel_rows, key=lambda r: float(r.cpu_usage_pct or 0.0))
            peak_ts = peak_row.timestamp.isoformat() if peak_row.timestamp else None

        # Trend comparison: first half vs second half
        trend = "STABLE"
        if len(cpus) >= 4:
            mid = len(cpus) // 2
            first_avg = sum(cpus[:mid]) / mid
            second_avg = sum(cpus[mid:]) / (len(cpus) - mid)
            if second_avg - first_avg > 3.0:
                trend = "INCREASING"
            elif first_avg - second_avg > 3.0:
                trend = "DECREASING"

        return {
            "status": "OK",
            "classification": "SIMULATED" if env == "SIMULATION" else "OBSERVED",
            "environment": env,
            "scope_type": scope_type,
            "scope_id": scope_id,
            "device_count": len(device_ids),
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "analysis_period_hours": eff_hours,
            "sample_count": len(tel_rows) + len(iface_rows),
            "utilization_trend": trend,
            "peak_traffic_timestamp": peak_ts,
            "jitter_ms": _compute_jitter(lats),
            "metrics": {
                "cpu_usage_pct": _metric_stats(cpus),
                "memory_usage_pct": _metric_stats(mems),
                "packet_loss_pct": _metric_stats(losses),
                "latency_ms": _metric_stats(lats),
                "availability_pct": _metric_stats(avails),
                "interface_utilization_pct": _metric_stats(utils),
                "inbound_bps": _metric_stats(in_bps),
                "outbound_bps": _metric_stats(out_bps),
                "total_interface_errors": sum(errs),
            },
        }

    @staticmethod
    def detect_bottlenecks(
        db: Session,
        environment: str = "SIMULATION",
        hours: int = 24,
    ) -> Dict[str, Any]:
        env = (environment or "SIMULATION").strip().upper()
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

        devs = db.query(Device).filter(Device.environment == env).all()
        dev_map = {d.id: d for d in devs}
        dev_ids = list(dev_map.keys())

        bottlenecks: List[Dict[str, Any]] = []
        if not dev_ids:
            return {"environment": env, "status": "INSUFFICIENT_DATA", "bottlenecks": [], "total_count": 0}

        # Check overloaded devices & packet loss from recent telemetry
        recent_tel = (
            db.query(DeviceTelemetry)
            .filter(
                DeviceTelemetry.device_id.in_(dev_ids),
                DeviceTelemetry.telemetry_source == env,
                DeviceTelemetry.timestamp >= cutoff,
            )
            .order_by(DeviceTelemetry.timestamp.desc())
            .limit(1500)
            .all()
        )
        seen_overloaded = set()
        seen_loss = set()
        for r in recent_tel:
            d = dev_map.get(r.device_id)
            if not d:
                continue
            if r.device_id not in seen_overloaded and ((r.cpu_usage_pct or 0) >= 80.0 or (r.memory_usage_pct or 0) >= 85.0):
                seen_overloaded.add(r.device_id)
                bottlenecks.append({
                    "type": "OVERLOADED_DEVICE",
                    "severity": "HIGH" if (r.cpu_usage_pct or 0) >= 90.0 else "MEDIUM",
                    "asset_id": d.id,
                    "asset_name": d.hostname,
                    "evidence": f"CPU {r.cpu_usage_pct:.1f}%, Memory {r.memory_usage_pct:.1f}%",
                    "classification": "SIMULATED" if env == "SIMULATION" else "OBSERVED",
                })
            if r.device_id not in seen_loss and (r.packet_loss_pct or 0) >= 1.5:
                seen_loss.add(r.device_id)
                bottlenecks.append({
                    "type": "REPEATED_PACKET_LOSS",
                    "severity": "CRITICAL" if (r.packet_loss_pct or 0) >= 5.0 else "HIGH",
                    "asset_id": d.id,
                    "asset_name": d.hostname,
                    "evidence": f"Packet loss {r.packet_loss_pct:.2f}% (latency {r.latency_ms:.1f}ms)",
                    "classification": "SIMULATED" if env == "SIMULATION" else "OBSERVED",
                })

        # Check congested interfaces & interface errors
        recent_if = (
            db.query(InterfaceTelemetry)
            .filter(
                InterfaceTelemetry.device_id.in_(dev_ids),
                InterfaceTelemetry.telemetry_source == env,
                InterfaceTelemetry.timestamp >= cutoff,
            )
            .order_by(InterfaceTelemetry.timestamp.desc())
            .limit(400)
            .all()
        )
        seen_if = set()
        for r in recent_if:
            if r.interface_id in seen_if:
                continue
            seen_if.add(r.interface_id)
            d = dev_map.get(r.device_id)
            if (r.utilization_pct or 0) >= 75.0:
                bottlenecks.append({
                    "type": "CONGESTED_INTERFACE",
                    "severity": "HIGH" if (r.utilization_pct or 0) >= 90.0 else "MEDIUM",
                    "asset_id": r.interface_id,
                    "asset_name": f"{d.hostname if d else r.device_id}:{r.interface_id[:8]}",
                    "evidence": f"Utilization {r.utilization_pct:.1f}%",
                    "classification": "SIMULATED" if env == "SIMULATION" else "OBSERVED",
                })
            if ((r.input_errors or 0) + (r.output_errors or 0)) >= 10:
                bottlenecks.append({
                    "type": "INTERFACE_ERRORS",
                    "severity": "MEDIUM",
                    "asset_id": r.interface_id,
                    "asset_name": f"{d.hostname if d else r.device_id}:{r.interface_id[:8]}",
                    "evidence": f"Errors in={r.input_errors}, out={r.output_errors}",
                    "classification": "SIMULATED" if env == "SIMULATION" else "OBSERVED",
                })

        # Check high-utilization links
        links = db.query(NetworkLink).filter(NetworkLink.utilization_pct >= 75.0).all()
        for lk in links:
            bottlenecks.append({
                "type": "CONGESTED_LINK",
                "severity": "HIGH" if lk.utilization_pct >= 90.0 else "MEDIUM",
                "asset_id": lk.id,
                "asset_name": lk.name,
                "evidence": f"Link utilization {lk.utilization_pct:.1f}% ({lk.status})",
                "classification": "SIMULATED" if env == "SIMULATION" else "OBSERVED",
            })

        return {
            "environment": env,
            "status": "OK",
            "analysis_period_hours": hours,
            "total_count": len(bottlenecks),
            "bottlenecks": bottlenecks,
        }

    @staticmethod
    def get_capacity_planning(
        db: Session,
        environment: str = "SIMULATION",
        hours: int = 24,
        horizon_minutes: int = 120,
        limit: int = 25,
    ) -> Dict[str, Any]:
        env = (environment or "SIMULATION").strip().upper()
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        devs = (
            db.query(Device)
            .filter(Device.environment == env, Device.asset_category != "student_endpoint")
            .limit(limit)
            .all()
        )
        forecasts: List[Dict[str, Any]] = []
        for d in devs:
            rows = (
                db.query(DeviceTelemetry)
                .filter(
                    DeviceTelemetry.device_id == d.id,
                    DeviceTelemetry.telemetry_source == env,
                    DeviceTelemetry.timestamp >= cutoff,
                )
                .order_by(DeviceTelemetry.timestamp.asc())
                .limit(200)
                .all()
            )
            ts = [r.timestamp for r in rows]
            cpu_fc = CapacityForecastingService.forecast_metric(
                "device", d.id, d.hostname, "cpu_usage_pct",
                [float(r.cpu_usage_pct or 0.0) for r in rows], ts,
                horizon_minutes=horizon_minutes, analysis_period_hours=hours,
            )
            cpu_fc["data_source"] = env
            cpu_fc["classification"] = "PREDICTED" if cpu_fc["status"] == "PREDICTED" else "INSUFFICIENT_DATA"
            forecasts.append(cpu_fc)

        return {
            "environment": env,
            "classification": "PREDICTED",
            "forecast_horizon_minutes": horizon_minutes,
            "limitations": "Linear-trend statistical extrapolation; requires >= 3 samples and does not account for sudden unscheduled traffic bursts.",
            "items": forecasts,
        }
