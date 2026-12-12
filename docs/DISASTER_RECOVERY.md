# Disaster Recovery & Database Backup Guide

## 1. Automated Backup (`scripts/backup_database.ps1`)
Supports SQLite (`netguardian.db`) and PostgreSQL (`-PostgresUrl`), generating a `.sha256` integrity checksum and pruning backups older than `-RetentionDays`.
```powershell
.\scripts\backup_database.ps1 -DatabasePath D:\NETGUARDIAN\netguardian.db -BackupDir D:\NETGUARDIAN\backups -RetentionDays 14
```

## 2. Verified Restoration (`scripts/restore_database.ps1`)
Verifies the `.sha256` checksum, requires explicit operator confirmation (`RESTORE`), and creates a `.pre_restore_*.bak` safety copy before overwriting the target database.
```powershell
.\scripts\restore_database.ps1 -BackupFile D:\NETGUARDIAN\backups\netguardian_sqlite_20261212_070000.db
```
