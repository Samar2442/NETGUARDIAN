import time
import math
import logging
import threading
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple
from fastapi import HTTPException, Request, status
from app.core.config import settings

logger = logging.getLogger("netguardian.ratelimit")


class BaseRateLimiter(ABC):
    @abstractmethod
    def is_blocked(self, key: str) -> Tuple[bool, int]:
        """Return (is_blocked, retry_after_seconds)."""
        pass

    @abstractmethod
    def record_failure(self, key: str) -> Tuple[bool, int]:
        """Record a failed attempt. Return (is_now_blocked, retry_after_seconds)."""
        pass

    @abstractmethod
    def reset(self, key: str) -> None:
        """Reset failed attempt counters upon successful authentication."""
        pass


class MemoryRateLimiter(BaseRateLimiter):
    """
    In-memory, thread-safe rate limiter implementing sliding-window failure tracking
    and temporary cooldown periods.
    """

    def __init__(
        self,
        max_attempts: int = 5,
        window_seconds: int = 60,
        cooldown_seconds: int = 300,
    ):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.cooldown_seconds = cooldown_seconds
        self._lock = threading.Lock()
        self._attempts: Dict[str, List[float]] = {}
        self._cooldowns: Dict[str, float] = {}

    def _cleanup_old_attempts(self, key: str, now: float):
        if key in self._attempts:
            cutoff = now - self.window_seconds
            self._attempts[key] = [t for t in self._attempts[key] if t > cutoff]
            if not self._attempts[key]:
                del self._attempts[key]

    def is_blocked(self, key: str) -> Tuple[bool, int]:
        now = time.time()
        with self._lock:
            if key in self._cooldowns:
                cooldown_until = self._cooldowns[key]
                if now < cooldown_until:
                    retry_after = int(math.ceil(cooldown_until - now))
                    return True, max(1, retry_after)
                else:
                    del self._cooldowns[key]

            self._cleanup_old_attempts(key, now)
            attempts = self._attempts.get(key, [])
            if len(attempts) >= self.max_attempts:
                self._cooldowns[key] = now + self.cooldown_seconds
                return True, self.cooldown_seconds

            return False, 0

    def record_failure(self, key: str) -> Tuple[bool, int]:
        now = time.time()
        with self._lock:
            self._cleanup_old_attempts(key, now)
            if key not in self._attempts:
                self._attempts[key] = []
            self._attempts[key].append(now)

            if len(self._attempts[key]) >= self.max_attempts:
                self._cooldowns[key] = now + self.cooldown_seconds
                logger.warning(
                    f"Rate limit triggered for key='{key}'. "
                    f"Attempts: {len(self._attempts[key])}. Cooldown: {self.cooldown_seconds}s."
                )
                return True, self.cooldown_seconds

            return False, 0

    def reset(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)
            self._cooldowns.pop(key, None)

    def clear_all(self) -> None:
        with self._lock:
            self._attempts.clear()
            self._cooldowns.clear()


