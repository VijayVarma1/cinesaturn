<#
.SYNOPSIS
  Voice Studio: install the optional local voice runtime (isolated Python environments + voice models).
.DESCRIPTION
  CineForge works without this. Nothing is installed into the backend (cineforge) or ComfyUI (cineforge-ai)
  environments, and nothing is written to the system drive: environments, package caches, model files and
  temporary files all go under -VoiceDir (default: <CineForge>\ai-engine\voice on the drive CineForge is on).

  Environments (Python 3.12, conda-forge, created by prefix under -VoiceDir\envs):
    tools : CPU only - huggingface_hub (downloads), faster-whisper (transcription / scoring), SpeechBrain ECAPA
    maya  : Maya 2 Native (Apache-2.0) - torch 2.8.0+cu128, triton-windows 3.4, maya3 at a pinned commit
    qwen  : Qwen3-TTS Base (Apache-2.0) - torch 2.8.0+cu128, qwen-tts 0.1.1

  Models: fetch_models.py pins each repository's revision on first install, verifies every large file against
  the SHA-256 that Hugging Face publishes, and records everything in models\manifest.json. A package list and
  the licence of every installed package are written per environment (envs\<name>.packages.json).
  Needs: ~35 GB free on the target drive, internet (downloads only; inference runs offline).
.PARAMETER Components  any of tools,maya,qwen,models (default: all)
.EXAMPLE
  .\scripts\windows\voice\install-voice-runtime.ps1
#>
param(
    [string]$VoiceDir,
    [string]$Components = 'tools,maya,qwen,models',
    [string]$MayaCommit = 'c6b376868e268551d065c4206193e96257bef4a1',
    [switch]$AllowSystemDrive
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\_common.ps1')
Assert-Conda
if (-not $VoiceDir) { $VoiceDir = Join-Path $Root 'ai-engine\voice' }
$VoiceDir = [IO.Path]::GetFullPath($VoiceDir)
$sysDrive = $env:SystemDrive.TrimEnd('\').ToUpperInvariant()
if ($VoiceDir.ToUpperInvariant().StartsWith($sysDrive) -and -not $AllowSystemDrive) {
    throw "VoiceDir $VoiceDir is on the system drive. Choose a data drive (or pass -AllowSystemDrive)."
}
$drive = Get-PSDrive -Name $VoiceDir.Substring(0, 1)
$freeGb = [math]::Round($drive.Free / 1GB, 1)
Write-Host "Voice runtime folder: $VoiceDir  (free on $($drive.Name): $freeGb GB)"
if ($freeGb -lt 35) { throw "Need about 35 GB free on $($drive.Name):, found $freeGb GB." }

foreach ($d in 'envs', 'models', 'cache\conda-pkgs', 'cache\pip', 'cache\hf', 'cache\torch', 'cache\triton', 'tmp') {
    New-Item -ItemType Directory -Force -Path (Join-Path $VoiceDir $d) | Out-Null
}
# every cache and temp file stays under VoiceDir (the system drive is nearly full on this workstation)
$env:CONDA_PKGS_DIRS = Join-Path $VoiceDir 'cache\conda-pkgs'
$env:PIP_CACHE_DIR = Join-Path $VoiceDir 'cache\pip'
$env:HF_HOME = Join-Path $VoiceDir 'cache\hf'
$env:TORCH_HOME = Join-Path $VoiceDir 'cache\torch'
$env:TRITON_CACHE_DIR = Join-Path $VoiceDir 'cache\triton'
$env:TEMP = Join-Path $VoiceDir 'tmp'; $env:TMP = $env:TEMP
$env:HF_HUB_DISABLE_TELEMETRY = '1'; $env:PYTHONUTF8 = '1'; $env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
$Runtime = Join-Path $Root 'backend\voice_runtime'
$cu128 = 'https://download.pytorch.org/whl/cu128'
$cpu = 'https://download.pytorch.org/whl/cpu'

function New-VoiceEnv([string]$Name) {
    $p = Join-Path $VoiceDir "envs\$Name"
    if (-not (Test-Path (Join-Path $p 'python.exe'))) {
        Write-Host "Creating environment $p" -ForegroundColor Cyan
        conda create -y -p $p -c conda-forge --override-channels python=3.12 pip | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "conda create failed for $Name" }
    }
    return (Join-Path $p 'python.exe')
}
function Pip([string]$Py, [string[]]$PipArgs) {
    & $Py -m pip install --no-input @PipArgs | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "pip install failed: $($PipArgs -join ' ')" }
}
function Write-Packages([string]$Py, [string]$Name) {
    $code = @'
import json, sys
from importlib import metadata
out = []
for d in sorted(metadata.distributions(), key=lambda d: (d.metadata["Name"] or "").lower()):
    m = d.metadata
    lic = m.get("License-Expression") or m.get("License") or ""
    if len(lic) > 120 or not lic.strip():
        lic = "; ".join(c.split("::")[-1].strip() for c in (m.get_all("Classifier") or []) if c.startswith("License")) or lic[:120]
    out.append({"name": m["Name"], "version": d.version, "licence": lic.strip()})
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), indent=1)
print(len(out), "packages")
'@
    $f = Join-Path $VoiceDir "tmp\pkgs_$Name.py"; Set-Content -LiteralPath $f -Value $code -Encoding ASCII
    & $Py $f (Join-Path $VoiceDir "envs\$Name.packages.json")
}

