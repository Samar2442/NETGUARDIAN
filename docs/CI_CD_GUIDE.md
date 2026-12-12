# CI/CD Pipeline Guide

Workflow definition: `.github/workflows/ci.yml`.

## Pipeline Stages
1. **Backend Security & Tests**: `ruff` lint, `bandit` static security scan, `pip-audit` dependency vulnerability scan, SQLite migration idempotency check, and `pytest -q backend/tests`.
2. **Frontend Build & Audit**: `npm ci`, `npx tsc --noEmit`, `npm run build`, and `npm audit --audit-level=high`.
3. **Secret Scan & Docker Verification**: `gitleaks` secret scan, `docker compose config -q`, and `docker compose build backend frontend`.
