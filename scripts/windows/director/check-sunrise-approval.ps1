<#
  Read-only check of the installed CineForge (must be running): final renders of a project with their render
  version, approval state, review records and approval record; stage 11 (final_export) and project progress; and
  whether the stage condition still reports a missing approval. Writes
  backend\data\test_output\concepts\sunrise_approval_<label>.json. Changes nothing.
#>
param([int]$ProjectId = 1, [string]$Label = 'check')
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$dataRoot = (Get-Content (Join-Path $env:LOCALAPPDATA 'CineForgeStudio\location.json') -Raw | ConvertFrom-Json).root
$url = (Get-Content (Join-Path $dataRoot 'runtime\runtime.json') -Raw | ConvertFrom-Json).url
$res = [ordered]@{ label = $Label; at = (Get-Date -Format s); url = $url }
$hl = Invoke-RestMethod "$url/api/health"
$res.health = "$($hl.status) $($hl.version) $($hl.schema_revision)"
$p = Invoke-RestMethod "$url/api/projects/$ProjectId"
$res.project = [ordered]@{ id = $p.id; title = $p.title; progress = $p.progress; status = $p.status; current_stage = $p.current_stage }
$ed = Invoke-RestMethod "$url/api/projects/$ProjectId/timeline"
$res.renders = @($ed.renders | Where-Object { $_.kind -eq 'final' } | ForEach-Object {
    $o = $_.output
    [ordered]@{ id = $_.id; render_version = $_.render_version; is_latest = $_.is_latest_final; status = $_.status
        approval_state = $_.approval_state; qa_passed = $o.qa.passed; qa_critical = @($o.qa.critical).Count; qa_warnings = @($o.qa.warnings).Count
        spoken_line_review = $o.review.status; contact_sheet_review = $o.contact_sheet_review.reviewed_at
        full_review = if ($o.full_review) { "$($o.full_review.confirmed_at) tracking=$($o.full_review.tracking) coverage=$($o.full_review.coverage)" } else { $null }
        approved_at = $_.approved_at
        approval = if ($o.approval) { [ordered]@{ render_id = $o.approval.render_id; render_version = $o.approval.render_version
            sha256 = $o.approval.sha256; approved_at = $o.approval.approved_at; reviewer = $o.approval.reviewer.account
            superseded_at = $o.approval.superseded_at; timeline_version = $o.approval.provenance.timeline_version
            audio_mix_version = $o.approval.provenance.audio_mix_version } } else { $null }
        sha256 = $o.sha256; file = $o.file } })
$st = Invoke-RestMethod "$url/api/projects/$ProjectId/stages"
$res.progress = $st.progress
$res.stages = @($st.stages | ForEach-Object { "$($_.sequence) $($_.key) $($_.status)" })
$fe = $st.stages | Where-Object { $_.key -eq 'final_export' }
$res.final_export = [ordered]@{ status = $fe.status
    failing = @($fe.exit_conditions | Where-Object { -not $_.satisfied } | ForEach-Object { "$($_.description): $($_.reason)" }) }
$out = Join-Path $Root "backend\data\test_output\concepts\sunrise_approval_$Label.json"
$res | ConvertTo-Json -Depth 6 | Set-Content $out -Encoding utf8
Get-Content $out | Write-Host
