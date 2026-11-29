<#
.SYNOPSIS
  Phase 11.8: overnight prompt tuning. PROPOSES extra prompt rules; nothing is applied.
.DESCRIPTION
  Replays past storyboard or visual-identity requests from the CineForge database with the local models, scores the
  answers with yes/no checks, and tries one new rule at a time, keeping only rules that raise the score.
  The proposal is written to backend\data\prompt_tuning\<timestamp>-<task>\proposal.md. To use a rule, copy it into
  backend\config\prompt_rules.json (or the desktop app's config folder). Run while CineForge is not generating.
.EXAMPLE
  .\scripts\windows\tune-prompts.ps1 -Task storyboard -Cases 12 -Rounds 6
#>
param(
    [ValidateSet('storyboard', 'visual_identity')][string]$Task = 'storyboard',
    [int]$Cases = 10,
    [int]$Rounds = 5,
    [string]$DatabaseUrl,        # e.g. the installed app's database: sqlite:///C:/Users/<you>/AppData/Local/CineForgeStudio/database/cineforge.db
    [string]$CondaEnv = 'cineforge'
)
. (Join-Path $PSScriptRoot '_common.ps1')
Assert-Conda

if ($DatabaseUrl) { $env:CINEFORGE_DATABASE_URL = $DatabaseUrl }
Push-Location (Join-Path $Root 'backend')
try {
    conda run -n $CondaEnv --no-capture-output python -m tools.prompt_tuning.tune --task $Task --cases $Cases --rounds $Rounds
    if ($LASTEXITCODE -ne 0) { throw "Prompt tuning stopped (exit $LASTEXITCODE)." }
} finally {
    Pop-Location
}
