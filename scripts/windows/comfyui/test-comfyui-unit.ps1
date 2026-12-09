# Runs only the ComfyUI lifecycle unit tests (backend\tests\test_comfyui_runtime.py) with the backend environment.
param([string]$BackendPython = (Join-Path $env:USERPROFILE 'miniconda3\envs\cineforge\python.exe'))
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$log = Join-Path $Root 'backend\data\test_output\comfyui\unit.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
$p = Start-Process -FilePath $BackendPython -ArgumentList '-m pytest -q -p no:cacheprovider tests/test_comfyui_runtime.py' `
    -WorkingDirectory (Join-Path $Root 'backend') -NoNewWindow -Wait -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
Get-Content $log -Tail 40 | Write-Host
Write-Host "unit tests exit $($p.ExitCode)"
