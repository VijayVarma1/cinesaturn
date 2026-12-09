<#
.SYNOPSIS
  Live acceptance of AI Director concept editing with the local Qwen3 14B (Ollama must be running).
  Uses an isolated database under backend\data\test_output\concepts\<run>\; the studio's own data is not opened.
#>
param([string]$BackendPython = (Join-Path $env:USERPROFILE 'miniconda3\envs\cineforge\python.exe'))
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$out = Join-Path $Root 'backend\data\test_output\concepts'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$log = Join-Path $out ("live_" + (Get-Date -Format 'MMdd-HHmm') + ".log")
Write-Host "$(Get-Date -Format s) concept editing live acceptance -> $log"
$p = Start-Process -FilePath $BackendPython -ArgumentList '-s tools\concept_editing_live.py' -WorkingDirectory (Join-Path $Root 'backend') `
    -NoNewWindow -Wait -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
Write-Host "$(Get-Date -Format s) exit $($p.ExitCode)"
Get-Content -LiteralPath $log -Tail 40
