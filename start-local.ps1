# HX TradeOS · 本机启动（SQL Server 版）
# 用法:  powershell -ExecutionPolicy Bypass -File d:\TradeOS\start-local.ps1
param(
    [int]$Port = 8010,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$backend = Join-Path $PSScriptRoot 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    Write-Host "找不到虚拟环境: $python" -ForegroundColor Red
    Write-Host "先执行:  C:\Python312\python.exe -m venv $backend\.venv" -ForegroundColor Yellow
    Write-Host "         $backend\.venv\Scripts\python.exe -m pip install -r $backend\requirements.txt" -ForegroundColor Yellow
    exit 1
}

$env:PYTHONPATH = $backend
$env:PYTHONUNBUFFERED = '1'
$env:PYTHONUTF8 = '1'
$env:FRONTEND_DIR = Join-Path $PSScriptRoot 'frontend'

Write-Host "启动 HX TradeOS  http://127.0.0.1:$Port" -ForegroundColor Cyan
Write-Host "数据库: SQL Server / tradeos  (连接参数见 backend\.env)" -ForegroundColor DarkGray

if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        param($url)
        Start-Sleep -Seconds 4
        Start-Process $url
    } -ArgumentList "http://127.0.0.1:$Port/entry.html" | Out-Null
}

Push-Location $backend
try {
    # 0.0.0.0：供 ERP 生产入口 iframe（a.hx268.com:8010）访问；本机仍可用 127.0.0.1:8010
    & $python -u -m uvicorn app.main:app --host 0.0.0.0 --port $Port
}
finally {
    Pop-Location
}