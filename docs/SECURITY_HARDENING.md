# Security Hardening Guide

## 1. Distributed Rate Limiting
- `backend/app/core/rate_limit.py` implements `RedisRateLimiter` using atomic Redis pipelines (`INCR` + `EXPIRE` + `SETEX` cooldown) across multiple backend workers.
- Separate limiters protect: `login`, `remediation`, `integration`, and `sensitive` endpoints.
- **Redis Failure Behavior**: If Redis is unreachable, `RedisRateLimiter` fails safely into a strict local fallback (`max_attempts // 2` in `PROD`), never granting unlimited unthrottled access.

## 2. JWT Session Management & Revocation
- `UserSession` tracks `jti`, IP, user agent, expiration, and `is_revoked`.
- `RefreshToken` stores only SHA-256 hashes of refresh tokens (never raw tokens) and enforces rotation + reuse detection (reusing an already-consumed refresh token revokes the entire token family and active sessions).
- `/api/v1/auth/logout` revokes the current session; `/api/v1/auth/change-password` revokes all active sessions for the user; admins can revoke sessions via `/api/v1/auth/sessions/{id}/revoke` and `/api/v1/auth/users/{id}/revoke-sessions`.

## 3. Secrets & Cryptography
- `SECRET_KEY` and `INTEGRATION_ENCRYPTION_KEY` must be provided via environment variables in `PROD` (never committed to Git).
- `CredentialVault` encrypts device/lab secrets using Fernet (`INTEGRATION_ENCRYPTION_KEY`).
- Secret rotation: provision a new key, re-encrypt `CredentialVault` entries, and revoke active sessions.
- `ObservabilityMiddleware` applies `sanitize_log_message()` to redact passwords, tokens, and SNMP secrets from structured logs.
