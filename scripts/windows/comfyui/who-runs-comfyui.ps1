# Read-only: which ComfyUI processes run, with command line, parent and start time.
$o = Join-Path (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path 'backend\data\test_output\comfyui\who.txt'
New-Item -ItemType Directory -Force -Path (Split-Path $o) | Out-Null
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*main.py*' -or $_.Name -like '*comfy*' -or $_.CommandLine -like '*run_nvidia_gpu*' } |
  ForEach-Object { $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($_.ParentProcessId)"; "{0}`t{1}`tparent {2} {3}`tstarted {4}`t{5}" -f $_.ProcessId, $_.Name, $_.ParentProcessId, $p.Name, $_.CreationDate, $_.CommandLine } |
  Set-Content $o -Encoding utf8
Get-Content $o | Write-Host
