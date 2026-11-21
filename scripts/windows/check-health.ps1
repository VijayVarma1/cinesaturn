<#
.SYNOPSIS
  Show the health of the backend and its engines (read-only).
#>
param([string]$Base = 'http://127.0.0.1:8000')
$ErrorActionPreference = 'Stop'
function Get-Json([string]$Path) {
    try { return Invoke-RestMethod -Uri ($Base + $Path) -TimeoutSec 15 } catch { return $null }
}
$h = Get-Json '/api/health'
if (-not $h) { Write-Host "Backend: NOT REACHABLE at $Base (start it with start-backend.ps1)" -ForegroundColor Red; exit 1 }
Write-Host ("Backend : {0} {1}  database {2}  schema {3}  workflows {4}" -f $h.service, $h.version, $h.database, $h.schema_revision, $h.workflows) -ForegroundColor Green
$d = Get-Json '/api/system/diagnostics'
if ($d) {
    foreach ($e in $d.engines) {
        # optional engines (e.g. Piper with no voices installed) being offline is not a fault
        $role = if ($e.required -eq $false) { '(optional)' } else { '' }
        Write-Host ("Engine  : {0,-12} {1,-8} {2,-10} {3}" -f $e.name, $e.status, $role, $e.version)
    }
    Write-Host ("GPU     : owner {0}, {1} / {2} MiB used" -f $d.gpu.state, $d.gpu.used_mib, $d.gpu.total_mib)
    Write-Host ("Disk    : {0} GB free of {1} GB on the data drive; studio data {2} GB" -f $d.disk.free_gb, $d.disk.total_gb, $d.disk.studio_gb)
    Write-Host ("Errors  : {0} failed job(s) in the last 24 h, {1} error line(s) in the current log" -f $d.recent.failed_jobs_24h, $d.recent.log_errors)
    if ($d.problems -and $d.problems.Count -gt 0) {
        foreach ($p in $d.problems) { Write-Host ("Attention: " + $p) -ForegroundColor Yellow }
    } else { Write-Host 'Status  : all required engines online, nothing needs attention' -ForegroundColor Green }
} else {
    Write-Host 'Diagnostics endpoint not available (older backend?).' -ForegroundColor Yellow
}
