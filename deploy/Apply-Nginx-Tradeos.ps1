<#
.SYNOPSIS
  Inject /tradeos/ reverse-proxy into the LIVE weberp nginx conf (bind-mounted) on both hosts and reload.
  Host 1: /opt/weberp/nginx/weberp.conf
  Host 2: /opt/weberp-build/nginx.conf
  Also ensures ufw allows 172.17.0.0/16 → :8010 (docker bridge → host TradeOS).
#>
[CmdletBinding()]
param(
    [string]$SshKey = "$env:USERPROFILE\.ssh\id_ed25519_ubuntu64",
    [string]$SnippetLocal = 'D:\TradeOS\deploy\nginx-tradeos-location.conf'
)

$ErrorActionPreference = 'Stop'
$snippet = (Get-Content -LiteralPath $SnippetLocal -Raw) -replace "`r`n", "`n"
$fixScript = Get-Content -LiteralPath 'D:\SourceCode\tmp\agent-scripts\fix-nginx-tradeos.sh' -Raw -ErrorAction SilentlyContinue
if (-not $fixScript) {
    throw 'Missing fix-nginx-tradeos.sh — run once from agent-scripts or re-create from prior deploy.'
}

$targets = @(
    @{ Host = '192.168.20.64'; Conf = '/opt/weberp/nginx/weberp.conf'; Hdr = 'b.hx268.com'; Lan = '192.168.20.0/24' }
    @{ Host = '10.66.66.6'; Conf = '/opt/weberp-build/nginx.conf'; Hdr = 'www.hx158.com'; Lan = '10.66.66.0/24' }
)

foreach ($t in $targets) {
    Write-Host "=== nginx tradeos $($t.Host) ===" -ForegroundColor Cyan
    scp -i $SshKey -o BatchMode=yes $SnippetLocal "root@$($t.Host):/tmp/nginx-tradeos-location.conf"
    scp -i $SshKey -o BatchMode=yes 'D:\SourceCode\tmp\agent-scripts\fix-nginx-tradeos.sh' "root@$($t.Host):/tmp/fix-nginx-tradeos.sh"
    ssh -i $SshKey -o BatchMode=yes "root@$($t.Host)" @"
set -e
ufw allow from 172.17.0.0/16 to any port 8010 proto tcp comment 'TradeOS via weberp nginx' || true
ufw allow from $($t.Lan) to any port 8010 proto tcp comment 'TradeOS LAN health' || true
sed -i 's/\r`$//' /tmp/fix-nginx-tradeos.sh
bash /tmp/fix-nginx-tradeos.sh '$($t.Conf)' '$($t.Hdr)'
"@
    if ($LASTEXITCODE -ne 0) { throw "nginx apply failed on $($t.Host)" }
}
Write-Host 'NGINX_DONE' -ForegroundColor Green
