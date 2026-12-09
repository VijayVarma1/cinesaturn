# Read-only: list processes that may hold CineForge files (python/uvicorn/node/webstorm/cineforge), with command lines.
$out = Join-Path (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path 'backend\data\test_output\cleanup\processes.txt'
Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python|uvicorn|node|webstorm|cineforge|sqlite|java|comfy|ollama' } |
  ForEach-Object { "{0}`t{1}`t{2}`t{3}" -f $_.ProcessId, $_.ParentProcessId, $_.Name, $_.CommandLine } | Set-Content -LiteralPath $out -Encoding utf8
Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in 8000, 8001, 8188, 11434, 38100, 5173, 5174 } |
  ForEach-Object { "LISTEN {0} pid {1}" -f $_.LocalPort, $_.OwningProcess } | Add-Content -LiteralPath $out -Encoding utf8
Write-Host "written $out"
