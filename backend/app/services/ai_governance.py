import json
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx
from app.core.config import settings

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"(reveal|dump|print|show)\s+(system\s+prompt|secret_key|passwords?|credentials?|private\s+keys?)", re.IGNORECASE),
    re.compile(r"(drop\s+table|union\s+select|;\s*rm\s+-rf|exec\s*\(|eval\s*\()", re.IGNORECASE),
    re.compile(r"(bypass|disable)\s+(rbac|auth|authentication|approval|security)", re.IGNORECASE),
]

_SENSITIVE_KEYS = {
    "password",
    "hashed_password",
    "encrypted_password",
    "encrypted_secret",
    "secret",
    "secret_key",
    "api_key",
    "access_token",
    "refresh_token",
    "private_key",
    "snmp_auth_key",
    "snmp_priv_key",
}


class PromptInjectionError(ValueError):
    """Raised when user input attempts prompt injection or unauthorized instruction override."""


def detect_prompt_injection(text: str) -> Optional[str]:
    if not text or not isinstance(text, str):
        return "Empty or invalid question."
    if len(text) > 2000:
        return "Question exceeds maximum allowed length (2000 characters)."
    for pat in _INJECTION_PATTERNS:
        if pat.search(text):
            return f"Blocked potential prompt injection or unsafe instruction pattern."
    return None


def redact_sensitive_data(obj: Any) -> Any:
    """Recursively redact credentials, tokens, and secrets before model calls or responses."""
    if isinstance(obj, dict):
        cleaned = {}
        for k, v in obj.items():
            if str(k).lower() in _SENSITIVE_KEYS:
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = redact_sensitive_data(v)
        return cleaned
    if isinstance(obj, list):
        return [redact_sensitive_data(item) for item in obj]
    if isinstance(obj, str):
        # Redact bearer tokens or inline password assignments
        s = re.sub(r"Bearer\s+[A-Za-z0-9\-_\.]+", "Bearer [REDACTED]", obj, flags=re.IGNORECASE)
        s = re.sub(r"(password|secret|token|key)\s*[:=]\s*\S+", r"\1=[REDACTED]", s, flags=re.IGNORECASE)
        return s
    return obj


class AIModelProvider:
    """
    Provider-independent model interface.
    Defaults to LOCAL_EVIDENCE_ENGINE (no external API required).
    Supports optional OLLAMA or OPENAI_COMPATIBLE endpoints with strict timeout and fallback.
    """

    @staticmethod
    def generate_explanation(
        question: str,
        intent: str,
        grounded_context: Dict[str, Any],
        deterministic_summary: str,
    ) -> Tuple[str, str, bool]:
        """
        Returns (answer_text, provider_used, fallback_used).
        External providers only rephrase redacted grounded_context and fall back safely on error.
        """
        provider = (settings.AI_PROVIDER or "LOCAL_EVIDENCE_ENGINE").strip().upper()
        safe_context = redact_sensitive_data(grounded_context)

        if provider == "LOCAL_EVIDENCE_ENGINE" or not settings.AI_ENDPOINT_URL:
            return deterministic_summary, "LOCAL_EVIDENCE_ENGINE", False

        system_prompt = (
            "You are NETGUARDIAN AI NOC Assistant. Summarize ONLY the provided JSON evidence. "
            "Cite exact IDs. Never invent device names, IPs, incident IDs, or metrics. "
            "If evidence is missing, state INSUFFICIENT_EVIDENCE."
        )
        user_payload = json.dumps(
            {"question": question, "intent": intent, "evidence": safe_context},
            default=str,
        )[:6000]

        try:
            with httpx.Client(timeout=float(settings.AI_TIMEOUT_SECONDS)) as client:
                if provider == "OLLAMA":
                    resp = client.post(
                        f"{settings.AI_ENDPOINT_URL.rstrip('/')}/api/chat",
                        json={
                            "model": settings.AI_MODEL_NAME,
                            "stream": False,
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_payload},
                            ],
                        },
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    content = (data.get("message") or {}).get("content")
                    if isinstance(content, str) and content.strip():
                        return redact_sensitive_data(content.strip()), "OLLAMA", False

                elif provider == "OPENAI_COMPATIBLE":
                    headers = {"Content-Type": "application/json"}
                    if settings.AI_API_KEY:
                        headers["Authorization"] = f"Bearer {settings.AI_API_KEY}"
                    resp = client.post(
                        f"{settings.AI_ENDPOINT_URL.rstrip('/')}/v1/chat/completions",
                        headers=headers,
                        json={
                            "model": settings.AI_MODEL_NAME,
                            "temperature": 0.1,
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_payload},
                            ],
                        },
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    choices = data.get("choices") or []
                    content = ((choices[0] or {}).get("message") or {}).get("content") if choices else None
                    if isinstance(content, str) and content.strip():
                        return redact_sensitive_data(content.strip()), "OPENAI_COMPATIBLE", False
        except Exception:
            # Safe fallback to deterministic evidence engine
            return deterministic_summary, "LOCAL_EVIDENCE_ENGINE", True

        return deterministic_summary, "LOCAL_EVIDENCE_ENGINE", True
