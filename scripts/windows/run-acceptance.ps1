<#
.SYNOPSIS
  Phase 10: run the film-workflow acceptance scenarios against the INSTALLED CineForge app.
.DESCRIPTION
  Reads the running app's address from <storage root>\runtime\runtime.json, checks its health, then runs each
  scenario in backend\tools\acceptance\scenarios (one dedicated "[ACCEPTANCE]" project each) with the acceptance
  runner. Approvals are given only inside those test projects (-OperatorApproves), recorded as "without visual or
  aural inspection"; human acceptance is a separate step. Nothing outside the test projects is touched.
  Reports: backend\data\test_output\acceptance\phase10\ (not committed).
.EXAMPLE
  .\scripts\windows\run-acceptance.ps1 -OperatorApproves
  .\scripts\windows\run-acceptance.ps1 -Only product_explainer,ai_filmmaking -OperatorApproves
#>
param(
    [string[]]$Only,
    [switch]$OperatorApproves,
    [string]$ReviewDir,          # Phase 11: a person reviews portraits, frames, clips and the film through this folder
    [string]$StorageRoot = (Join-Path $env:LOCALAPPDATA 'CineForgeStudio'),
    [string]$CondaEnv = 'cineforge'
)
. (Join-Path $PSScriptRoot '_common.ps1')
Assert-Conda

$runtime = Join-Path $StorageRoot 'runtime\runtime.json'
if (-not (Test-Path -LiteralPath $runtime)) { throw "CineForge is not running (no $runtime). Start CineForge AI Studio first." }
$info = Get-Content -LiteralPath $runtime -Raw | ConvertFrom-Json
$base = $info.url
$health = Invoke-RestMethod -Uri "$base/api/health" -TimeoutSec 15
Write-Host ("Installed app {0} at {1}: {2}, schema {3}, {4} workflows" -f $info.version, $base, $health.status, $health.schema_revision, $health.workflows) -ForegroundColor Green
& (Join-Path $PSScriptRoot 'check-health.ps1') -Base $base

$backend = Join-Path $Root 'backend'
$out = Join-Path $backend 'data\test_output\acceptance\phase10'
$scenarios = Get-ChildItem -LiteralPath (Join-Path $backend 'tools\acceptance\scenarios') -Filter *.json | Sort-Object Name
if ($Only) { $scenarios = $scenarios | Where-Object { $Only -contains $_.BaseName } }
if (-not $scenarios) { throw 'No scenarios selected.' }

$approve = @(); if ($OperatorApproves) { $approve = @('--operator-approves') }
if ($ReviewDir) { New-Item -ItemType Directory -Force -Path $ReviewDir | Out-Null; $approve += @('--review-dir', $ReviewDir) }
$summary = @()
Push-Location -LiteralPath $backend
try {
    foreach ($s in $scenarios) {
        Write-Host ("`n=== {0} ({1}) ===" -f $s.BaseName, (Get-Date -Format 'HH:mm:ss')) -ForegroundColor Cyan
        $t = [Diagnostics.Stopwatch]::StartNew()
        conda run -n $CondaEnv --no-capture-output python -m tools.acceptance.runner $s.FullName --base-url $base --out $out @approve
        $summary += [pscustomobject]@{ Scenario = $s.BaseName; Minutes = [math]::Round($t.Elapsed.TotalMinutes, 1); Exit = $LASTEXITCODE }
    }
} finally { Pop-Location }
Write-Host "`nSummary" -ForegroundColor Cyan
$summary | Format-Table -AutoSize
Write-Host "Reports: $out"
