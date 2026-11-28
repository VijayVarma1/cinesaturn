<#
.SYNOPSIS
  Phase 10: installed-app operations checks - verified backup, film export, Standard Mode, tidy-up of test projects.
.DESCRIPTION
  1. Backup: creates a studio backup in the installed app and verifies every file's SHA-256.
  2. Export: downloads the export package of the AI Filmmaking acceptance project (#9 by default) and checks
     that it holds the final film and the manifest.
  3. Standard Mode: starts a SECOND copy of the installed service on a separate, empty test data folder on G:
     with mode = standard, confirms the mode, confirms image generation is refused with a clear message, then
     stops it cleanly. Your real data is not used for this.
  4. Archives the unfinished "[ACCEPTANCE]" projects of the first run (#2-#8, below 100 %). Archiving only hides
     them; nothing is deleted, and they can be unarchived.
  Results: backend\data\test_output\acceptance\phase10\installed_checks.json (not committed).
.EXAMPLE
  .\scripts\windows\run-installed-checks.ps1
#>
param(
    [int]$ExportProject = 9,
    [int[]]$ArchiveProjects = @(2, 3, 4, 5, 6, 7, 8),
    [string]$StorageRoot = (Join-Path $env:LOCALAPPDATA 'CineForgeStudio'),
    [string]$Program = (Join-Path $env:LOCALAPPDATA 'CineForge AI Studio\backend\cineforge-backend.exe')
)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Out = Join-Path $Root 'backend\data\test_output\acceptance\phase10'
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$results = [ordered]@{ started = (Get-Date -Format s) }
function Show($ok, $text) { Write-Host ("[{0}] {1}" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $text) -ForegroundColor $(if ($ok) { 'Green' } else { 'Red' }) }

$runtime = Join-Path $StorageRoot 'runtime\runtime.json'
if (-not (Test-Path -LiteralPath $runtime)) { throw 'CineForge is not running. Start CineForge AI Studio first.' }
$base = (Get-Content -LiteralPath $runtime -Raw | ConvertFrom-Json).url
$h = Invoke-RestMethod "$base/api/health"
Write-Host ("Installed app {0} at {1}" -f $h.version, $base) -ForegroundColor Cyan
$results.version = $h.version

# 1. backup + verify -------------------------------------------------------------------------------------------
# Windows PowerShell 5.1 returns a JSON list from Invoke-RestMethod as ONE object; unroll it into items
function Get-Items([string]$url) { @(Invoke-RestMethod $url | ForEach-Object { $_ }) }
$before = Get-Items "$base/api/system/backups"
$names = @($before | ForEach-Object { $_.name })
Invoke-RestMethod -Method Post "$base/api/system/backups" -ContentType 'application/json' -Body '{"note":"[ACCEPTANCE] Phase 10 installed-app check"}' | Out-Null
$new = $null
for ($i = 0; $i -lt 300 -and -not $new; $i++) {
    Start-Sleep -Seconds 2
    $new = Get-Items "$base/api/system/backups" | Where-Object { $names -notcontains $_.name -and -not $_.error } | Select-Object -First 1   # complete backups only
}
if ($new) {
    $v = Invoke-RestMethod -Method Post "$base/api/system/backups/$($new.name)/verify"
    $results.backup = @{ name = $new.name; verify = $v }
    Show ($v.ok -or $v.verified -or $v.status -eq 'ok') ("backup {0} verified: {1}" -f $new.name, ($v | ConvertTo-Json -Compress -Depth 4))
} else { $results.backup = 'no completed new backup within 10 minutes'; Show $false $results.backup }

# 2. export package --------------------------------------------------------------------------------------------
$zip = Join-Path $Out ("export_project{0}.zip" -f $ExportProject)
Invoke-WebRequest -UseBasicParsing "$base/api/projects/$ExportProject/export?media=true" -OutFile $zip
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [IO.Compression.ZipFile]::OpenRead($zip)
try {
    $entries = @($archive.Entries | ForEach-Object { $_.FullName })
    $films = @($entries | Where-Object { $_ -match '\.mp4$' })
    $manifest = @($entries | Where-Object { $_ -match 'manifest' })
} finally { $archive.Dispose() }
$results.export = @{ file = $zip; mb = [math]::Round((Get-Item $zip).Length / 1MB, 1); entries = $entries.Count; films = $films; manifest = $manifest }
Show ($films.Count -gt 0 -and $manifest.Count -gt 0) ("export of project #{0}: {1} files, {2} MB, films: {3}" -f $ExportProject, $entries.Count, $results.export.mb, ($films -join ', '))

# 3. Standard Mode on a separate test data folder --------------------------------------------------------------
$home2 = Join-Path $Out 'standard_mode_home'
New-Item -ItemType Directory -Force -Path $home2 | Out-Null
[IO.File]::WriteAllText((Join-Path $home2 'settings.json'), '{"mode": "standard"}', (New-Object Text.UTF8Encoding($false)))
$psi = New-Object Diagnostics.ProcessStartInfo
$psi.FileName = $Program
$psi.Arguments = ('--home "{0}" serve --watch-stdin' -f $home2)   # --home is a global option, before the command
$psi.UseShellExecute = $false; $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true; $psi.CreateNoWindow = $true
$proc = [Diagnostics.Process]::Start($psi)
$ready = $null
$deadline = (Get-Date).AddMinutes(3)
while (-not $ready -and (Get-Date) -lt $deadline) {
    $line = $proc.StandardOutput.ReadLine()
    if ($null -eq $line) { break }
    if ($line.StartsWith('CINEFORGE_READY')) { $ready = $line.Substring('CINEFORGE_READY'.Length) | ConvertFrom-Json }
    elseif ($line.StartsWith('CINEFORGE_FAILED')) { break }
}
if ($ready) {
    $sb = $ready.url
    $mode = Invoke-RestMethod "$sb/api/system/mode"
    $p = Invoke-RestMethod -Method Post "$sb/api/projects" -ContentType 'application/json' -Body '{"title":"[ACCEPTANCE] Standard Mode check","genre":"Drama","description":"Standard Mode test data folder","workflow_id":"ai_filmmaking"}'
    $refused = $null
    try { Invoke-RestMethod -Method Post "$sb/api/projects/$($p.id)/images/generate" -ContentType 'application/json' -Body '{"mode":"missing"}' | Out-Null }
    catch { $refused = @{ status = [int]$_.Exception.Response.StatusCode; detail = $_.ErrorDetails.Message } }
    $results.standard_mode = @{ mode = $mode; image_generation = $refused }
    Show ($mode.effective -eq 'standard') ("Standard Mode active (configured {0}, effective {1})" -f $mode.configured, $mode.effective)
    Show ($refused -and $refused.status -eq 409) ("image generation refused in Standard Mode: {0}" -f $refused.detail)
    $proc.StandardInput.WriteLine('shutdown'); $proc.StandardInput.Close()
    $stopped = $proc.WaitForExit(30000)
    $results.standard_mode.stopped_cleanly = ($stopped -and $proc.ExitCode -eq 0)
    Show $results.standard_mode.stopped_cleanly ("Standard Mode service stopped (exit {0})" -f $(if ($stopped) { $proc.ExitCode } else { 'still running' }))
} else {
    $results.standard_mode = 'the second service did not report READY'
    Show $false $results.standard_mode
    if (-not $proc.HasExited) { $proc.Kill() }
}

# 4. archive the first run's unfinished test projects ----------------------------------------------------------
$archived = @()
foreach ($id in $ArchiveProjects) {
    try { $pr = Invoke-RestMethod "$base/api/projects/$id" } catch { continue }
    if ($pr.title -like '`[ACCEPTANCE`]*' -and $pr.progress -lt 100 -and -not $pr.archived_at) {
        Invoke-RestMethod -Method Post "$base/api/projects/$id/archive" | Out-Null
        $archived += "#$id $($pr.title)"
    }
}
$results.archived = $archived
Show $true ("archived {0} unfinished first-run test project(s); nothing deleted" -f $archived.Count)

$results.finished = (Get-Date -Format s)
$results | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $Out 'installed_checks.json') -Encoding UTF8
Write-Host ("Results: {0}" -f (Join-Path $Out 'installed_checks.json'))
