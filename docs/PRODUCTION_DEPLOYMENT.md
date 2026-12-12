# Production Deployment Guide

## 1. Prerequisites
- Docker & Docker Compose v2
- TLS certificates (for HTTPS termination at Nginx or upstream load balancer)
- Provisioned `.env` with strong random values for `SECRET_KEY`, `INTEGRATION_ENCRYPTION_KEY`, `POSTGRES_PASSWORD`, `ADMIN_PASSWORD`, `ENGINEER_PASSWORD`, `VIEWER_PASSWORD`, and explicit `BACKEND_CORS_ORIGINS`.

## 2. HTTPS & TLS Configuration
- Terminate TLS 1.2/1.3 at the reverse proxy (`infra/nginx/nginx.conf` or cloud ALB).
- Enable HSTS (`Strict-Transport-Security`) only after HTTPS termination is verified end-to-end.
- Configure `TRUSTED_PROXIES` in `.env` so `X-Forwarded-For` is honored only from verified proxy IPs.

## 3. Startup
```powershell
docker compose up --build -d
docker compose ps
```
Verify `/health/ready` returns `status: ready` before routing live traffic.
