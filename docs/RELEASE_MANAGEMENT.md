# Release Management

## 1. Version & Build Metadata
- Application version (`APP_VERSION`) and build identifier (`BUILD_SHA`) are configured in `backend/app/core/config.py` and exposed to authenticated viewers via `GET /api/v1/system/deployment` (without leaking secrets or internal hostnames).

## 2. Pre-Release Checklist
- [ ] All backend unit, security, RBAC, and regression tests pass.
- [ ] `npx tsc --noEmit` and `npm run build` succeed.
- [ ] `run_safe_migrations` verified idempotent.
- [ ] Database backup taken prior to deployment (`scripts/backup_database.ps1`).
- [ ] `ALLOW_PRODUCTION_EXECUTION` confirmed `false` unless explicitly authorized.

## 3. Release Notes Template
```markdown
## Release vX.Y.Z
- **Summary**:
- **Security & Auth Changes**:
- **Database Migrations**:
- **Rollback Procedure**: Restore pre-release DB backup and redeploy previous image tag.
```
