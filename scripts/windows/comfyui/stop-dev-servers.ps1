<#
  Owner-approved (2026-12-09): stop this project's development servers (uvicorn main:app and Vite) before the real
  ComfyUI lifecycle tests, and record whether the dev backend's managed ComfyUI ended with it (Job Object).
  Writes backend\data\test_output\comfyui\stop_dev_servers.txt.
#>
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$o = Join-Path $Root 'backend\data\test_output\comfyui\stop_dev_servers.txt'
New-Item -ItemType Directory -Force -Path (Split-Path $o) | Out-Null
function Comfy { @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*main.py*' -and $_.CommandLine -like '*8188*' }) }
$before = Comfy
"ComfyUI before: " + (($before | ForEach-Object { "$($_.ProcessId) parent $($_.ParentProcessId)" }) -join '; ') | Set-Content $o
$dev = @(Get-CimInstance Win32_Process | Where-Object {
    ($_.Name -eq 'python.exe' -and $_.CommandLine -like '*uvicorn main:app*') -or
    ($_.Name -eq 'node.exe' -and $_.CommandLine -like "*$Root\frontend\node_modules*vite*") })
"dev servers: " + (($dev | ForEach-Object { "$($_.ProcessId) $($_.Name)" }) -join '; ') | Add-Content $o
# the uvicorn reloader's worker is a multiprocessing child; ending the tree by force means NO shutdown code runs
foreach ($d in $dev) {
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$($d.ProcessId)" | Where-Object { $_.Name -eq 'python.exe' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Stop-Process -Id $d.ProcessId -Force -ErrorAction SilentlyContinue
}
$t = Get-Date
while ((Comfy).Count -and ((Get-Date) - $t).TotalSeconds -lt 30) { Start-Sleep 1 }
"ComfyUI after killing the dev backend (no shutdown code ran): " + (Comfy).Count + " process(es) after $([int]((Get-Date) - $t).TotalSeconds) s" | Add-Content $o
Get-Content $o | Write-Host
