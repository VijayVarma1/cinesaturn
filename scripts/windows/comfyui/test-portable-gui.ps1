<#
.SYNOPSIS
  Packaged desktop app (Tauri window) with automatic ComfyUI: unpack the portable zip of the current VERSION into a new
  test folder (its data stays beside it; the installed app and its data are not touched), point it at the existing
  ComfyUI folder, start "CineForge AI Studio.exe" and wait until ComfyUI is online. -Close closes the window, checks
  that the app, its service and its ComfyUI are gone, starts it again (restart), checks again and closes it.
  Evidence: backend\data\test_output\comfyui\portable_gui.json
#>
param([switch]$Close)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$ver = (Get-Content (Join-Path $Root 'VERSION') -Raw).Trim()
$base = Join-Path $Root 'backend\data\test_output\comfyui'
$state = Join-Path $base 'portable_gui_folder.txt'
$evid = Join-Path $base 'portable_gui.json'
function Comfy { @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*main.py*' -and $_.CommandLine -like '*8188*' }) }
function Rec($item, [bool]$ok, $detail) { $script:res += [ordered]@{ item = $item; status = $(if ($ok) { 'PASS' } else { 'FAIL' }); detail = "$detail" }; Write-Host ("[{0}] {1}: {2}" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $item, $detail) }
function WaitOnline($dataRoot) {
    $rt = Join-Path $dataRoot 'runtime\runtime.json'
    $t = Get-Date
    while (-not (Test-Path $rt) -and ((Get-Date) - $t).TotalSeconds -lt 240) { Start-Sleep 1 }
    $url = (Get-Content $rt -Raw | ConvertFrom-Json).url
    $ready = ((Get-Date) - $t).TotalSeconds
    $st = $null
    while (((Get-Date) - $t).TotalSeconds -lt 360) {
        $st = Invoke-RestMethod "$url/api/ai/comfyui" -TimeoutSec 30
        if ($st.state -in 'online', 'failed') { break }
        Start-Sleep 2
    }
    return @{ url = $url; ready = $ready; st = $st; total = ((Get-Date) - $t).TotalSeconds }
}
function Gone { $t = Get-Date; while (((Get-Process -Name 'CineForge AI Studio', 'cineforge-backend' -ErrorAction SilentlyContinue) -or (Comfy).Count) -and ((Get-Date) - $t).TotalSeconds -lt 60) { Start-Sleep 1 }
    return [ordered]@{ app = @(Get-Process -Name 'CineForge AI Studio' -ErrorAction SilentlyContinue).Count; service = @(Get-Process -Name 'cineforge-backend' -ErrorAction SilentlyContinue).Count; comfyui = (Comfy).Count } }

$script:res = @()
if (Test-Path $evid) { $script:res = @((Get-Content $evid -Raw | ConvertFrom-Json).results) }
if (-not $Close) {
    if ((Comfy).Count) { throw 'ComfyUI is already running; stop it first (this test needs it offline).' }
    # the desktop app is single-instance: with another CineForge window open, the portable copy would only focus it
    $other = @(Get-Process -Name 'cineforge-desktop', 'CineForge AI Studio' -ErrorAction SilentlyContinue)
    if ($other.Count) { throw "Another CineForge window is open (pid $($other[0].Id)); close it first." }
    $zip = Get-ChildItem (Join-Path $Root "release\$ver") -Filter '*-portable.zip' | Select-Object -First 1
    $dest = Join-Path $base ("portable_gui_" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($zip.FullName, $dest)
    $app = Join-Path $dest 'CineForge AI Studio'
    $cfg = Join-Path $app 'CineForgeData\config'
    New-Item -ItemType Directory -Force -Path $cfg | Out-Null
    @{ comfyui_dir = (Join-Path $Root 'ai-engine\ComfyUI'); auto_start = $true } | ConvertTo-Json | Set-Content (Join-Path $cfg 'comfyui.json') -Encoding ascii
    Set-Content $state $app -Encoding ascii
    Start-Process -FilePath (Join-Path $app 'CineForge AI Studio.exe')
    $w = WaitOnline (Join-Path $app 'CineForgeData')
    $h = Invoke-RestMethod "$($w.url)/api/health"
    Rec "portable $ver window started; service healthy" ($h.status -eq 'healthy' -and $h.version -eq $ver) "service ready after $([int]$w.ready) s; version $($h.version)"
    Rec 'ComfyUI started automatically by the packaged app' ($w.st.state -eq 'online' -and $w.st.managed -and (Comfy).Count -eq 1) "$($w.st.state), managed $($w.st.managed), $($w.st.startup_seconds) s, python $($w.st.python) ($($w.st.python_source))"
} else {
    $app = (Get-Content $state -Raw).Trim()
    $d = Get-Process -Name 'CineForge AI Studio' -ErrorAction SilentlyContinue | Select-Object -First 1
    [void]$d.CloseMainWindow()
    $g = Gone
    Rec 'closing the window stops the app, its service and its ComfyUI' ($g.app -eq 0 -and $g.service -eq 0 -and $g.comfyui -eq 0) ($g | ConvertTo-Json -Compress)
    Start-Process -FilePath (Join-Path $app 'CineForge AI Studio.exe')
    $w = WaitOnline (Join-Path $app 'CineForgeData')
    Rec 'restart: ComfyUI started again by the packaged app' ($w.st.state -eq 'online' -and $w.st.managed -and (Comfy).Count -eq 1) "$($w.st.state) in $($w.st.startup_seconds) s"
    $d = Get-Process -Name 'CineForge AI Studio' -ErrorAction SilentlyContinue | Select-Object -First 1
    [void]$d.CloseMainWindow()
    $g = Gone
    Rec 'closing again leaves nothing running' ($g.app -eq 0 -and $g.service -eq 0 -and $g.comfyui -eq 0) ($g | ConvertTo-Json -Compress)
}
@{ results = $script:res } | ConvertTo-Json -Depth 4 | Set-Content $evid -Encoding utf8
