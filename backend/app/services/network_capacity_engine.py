from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models import Device, DeviceTelemetry, InterfaceTelemetry, NetworkInterface, NetworkLink, VLAN
from app.services.anomaly_detection import compute_stats
from app.services.capacity_forecasting import linear_regression_slope


class NetworkCapacityEngine:
    """
    Milestone 15 Intelligent Capacity Planning, Bottleneck Detection & Optimization Engine.
    Supports 7, 30, 90, and 180 day forecast windows using observed telemetry only.
    Never fabricates missing historical observations.
    """

    SUPPORTED_WINDOWS_DAYS = {7, 30, 90, 180}

    @staticmethod
    def analyze_capacity(
        db: Session,
        forecast_days: int = 30,
        environment: str = "SIMULATION",
    ) -> Dict[str, Any]:
        days = forecast_days if forecast_days in NetworkCapacityEngine.SUPPORTED_WINDOWS_DAYS else 30
        env = (environment or "SIMULATION").upper()

        links = db.query(NetworkLink).all()
        devices = db.query(Device).filter(Device.environment == env).all()
        dev_ids = {d.id for d in devices}
        vlans = db.query(VLAN).all()

        # Department capacity summary
        dept_summary: List[Dict[str, Any]] = []
        for v in vlans:
            dept_devs = [d for d in devices if d.vlan_id == v.vlan_id]
            cpu_vals = [float(d.cpu_percent or 0.0) for d in dept_devs if d.asset_category == "infrastructure"]
            dept_summary.append({
                "department": v.department or v.name,
                "vlan_id": v.vlan_id,
                "device_count": len(dept_devs),
                "avg_infra_cpu_pct": round(sum(cpu_vals) / len(cpu_vals), 2) if cpu_vals else None,
                "environment": env,
            })

        # Interface bandwidth & exhaustion forecast
        ifaces = db.query(InterfaceTelemetry).filter(InterfaceTelemetry.telemetry_source == env).all()
        by_iface: Dict[str, List[InterfaceTelemetry]] = {}
        for row in ifaces:
            by_iface.setdefault(row.interface_id, []).append(row)

        iface_forecasts: List[Dict[str, Any]] = []
        for iface_id, rows in list(by_iface.items())[:30]:
            rows_sorted = sorted(rows, key=lambda r: r.timestamp)
            if len(rows_sorted) < 3:
                continue
            vals = [float(r.utilization_pct or 0.0) for r in rows_sorted]
            stats = compute_stats(vals)
            t0 = rows_sorted[0].timestamp
            xs = [(r.timestamp - t0).total_seconds() / 86400.0 for r in rows_sorted]
            reg = linear_regression_slope(xs, vals)
            projected = round(min(100.0, max(0.0, stats["latest"] + reg["slope"] * days)), 2)
            iface_obj = db.query(NetworkInterface).filter(NetworkInterface.id == iface_id).first()
            iface_forecasts.append({
                "interface_id": iface_id,
                "device_id": rows_sorted[-1].device_id,
                "interface_name": iface_obj.name if iface_obj else iface_id,
                "avg_utilization_pct": stats["mean"],
                "peak_utilization_pct": stats["max"],
                "current_utilization_pct": stats["latest"],
                "growth_pct_per_day": round(reg["slope"], 4),
                "forecast_utilization_pct": projected,
                "forecast_window_days": days,
                "sample_count": len(rows_sorted),
                "classification": "PREDICTED",
                "environment": env,
            })

        # Bottleneck detection from actual topology links
        bottlenecks: List[Dict[str, Any]] = []
        recommendations: List[Dict[str, Any]] = []
        for lnk in links:
            if lnk.source_device_id not in dev_ids and lnk.target_device_id not in dev_ids:
                continue
            if (lnk.utilization_pct or 0.0) >= 75.0 or (lnk.latency_ms or 0.0) >= 80.0:
                bottlenecks.append({
                    "link_id": lnk.id,
                    "link_name": lnk.name,
                    "type": "CONGESTED_UPLINK" if (lnk.utilization_pct or 0.0) >= 75.0 else "HIGH_LATENCY_PATH",
                    "utilization_pct": lnk.utilization_pct,
                    "latency_ms": lnk.latency_ms,
                    "is_redundant": lnk.is_redundant,
                    "environment": env,
                })
                recommendations.append({
                    "recommendation_type": "INCREASE_UPLINK_CAPACITY" if (lnk.utilization_pct or 0.0) >= 75.0 else "REBALANCE_NETWORK_PATHS",
                    "problem_statement": f"Link {lnk.name} exhibits elevated load (util={lnk.utilization_pct}%, latency={lnk.latency_ms}ms).",
                    "supporting_evidence": [f"link:{lnk.id}"],
                    "expected_benefit": "Reduces congestion and tail latency on campus aggregation paths.",
                    "risk": "LOW" if lnk.is_redundant else "MEDIUM",
                    "estimated_impact": "Improves throughput headroom by >= 30%.",
                    "implementation_complexity": "MEDIUM",
                    "validation_procedure": "Verify interface counters and latency after EtherChannel/path rebalance.",
                    "rollback_considerations": "Revert port-channel/routing weight via approved change request.",
                })
            if not lnk.is_redundant and lnk.link_type in {"core-dist", "edge-fw", "fw-core"}:
                bottlenecks.append({
                    "link_id": lnk.id,
                    "link_name": lnk.name,
                    "type": "SINGLE_POINT_OF_FAILURE",
                    "utilization_pct": lnk.utilization_pct,
                    "is_redundant": False,
                    "environment": env,
                })

        status = "OK" if (iface_forecasts or dept_summary or bottlenecks) else "INSUFFICIENT_DATA"
        return {
            "status": status,
            "environment": env,
            "forecast_window_days": days,
            "department_capacity": dept_summary,
            "interface_forecasts": iface_forecasts,
            "bottlenecks": bottlenecks,
            "recommendations": recommendations,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
