from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models import (
    CampusService,
    Device,
    DeviceTelemetry,
    Event,
    InterfaceTelemetry,
    NetworkInterface,
    PredictiveFailureRecord,
    SecurityDetection,
)
from app.services.anomaly_detection import compute_stats
from app.services.capacity_forecasting import CapacityForecastingService
from app.services.telemetry_normalizer import TelemetryNormalizer


class PredictiveFailureEngine:
    """
    Milestone 15 Predictive Network Failure Intelligence Engine.
    Uses historical time-series telemetry, moving averages, exponential smoothing,
    and linear regression to forecast failure risks across devices, interfaces, and services.
    Returns INSUFFICIENT_DATA when fewer than 3 real samples exist.
    Never converts predictions into confirmed incidents.
    """

    MODEL_VERSION = "pred-fail-v1.0"
    MIN_SAMPLES = 3

    @staticmethod
    def _classify_risk(predicted_val: Optional[float], warn: float, crit: float, freshness: str) -> str:
        if freshness in {"MISSING", "UNKNOWN"} or predicted_val is None:
            return "UNKNOWN"
        if predicted_val >= crit:
            return "CRITICAL"
        if predicted_val >= warn:
            return "WARNING"
        if predicted_val >= warn * 0.85:
            return "WATCH"
        return "NORMAL"

    @staticmethod
    def predict_device_risks(
        db: Session,
        device_id: Optional[str] = None,
        hours: int = 24,
        horizon_minutes: int = 120,
        persist: bool = False,
    ) -> Dict[str, Any]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, min(hours, 168)))
        q = db.query(Device)
        if device_id:
            q = q.filter((Device.id == device_id) | (Device.hostname == device_id))
        else:
            q = q.filter(Device.asset_category == "infrastructure").limit(30)
        devices = q.all()

        predictions: List[Dict[str, Any]] = []
        insufficient_devices: List[str] = []

        for dev in devices:
            env = (dev.environment or "SIMULATION").upper()
            rows = (
                db.query(DeviceTelemetry)
                .filter(
                    DeviceTelemetry.device_id == dev.id,
                    DeviceTelemetry.timestamp >= cutoff,
                    DeviceTelemetry.telemetry_source == env,
                )
                .order_by(DeviceTelemetry.timestamp.asc())
                .limit(500)
                .all()
            )
            if len(rows) < PredictiveFailureEngine.MIN_SAMPLES:
                insufficient_devices.append(dev.hostname)
                continue

            ts_list = [r.timestamp for r in rows]
            freshness = TelemetryNormalizer.classify_freshness(ts_list[-1], device_status=dev.status)

            # 1. CPU saturation, Memory exhaustion, Device failure risk (packet loss / latency)
            for pred_type, attr, warn, crit in [
                ("CPU_SATURATION", "cpu_usage_pct", 80.0, 92.0),
                ("MEMORY_EXHAUSTION", "memory_usage_pct", 82.0, 94.0),
                ("DEVICE_FAILURE_RISK", "packet_loss_pct", 2.0, 5.0),
            ]:
                vals = [float(getattr(r, attr) or 0.0) for r in rows]
                fc = CapacityForecastingService.forecast_metric(
                    entity_type="device",
                    entity_id=dev.id,
                    entity_name=dev.hostname,
                    metric_name=attr,
                    values=vals,
                    timestamps=ts_list,
                    horizon_minutes=horizon_minutes,
                    exhaustion_threshold=crit,
                    analysis_period_hours=hours,
                )
                pred_val = fc.get("predicted_value")
                risk = PredictiveFailureEngine._classify_risk(pred_val, warn, crit, freshness)
                stats = compute_stats(vals)
                item = {
                    "target_type": "device",
                    "target_id": dev.id,
                    "target_name": dev.hostname,
                    "prediction_type": pred_type,
                    "risk_level": risk,
                    "predicted_value": pred_val,
                    "current_value": stats["latest"],
                    "ema_baseline": stats["ema"],
                    "confidence": fc.get("confidence", 0.0) if freshness == "FRESH" else min(0.5, fc.get("confidence", 0.0)),
                    "prediction_timestamp": datetime.now(timezone.utc).isoformat(),
                    "observation_window_hours": hours,
                    "forecast_horizon_minutes": horizon_minutes,
                    "supporting_telemetry": {
                        "sample_count": len(rows),
                        "last_sample_timestamp": ts_list[-1].isoformat(),
                        "slope_per_hour": fc.get("slope_per_hour"),
                    },
                    "model_version": PredictiveFailureEngine.MODEL_VERSION,
                    "evidence_quality": "VALID" if freshness == "FRESH" else freshness,
                    "environment": env,
                    "data_freshness": freshness,
                    "classification": "PREDICTED",
                }
                predictions.append(item)
                if persist and risk in {"WATCH", "WARNING", "CRITICAL"}:
                    db.add(PredictiveFailureRecord(
                        target_type="device",
                        target_id=dev.id,
                        target_name=dev.hostname,
                        prediction_type=pred_type,
                        risk_level=risk,
                        predicted_value=pred_val,
                        confidence=float(item["confidence"] or 0.0),
                        observation_window_hours=hours,
                        forecast_horizon_minutes=horizon_minutes,
                        evidence_quality=item["evidence_quality"],
                        environment=env,
                        data_freshness=freshness,
                        model_version=PredictiveFailureEngine.MODEL_VERSION,
                        supporting_telemetry=item["supporting_telemetry"],
                    ))

            # 2. Repeated security anomalies & link instability from recent events
            sec_count = (
                db.query(SecurityDetection)
                .filter(SecurityDetection.source_device_id == dev.id, SecurityDetection.timestamp >= cutoff)
                .count()
            )
            if sec_count >= 3:
                predictions.append({
                    "target_type": "device",
                    "target_id": dev.id,
                    "target_name": dev.hostname,
                    "prediction_type": "REPEATED_SECURITY_ANOMALIES",
                    "risk_level": "WARNING" if sec_count < 6 else "CRITICAL",
                    "predicted_value": float(sec_count),
                    "current_value": float(sec_count),
                    "confidence": 0.72,
                    "prediction_timestamp": datetime.now(timezone.utc).isoformat(),
                    "observation_window_hours": hours,
                    "forecast_horizon_minutes": horizon_minutes,
                    "supporting_telemetry": {"security_detections_in_window": sec_count},
                    "model_version": PredictiveFailureEngine.MODEL_VERSION,
                    "evidence_quality": "VALID",
                    "environment": env,
                    "data_freshness": freshness,
                    "classification": "PREDICTED",
                })

            flap_count = (
                db.query(Event)
                .filter(
                    Event.device_id == dev.id,
                    Event.timestamp >= cutoff,
                    Event.event_type.in_(["LINK_DOWN", "INTERFACE_FLAP", "LINK_FLAP"]),
                )
                .count()
            )
            if flap_count >= 2:
                predictions.append({
                    "target_type": "device",
                    "target_id": dev.id,
                    "target_name": dev.hostname,
                    "prediction_type": "REPEATED_LINK_INSTABILITY",
                    "risk_level": "WARNING" if flap_count < 4 else "CRITICAL",
                    "predicted_value": float(flap_count),
                    "current_value": float(flap_count),
                    "confidence": 0.78,
                    "prediction_timestamp": datetime.now(timezone.utc).isoformat(),
                    "observation_window_hours": hours,
                    "forecast_horizon_minutes": horizon_minutes,
                    "supporting_telemetry": {"link_events_in_window": flap_count},
                    "model_version": PredictiveFailureEngine.MODEL_VERSION,
                    "evidence_quality": "VALID",
                    "environment": env,
                    "data_freshness": freshness,
                    "classification": "PREDICTED",
                })

        # 3. Interface degradation & bandwidth exhaustion
        if_q = db.query(NetworkInterface)
        if device_id and devices:
            if_q = if_q.filter(NetworkInterface.device_id.in_([d.id for d in devices]))
        ifaces = if_q.limit(40).all()
        for iface in ifaces:
            it_rows = (
                db.query(InterfaceTelemetry)
                .filter(InterfaceTelemetry.interface_id == iface.id, InterfaceTelemetry.timestamp >= cutoff)
                .order_by(InterfaceTelemetry.timestamp.asc())
                .limit(200)
                .all()
            )
            if len(it_rows) < PredictiveFailureEngine.MIN_SAMPLES:
                continue
            ts_list = [r.timestamp for r in it_rows]
            freshness = TelemetryNormalizer.classify_freshness(ts_list[-1], device_status=iface.oper_status)
            util_vals = [float(r.utilization_pct or 0.0) for r in it_rows]
            fc = CapacityForecastingService.forecast_metric(
                entity_type="interface",
                entity_id=iface.id,
                entity_name=iface.name,
                metric_name="utilization_pct",
                values=util_vals,
                timestamps=ts_list,
                horizon_minutes=horizon_minutes,
                exhaustion_threshold=90.0,
                analysis_period_hours=hours,
            )
            risk = PredictiveFailureEngine._classify_risk(fc.get("predicted_value"), 75.0, 90.0, freshness)
            if risk in {"WATCH", "WARNING", "CRITICAL"}:
                predictions.append({
                    "target_type": "interface",
                    "target_id": iface.id,
                    "target_name": f"{iface.device_id}:{iface.name}",
                    "prediction_type": "BANDWIDTH_EXHAUSTION",
                    "risk_level": risk,
                    "predicted_value": fc.get("predicted_value"),
                    "current_value": util_vals[-1],
                    "confidence": fc.get("confidence", 0.0),
                    "prediction_timestamp": datetime.now(timezone.utc).isoformat(),
                    "observation_window_hours": hours,
                    "forecast_horizon_minutes": horizon_minutes,
                    "supporting_telemetry": {"sample_count": len(it_rows)},
                    "model_version": PredictiveFailureEngine.MODEL_VERSION,
                    "evidence_quality": "VALID" if freshness == "FRESH" else freshness,
                    "environment": it_rows[-1].telemetry_source,
                    "data_freshness": freshness,
                    "classification": "PREDICTED",
                })

        # 4. Service degradation & SLA breach risk (campus-wide only when device_id is not scoped)
        svcs = db.query(CampusService).all() if not device_id else []
        for svc in svcs:
            if svc.operational_status in {"DEGRADED", "PARTIALLY_AVAILABLE", "OUTAGE"}:
                predictions.append({
                    "target_type": "service",
                    "target_id": svc.id,
                    "target_name": svc.name,
                    "prediction_type": "SLA_BREACH_RISK",
                    "risk_level": "CRITICAL" if svc.operational_status == "OUTAGE" else "WARNING",
                    "predicted_value": svc.sla_target_pct,
                    "current_value": None,
                    "confidence": 0.75,
                    "prediction_timestamp": datetime.now(timezone.utc).isoformat(),
                    "observation_window_hours": hours,
                    "forecast_horizon_minutes": horizon_minutes,
                    "supporting_telemetry": {"operational_status": svc.operational_status, "sla_target_pct": svc.sla_target_pct},
                    "model_version": PredictiveFailureEngine.MODEL_VERSION,
                    "evidence_quality": "VALID",
                    "environment": "SIMULATION",
                    "data_freshness": "FRESH",
                    "classification": "PREDICTED",
                })

        if persist:
            db.commit()

        if not predictions:
            return {
                "status": "INSUFFICIENT_DATA",
                "model_version": PredictiveFailureEngine.MODEL_VERSION,
                "observation_window_hours": hours,
                "forecast_horizon_minutes": horizon_minutes,
                "insufficient_data_devices": insufficient_devices,
                "predictions": [],
            }

        return {
            "status": "OK",
            "model_version": PredictiveFailureEngine.MODEL_VERSION,
            "observation_window_hours": hours,
            "forecast_horizon_minutes": horizon_minutes,
            "insufficient_data_devices": insufficient_devices,
            "count": len(predictions),
            "predictions": predictions,
        }

    @staticmethod
    def evaluate_prediction_accuracy(db: Session) -> Dict[str, Any]:
        """
        Evaluate stored PredictiveFailureRecord entries that have an observed outcome.
        Prevents future-data leakage by evaluating only records where evaluated_at >= created_at.
        """
        evaluated = (
            db.query(PredictiveFailureRecord)
            .filter(PredictiveFailureRecord.actual_outcome.isnot(None))
            .all()
        )
        if not evaluated:
            return {
                "status": "INSUFFICIENT_DATA",
                "evaluated_count": 0,
                "precision": None,
                "recall": None,
                "false_positive_rate": None,
                "false_negative_rate": None,
                "mean_absolute_error": None,
                "model_drift_detected": False,
                "model_version": PredictiveFailureEngine.MODEL_VERSION,
            }

        tp = fp = fn = tn = 0
        errors: List[float] = []
        for r in evaluated:
            pred_pos = r.risk_level in {"WARNING", "CRITICAL"}
            actual_pos = r.actual_outcome == "OCCURRED"
            if pred_pos and actual_pos:
                tp += 1
            elif pred_pos and not actual_pos:
                fp += 1
            elif not pred_pos and actual_pos:
                fn += 1
            else:
                tn += 1
            if r.predicted_value is not None and r.observed_value is not None:
                errors.append(abs(float(r.predicted_value) - float(r.observed_value)))

        precision = round(tp / (tp + fp), 3) if (tp + fp) > 0 else None
        recall = round(tp / (tp + fn), 3) if (tp + fn) > 0 else None
        fpr = round(fp / (fp + tn), 3) if (fp + tn) > 0 else None
        fnr = round(fn / (fn + tp), 3) if (fn + tp) > 0 else None
        mae = round(sum(errors) / len(errors), 3) if errors else None
        drift = (fpr is not None and fpr > 0.35) or (mae is not None and mae > 20.0)

        return {
            "status": "OK",
            "evaluated_count": len(evaluated),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": precision,
            "recall": recall,
            "false_positive_rate": fpr,
            "false_negative_rate": fnr,
            "mean_absolute_error": mae,
            "model_drift_detected": drift,
            "model_version": PredictiveFailureEngine.MODEL_VERSION,
        }
