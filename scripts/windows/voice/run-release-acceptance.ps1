<#
.SYNOPSIS
  Voice Studio release acceptance on this workstation: film integration, full backup -> isolated restore,
  and the real GPU handover (Maya -> ComfyUI image -> Maya, plus Ollama). Separate databases and folders under
  backend\data\test_output\voice\release\<stage>; real projects, database and backups are not used.
  For the GPU stage ComfyUI is started in its own window if it is not running, and stopped again afterwards.
#>
param([string[]]$Stages = @('film,backup,gpu'),
      [string]$BackendPython = (Join-Path $env:USERPROFILE 'miniconda3\envs\cineforge\python.exe'))
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$base = Join-Path $Root 'backend\data\test_output\voice\release'
New-Item -ItemType Directory -Force -Path $base | Out-Null
$runtime = Join-Path $Root 'ai-engine\voice'
$bench = Join-Path $Root 'backend\data\test_output\voice\bench'
$tool = Join-Path $Root 'backend\tools\voice_release_acceptance.py'
$env:PYTHONUTF8 = '1'
function ComfyUp { try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 http://127.0.0.1:8188/queue | Out-Null; return $true } catch { return $false } }
foreach ($stage in (($Stages -join ',').Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ })) {
    $started = $null
    if ($stage -eq 'gpu' -and -not (ComfyUp)) {
        $clog = Join-Path $base 'comfyui.log'
        $started = Start-Process powershell.exe -ArgumentList '-NoLogo', '-ExecutionPolicy', 'Bypass', '-File', "`"$(Join-Path $PSScriptRoot '..\start-comfyui.ps1')`"" `
            -PassThru -RedirectStandardOutput $clog -RedirectStandardError "$clog.err"
        for ($i = 0; $i -lt 180 -and -not (ComfyUp) -and -not $started.HasExited; $i++) { Start-Sleep -Seconds 2 }
        Write-Host "ComfyUI up: $(ComfyUp)"
    }
    $out = Join-Path $base $stage
    $log = Join-Path $base "$stage.log"
    $a = "`"$tool`" $stage --out `"$out`" --runtime `"$runtime`" --bench `"$bench`""
    Write-Host "$(Get-Date -Format s) $stage -> $log"
    $p = Start-Process -FilePath $BackendPython -ArgumentList $a -WorkingDirectory (Join-Path $Root 'backend') -NoNewWindow -Wait -PassThru `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    Write-Host "$(Get-Date -Format s) $stage exit $($p.ExitCode)"
    if ($started) { & taskkill.exe /PID $started.Id /T /F | Out-Host; Write-Host 'ComfyUI stopped.' }
}
