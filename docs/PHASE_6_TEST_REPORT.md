# Phase 6 — Test report

## Automated (dev VM, Python 3.12, FFmpeg 4.4) — 172 passed, 0 failed
New `tests/test_lfi.py` (11 tests, synthetic documents from `tests/lfi_fixtures.py`; no real report is used or modified):
| Test | Covers |
|---|---|
| pdf_pages_fingerprint_and_ocr_detection | PDF page text, SHA-256, blank page reported `partial_ocr_required` (never "extracted"), page API, original download |
| docx_page_breaks_and_document_versions | DOCX page breaks → pages; same file name re-uploaded → v2, v1 superseded |
| extraction_is_traceable_unverified_and_idempotent | protected structured_findings v0.2.0 called (spy); generic profile chosen; chronology/root cause/recommendations/lessons; **every excerpt found on its page**; all UNVERIFIED; re-extraction creates nothing |
| discrepancies_across_documents_require_human_resolution | date conflict (14/03 vs 15/03, blocking), equipment P-101A vs P-101B, unlinked recommendation, summary figure not in detail; resolution needs a note; survives re-analysis |
| unrelated_reports_are_flagged_not_merged | different incident references → blocking `different_incidents` |
| review_actions_audit_and_manual_evidence | verify / reject needs reason / edit resets to UNVERIFIED keeping excerpt / audit history / manual evidence must be verbatim on the page |
| ai_suggestions_are_verbatim_checked_and_never_verified | fake model: verbatim proposal kept (origin ai, UNVERIFIED), hallucinated one discarded, OCR page never sent |
| lfi_end_to_end_gates_record_narrative_plan_and_invalidation | every stage gate in order; record from verified only; approval needs reviews + resolved discrepancies; brief; narrative guard rails (uncited fact, blame, invented 09:45, unknown citation); approval → plan; shared `approved_plan` returns it; new document version → record stale, plan gone, condition fails |
| lfi_endpoints_refuse_other_workflows_and_archived_projects | 409 for AI Filmmaking projects; archived LFI read-only; film workflow has no plan hook |
| lfi_visual_disclosure_and_forbidden_content | forbidden terms block shots; verified reconstruction gated; evidence_reference image still labelled ILLUSTRATIVE; film workflow unaffected |
| screenplay_consistency_flags_unsupported_figures | "9 bar" and "08:40" not in the record are flagged |

Existing tests adjusted (behaviour preserved, reason recorded):
- `helpers.COMPLETE_BRIEFS["industrial_safety_lfi"]` — new required LFI brief fields.
- `test_director` — the obsolete "Sprint 9" roadmap text replaced by the real reason (409 unchanged).
- `test_stages` reopen test — now extracts evidence before completing `incident_extraction` (new gate).
- `test_project_documents` — compares the upload folder before/after instead of assuming no PDF exists (other tests now store valid PDFs).

Regression: full previous suite (161) passes, incl. AI Filmmaking director/screenplay/storyboard/images/audio/editing/render/production.
Frontend: `tsc` clean, ESLint 0 errors (1 pre-existing warning).

## Live (Windows backend, real database)
| Check | Result |
|---|---|
| Migration 0010 on the real DB (automatic pre-migration backup) | applied; v0.12.0 |
| Legacy LFI project 3 workspace | opens (no documents uploaded yet); its 15 legacy stage records untouched |
| AI Filmmaking project 4 | storyboard approved, 66 approved images, 9 identities — unchanged; LFI API refuses it (409) |
| LFI end-to-end with a real model / real report | **not run** (no synthetic LFI project created in the user's studio; AI paths unit-tested with a fake model) |

## Validation commands for the user (PowerShell)
```powershell
conda activate cineforge
cd "<repository folder>\backend"; python -m pytest -q tests\test_lfi.py; python -m pytest -q
cd ..\frontend; npm run build
```
Then in the app: create an Industrial Safety LFI project → upload a report (project Documents) → LFI workspace →
Extract → review evidence → resolve discrepancies → build/approve record → narrative → Screenplay Studio.
