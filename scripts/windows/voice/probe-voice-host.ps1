<#
.SYNOPSIS
  Voice Studio: read-only check of this computer for the local voice runtime. Changes nothing.
.DESCRIPTION
  Records the NVIDIA driver and the CUDA version it supports, GPU memory, free space on every fixed drive,
  conda, FFmpeg, CPU and RAM, whether Ollama / ComfyUI are running, and whether the model download hosts answer.
  Output: JSON to -Out (default backend\data\test_output\voice\probe.json). No audio, no personal data.
#>
param([string]$Out)
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
if (-not $Out) { $Out = Join-Path $Root 'backend\data\test_output\voice\probe.json' }
New-Item -ItemType Directory -Force -Path (Split-Path $Out) | Out-Null

$r = [ordered]@{ at = (Get-Date).ToString('s'); computer = $env:COMPUTERNAME }
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($smi) {
    $q = & nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used --format=csv,noheader,nounits 2>&1
    $r.gpu = "$q"
    $head = (& nvidia-smi 2>&1) -join "`n"
    if ($head -match 'CUDA Version:\s*([0-9.]+)') { $r.cuda_supported = $Matches[1] }
} else { $r.gpu = 'nvidia-smi not found' }
$r.drives = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | ForEach-Object {
    [ordered]@{ drive = $_.DeviceID; free_gb = [math]::Round($_.FreeSpace / 1GB, 1); size_gb = [math]::Round($_.Size / 1GB, 1) } })
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$r.cpu = "$($cpu.Name) ($($cpu.NumberOfLogicalProcessors) logical)"
$r.ram_gb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
$r.os = (Get-CimInstance Win32_OperatingSystem).Caption + ' ' + [Environment]::OSVersion.Version.ToString()
$r.powershell = $PSVersionTable.PSVersion.ToString()
$conda = Get-Command conda -ErrorAction SilentlyContinue
if (-not $conda) { foreach ($c in @("$env:USERPROFILE\miniconda3\condabin\conda.bat", "$env:USERPROFILE\anaconda3\condabin\conda.bat")) { if (Test-Path $c) { $conda = $c; break } } }
$r.conda = if ($conda) { "$conda" } else { $null }
if ($conda) { $r.conda_envs = ((& $conda env list 2>&1) -join "`n") }
$ff = Get-Command ffmpeg -ErrorAction SilentlyContinue
$r.ffmpeg = if ($ff) { $ff.Source } else { $null }
$r.ollama_running = [bool](Get-Process ollama -ErrorAction SilentlyContinue)
$r.python_processes = @(Get-Process python -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }) | Select-Object -Unique
$curl = Join-Path $env:SystemRoot 'System32\curl.exe'
$r.hosts = [ordered]@{}
foreach ($u in 'https://huggingface.co', 'https://pypi.org/simple/', 'https://download.pytorch.org/whl/', 'https://github.com') {
    $code = & $curl -s -o NUL -w '%{http_code}' --max-time 15 $u 2>&1
    $r.hosts[$u] = "$code"
}
$r | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $Out -Encoding ASCII
Write-Host "Written: $Out"