$want = $Components.Split(',') | ForEach-Object { $_.Trim() }
if ($want -contains 'tools') {
    $py = New-VoiceEnv 'tools'
    Pip $py @('torch==2.8.0', 'torchaudio==2.8.0', '--index-url', $cpu)
    Pip $py @('huggingface_hub==1.9.2', 'faster-whisper==1.2.1', 'speechbrain==1.1.2', 'soundfile', 'numpy')
    Write-Packages $py 'tools'
}
if ($want -contains 'maya') {
    $py = New-VoiceEnv 'maya'
    Pip $py @('torch==2.8.0', 'torchaudio==2.8.0', '--index-url', $cu128)
    Pip $py @('triton-windows==3.4.0.post21')
    Pip $py @("maya3 @ https://github.com/MayaResearch/maya2-native/archive/$MayaCommit.zip", '--extra-index-url', $cu128)
    Write-Packages $py 'maya'
}
if ($want -contains 'qwen') {
    $py = New-VoiceEnv 'qwen'
    Pip $py @('torch==2.8.0', 'torchaudio==2.8.0', '--index-url', $cu128)
    Pip $py @('qwen-tts==0.1.1', '--extra-index-url', $cu128)
    Write-Packages $py 'qwen'
}
if ($want -contains 'models') {
    $py = Join-Path $VoiceDir 'envs\tools\python.exe'
    & $py (Join-Path $Runtime 'fetch_models.py') --dest (Join-Path $VoiceDir 'models') --set 'maya,qwen,tools'
    if ($LASTEXITCODE -ne 0) { throw 'Model download or verification failed; run again to resume.' }
}
# quick import check of each engine environment (no GPU work)
foreach ($n in 'maya', 'qwen', 'tools') {
    $py = Join-Path $VoiceDir "envs\$n\python.exe"
    if (Test-Path $py) {
        & $py -c "import torch, sys; print('$n', sys.version.split()[0], 'torch', torch.__version__, 'cuda', torch.cuda.is_available())"
    }
}
$info = [ordered]@{ voice_dir = $VoiceDir; installed_at = (Get-Date).ToString('s'); maya_commit = $MayaCommit;
    envs = @('tools', 'maya', 'qwen') | Where-Object { Test-Path (Join-Path $VoiceDir "envs\$_\python.exe") } }
$info | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $VoiceDir 'runtime.json') -Encoding ASCII
Write-Host "Voice runtime ready in $VoiceDir" -ForegroundColor Green
