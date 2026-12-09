<#
.SYNOPSIS
  Voice Studio: run the real-inference benchmark (Maya 2 Native, Qwen3-TTS) and score it.
.DESCRIPTION
  Stops if Ollama has a model loaded or ComfyUI is busy (it never unloads them itself). Output under
  backend\data\test_output\voice\bench\: references\, <engine>_<device>\*.wav + results.json, scores.json,
  summary.json. Steps: refs, maya, qwen, qwen_cpu, score (default: all).
#>
param([string]$VoiceDir, [string[]]$Steps = @('refs,maya,qwen,qwen_cpu,score'))
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
if (-not $VoiceDir) { $VoiceDir = Join-Path $Root 'ai-engine\voice' }
$env:HF_HOME = Join-Path $VoiceDir 'cache\hf'; $env:HF_HUB_OFFLINE = '1'; $env:TRANSFORMERS_OFFLINE = '1'
$env:TORCH_HOME = Join-Path $VoiceDir 'cache\torch'; $env:TRITON_CACHE_DIR = Join-Path $VoiceDir 'cache\triton'
$env:TEMP = Join-Path $VoiceDir 'tmp'; $env:TMP = $env:TEMP; $env:PYTHONUTF8 = '1'
$rt = Join-Path $Root 'backend\voice_runtime'
$models = Join-Path $VoiceDir 'models'
$out = Join-Path $Root 'backend\data\test_output\voice\bench'
$s = ($Steps -join ',').Split(',') | ForEach-Object { $_.Trim() }
function Py($n) { Join-Path $VoiceDir "envs\$n\python.exe" }
$logs = Join-Path $out 'logs'; New-Item -ItemType Directory -Force -Path $logs | Out-Null
function Run([string]$Name, [string]$EnvName, [string[]]$PyArgs) {
    # output goes to log files per step (native output is not captured by a PowerShell transcript)
    $log = Join-Path $logs "$Name.log"
    $quoted = ($PyArgs | ForEach-Object { '"' + $_ + '"' }) -join ' '
    Write-Host "$(Get-Date -Format s) $Name -> $log"
    $p = Start-Process -FilePath (Py $EnvName) -ArgumentList $quoted -NoNewWindow -Wait -PassThru `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    Write-Host "$(Get-Date -Format s) $Name exit $($p.ExitCode)"
}
$b = Join-Path $rt 'benchmark.py'
if ($s -contains 'refs') { Run 'refs' 'maya' @($b, 'make_refs', '--models', $models, '--out', (Join-Path $out 'references')) }
if ($s -contains 'maya') { Run 'maya' 'maya' @($b, 'run', '--engine', 'maya2-native', '--models', $models, '--out', $out) }
if ($s -contains 'qwen') { Run 'qwen' 'qwen' @($b, 'run', '--engine', 'qwen3-tts-1.7b-base', '--models', $models, '--out', $out) }
if ($s -contains 'qwen_b') { Run 'qwen_b' 'qwen' @($b, 'run', '--engine', 'qwen3-tts-1.7b-base', '--models', $models, '--out', $out, '--refs-only', 'ref_en,ref_hi', '--tests-only', 'en_short,hi_short,gu_short,en_numbers,en_hi_mix,en_gu_mix,en_long', '--tag', 'b') }
if ($s -contains 'qwen_cpu') { Run 'qwen_cpu' 'qwen' @($b, 'run', '--engine', 'qwen3-tts-1.7b-base', '--models', $models, '--out', $out, '--device', 'cpu') }
if ($s -contains 'recheck_long') { Run 'recheck_long' 'tools' @((Join-Path $rt 'evaluate.py'), '--models', $models, '--bench', $out, '--only-tests', 'en_long,hi_long,gu_long', '--vad', '--tag', 'vad') }
if ($s -contains 'score') { Run 'score' 'tools' @((Join-Path $rt 'evaluate.py'), '--models', $models, '--bench', $out) }
Write-Host 'Benchmark steps finished.' -ForegroundColor Green
