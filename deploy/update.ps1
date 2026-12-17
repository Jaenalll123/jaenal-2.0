# Update aplikasi ke VPS dari laptop (Windows PowerShell)
#
# Pemakaian:
#   .\deploy\update.ps1 -Vps 203.0.113.10 -User ubuntu
#   .\deploy\update.ps1 -Vps asisten.domainanda.com -User asisten -Path /opt/asisten-data
#
# Yang dilakukan:
#   1. Membuat arsip kode (tanpa data/.venv/laporan)
#   2. Upload ke VPS via scp
#   3. Extract di server, install dependensi, restart service

param(
  [Parameter(Mandatory = $true)] [string]$Vps,
  [string]$User = "ubuntu",
  [string]$Path = "/opt/asisten-data",
  [string]$Service = "asisten"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$tmp = Join-Path $env:TEMP ("asisten_" + (Get-Date -Format "yyyyMMdd_HHmmss") + ".tar.gz")

Write-Host "==> Membuat arsip kode..."
Push-Location $root
try {
  tar -czf $tmp --exclude=.git --exclude=.venv --exclude=__pycache__ `
      --exclude=data --exclude=laporan --exclude=".dsh-office-*" `
      --exclude=cloudflared.exe --exclude=.env .
} finally { Pop-Location }

Write-Host "==> Upload ke ${User}@${Vps}..."
scp $tmp "${User}@${Vps}:/tmp/asisten_update.tar.gz"

Write-Host "==> Extract & restart di server..."
ssh "${User}@${Vps}" @"
set -e
cd $Path
tar -xzf /tmp/asisten_update.tar.gz
if [ -d .venv ]; then .venv/bin/pip install -q -r requirements.txt; fi
sudo systemctl restart $Service
rm -f /tmp/asisten_update.tar.gz
sudo systemctl is-active $Service
"@

Remove-Item $tmp -ErrorAction SilentlyContinue
Write-Host "==> Selesai. Cek: https://$Vps" -ForegroundColor Green
