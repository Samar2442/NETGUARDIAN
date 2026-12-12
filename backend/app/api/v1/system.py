from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.dependencies import require_viewer
from app.core.rate_limit import check_redis_health
from app.database.session import check_database_health, get_db
from app.middleware.observability import metrics_registry
from app.models import User
from app.services.task_queue import DistributedTaskQueue
from app.services.telemetry_scheduler import telemetry_scheduler

router = APIRouter(tags=["System & Observability"])


@router.get("/health/live")
def liveness_probe():
    """Application liveness probe (distinct from managed network-device health)."""
    return {"status": "alive", "service": "netguardian-api"}


@router.get("/health/ready")
def readiness_probe(db: Session = Depends(get_db)):
    """Application readiness probe checking database, Redis, scheduler, and worker queue."""
    db_health = check_database_health()
    redis_health = check_redis_health()
    queue_depth = DistributedTaskQueue.get_queue_depth(db) if db_health["status"] == "healthy" else -1
    ready = db_health["status"] == "healthy"
    return {
        "status": "ready" if ready else "degraded",
        "database": db_health,
        "redis": redis_health,
        "scheduler": {
            "running": telemetry_scheduler.is_running,
            "cycles_completed": telemetry_scheduler.cycles_completed,
        },
        "worker_queue_depth": queue_depth,
        "integrations": {
            "lab_enabled": settings.LAB_INTEGRATION_ENABLED,
            "production_enabled": settings.PRODUCTION_INTEGRATION_ENABLED,
        },
    }


@router.get("/metrics")
def prometheus_metrics(db: Session = Depends(get_db)):
    db_h = check_database_health()
    red_h = check_redis_health()
    q_depth = DistributedTaskQueue.get_queue_depth(db) if db_h["status"] == "healthy" else 0
    text = metrics_registry.render_prometheus(
        queue_depth=q_depth,
        redis_up=1 if red_h["status"] == "healthy" else 0,
        db_up=1 if db_h["status"] == "healthy" else 0,
    )
    return Response(content=text, media_type="text/plain; version=0.0.4")


@router.get(f"{settings.API_V1_STR}/system/deployment")
def get_deployment_info(current_user: User = Depends(require_viewer)):
    """Safe release/build metadata without exposing secrets or internal hostnames."""
    return {
        "project": settings.PROJECT_NAME,
        "version": settings.APP_VERSION,
        "build_sha": settings.BUILD_SHA,
        "environment": settings.ENVIRONMENT,
        "database_dialect": "sqlite" if settings.DATABASE_URL.startswith("sqlite") else "postgresql",
        "rate_limit_backend": "redis" if (settings.LOGIN_RATE_LIMIT_BACKEND == "redis" or settings.REDIS_URL) else "memory",
        "production_execution_enabled": settings.ALLOW_PRODUCTION_EXECUTION,
    }
