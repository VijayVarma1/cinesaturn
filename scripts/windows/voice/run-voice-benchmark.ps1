<#
.SYNOPSIS
  Voice Studio: run the real-inference benchmark (Maya 2 Native, Qwen3-TTS) and score it.
.DESCRIPTION
  Stops if Ollama has a model loaded or ComfyUI is busy (it never unloads them itself). Output under
  backend\data\test_output\voice\bench\: references\, <engine>_<device>\*.wav + results.json, scores.json,
  summary.json. Steps: refs, maya, qwen, qwen_cpu, score (default: all).
#>
param([string]$VoiceDir, [string]$Steps = 'refs,maya,qwen,qwen_cpu,score')
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
if (-not $VoiceDir) { $VoiceDir = Join-Path $Root 'ai-engine\voice' }
$env:HF_HOME = Join-Path $VoiceDir 'cache\hf'; $env:HF_HUB_OFFLINE = '1'; $env:TRANSFORMERS_OFFLINE = '1'
$env:TORCH_HOME = Join-Path $VoiceDir 'cache\torch'; $env:TRITON_CACHE_DIR = Join-Path $VoiceDir 'cache\triton'
$env:TEMP = Join-Path $VoiceDir 'tmp'; $env:TMP = $env:TEMP; $env:PYTHONUTF8 = '1'
$rt = Join-Path $Root 'backend\voice_runtime'
$models = Join-Path $VoiceDir 'models'
$out = Join-Path $Root 'backend\data\test_output\voice\bench'
$s = $Steps.Split(',') | ForEach-Object { $_.Trim() }
function Py($n) { Join-Path $VoiceDir "envs\$n\python.exe" }
if ($s -contains 'refs') { & (Py 'maya') (Join-Path $rt 'benchmark.py') make_refs --models $models --out (Join-Path $out 'references') }
if ($s -contains 'maya') { & (Py 'maya') (Join-Path $rt 'benchmark.py') run --engine maya2-native --models $models --out $out }
if ($s -contains 'qwen') { & (Py 'qwen') (Join-Path $rt 'benchmark.py') run --engine qwen3-tts-1.7b-base --models $models --out $out }
if ($s -contains 'qwen_cpu') { & (Py 'qwen') (Join-Path $rt 'benchmark.py') run --engine qwen3-tts-1.7b-base --models $models --out $out --device cpu }
if ($s -contains 'score') { & (Py 'tools') (Join-Path $rt 'evaluate.py') --models $models --bench $out }
Write-Host 'Benchmark steps finished.' -ForegroundColor Green
