<#
.SYNOPSIS
  Full acceptance of the INSTALLED 1.0.0 service on an isolated storage root (v1_installed_check.py): workflows,
  Voice Studio EN/HI/GU, exports, restart, backup, restore with hashes. Needs the synthetic references from
  run-voice-benchmark.ps1 -Steps refs. The real installation's storage is not touched.
#>
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$out = Join-Path $Root 'backend\data\test_output\acceptance_v1'
$home1 = Join-Path $out 'installed_root'
foreach ($p in @($home1, "${home1}_restored")) { if (Test-Path $p) { Remove-Item -Recurse -Force -LiteralPath $p } }   # this script's own test roots
New-Item -ItemType Directory -Force -Path $out | Out-Null
$py = Join-Path $env:USERPROFILE 'miniconda3\envs\cineforge\python.exe'
$exe = Join-Path $env:LOCALAPPDATA 'CineForge AI Studio\backend\cineforge-backend.exe'
$a = "`"$(Join-Path $Root 'backend\tools\v1_installed_check.py')`" --exe `"$exe`" --home `"$home1`" --runtime `"$(Join-Path $Root 'ai-engine\voice')`" " +
     "--refs `"$(Join-Path $Root 'backend\data\test_output\voice\bench\references')`" --out `"$out`""
$p = Start-Process -FilePath $py -ArgumentList $a -NoNewWindow -Wait -PassThru -RedirectStandardOutput (Join-Path $out 'installed_check.log') -RedirectStandardError (Join-Path $out 'installed_check.err')
Get-Content (Join-Path $out 'installed_check.log') | Write-Host
Write-Host "installed acceptance exit $($p.ExitCode)"
