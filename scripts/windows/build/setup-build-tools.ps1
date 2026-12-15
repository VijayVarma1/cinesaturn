<#
.SYNOPSIS
  One-time set-up of the CineForge BUILD machine (not needed on end-user laptops).
.DESCRIPTION
  Installs, per user and without administrator rights, into the toolchains folder ($env:CINEFORGE_TOOLCHAINS, .local\toolchains-path.txt, or %LOCALAPPDATA%\cinesaturn-toolchains):
    - Rust (stable, minimal profile) via the official rustup-init.exe, with RUSTUP_HOME/CARGO_HOME inside it.
      Your PATH and registry are NOT modified (--no-modify-path); the build scripts set PATH themselves.
    - A separate conda environment for packaging (Python 3.12 + backend\requirements.txt + PyInstaller 6.22.3).
      The development environment 'cineforge' is not touched.
  Requires: internet access for the downloads, conda, Node.js (already used for the frontend), and the
  "Desktop development with C++" workload of Visual Studio / Build Tools (MSVC), which Rust needs on Windows.
  Nothing else is installed. Run again at any time; it skips what is already present.
#>
param([switch]$SkipRust, [switch]$SkipPython)
. (Join-Path $PSScriptRoot '_build-common.ps1')
New-Item -ItemType Directory -Force -Path $Toolchains | Out-Null

if (-not $SkipRust) {
    if (Get-Command cargo -ErrorAction SilentlyContinue) {
        Write-Host ("Rust already present: " + (& cargo --version))
    } else {
        $init = Join-Path $Toolchains 'rustup-init.exe'
        Write-Host "Downloading rustup-init.exe from https://win.rustup.rs/x86_64 ..."
        Invoke-WebRequest -Uri 'https://win.rustup.rs/x86_64' -OutFile $init -UseBasicParsing
        $sig = Get-AuthenticodeSignature $init
        Write-Host ("rustup-init signature: " + $sig.Status + " " + $sig.SignerCertificate.Subject)
        & $init -y --default-toolchain stable --profile minimal --no-modify-path
        if ($LASTEXITCODE -ne 0) { throw "rustup-init failed ($LASTEXITCODE)" }
        Write-Host ("Installed: " + (& cargo --version))
    }
}

if (-not $SkipPython) {
    Assert-Conda
    if (-not (Test-Path (Join-Path $BuildEnv 'python.exe'))) {
        Write-Host "Creating the packaging environment at $BuildEnv (Python 3.12) ..."
        conda create -y -p $BuildEnv python=3.12
        if ($LASTEXITCODE -ne 0) { throw "conda create failed ($LASTEXITCODE)" }
    }
    $py = Join-Path $BuildEnv 'python.exe'
    & $py -m pip install --upgrade pip
    & $py -m pip install -r (Join-Path $Root 'backend\requirements.txt') 'pyinstaller==6.22.3'
    if ($LASTEXITCODE -ne 0) { throw "pip install failed ($LASTEXITCODE)" }
    Write-Host ("Packaging environment ready: " + (& $py -m PyInstaller --version))
}

$msvc = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath 2>$null
if ($msvc) { Write-Host "MSVC C++ tools: $msvc" -ForegroundColor Green }
else { Write-Host 'MSVC C++ tools NOT found: install the "Desktop development with C++" workload (Visual Studio Installer).' -ForegroundColor Yellow }
Write-Host 'Build tools ready. Next: build-backend.ps1, then build-desktop.ps1.' -ForegroundColor Green