class RedisRateLimiter(BaseRateLimiter):
    """
    Distributed Redis-backed rate limiter using atomic Redis operations.
    If Redis becomes unavailable:
    - In PROD with RATE_LIMIT_FAIL_CLOSED_PROD=True: enforces a strict local fallback
      (never granting unlimited access).
    - In DEV: falls back to MemoryRateLimiter.
    """

    def __init__(
        self,
        namespace: str = "login",
        max_attempts: int = 5,
        window_seconds: int = 60,
        cooldown_seconds: int = 300,
        redis_url: Optional[str] = None,
        redis_client=None,
    ):
        self.namespace = namespace
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.cooldown_seconds = cooldown_seconds
        self.redis_url = redis_url or settings.REDIS_URL
        self._client = redis_client
        # Strict fallback limiter (half max_attempts in PROD when Redis is down)
        fallback_attempts = max(1, max_attempts // 2) if settings.ENVIRONMENT == "PROD" else max_attempts
        self._fallback = MemoryRateLimiter(
            max_attempts=fallback_attempts,
            window_seconds=window_seconds,
            cooldown_seconds=cooldown_seconds,
        )

    def _get_client(self):
        if self._client is not None:
            return self._client
        if not self.redis_url:
            return None
        import redis
        self._client = redis.Redis.from_url(
            self.redis_url,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
            decode_responses=True,
        )
        return self._client

    def _keys(self, key: str) -> Tuple[str, str]:
        return (
            f"ng:rl:{self.namespace}:cnt:{key}",
            f"ng:rl:{self.namespace}:cd:{key}",
        )

    def is_blocked(self, key: str) -> Tuple[bool, int]:
        cnt_key, cd_key = self._keys(key)
        try:
            client = self._get_client()
            if client is None:
                return self._fallback.is_blocked(key)
            ttl = client.ttl(cd_key)
            if ttl and ttl > 0:
                return True, int(ttl)
            cnt = client.get(cnt_key)
            if cnt and int(cnt) >= self.max_attempts:
                client.setex(cd_key, self.cooldown_seconds, "1")
                return True, self.cooldown_seconds
            return False, 0
        except Exception as exc:
            logger.warning(f"Redis unavailable in is_blocked ({self.namespace}); using safe fallback: {exc}")
            if settings.ENVIRONMENT == "PROD" and settings.RATE_LIMIT_FAIL_CLOSED_PROD:
                # Strict fallback: never allow unlimited access
                return self._fallback.is_blocked(key)
            return self._fallback.is_blocked(key)

    def record_failure(self, key: str) -> Tuple[bool, int]:
        cnt_key, cd_key = self._keys(key)
        try:
            client = self._get_client()
            if client is None:
                return self._fallback.record_failure(key)
            pipe = client.pipeline()
            pipe.incr(cnt_key)
            pipe.expire(cnt_key, self.window_seconds)
            count, _ = pipe.execute()
            if int(count) >= self.max_attempts:
                client.setex(cd_key, self.cooldown_seconds, "1")
                return True, self.cooldown_seconds
            return False, 0
        except Exception as exc:
            logger.warning(f"Redis unavailable in record_failure ({self.namespace}); using safe fallback: {exc}")
            return self._fallback.record_failure(key)

    def reset(self, key: str) -> None:
        cnt_key, cd_key = self._keys(key)
        try:
            client = self._get_client()
            if client is not None:
                client.delete(cnt_key, cd_key)
        except Exception:
            pass
        self._fallback.reset(key)

    def clear_all(self) -> None:
        self._fallback.clear_all()


def _build_limiter(namespace: str, max_attempts: int, window_seconds: int, cooldown_seconds: int) -> BaseRateLimiter:
    if settings.LOGIN_RATE_LIMIT_BACKEND.lower() == "redis" or settings.REDIS_URL:
        return RedisRateLimiter(
            namespace=namespace,
            max_attempts=max_attempts,
            window_seconds=window_seconds,
            cooldown_seconds=cooldown_seconds,
        )
    return MemoryRateLimiter(
        max_attempts=max_attempts,
        window_seconds=window_seconds,
        cooldown_seconds=cooldown_seconds,
    )


# Global rate limiters by security domain
login_rate_limiter = _build_limiter(
    namespace="login",
    max_attempts=settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
    window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    cooldown_seconds=settings.LOGIN_RATE_LIMIT_COOLDOWN_SECONDS,
)
remediation_rate_limiter = _build_limiter("remediation", max_attempts=20, window_seconds=60, cooldown_seconds=120)
integration_rate_limiter = _build_limiter("integration", max_attempts=30, window_seconds=60, cooldown_seconds=120)
sensitive_rate_limiter = _build_limiter("sensitive", max_attempts=15, window_seconds=60, cooldown_seconds=180)


def enforce_endpoint_rate_limit(limiter: BaseRateLimiter, scope: str):
    """FastAPI dependency enforcing rate limits on sensitive/remediation/integration endpoints."""
    def _checker(request: Request):
        ip = get_client_ip(request) if request else "127.0.0.1"
        key = f"{scope}:{ip}"
        blocked, retry_after = limiter.is_blocked(key)
        if blocked:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for {scope}. Please retry later.",
                headers={"Retry-After": str(retry_after)},
            )
        limiter.record_failure(key)
    return _checker


def check_redis_health() -> dict:
    if not settings.REDIS_URL:
        return {"status": "not_configured", "backend": settings.LOGIN_RATE_LIMIT_BACKEND}
    try:
        import redis
        client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=1.5, socket_timeout=1.5)
        ok = client.ping()
        return {"status": "healthy" if ok else "unhealthy", "backend": "redis"}
    except Exception as exc:
        return {"status": "unhealthy", "backend": "redis", "error": str(exc)[:120]}


def get_client_ip(request: Request) -> str:
    """
    Resolve client IP address securely.
    Only honors X-Forwarded-For if client directly connects from an IP
    explicitly listed in settings.TRUSTED_PROXIES.
    """
    direct_ip = request.client.host if request.client else "127.0.0.1"
    if direct_ip in settings.TRUSTED_PROXIES:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            ips = [ip.strip() for ip in forwarded.split(",") if ip.strip()]
            if ips:
                return ips[0]
    return direct_ip


def normalize_username(username: str) -> str:
    """Case-insensitive normalized username identifier for rate limiting."""
    return username.strip().lower()
