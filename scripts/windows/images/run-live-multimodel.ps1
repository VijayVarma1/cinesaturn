<#
.SYNOPSIS
  Live multi-model acceptance through CineForge's API on this PC's GPU (backend\tools\live_multimodel.py), in an
  isolated studio under backend\data\test_output\live_multimodel\. Needs ComfyUI running (start CineForge).
  Phases: run | verify | discover
#>
param([string]$Phase = 'run', [string]$Model = 'sd_xl_base_1.0.safetensors',
      [string]$BackendPython = (Join-Path $env:USERPROFILE 'miniconda3\envs\cineforge\python.exe'))
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$out = Join-Path $Root 'backend\data\test_output\live_multimodel'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$log = Join-Path $out ("live_" + $Phase + "_" + (Get-Date -Format 'MMdd-HHmm') + ".log")
Write-Host "$(Get-Date -Format s) live multi-model ($Phase) -> $log"
$p = Start-Process -FilePath $BackendPython -ArgumentList "-s tools\live_multimodel.py $Phase --model $Model" -WorkingDirectory (Join-Path $Root 'backend') `
    -NoNewWindow -Wait -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
Write-Host "$(Get-Date -Format s) exit $($p.ExitCode)"
Get-Content -LiteralPath $log -Tail 40
