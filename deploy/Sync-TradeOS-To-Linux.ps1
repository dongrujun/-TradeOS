<#
.SYNOPSIS
  Sync HX TradeOS to both Linux hosts (/opt/hx-tradeos) and (re)start systemd service.
  Does NOT touch weberp container / rebuild.
#>
[CmdletBinding()]
param(
    [string[]]$LinuxHosts = @('192.168.20.64', '10.66.66.6'),
    [string]$SshKey = "$env:USERPROFILE\.ssh\id_ed25519_ubuntu64",
    [string]$RemoteRoot = '/opt/hx-tradeos',
    [string]$LocalRoot = 'D:\TradeOS',
    [string]$SqlPasswordFile = 'D:\SourceCode\tmp\agent-scripts\tradeos-sql-pwd.txt',
    [string]$AiUpstream = 'http://a.hx268.com:8010',
    [string]$DbHost = '10.66.66.2',
    [int]$DbPort = 6388,
    [string]$PlatformMainDatabase = $env:ConnectionStrings__MainDatabase,
    [switch]$SkipPip
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path $SshKey)) { throw "SSH key not found: $SshKey" }
if (-not (Test-Path $SqlPasswordFile)) { throw "SQL password file missing: $SqlPasswordFile" }
$sqlPwd = (Get-Content -LiteralPath $SqlPasswordFile -Raw).Trim()
if ($sqlPwd.Length -lt 8) { throw 'SQL password too short' }

$tar = Join-Path $env:TEMP ("hx-tradeos-{0}.tgz" -f [guid]::NewGuid().ToString('N'))
$stage = Join-Path $env:TEMP ("hx-tradeos-stage-{0}" -f [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $stage | Out-Null

# Stage without venv / caches
$robolog = Join-Path $env:TEMP 'hx-tradeos-robo.log'
& robocopy $LocalRoot $stage /MIR /XD .git .venv backend\.venv __pycache__ .cursor node_modules /XF *.pyc /NFL /NDL /NJH /NJS /nc /ns /np | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy failed: $LASTEXITCODE" }

Push-Location $stage
try {
    tar -czf $tar --exclude='.git' --exclude='.venv' --exclude='backend/.venv' .
} finally {
    Pop-Location
}

foreach ($h in $LinuxHosts) {
    Write-Host "=== deploy $h ===" -ForegroundColor Cyan
    $frontendUrl = if ($h -eq '10.66.66.6') { 'https://www.hx158.com/tradeos' } else { 'https://b.hx268.com/tradeos' }
    $erpApi = if ($h -eq '10.66.66.6') { 'https://api.hx158.com/api' } else { 'https://b-api.hx268.com/api' }
    $erpOrigin = if ($h -eq '10.66.66.6') { 'https://www.hx158.com' } else { 'https://b.hx268.com' }

    scp -i $SshKey -o BatchMode=yes $tar "root@${h}:/tmp/hx-tradeos.tgz"
    if ($LASTEXITCODE -ne 0) { throw "scp failed for $h" }

    $remote = @"
set -euo pipefail
mkdir -p $RemoteRoot
tar -xzf /tmp/hx-tradeos.tgz -C $RemoteRoot
rm -f /tmp/hx-tradeos.tgz
# Never keep Windows developer .env from the tarball
rm -f $RemoteRoot/backend/.env
cd $RemoteRoot/backend
PIP_INDEX=https://mirrors.aliyun.com/pypi/simple/
if [ ! -x .venv/bin/python ]; then
  rm -rf .venv
  if python3 -m venv .venv 2>/tmp/venv.err; then
    true
  else
    python3 -m venv --without-pip .venv
    curl -fsSL https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py
    .venv/bin/python /tmp/get-pip.py
  fi
fi
if [ '$SkipPip' != 'True' ]; then
  .venv/bin/pip install -q -U pip -i `$PIP_INDEX
  REQ=requirements-linux.txt
  [ -f `$REQ ] || REQ=requirements.txt
  .venv/bin/pip install -q -r `$REQ -i `$PIP_INDEX
fi
cat > $RemoteRoot/backend/.env <<'ENVEOF'
APP_NAME=HX TradeOS
APP_ENV=production
APP_HOST=127.0.0.1
APP_PORT=8010
APP_PUBLIC_BASE_URL=$frontendUrl
LOG_LEVEL=INFO
CORS_ORIGINS=https://b.hx268.com,https://www.hx158.com,https://a.hx268.com,http://a.hx268.com,http://127.0.0.1:8010
DB_DIALECT=mssql
DB_HOST=$DbHost
DB_PORT=$DbPort
DB_USER=tradeos_app
DB_PASSWORD=$sqlPwd
DB_NAME=tradeos
DB_TRUSTED=false
ODBC_DRIVER=ODBC Driver 18 for SQL Server
FRONTEND_DIR=$RemoteRoot/frontend
TRADEOS_PUBLIC_BASE_PATH=/tradeos
TRADEOS_AI_UPSTREAM=$AiUpstream
TRADEOS_AI_UPSTREAM_TIMEOUT=120
TRADEOS_ERP_TICKET_SECRET=tradeos-dev-ticket-key-change-me
TRADEOS_ENTERPRISE_DB=1
TRADEOS_TABLE_PREFIX=trade_
ConnectionStrings__MainDatabase=$PlatformMainDatabase
ERP_API_BASE=$erpApi
ERP_ORIGIN=$erpOrigin
ERP_TIMEOUT=30
ENVEOF
chmod 600 $RemoteRoot/backend/.env
cp -f $RemoteRoot/deploy/hx-tradeos.service /etc/systemd/system/hx-tradeos.service
systemctl daemon-reload
systemctl enable hx-tradeos
systemctl restart hx-tradeos
sleep 2
systemctl is-active hx-tradeos
curl -fsS http://127.0.0.1:8010/health
echo
curl -fsS http://127.0.0.1:8010/db-check
echo
"@
    # Write remote script LF
    $remotePath = "d:\SourceCode\tmp\agent-scripts\remote-deploy-$h.sh"
    $remote = $remote -replace "`r`n", "`n"
    [IO.File]::WriteAllText($remotePath, $remote)
    scp -i $SshKey -o BatchMode=yes $remotePath "root@${h}:/tmp/remote-deploy-tradeos.sh"
    ssh -i $SshKey -o BatchMode=yes "root@$h" "sed -i 's/\r$//' /tmp/remote-deploy-tradeos.sh; bash /tmp/remote-deploy-tradeos.sh; rm -f /tmp/remote-deploy-tradeos.sh"
    if ($LASTEXITCODE -ne 0) { throw "remote deploy failed on $h" }
    Write-Host "DONE $h" -ForegroundColor Green
}

Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue
Remove-Item -Force $tar -ErrorAction SilentlyContinue
Write-Host 'ALL_DONE' -ForegroundColor Green
