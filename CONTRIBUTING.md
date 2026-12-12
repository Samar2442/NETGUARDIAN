# Contributing to NETGUARDIAN

Thank you for contributing to NETGUARDIAN!

## Development Standards
1. **Security First:** Never commit `.env` files, API keys, passwords, or private keys. Preserve RBAC guards (`require_viewer`, `require_engineer`, `require_admin`) on all endpoints.
2. **Environment Isolation:** Keep `SIMULATION`, `LAB`, and `PRODUCTION` telemetry and remediation paths strictly separated. Never enable `ALLOW_PRODUCTION_EXECUTION` by default.
3. **Code Quality:**
   - Backend: Run `ruff check backend/app --select E9,F63,F7,F82` and `pytest -q tests` in `backend/`.
   - Frontend: Run `npm run build` (`tsc && vite build`) in `frontend/`.
   - Acceptance Demo: Run `python scripts/demo_runner.py` from the repository root.
4. **Pull Requests:** Include focused tests for any bug fix or new capability and update relevant documentation under `docs/`.
