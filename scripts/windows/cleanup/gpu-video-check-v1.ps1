<#
.SYNOPSIS
  1.0.0 acceptance with ComfyUI: start ComfyUI (output logged), run the real GPU handover stage (Maya -> SDXL image
  -> Maya, Ollama, queue) and a real Wan 2.2 movement clip made from that new test image, then stop ComfyUI and
  remove the copied test input from ComfyUI's input folder. Evidence: backend\data\test_output\voice\release\.
#>
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$base = Join-Path $Root 'backend\data\test_output\voice\release'
New-Item -ItemType Directory -Force -Path $base | Out-Null
function ComfyUp { try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 http://127.0.0.1:8188/queue | Out-Null; return $true } catch { return $false } }
$clog = Join-Path $base 'comfyui.log'
$started = $null
if (-not (ComfyUp)) {
    $started = Start-Process powershell.exe -ArgumentList '-NoLogo', '-ExecutionPolicy', 'Bypass', '-File', "`"$(Join-Path $Root 'scripts\windows\start-comfyui.ps1')`"" `
        -PassThru -RedirectStandardOutput $clog -RedirectStandardError "$clog.err"
    for ($i = 0; $i -lt 180 -and -not (ComfyUp) -and -not $started.HasExited; $i++) { Start-Sleep -Seconds 2 }
}
Write-Host "ComfyUI up: $(ComfyUp) (exited: $($started -and $started.HasExited))"
if (-not (ComfyUp)) { Get-Content $clog -Tail 30 -ErrorAction SilentlyContinue | Write-Host; Get-Content "$clog.err" -Tail 30 -ErrorAction SilentlyContinue | Write-Host }
$py = Join-Path $env:USERPROFILE 'miniconda3\envs\cineforge\python.exe'
if (ComfyUp) {
    $out = Join-Path $base 'gpu'
    $a = "`"$(Join-Path $Root 'backend\tools\voice_release_acceptance.py')`" gpu --out `"$out`" --runtime `"$(Join-Path $Root 'ai-engine\voice')`" --bench `"$(Join-Path $Root 'backend\data\test_output\voice\bench')`""
    $p = Start-Process -FilePath $py -ArgumentList $a -WorkingDirectory (Join-Path $Root 'backend') -NoNewWindow -Wait -PassThru -RedirectStandardOutput (Join-Path $base 'gpu.log') -RedirectStandardError (Join-Path $base 'gpu.log.err')
    Write-Host "gpu stage exit $($p.ExitCode)"
    $img = Join-Path $out 'gpu_test_image.png'
    $inp = Join-Path $Root 'ai-engine\ComfyUI\input\cf_feas_motion.png'
    if (Test-Path $img) {
        Copy-Item $img $inp -Force
        $vo = Join-Path $base 'video'
        $p = Start-Process -FilePath $py -ArgumentList "-m tools.video_feasibility --only motion --max-minutes 30 --out `"$vo`"" -WorkingDirectory (Join-Path $Root 'backend') `
            -NoNewWindow -Wait -PassThru -RedirectStandardOutput (Join-Path $base 'video.log') -RedirectStandardError (Join-Path $base 'video.log.err')
        Write-Host "video (Wan 2.2 movement) exit $($p.ExitCode)"
        Remove-Item -LiteralPath $inp -Force   # the copied test input only
    }
}
if ($started) { & taskkill.exe /PID $started.Id /T /F | Out-Host; Write-Host 'ComfyUI stopped.' }
