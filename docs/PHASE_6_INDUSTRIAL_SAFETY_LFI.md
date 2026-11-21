# Phase 6 — Industrial Safety LFI workflow (v0.12.0)

Industrial Safety LFI is one workflow of CineForge. Its domain logic lives in `backend/app/lfi/`; the shared engines
gained only small, **config-driven** extension points that any workflow can use.

## Architecture
```
Project documents (existing upload API)  ── fingerprint, page text, OCR status, version chain (app/lfi/documents.py)
        │
        ▼
Evidence extraction (app/lfi/extraction.py)
   existing parser: G7 profile + NEW generic profile (more sections wins)
   existing extractors: incident_fields, incident_findings (chronology)
   PROTECTED structured_findings v0.2.0 (unchanged; called for root causes, conclusions, contributing factors,
   OMS failures, recommendations) + generic item splitter for other layouts
   optional AI proposals: one page per request, excerpt must be verbatim on the page, origin 'ai'
        │  every item: evidence ID, document, page located by searching the page text, exact excerpt, statement,
        │  type, category, origin, UNVERIFIED, confidence, audit history
        ▼
Discrepancy analysis (app/lfi/discrepancies.py) — date conflicts, equipment tag variants, unsupported root causes,
   unlinked recommendations, unlocated sources, summary-vs-detail figures, missing/thin chronology, different
   incidents across documents (never merged), existing timing engine. Stable fingerprints; human resolution required.
        ▼
Reviewer: verify / reject (reason) / edit (back to UNVERIFIED; excerpt never changes) / comment / add from a page (verbatim)
        ▼
Incident intelligence record (versioned, VERIFIED evidence only; unknowns listed; snapshot hash)
        ▼  approval: no unverified evidence, no open discrepancies, warnings acknowledged
Learning narrative (deterministic draft or local-AI draft; every fact/explanation/barrier/recommendation must cite
   evidence in the approved record; invented figures, blame and unknown citations are blocking; sensational wording
   and chronology order are warnings)
        ▼  approval
Production plan derived mechanically (no AI) → SHARED screenplay / storyboard / image / audio / editing / render
```

## Shared-engine extension points (generic, used by LFI through configuration)
| Extension | Where | LFI setting |
|---|---|---|
| `director.plan_source` (named hook) | `app/workflows/registry.py`, `director.service.approved_plan` | `learning_narrative` → plan derived from the approved narrative |
| `storyboard.generated_image_label` | registry + `build_image_spec` | `ILLUSTRATIVE ONLY — NOT INCIDENT FOOTAGE` on every generated image whose provenance has no label (an AI image is never evidence) |
| `storyboard.forbidden_terms` | registry + `check_shots` | blood, injury, wound, corpse, fatality, victim … → blocking shot error |
| `storyboard.reconstruction_requires` (hook) | registry + storyboard views | `verified_reconstruction` shots only once a current approved record exists |
| Hook registry | `app/workflows/hooks.py` | domain modules imported lazily; shared engines never import `app.lfi` directly |
AI Filmmaking and Product Explainer leave all of these empty: behaviour unchanged (regression-tested).

## Invalidation chain
Each approval stores a snapshot hash of documents (fingerprint, superseded) and evidence (status, statement, type).
A new document version, an edited or re-reviewed item, or new evidence makes the approved record stale →
`approved_narrative` → `approved_narrative_plan` → the shared screenplay's `is_current` → storyboard/images/…
all fail their existing currency checks. Nothing approved is deleted; it becomes non-current.

## Stage gates (industrial_safety_lfi.json)
| Stage | Exit conditions |
|---|---|
| report_ingestion | source_document_ingested, **lfi_documents_ingested** (extractable text; OCR-only files do not count) |
| incident_extraction | **lfi_evidence_extracted** |
| discrepancy_review (approval) | **lfi_discrepancies_resolved** |
| evidence_verification (approval) | **lfi_evidence_reviewed**, **lfi_intelligence_approved** |
| creative_brief (approval) | brief_complete (new LFI brief fields) |
| learning_narrative (approval) | **lfi_narrative_approved** (and plan derived) |
| screenplay … final_export | shared conditions (screenplay, storyboard, images, audio, timeline, QA, film) |
| factual_review (approval) | **lfi_intelligence_approved**, **lfi_screenplay_consistent** (no figure in the screenplay absent from the record) |
The existing stage engine enforces order, so no downstream stage can start before these.

## LFI brief
Incident title, reference, organisation/site, date, location, category, actual and potential consequences,
equipment/process, intended audience, learning objectives, target duration, language, tone, confidentiality,
required anonymisation. Supporting documents are the project documents.

## API (all under `/api/projects/{id}/lfi`, LFI projects only; writes refused for archived projects)
`GET ""` workspace · `GET /documents/{doc}/pages/{n}` · `GET /documents/{doc}/file` (original) · `POST /extract` ·
`POST /discrepancies/analyse` · `POST /discrepancies/{id}` · `POST /evidence/{eid}` · `POST /evidence/bulk` ·
`POST /evidence` (manual, verbatim) · `POST /ai-suggestions` · `POST /record/build` · `PUT /record/{id}` ·
`POST /record/{id}/approve` · `POST /narrative/draft` · `POST /narrative/ai` · `PUT /narrative/{id}` ·
`POST /narrative/{id}/approve` · `POST /plan/rebuild` · `GET /audit`.
AI tasks (registry, local by default): `lfi_evidence`, `lfi_narrative` (qwen3-14b via the existing job runner and GPU coordinator).

## Database
Migration `0010_lfi` (additive): `lfi_evidence`, `lfi_discrepancies`, `lfi_outputs`; `project_documents` gains
`sha256`, `doc_version`, `superseded_by`, `extraction`. Existing incident upload API and ingestion untouched.

## UI
"LFI workspace" (shown only when an LFI project exists): document register, evidence register with filters, bulk
verify and source-page viewer (excerpt highlighted, open original), discrepancies with resolve/dismiss notes,
incident intelligence record (basis badges, unknowns, checks, reviewer summary, approval), narrative editor
(statement kind + citations, live checks), downstream consistency, audit trail.

## Preserved
`structured_findings.py` v0.2.0 and its seven functions unchanged (guard test + extraction spy test). Existing
incident upload API, ingestion, parser G7 profile and discrepancy engine unchanged (generic profile registered additively).
Legacy project 3 stage records untouched.

## Limitations
- No OCR engine: scanned pages are detected and reported, never used as evidence (backlog B-23).
- DOCX has no fixed pages: pages follow explicit/rendered page breaks, otherwise page 1 (stated in the viewer).
- Single local reviewer identity ("reviewer"); no multi-user sign-off (Phase 8/9 access control).
- Discrepancy checks are heuristic (keyword overlap, tag patterns); they surface items for people, never decide.
- AI narrative / AI evidence proposals not live-tested against Ollama in this phase (unit-tested with a fake model).
