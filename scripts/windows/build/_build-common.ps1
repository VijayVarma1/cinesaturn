# Shared settings for the CineForge build scripts (build machine only; end users never run these).
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
# Toolchains live on G: (large files stay off the system drive). Override with CINEFORGE_TOOLCHAINS.
$Toolchains = if ($env:CINEFORGE_TOOLCHAINS) { $env:CINEFORGE_TOOLCHAINS } else { 'G:\toolchains' }
$BuildEnv = Join-Path $Toolchains 'cineforge-build-env'
$env:RUSTUP_HOME = Join-Path $Toolchains 'rustup'
$env:CARGO_HOME = Join-Path $Toolchains 'cargo'
$cargoBin = Join-Path $env:CARGO_HOME 'bin'
if (($env:PATH -split ';') -notcontains $cargoBin) { $env:PATH = "$cargoBin;$env:PATH" }
# The product version has one source: the repository VERSION file (scripts\release\set_version.py propagates it).
$Version = (Get-Content (Join-Path $Root 'VERSION') -Raw).Trim()
$tauriVersion = (Get-Content (Join-Path $Root 'frontend\src-tauri\tauri.conf.json') -Raw | ConvertFrom-Json).version
if ($tauriVersion -ne $Version) { throw "VERSION is $Version but tauri.conf.json says $tauriVersion. Run: python scripts\release\set_version.py" }

function Assert-Command([string]$Name, [string]$Hint) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) { throw "$Name was not found. $Hint" }
}

function Assert-Conda {
    if (-not (Get-Command conda -ErrorAction SilentlyContinue)) { throw 'conda was not found. Use an Anaconda/Miniconda PowerShell prompt.' }
}
