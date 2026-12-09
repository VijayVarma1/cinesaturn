<#
  Owner-approved (2026-12-09): reinstall the rebuilt 1.0.0 (Help & Tutorial + AI Director concept editing) over the
  installed 1.0.0, keeping the data. The first start upgrades the database to 0015_concept_versions through the safe
  upgrade procedure (verified backup first). Records health, schema, projects and each project's concepts before/after
  in backend\data\test_output\concepts\reinstall.json. Leaves the app running.
#>
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$outDir = Join-Path $Root 'backend\data\test_output\concepts'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$out = Join-Path $outDir 'reinstall.json'
$res = [ordered]@{ started = (Get-Date -Format s) }
if (Get-Process -Name 'cineforge-desktop', 'cineforge-backend', 'CineForge AI Studio' -ErrorAction SilentlyContinue) { throw 'CineForge is running; close it first.' }
$dataRoot = (Get-Content (Join-Path $env:LOCALAPPDATA 'CineForgeStudio\location.json') -Raw | ConvertFrom-Json).root
$res.data_root = $dataRoot
$db = Get-ChildItem -Path $dataRoot -Recurse -Filter 'cineforge.db' -ErrorAction SilentlyContinue | Select-Object -First 1
if ($db) { $res.database = $db.FullName; $res.database_bytes_before = $db.Length; $res.database_time_before = $db.LastWriteTime.ToString('s') }
$setup = Join-Path $Root 'release\1.0.0\CineForge-AI-Studio_1.0.0_x64-setup.exe'
$h = (Get-FileHash -Algorithm SHA256 $setup).Hash.ToLower()
$res.setup_sha256 = $h
$res.setup_sha256_matches = ((Get-Content (Join-Path $Root 'release\1.0.0\SHA256SUMS.txt')) -match $h).Count -eq 1
$p = Start-Process -FilePath $setup -ArgumentList '/S' -PassThru -Wait
$inst = Join-Path $env:LOCALAPPDATA 'CineForge AI Studio'
Start-Sleep 3
$res.installer_exit = $p.ExitCode
$res.installed_exe_time = (Get-Item (Join-Path $inst 'backend\cineforge-backend.exe')).LastWriteTime.ToString('s')
$rt = Join-Path $dataRoot 'runtime\runtime.json'
Remove-Item $rt -ErrorAction SilentlyContinue
Start-Process -FilePath (Join-Path $inst 'cineforge-desktop.exe')
$t = Get-Date
while (-not (Test-Path $rt) -and ((Get-Date) - $t).TotalSeconds -lt 300) { Start-Sleep 1 }
$url = (Get-Content $rt -Raw | ConvertFrom-Json).url
do { Start-Sleep 2; try { $hl = Invoke-RestMethod "$url/api/health" -TimeoutSec 10 } catch { $hl = $null } } while (-not $hl -and ((Get-Date) - $t).TotalSeconds -lt 300)
$res.service_ready_s = [int]((Get-Date) - $t).TotalSeconds
$res.health = "$($hl.status) $($hl.version) $($hl.schema_revision)"
$projects = @(Invoke-RestMethod "$url/api/projects?include_archived=true")
$res.projects = @($projects | ForEach-Object {
    $d = $null; try { $d = Invoke-RestMethod "$url/api/projects/$($_.id)/director" -TimeoutSec 30 } catch {}
    [ordered]@{ id = $_.id; title = $_.title; workflow = $_.workflow_id; progress = $_.progress
        concept_set = if ($d -and $d.concepts) { "v$($d.concepts.version) $($d.concepts.status)" } else { $null }
        concepts = if ($d) { @($d.concept_versions | ForEach-Object { "$($_.concept_id) v$($_.current.version) $($_.current.source): $($_.current.content.title)" }) } else { @() }
        selected = if ($d -and $d.selected) { "$($d.selected.concept.id) v$($d.selected.concept.version)" } else { $null }
        approved_plan_id = if ($d) { $d.approved_plan_id } else { $null } } })
$reports = Get-ChildItem -Path $dataRoot -Recurse -Filter '*.json' -ErrorAction SilentlyContinue | Where-Object { $_.FullName -match 'upgrade_reports' } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($reports) { $res.upgrade_report = $reports.FullName; $res.upgrade = (Get-Content $reports.FullName -Raw | ConvertFrom-Json) }
try { $st = Invoke-RestMethod "$url/api/ai/comfyui" -TimeoutSec 30; $res.comfyui = "$($st.state) managed=$($st.managed)" } catch {}
$res | ConvertTo-Json -Depth 6 | Set-Content $out -Encoding utf8
Get-Content $out | Write-Host
