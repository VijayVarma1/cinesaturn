<#
.SYNOPSIS
  Install CineForge AI Studio 1.0.0 from release\1.0.0 (supported per-user NSIS installer, silent /S, no elevation)
  after verifying checksums, metadata, the manifest, a clean data root and the preserved models; then start the
  installed app on its real storage root (G:\CineForgeData via the saved location) and check it read-only, apart from
  setting the Voice Studio runtime folder. Leaves the app running for the window checks.
  Writes backend\data\test_output\cleanup\install_report.json.
#>
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$Version = (Get-Content (Join-Path $Root 'VERSION') -Raw).Trim()
$rel = Join-Path $Root "release\$Version"
$evid = Join-Path $Root 'backend\data\test_output\cleanup'
New-Item -ItemType Directory -Force -Path $evid | Out-Null
$rep = [ordered]@{ started = (Get-Date -Format s); checks = @() }
function Check($item, [bool]$ok, $detail) { $script:rep.checks += [ordered]@{ item = $item; status = $(if ($ok) { 'PASS' } else { 'FAIL' }); detail = "$detail" }; Write-Host ("[{0}] {1}: {2}" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $item, $detail) }
function Save { $rep | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $evid 'install_report.json') -Encoding utf8 }

# ---- pre-installation
$setup = Join-Path $rel "CineForge-AI-Studio_${Version}_x64-setup.exe"
$files = @(Get-ChildItem -LiteralPath $rel -File | ForEach-Object { $_.Name })
Check 'release folder contents' (Test-Path $setup) ($files -join ', ')
$bad = @()
foreach ($l in Get-Content (Join-Path $rel 'SHA256SUMS.txt')) {
    $h, $n = $l -split '\s+', 2
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $rel $n)).Hash.ToLower() -ne $h) { $bad += $n }
}
Check 'installer and package checksums (SHA256SUMS.txt)' ($bad.Count -eq 0) "mismatches: $($bad -join ', ')"
$vi = (Get-Item -LiteralPath $setup).VersionInfo
Check 'installer metadata' ($vi.ProductVersion -like "$Version*" -and $vi.ProductName -like '*CineForge AI Studio*') "ProductName '$($vi.ProductName)', ProductVersion '$($vi.ProductVersion)', FileVersion '$($vi.FileVersion)'"
$man = Get-Content (Join-Path $rel 'RELEASE_MANIFEST.json') -Raw | ConvertFrom-Json
$manOk = $man.version -eq $Version -and $man.product -eq 'CineForge AI Studio'
foreach ($f in $man.files) { if ((Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $rel $f.name)).Hash.ToLower() -ne $f.sha256) { $manOk = $false } }
Check 'release manifest (version, product, file hashes)' $manOk "version $($man.version), commit $($man.git_commit), schema $($man.database_schema)"
$old = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -like '*CineForge*' }
Check 'no older CineForge installed' (-not $old) "$($old.DisplayVersion)"
$ptr = Join-Path $env:LOCALAPPDATA 'CineForgeStudio\location.json'
$dataRoot = (Get-Content $ptr -Raw | ConvertFrom-Json).root
$rootItems = @(Get-ChildItem -LiteralPath $dataRoot -Force -ErrorAction SilentlyContinue)
Check 'application data directory clean before installation' ($rootItems.Count -eq 0) "$dataRoot : $($rootItems.Count) items"
$models = @('ai-engine\voice\models\manifest.json', 'ai-engine\voice\models\maya-research__maya2-native', 'ai-engine\voice\envs\maya\python.exe',
            'ai-engine\models\checkpoints\juggernautXL_ragnarok.safetensors', 'ai-engine\models\ipadapter\ip-adapter-plus_sdxl_vit-h.safetensors',
            'ai-engine\models\clip_vision\CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors', 'ai-engine\models\diffusion_models\wan2.2_ti2v_5B_fp16.safetensors',
            'ai-engine\models\diffusion_models\wan2.2_s2v_14B_fp8_scaled.safetensors', 'ai-engine\ComfyUI\main.py', 'ai-engine\ComfyUI\custom_nodes\ComfyUI_IPAdapter_plus')
