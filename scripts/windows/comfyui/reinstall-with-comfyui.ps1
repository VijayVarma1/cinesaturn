<#
  Owner-approved (2026-12-09): reinstall the rebuilt 1.0.0 (with the ComfyUI lifecycle) over the installed 1.0.0,
  keep the data, set the ComfyUI folder in the installation's settings, start the app and wait until ComfyUI is
  online. Writes backend\data\test_output\comfyui\reinstall.json. Leaves the app running.
#>
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$out = Join-Path $Root 'backend\data\test_output\comfyui\reinstall.json'
$res = [ordered]@{}
if (Get-Process -Name 'cineforge-desktop', 'cineforge-backend', 'CineForge AI Studio' -ErrorAction SilentlyContinue) { throw 'CineForge is running; close it first.' }
$dataRoot = (Get-Content (Join-Path $env:LOCALAPPDATA 'CineForgeStudio\location.json') -Raw | ConvertFrom-Json).root
$cfgFile = Join-Path $dataRoot 'config\comfyui.json'
$cfg = @{}
if (Test-Path $cfgFile) { (Get-Content $cfgFile -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $cfg[$_.Name] = $_.Value } }
$cfg['comfyui_dir'] = (Join-Path $Root 'ai-engine\ComfyUI'); $cfg['auto_start'] = $true
$cfg | ConvertTo-Json | Set-Content $cfgFile -Encoding ascii
$res.settings = $cfg
$setup = Join-Path $Root 'release\1.0.0\CineForge-AI-Studio_1.0.0_x64-setup.exe'
$h = (Get-FileHash -Algorithm SHA256 $setup).Hash.ToLower()
$res.setup_sha256_matches = ((Get-Content (Join-Path $Root 'release\1.0.0\SHA256SUMS.txt')) -match $h).Count -eq 1
$p = Start-Process -FilePath $setup -ArgumentList '/S' -PassThru -Wait
$inst = Join-Path $env:LOCALAPPDATA 'CineForge AI Studio'
Start-Sleep 3
$res.installer_exit = $p.ExitCode
$res.installed_exe_time = (Get-Item (Join-Path $inst 'backend\cineforge-backend.exe')).LastWriteTime.ToString('s')
Start-Process -FilePath (Join-Path $inst 'cineforge-desktop.exe')
$rt = Join-Path $dataRoot 'runtime\runtime.json'
$t = Get-Date
while (-not (Test-Path $rt) -and ((Get-Date) - $t).TotalSeconds -lt 240) { Start-Sleep 1 }
$url = (Get-Content $rt -Raw | ConvertFrom-Json).url
$res.service_ready_s = [int]((Get-Date) - $t).TotalSeconds
do { Start-Sleep 2; $st = Invoke-RestMethod "$url/api/ai/comfyui" -TimeoutSec 30 } while ($st.state -eq 'starting' -and ((Get-Date) - $t).TotalSeconds -lt 360)
$hl = Invoke-RestMethod "$url/api/health"
$res.health = "$($hl.status) $($hl.version) $($hl.schema_revision)"
$res.projects_kept = (Invoke-RestMethod "$url/api/projects?include_archived=true" | ForEach-Object { $_ } | Measure-Object).Count
$res.comfyui = [ordered]@{ state = $st.state; managed = $st.managed; startup_seconds = $st.startup_seconds; python = $st.python; error = $st.error }
$res | ConvertTo-Json -Depth 4 | Set-Content $out -Encoding utf8
Get-Content $out | Write-Host
