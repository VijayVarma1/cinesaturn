<#
.SYNOPSIS
  Downloads one model file from its official Hugging Face repository into CineForge's model storage on G:,
  verifies its SHA-256 against the checksum Hugging Face publishes for the file (X-Linked-Etag of the LFS object)
  and only then gives it its final name. Never overwrites an existing file. Writes a JSON record.
.EXAMPLE
  download-model.ps1 -Repo SG161222/RealVisXL_V5.0 -File RealVisXL_V5.0_fp16.safetensors -Folder checkpoints
#>
param(
    [Parameter(Mandatory)] [string]$Repo,
    [Parameter(Mandatory)] [string]$File,
    [string]$Folder = 'checkpoints',
    [string]$Revision = 'main'
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$destDir = Join-Path $root "ai-engine\models\$Folder"
$dest = Join-Path $destDir $File
$partial = "$dest.partial"
$recordDir = Join-Path $root 'backend\data\test_output\models'
New-Item -ItemType Directory -Force -Path $recordDir | Out-Null
$record = Join-Path $recordDir ("download_" + ($File -replace '[^\w.-]', '_') + ".json")
if (-not $destDir.StartsWith('G:', 'OrdinalIgnoreCase')) { throw "Model storage is not on G: ($destDir)" }
New-Item -ItemType Directory -Force -Path $destDir | Out-Null
if (Test-Path -LiteralPath $dest) { throw "$dest already exists; nothing downloaded." }

$url = "https://huggingface.co/$Repo/resolve/$Revision/$File"
Write-Host "$(Get-Date -Format s) HEAD $url"
$head = & curl.exe -sSI $url | Out-String
$etag = ([regex]::Match($head, '(?im)^x-linked-etag:\s*"?([0-9a-f]{64})"?')).Groups[1].Value
$size = ([regex]::Match($head, '(?im)^x-linked-size:\s*(\d+)')).Groups[1].Value
$commit = ([regex]::Match($head, '(?im)^x-repo-commit:\s*([0-9a-f]+)')).Groups[1].Value
if (-not $etag) { Write-Host $head; throw 'Hugging Face did not publish a SHA-256 for this file; refusing to download.' }
Write-Host "expected sha256 $etag size $size commit $commit"
$free = (Get-PSDrive G).Free
if ($size -and ($free - [int64]$size) -lt 20GB) { throw "Not enough space on G: ($([math]::Round($free/1GB)) GB free)" }

$start = Get-Date
& curl.exe -L --fail --retry 5 --retry-delay 5 -C - -o $partial $url
if ($LASTEXITCODE -ne 0) { throw "curl failed ($LASTEXITCODE); the partial file is kept for resuming." }
$secs = [int]((Get-Date) - $start).TotalSeconds
Write-Host "$(Get-Date -Format s) downloaded in $secs s; hashing"
$hash = (Get-FileHash -LiteralPath $partial -Algorithm SHA256).Hash.ToLower()
$bytes = (Get-Item -LiteralPath $partial).Length
$ok = ($hash -eq $etag) -and (-not $size -or [int64]$size -eq $bytes)
if ($ok) { Move-Item -LiteralPath $partial -Destination $dest }
[ordered]@{ repo = $Repo; file = $File; revision = $Revision; repo_commit = $commit; url = $url
            expected_sha256 = $etag; sha256 = $hash; expected_bytes = $size; bytes = $bytes; verified = $ok
            path = $(if ($ok) { $dest } else { $partial }); seconds = $secs; finished = (Get-Date -Format s) } |
    ConvertTo-Json | Set-Content -LiteralPath $record -Encoding UTF8
if (-not $ok) { throw "Checksum mismatch: expected $etag got $hash. The file was NOT installed ($partial)." }
Write-Host "$(Get-Date -Format s) verified and installed: $dest"
