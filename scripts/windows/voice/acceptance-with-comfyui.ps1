<#
.SYNOPSIS
  Voice Studio acceptance including the GPU handover with ComfyUI: starts ComfyUI in its own window (unchanged
  start-comfyui.ps1), waits until it answers, runs run-voice-acceptance.ps1, then stops the ComfyUI it started.
  A ComfyUI that was already running is left alone.
#>
$ErrorActionPreference = 'Continue'
$started = $null
$up = $false
try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 http://127.0.0.1:8188/queue | Out-Null; $up = $true } catch { }
if (-not $up) {
    $started = Start-Process powershell.exe -ArgumentList '-NoLogo', '-ExecutionPolicy', 'Bypass', '-File', "`"$(Join-Path $PSScriptRoot '..\start-comfyui.ps1')`"" -PassThru
    for ($i = 0; $i -lt 90; $i++) {
        Start-Sleep -Seconds 2
        try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 http://127.0.0.1:8188/queue | Out-Null; $up = $true; break } catch { }
    }
    Write-Host "ComfyUI started: $up"
}
& (Join-Path $PSScriptRoot 'run-voice-acceptance.ps1')
if ($started) {
    # stop the ComfyUI this script started (its window and the python under it)
    & taskkill.exe /PID $started.Id /T /F | Out-Host
    Write-Host 'ComfyUI stopped.'
}
