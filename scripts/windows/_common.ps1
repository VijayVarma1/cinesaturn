# Shared helpers for the CineForge start scripts (Windows PowerShell 5.1+). Dot-sourced, not run directly.
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

function Assert-Conda {
    # conda may be an .exe, a .bat or (after "conda init powershell") a PowerShell function: always call it by name
    if (-not (Get-Command conda -ErrorAction SilentlyContinue)) {
        throw 'conda was not found. Open an "Anaconda PowerShell Prompt" (or run "conda init powershell" once) and try again.'
    }
}

function Test-PortFree([int]$Port) {
    $inUse = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    return -not $inUse
}
