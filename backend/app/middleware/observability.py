import json
import logging
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Dict
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from app.core.config import settings

logger = logging.getLogger("netguardian.access")

_SENSITIVE_LOG_RE = re.compile(
    r"(password|secret|token|authorization|private_key|snmp_auth|snmp_priv|api_key)\s*[=:]\s*([^\s,;\"']+)",
    re.IGNORECASE,
)


def sanitize_log_message(message: str) -> str:
    """Redact passwords, tokens, private keys, and SNMP secrets from log strings."""
    if not message:
        return ""
    return _SENSITIVE_LOG_RE.sub(r"\1=[REDACTED]", str(message))


class MetricsRegistry:
    """Thread-safe Prometheus-compatible metrics registry."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.counters: Dict[str, int] = {
            "netguardian_http_requests_total": 0,
            "netguardian_http_errors_total": 0,
            "netguardian_auth_failures_total": 0,
            "netguardian_rate_limit_events_total": 0,
        }
        self.latency_sum_seconds: float = 0.0
        self.latency_count: int = 0

    def record_request(self, status_code: int, duration_sec: float, path: str) -> None:
        with self._lock:
            self.counters["netguardian_http_requests_total"] += 1
            self.latency_sum_seconds += duration_sec
            self.latency_count += 1
            if status_code >= 500:
                self.counters["netguardian_http_errors_total"] += 1
            if status_code == 401 and "/auth/" in path:
                self.counters["netguardian_auth_failures_total"] += 1
            if status_code == 429:
                self.counters["netguardian_rate_limit_events_total"] += 1

    def render_prometheus(self, queue_depth: int = 0, redis_up: int = 0, db_up: int = 1) -> str:
        with self._lock:
            lines = [
                "# HELP netguardian_http_requests_total Total HTTP requests processed",
                "# TYPE netguardian_http_requests_total counter",
                f"netguardian_http_requests_total {self.counters['netguardian_http_requests_total']}",
                "# HELP netguardian_http_errors_total Total 5xx HTTP errors",
                "# TYPE netguardian_http_errors_total counter",
                f"netguardian_http_errors_total {self.counters['netguardian_http_errors_total']}",
                "# HELP netguardian_auth_failures_total Total authentication failures",
                "# TYPE netguardian_auth_failures_total counter",
                f"netguardian_auth_failures_total {self.counters['netguardian_auth_failures_total']}",
                "# HELP netguardian_rate_limit_events_total Total HTTP 429 rate-limit responses",
                "# TYPE netguardian_rate_limit_events_total counter",
                f"netguardian_rate_limit_events_total {self.counters['netguardian_rate_limit_events_total']}",
                "# HELP netguardian_http_request_duration_seconds_sum Cumulative HTTP request duration",
                "# TYPE netguardian_http_request_duration_seconds_sum counter",
                f"netguardian_http_request_duration_seconds_sum {self.latency_sum_seconds:.6f}",
                "# HELP netguardian_worker_queue_depth Current queued background tasks",
                "# TYPE netguardian_worker_queue_depth gauge",
                f"netguardian_worker_queue_depth {queue_depth}",
                "# HELP netguardian_database_up Database connectivity (1=up, 0=down)",
                "# TYPE netguardian_database_up gauge",
                f"netguardian_database_up {db_up}",
                "# HELP netguardian_redis_up Redis connectivity (1=up, 0=down)",
                "# TYPE netguardian_redis_up gauge",
                f"netguardian_redis_up {redis_up}",
            ]
        return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """Structured JSON request logging + Request ID + Prometheus metrics."""

    async def dispatch(self, request: Request, call_next):
        req_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        start = time.perf_counter()
        status_code = 500
        err_cat = None

        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = req_id
            return response
        except Exception as exc:
            err_cat = type(exc).__name__
            raise
        finally:
            dur = time.perf_counter() - start
            metrics_registry.record_request(status_code, dur, request.url.path)
            log_record = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "request_id": req_id,
                "method": request.method,
                "endpoint": request.url.path,
                "status": status_code,
                "duration_ms": round(dur * 1000.0, 2),
                "environment": settings.ENVIRONMENT,
                "error_category": err_cat,
            }
            logger.info(sanitize_log_message(json.dumps(log_record)))
