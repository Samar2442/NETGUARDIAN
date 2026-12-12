param(
    [Parameter(Mandatory=$true)][string]$BackupFile,
    [string]$TargetDatabasePath = "D:\NETGUARDIAN\netguardian.db",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $BackupFile)) {
    throw "Backup file not found: $BackupFile"
}

$checksumFile = "$BackupFile.sha256"
if (Test-Path $checksumFile) {
    $expected = ((Get-Content $checksumFile -Raw).Trim() -split "\s+")[0].ToLower()
    $actual = (Get-FileHash -Path $BackupFile -Algorithm SHA256).Hash.ToLower()
    if ($expected -ne $actual) {
        throw "Backup checksum verification FAILED! Expected $expected, got $actual."
    }
    Write-Host "[+] Backup SHA-256 integrity verified."
}

if (-not $Force) {
    $confirm = Read-Host "WARNING: This will overwrite $TargetDatabasePath. Type 'RESTORE' to continue"
    if ($confirm -ne "RESTORE") {
        Write-Host "[!] Restoration cancelled by operator."
        exit 1
    }
}

if (Test-Path $TargetDatabasePath) {
    $safetyCopy = "$TargetDatabasePath.pre_restore_$(Get-Date -Format 'yyyyMMdd_HHmmss').bak"
    Copy-Item -Path $TargetDatabasePath -Destination $safetyCopy -Force
    Write-Host "[*] Created pre-restore safety backup at $safetyCopy"
}

Copy-Item -Path $BackupFile -Destination $TargetDatabasePath -Force
Write-Host "[+] Database restored successfully from $BackupFile"
