import json
import logging
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models import BackgroundTaskRecord

logger = logging.getLogger("netguardian.worker")

TASK_HANDLERS: Dict[str, Callable[[Session, Dict[str, Any]], Dict[str, Any]]] = {}


def register_task(name: str):
    def _wrap(fn: Callable[[Session, Dict[str, Any]], Dict[str, Any]]):
        TASK_HANDLERS[name] = fn
        return fn
    return _wrap


@register_task("telemetry.collect_once")
def _task_collect_telemetry(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    from app.services.telemetry_engine import TelemetryEngine
    return TelemetryEngine.collect_once(db)


@register_task("reports.evaluate_due")
def _task_eval_reports(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    from app.services.executive_reporting import ExecutiveReportingService
    count = ExecutiveReportingService.evaluate_due_schedules(db)
    return {"executed_schedules": count}


class DistributedTaskQueue:
    """
    Redis-backed task queue with SQLite/PostgreSQL BackgroundTaskRecord persistence,
    duplicate-task protection, retry policies, and distributed scheduler locking.
    """

    QUEUE_KEY = "ng:queue:tasks"

    @staticmethod
    def _get_redis():
        if not settings.REDIS_URL:
            return None
        import redis
        return redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=1.5, socket_timeout=1.5, decode_responses=True)

    @staticmethod
    def acquire_scheduler_lock(lock_name: str = "telemetry_scheduler", ttl_seconds: int = 15) -> bool:
        try:
            r = DistributedTaskQueue._get_redis()
            if r is None:
                return True  # Single-node dev mode
            return bool(r.set(f"ng:lock:{lock_name}", "1", nx=True, ex=ttl_seconds))
        except Exception:
            return True

    @staticmethod
    def enqueue(
        db: Session,
        task_name: str,
        payload: Optional[Dict[str, Any]] = None,
        dedupe_key: Optional[str] = None,
        max_retries: int = 3,
        created_by: str = "system",
    ) -> BackgroundTaskRecord:
        if task_name not in TASK_HANDLERS:
            raise ValueError(f"Unknown task '{task_name}'")

        if dedupe_key:
            existing = db.query(BackgroundTaskRecord).filter(
                BackgroundTaskRecord.dedupe_key == dedupe_key,
                BackgroundTaskRecord.status.in_(["QUEUED", "RUNNING"]),
            ).first()
            if existing:
                return existing

        rec = BackgroundTaskRecord(
            task_name=task_name,
            dedupe_key=dedupe_key,
            payload=payload or {},
            status="QUEUED",
            max_retries=max_retries,
            created_by=created_by,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)

        try:
            r = DistributedTaskQueue._get_redis()
            if r is not None:
                r.lpush(DistributedTaskQueue.QUEUE_KEY, json.dumps({"task_id": rec.id}))
        except Exception as exc:
            logger.warning(f"Redis push failed for task {rec.id}; task remains persisted in DB: {exc}")

        return rec

    @staticmethod
    def process_task(db: Session, task_id: str) -> BackgroundTaskRecord:
        rec = db.query(BackgroundTaskRecord).filter(BackgroundTaskRecord.id == task_id).first()
        if not rec:
            raise ValueError(f"Task '{task_id}' not found")
        if rec.status == "SUCCEEDED":
            return rec

        handler = TASK_HANDLERS.get(rec.task_name)
        if not handler:
            rec.status = "FAILED"
            rec.error_message = f"No handler registered for '{rec.task_name}'"
            db.commit()
            return rec

        rec.status = "RUNNING"
        rec.attempts = (rec.attempts or 0) + 1
        rec.started_at = datetime.now(timezone.utc)
        db.commit()

        try:
            res = handler(db, rec.payload or {})
            rec.status = "SUCCEEDED"
            rec.result_summary = res if isinstance(res, dict) else {"result": str(res)}
            rec.error_message = None
            rec.finished_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as exc:
            rec.error_message = str(exc)[:250]
            if rec.attempts < rec.max_retries:
                rec.status = "QUEUED"
            else:
                rec.status = "FAILED"
                rec.finished_at = datetime.now(timezone.utc)
            db.commit()
        db.refresh(rec)
        return rec

    @staticmethod
    def get_queue_depth(db: Session) -> int:
        return db.query(BackgroundTaskRecord).filter(BackgroundTaskRecord.status == "QUEUED").count()
