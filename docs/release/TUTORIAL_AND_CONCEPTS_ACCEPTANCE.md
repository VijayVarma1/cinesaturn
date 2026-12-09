# CineForge AI Studio 1.0.0 — Help & Tutorial and AI Director concept editing: acceptance

Date: 2026-12-09 · Version: **1.0.0** (unchanged) · Build: `release/1.0.0` from commit `fb2ff20`, database schema
`0015_concept_versions` · Installed over the owner's 1.0.0 at 21:40 with the data kept.

## 1. Help & Tutorial

| Requirement | Result |
|---|---|
| *Tutorial* button in the header, beside Search, on every screen; opens without leaving the page | PASS (packaged app; `AppTutorial.test.tsx`) |
| Start, Continue, Browse modules, Full lifecycle, Search, Restart, Reset; progress and completion | PASS (`TutorialPanel.test.tsx`) |
| One fictional example film ("The Last Sunrise", Creative Storytelling); all 8 workflows explained | PASS (registry + backend test against the installed workflow definitions) |
| Lessons for all 14 modules in sidebar order, plus welcome and lifecycle (16 lessons, ~151 min) | PASS |
| Guided steps with numbers, time estimates, mark complete, resume across restarts | PASS (localStorage `cineforge.tutorial.v1`, separate from project data) |
| "Show me" highlights the real control (what / why / next), Escape exits | PASS (packaged app, screenshot 03) |
| Practice mode never creates or changes projects | PASS (test; no backend calls from the tutorial) |
| Offline; no database change for the tutorial | PASS |
| Written guide matches the tutorial (`docs/user-guide/MODULES.md` generated from the registry; `--check`) | PASS (`test_tutorial_content.py`) |

## 2. AI Director concept editing

Workflow implemented: **Generate → Review → Edit → Refine → Save → Approve → Production plan.**

| Requirement | Implementation |
|---|---|
| Card actions | View · Edit · Improve with AI · Regenerate · Duplicate · Versions · Select this concept (approve vN) |
| Editable fields | title, summary (logline), full narrative (up to 8,000 characters), tone, visual style, structure, key scenes, characters, risks, fit with the brief |
| AI refinement | instruction (free text or suggestions) → *proposed* version; accept (becomes current) or reject (kept as rejected); never overwrites |
| Regenerate one concept | new `ai_regenerated` version of that concept only; others untouched; previous kept |
| Versions | number, date/time, source (AI-generated / User-edited / AI-refined / AI-regenerated / Restored / Duplicated), summary, instruction, status (current, approved, previously approved, proposed, rejected); word-level comparison of any two; restore |
| Approval | approves one exact saved version; proposed/rejected versions cannot be approved; editing after approval needs a new approval, and production keeps using the approved version meanwhile |
| Production plan | written from the approved version's full content; records `concept.version_id`; a plan for any other version is not current and cannot be approved |
| Persistence | table `director_concept_versions` (migration 0015, additive); original AI output untouched; existing concepts backfilled as version 1 |
| Data safety | save refused if the concept changed since the editor opened; unsaved-changes guard; consistency warning when listed characters vanish from the narrative |

### Live acceptance with the local Qwen3 14B (`tools/concept_editing_live.py`, isolated database)

Run `run_20261209_214644`: **PASS, 21/21 checks.** Generate 3 concepts (50.6 s) → edit C1 title, narrative, tone,
visual direction and characters = v2 → Improve with AI "make the ending more impactful" = proposed v3 (30.6 s) →
accept → compare v1→v2 (title, logline, synopsis, tone, visual style, characters) and v2→v3 (synopsis, brief fit,
risks) → approve v3 → production plan (65.5 s) records C1 **version 3**, its request carried v3's title and
narrative and not the original concept, its characters are v3's (Asha Rao, Ravi) and none of the original's
(Elias, Mira) → plan approved → regenerate C2 (25.1 s): C1, C3, the approval and the plan unchanged → restart: every
version, the approval and the plan still there.

Earlier runs, kept for the record: `run_20261209_210240` (19/20) exposed a real gap — editing only the narrative
left the original Characters list, which the plan followed; fixed by the editor's consistency warning and a
realistic edit. `run_20261209_213702` and `run_20261209_214248` (20/21 each) failed only on the check itself
("Control Room Operator" / a personified "The Sunrise" matched ordinary plan text); the named dropped characters
were absent from the plans in both. The check was corrected before the passing run.

## 3. Tests

| Suite | Result |
|---|---|
| Backend, Windows (`windows-tests.ps1`) | 369 passed, 1 skipped (environmental) |
| Frontend, Windows | 90 passed (12 files) |
| New backend tests | `test_director_concepts.py` (14), `test_tutorial_content.py` (5) |
| New frontend tests | `ConceptPanels.test.tsx` (16), `AIDirector.test.tsx` (7), tutorial (27) |
| Type check / lint | `tsc -b` clean; eslint 0 errors (1 existing warning in AIDirector.tsx) |

## 4. Packaged application and data

Installer SHA-256 `ff677e3d…f7a` matched `SHA256SUMS.txt`; silent install exit 0; service ready in 7 s; health
`healthy 1.0.0 0015_concept_versions`. The upgrade from 0014 made a verified backup first
(`G:\CineForgeData\backups\cineforge_pre_0015_concept_versions_20261209_214043.db`, integrity ok) and validated
(integrity ok, no rows lost). The owner's project "Sunrise" kept its progress and its three concepts (now version 1
each, created 9 Dec 7:18 pm as before). Screenshots of the tutorial and the concept tools were taken in the installed
app; no project data was changed while taking them.

## 5. Known limitations

- Concept "characters" is a new field: concepts generated before it show an empty Characters list until edited.
- Comparison shows two versions at a time (any pair can be chosen).
- The installed build is commit `fb2ff20`; commit `c710ac2` (keeps the tutorial callout on screen for very tall
  highlighted sections, and the acceptance check fix) is in the repository and reaches the app with the next rebuild.
- Header search and bell icons remain placeholders in 1.0.0 (the tutorial says so).
