<#
.SYNOPSIS
  Build the Windows desktop application: NSIS per-user installer + portable zip, with SHA-256 checksums.
.DESCRIPTION
  Requires build-backend.ps1 to have run. Output: release\<version>\ (ignored by git):
    CineForge-AI-Studio_<version>_x64-setup.exe   per-user installer, no administrator rights
    CineForge-AI-Studio_<version>_x64-portable.zip  unzip anywhere; data is kept beside the program
    SHA256SUMS.txt
  FFmpeg, Ollama, ComfyUI and models are NOT bundled (see docs\release\INSTALLATION_AND_DEPLOYMENT.md).
#>
. (Join-Path $PSScriptRoot '_build-common.ps1')
Assert-Command cargo 'Run setup-build-tools.ps1 first.'
Assert-Command npm 'Install Node.js on the build machine.'
$backendExe = Join-Path $Root 'backend\dist\cineforge-backend\cineforge-backend.exe'
if (-not (Test-Path $backendExe)) { throw 'Packaged backend not found. Run build-backend.ps1 first.' }
$frontend = Join-Path $Root 'frontend'
Push-Location -LiteralPath $frontend
try {
    npm ci
    if ($LASTEXITCODE -ne 0) { throw "npm ci failed ($LASTEXITCODE). Close any running Vite dev server first." }
    # Third-party notices from what actually ships: packaging env (Python), npm production tree, Cargo crates
    $meta = Join-Path $Root 'backend\build\cargo-metadata.json'
    New-Item -ItemType Directory -Force -Path (Split-Path $meta) | Out-Null
    cargo metadata --format-version 1 --filter-platform x86_64-pc-windows-msvc --manifest-path (Join-Path $frontend 'src-tauri\Cargo.toml') | Out-File -Encoding utf8 $meta
    if ($LASTEXITCODE -ne 0) { throw "cargo metadata failed ($LASTEXITCODE)" }
    & (Join-Path $BuildEnv 'python.exe') -s (Join-Path $Root 'scripts\release\make_notices.py') --cargo-metadata $meta
    if ($LASTEXITCODE -ne 0) { throw "make_notices.py failed ($LASTEXITCODE)" }
    npx tauri build
    if ($LASTEXITCODE -ne 0) { throw "tauri build failed ($LASTEXITCODE)" }
} finally { Pop-Location }

$out = Join-Path $Root "release\$Version"
New-Item -ItemType Directory -Force -Path $out | Out-Null
$target = Join-Path $frontend 'src-tauri\target\release'
$setup = Get-ChildItem (Join-Path $target 'bundle\nsis') -Filter '*-setup.exe' | Sort-Object LastWriteTime | Select-Object -Last 1
$setupName = "CineForge-AI-Studio_${Version}_x64-setup.exe"
Copy-Item $setup.FullName (Join-Path $out $setupName) -Force

# Portable: the program, its service and a portable.flag (data is kept in CineForgeData beside the program)
$stage = Join-Path $out 'portable-stage'
if (Test-Path $stage) { Remove-Item -Recurse -Force -LiteralPath $stage }   # build output only
$app = Join-Path $stage 'CineForge AI Studio'
New-Item -ItemType Directory -Force -Path $app | Out-Null
Copy-Item (Join-Path $target 'cineforge-desktop.exe') (Join-Path $app 'CineForge AI Studio.exe')
Copy-Item -Recurse (Join-Path $Root 'backend\dist\cineforge-backend') (Join-Path $app 'backend')
Copy-Item -Recurse (Join-Path $Root 'docs\release') (Join-Path $app 'docs')
Set-Content -Path (Join-Path $app 'portable.flag') -Value 'Portable mode: data is stored in CineForgeData next to this file.' -Encoding ascii
$zipName = "CineForge-AI-Studio_${Version}_x64-portable.zip"
$zip = Join-Path $out $zipName
if (Test-Path $zip) { Remove-Item -Force -LiteralPath $zip }
# .NET ZipFile instead of Compress-Archive: Windows PowerShell 5.1's Compress-Archive failed on the portable stage
# with "Stream was not readable" (it opens every file for writing checks); ZipFile only reads.
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::CreateFromDirectory($stage, $zip, [System.IO.Compression.CompressionLevel]::Optimal, $false)
Remove-Item -Recurse -Force -LiteralPath $stage

$sums = foreach ($f in @($setupName, $zipName)) {
    $h = Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $out $f)
    "{0}  {1}" -f $h.Hash.ToLower(), $f
}
Set-Content -Path (Join-Path $out 'SHA256SUMS.txt') -Value $sums -Encoding ascii
Write-Host "Release files in $out" -ForegroundColor Green
$sums | ForEach-Object { Write-Host "  $_" }
