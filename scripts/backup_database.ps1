param(
    [string]$DatabasePath = "D:\NETGUARDIAN\netguardian.db",
    [string]$BackupDir = "D:\NETGUARDIAN\backups",
    [int]$RetentionDays = 14,
    [string]$PostgresUrl = ""
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $BackupDir)) {
    New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
}

$timestamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd_HHmmss")

if ($PostgresUrl -ne "") {
    $outFile = Join-Path $BackupDir "netguardian_pg_$timestamp.sql"
    Write-Host "[*] Running pg_dump to $outFile..."
    pg_dump $PostgresUrl -f $outFile
} else {
    if (-not (Test-Path $DatabasePath)) {
        throw "SQLite database not found at $DatabasePath"
    }
    $outFile = Join-Path $BackupDir "netguardian_sqlite_$timestamp.db"
    Write-Host "[*] Backing up SQLite database to $outFile..."
    Copy-Item -Path $DatabasePath -Destination $outFile -Force
}

$hash = (Get-FileHash -Path $outFile -Algorithm SHA256).Hash.ToLower()
$checksumFile = "$outFile.sha256"
Set-Content -Path $checksumFile -Value "$hash  $(Split-Path $outFile -Leaf)"

# Prune backups older than RetentionDays
$cutoff = (Get-Date).AddDays(-$RetentionDays)
Get-ChildItem -Path $BackupDir -File | Where-Object { $_.LastWriteTime -lt $cutoff } | Remove-Item -Force

Write-Host "[+] Backup complete: $outFile"
Write-Host "[+] SHA-256: $hash"