$missing = @($models | Where-Object { -not (Test-Path (Join-Path $Root $_)) })
$ol = (& ollama list 2>&1 | Out-String)
Check 'required models and runtimes present' ($missing.Count -eq 0 -and $ol -match 'qwen3:14b' -and $ol -match 'qwen2.5vl:7b') "missing: $($missing -join ', ')"
Save

# ---- installation (supported per-user installer, silent)
$p = Start-Process -FilePath $setup -ArgumentList '/S' -PassThru -Wait
$inst = Join-Path $env:LOCALAPPDATA 'CineForge AI Studio'
$deadline = (Get-Date).AddSeconds(120)
while (-not (Test-Path (Join-Path $inst 'cineforge-desktop.exe')) -and (Get-Date) -lt $deadline) { Start-Sleep 2 }
$reg = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -like '*CineForge*' }
Check 'installer ran (per user, no elevation)' ($p.ExitCode -eq 0 -and (Test-Path (Join-Path $inst 'cineforge-desktop.exe')) -and (Test-Path (Join-Path $inst 'backend\cineforge-backend.exe'))) "exit $($p.ExitCode); $inst"
Check 'uninstall entry shows 1.0.0' ($reg.DisplayVersion -eq $Version) "$($reg.DisplayName) $($reg.DisplayVersion)"
$lnk = @((Join-Path ([Environment]::GetFolderPath('Desktop')) 'CineForge AI Studio.lnk'), (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\CineForge AI Studio.lnk')) | Where-Object { Test-Path $_ }
Check 'shortcuts' ($lnk.Count -ge 1) ($lnk -join ', ')
$exeVer = (Get-Item (Join-Path $inst 'cineforge-desktop.exe')).VersionInfo.ProductVersion
$cli = (& (Join-Path $inst 'backend\cineforge-backend.exe') version 2>&1 | Out-String).Trim()
Check 'installed program version' ($exeVer -like "$Version*" -and $cli -match [regex]::Escape($Version)) "desktop $exeVer; service '$cli'"
Save

# ---- first start on the real storage root
Start-Process -FilePath (Join-Path $inst 'cineforge-desktop.exe')
$rt = Join-Path $dataRoot 'runtime\runtime.json'
$deadline = (Get-Date).AddSeconds(240)
while (-not (Test-Path $rt) -and (Get-Date) -lt $deadline) { Start-Sleep 2 }
$url = (Get-Content $rt -Raw | ConvertFrom-Json).url
$py = Join-Path $env:USERPROFILE 'miniconda3\envs\cineforge\python.exe'
$lc = Start-Process -FilePath $py -ArgumentList ("`"$(Join-Path $Root 'backend\tools\v1_live_check.py')`" --url $url --root `"$dataRoot`" " +
      "--runtime `"$(Join-Path $Root 'ai-engine\voice')`" --out `"$evid`" --tag first") -NoNewWindow -Wait -PassThru `
      -RedirectStandardOutput (Join-Path $evid 'live_check_first.log') -RedirectStandardError (Join-Path $evid 'live_check_first.err')
Get-Content (Join-Path $evid 'live_check_first.log') | Write-Host
Check 'live checks of the running installation (live_check_first.json)' ($lc.ExitCode -eq 0) "exit $($lc.ExitCode)"
# single instance: a second launch must not start a second app
Start-Process -FilePath (Join-Path $inst 'cineforge-desktop.exe'); Start-Sleep 8
$procs = @(Get-Process -Name 'cineforge-desktop' -ErrorAction SilentlyContinue)
$svc = @(Get-Process -Name 'cineforge-backend' -ErrorAction SilentlyContinue)
Check 'single instance (second launch)' ($procs.Count -eq 1 -and $svc.Count -eq 1) "desktop processes $($procs.Count), service processes $($svc.Count)"
$rep.url = $url; $rep.data_root = $dataRoot; $rep.finished = (Get-Date -Format s)
Save
Write-Host 'CineForge 1.0.0 installed and running.'
