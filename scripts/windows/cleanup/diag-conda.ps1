# Read-only diagnosis of "conda run" from a folder with spaces (output to backend\data\test_output\cleanup\diag_conda.txt)
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$o = Join-Path $Root 'backend\data\test_output\cleanup\diag_conda.txt'
"TEMP=$env:TEMP`nComSpec=$env:ComSpec`nCONDA_EXE=$env:CONDA_EXE`nCONDA_PREFIX=$env:CONDA_PREFIX`nPWD=$(Get-Location)" | Set-Content $o
foreach ($k in 'HKCU:\Software\Microsoft\Command Processor', 'HKLM:\Software\Microsoft\Command Processor') { "AutoRun $k = $((Get-ItemProperty $k -ErrorAction SilentlyContinue).AutoRun)" | Add-Content $o }
"conda: $((Get-Command conda).CommandType) $((Get-Command conda).Source)" | Add-Content $o
(& conda --version 2>&1 | Out-String) | Add-Content $o
Push-Location -LiteralPath (Join-Path $Root 'backend')
"--- conda run from backend:" | Add-Content $o
(& conda run -n cineforge --no-capture-output python -c "import os;print('ok', os.getcwd())" 2>&1 | Out-String) | Add-Content $o
Pop-Location
Push-Location C:\
"--- conda run from C:\:" | Add-Content $o
(& conda run -n cineforge --no-capture-output python -c "import os;print('ok', os.getcwd())" 2>&1 | Out-String) | Add-Content $o
Pop-Location
"--- TEMP listing (conda run scripts):" | Add-Content $o
(Get-ChildItem $env:TEMP -Filter 'tmp*.bat' -ErrorAction SilentlyContinue | Select-Object -First 5 | Out-String) | Add-Content $o
Write-Host (Get-Content $o -Raw)
