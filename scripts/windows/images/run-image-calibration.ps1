<#
.SYNOPSIS
  Image-generation diagnosis / calibration on this PC's GPU (backend\tools\image_calibration.py).
  Needs ComfyUI running (start CineForge, which starts it). Writes to backend\data\test_output\imagecal\.
#>
param([string]$Phase = 'leak', [string]$BackendPython = (Join-Path $env:USERPROFILE 'miniconda3\envs\cineforge\python.exe'))
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$out = Join-Path $Root 'backend\data\test_output\imagecal'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$log = Join-Path $out ("cal_" + $Phase + "_" + (Get-Date -Format 'MMdd-HHmm') + ".log")
Write-Host "$(Get-Date -Format s) image calibration ($Phase) -> $log"
$p = Start-Process -FilePath $BackendPython -ArgumentList "-s tools\image_calibration.py $Phase" -WorkingDirectory (Join-Path $Root 'backend') `
    -NoNewWindow -Wait -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
Write-Host "$(Get-Date -Format s) exit $($p.ExitCode)"
Get-Content -LiteralPath $log -Tail 30
