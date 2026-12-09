<#
.SYNOPSIS
  Real-ComfyUI lifecycle acceptance (backend\tools\comfyui_lifecycle_check.py) on throw-away storage roots under
  backend\data\test_output\comfyui\. ComfyUI must not be running before the test. No user data is touched.
.PARAMETER Mode
  source (cineforge_desktop.py from the source tree), uvicorn (development server), packaged (backend\dist exe or -Exe)
#>
param([ValidateSet('source', 'uvicorn', 'packaged')][string]$Mode = 'source', [string]$Exe = '', [switch]$GpuStage,
      [string]$BackendPython = (Join-Path $env:USERPROFILE 'miniconda3\envs\cineforge\python.exe'))
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$base = Join-Path $Root 'backend\data\test_output\comfyui'
$home1 = Join-Path $base "home_$Mode"
if (Test-Path $home1) { Remove-Item -Recurse -Force -LiteralPath $home1 }   # this script's own test root
New-Item -ItemType Directory -Force -Path $home1 | Out-Null
if ($Mode -eq 'packaged' -and -not $Exe) { $Exe = Join-Path $Root 'backend\dist\cineforge-backend\cineforge-backend.exe' }
$a = "-s `"$(Join-Path $Root 'backend\tools\comfyui_lifecycle_check.py')`" --mode $Mode --home `"$home1`" --out `"$base`""
if ($Exe) { $a += " --exe `"$Exe`"" }
if ($GpuStage) { $a += ' --gpu-stage' }
$log = Join-Path $base "lifecycle_$Mode.log"
$p = Start-Process -FilePath $BackendPython -ArgumentList $a -WorkingDirectory (Join-Path $Root 'backend') -NoNewWindow -Wait -PassThru `
    -RedirectStandardOutput $log -RedirectStandardError "$log.err"
Get-Content $log | Write-Host
Write-Host "lifecycle ($Mode) exit $($p.ExitCode)"
