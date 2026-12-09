<#
.SYNOPSIS
  Voice Studio in the packaged 0.20.0 backend (backend\dist, the same files the installer ships): runtime
  configuration, model discovery, storage relocation, real generation, stop and restart. Uses a throw-away storage
  root under backend\data\test_output\voice\release\packaged; no administrator rights; no real user data.
#>
param([string]$BackendPython = (Join-Path $env:USERPROFILE 'miniconda3\envs\cineforge\python.exe'))
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$base = Join-Path $Root 'backend\data\test_output\voice\release\packaged'
if (Test-Path $base) { Remove-Item -Recurse -Force -LiteralPath $base }   # this script's own test folder only
New-Item -ItemType Directory -Force -Path $base | Out-Null
$exe = Join-Path $Root 'backend\dist\cineforge-backend\cineforge-backend.exe'
$a = "`"$(Join-Path $Root 'backend\tools\voice_packaged_check.py')`" --exe `"$exe`" --home `"$(Join-Path $base 'home')`" " +
     "--runtime `"$(Join-Path $Root 'ai-engine\voice')`" --bench `"$(Join-Path $Root 'backend\data\test_output\voice\bench')`" " +
     "--voice-data `"$(Join-Path $base 'VoiceData_relocated')`""
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Write-Host "Running elevated: $admin (this check needs no elevation)"
"elevated=$admin" | Set-Content -LiteralPath (Join-Path $base 'elevation.txt') -Encoding ascii
$p = Start-Process -FilePath $BackendPython -ArgumentList $a -NoNewWindow -Wait -PassThru `
    -RedirectStandardOutput (Join-Path $base 'packaged.log') -RedirectStandardError (Join-Path $base 'packaged.log.err')
Write-Host "packaged check exit $($p.ExitCode)"
