# Acceptance record — Piper, Theme & Colour Palette Studio, documentation and tutorial (CineForge AI Studio 1.0.0)

Date: 11 Dec 2026 · Version: 1.0.0 (VERSION unchanged) · Studio PC: Windows 11, i9-12900K, 64 GB, RTX 3060 12 GB.
Local commits: `73d1646`, `f9fc179`, `bbdcc88`, `d8c892a` and the commit adding this record. Nothing was pushed.

## 1. Results

| Area | Result | Evidence |
|---|---|---|
| Backend tests (Linux VM) | PASS — 431 passed, 1 skipped | 10 chunks of `backend/tests` |
| Backend tests (Windows) | 421 passed, 1 skipped, 10 failed → fixed | the 10 were Piper test-harness failures on Windows only (fake runtime had no interpreter); after `d8c892a` `test_piper.py` + `test_tutorial_content.py` re-run on Windows: 31 passed |
| Frontend (Vitest) | PASS — 140 tests, 18 files (Linux and Windows) | `npm test`; `tsc -b` clean; ESLint 0 errors (1 pre-existing warning in AIDirector.tsx); `vite build` OK |
| Tutorial consistency | PASS | `export_tutorial_docs.py --check` (35 files); every page, target, link, diagram, chart and the version checked by tests |
| Mermaid | PASS — 27 tutorial diagrams + every block in README/ARCHITECTURE rendered (mermaid 11.17.2, Chrome) | `render.py` |
| Links | PASS — 43 Markdown files, 308 relative links, 0 broken | link check |
| Desktop build | PASS — backend smoke test healthy (schema 0016, 8 workflows); installer and portable built | `build-backend.ps1`, `build-desktop.ps1` |
| Installed app | see §3 | computer-use check of the installed build |

## 2. Piper live check (development code on Windows)

`scripts/windows/voice/piper-live-check.ps1` → `backend/data/test_output/piper_live/piper_live_report.json` (own folder,
not the studio data root): real downloads; runtime installed and self-tested (piper-tts 1.9.0, onnxruntime 1.32.0,
Python 3.12.10; python.org SHA-256 matched); three voices installed and validated (en_GB-alba-medium CC BY 4.0;
hi_IN-pratham-medium and en_US-ryan-medium CC BY-NC-SA 4.0); 9 syntheses, real-time factor 0.020–0.023, peak RAM
223–252 MB; synthesis with network calls blocked in-process succeeded; a corrupted model copy was refused. The first
run found a defect (peak-RAM measurement failed every synthesis); fixed in `bbdcc88` before the second run.

## 3. Installed application (packaged build, `G:\CineForgeData`)

| Check | Result |
|---|---|
| Palette button immediately left of Tutorial; Theme Studio opens beside the page | PASS (screenshot 05) |
| 201 themes / 20 categories listed; AA badges | PASS |
| Preview of a light theme recolours the whole app; Cancel preview returns to the active theme | PASS (06) |
| Applied theme ("Rainforest", applied by the user) kept after closing and reopening the app | PASS (10) |
| Piper runtime installed through the packaged app's Settings (state Ready, `G:\CineForgeData\data\piper\runtime`, 161.4 MB) | PASS (01) — the install itself had been started from the UI before this check |
| Refresh catalogue (191 voices) | PASS (02) |
| Install hi_IN-pratham-medium from the UI: downloaded, validated, licence CC BY-NC-SA shown with details and SHA-256 | PASS (03) |
| Test synthesis in Hindi: 3.495 s of speech in 0.109 s, peak RAM 222.7 MB, CPU | PASS (03) |
| Voice Studio → Text-to-Voice → Piper: two Hindi paragraphs → 2 segments, 22.3 s, generated in 0.453 s on the CPU; regenerate segment 2 → take 2, re-stitched | PASS (04) |
| Tutorial: 57 lessons, modules 1–19, version line, Mermaid diagram rendered in theme colours under the app's CSP, "Open Theme Studio" link opens the drawer | PASS (07–09) |
| Final rebuild (`d8c892a`) reinstalled at 20:14: installer SHA-256 matches, health `healthy 1.0.0 0016_shot_image_settings`; Sunrise final-film approval (render v2) still recorded; theme still applied after the reinstall | PASS (`step_1211-2010.log`) |

Screenshots: `Downloads\CineForge-screenshots\piper-themes\` (01–10).

Not tested in the installed app: *Save to project* of a Piper take and its use in the Audio Studio mix and Editing
timeline (not done, to avoid adding assets to the Sunrise project; covered by the automated test
`test_voice_studio_generates_long_text_with_piper_on_the_cpu`), a physical network disconnection (offline verified
by blocking network calls in-process and by the code path), a machine without the Visual C++ runtime, and a clean
second computer.

## 4. Sunrise project

The final-film approval of render v2 (10 Dec 2026, 22:27 UTC) is still recorded. The project shows *In production*
(73 %) because on 11 Dec 2026 at 10:37 UTC (16:07 IST) a new image for shot P1-SB1-S03-05 was generated with Juggernaut
XL and approved in the app (asset 164 replaced asset 48), which reopened Editing, Quality review and Render & export.
This happened before this work began; no project, asset or database record was changed by this work.

## 5. Coverage matrix (requirement × README / ARCHITECTURE / Tutorial)

| Requirement | README | ARCHITECTURE | Tutorial |
|---|---|---|---|
| Product, philosophy, 8 workflows, lifecycle | §1–3 | §1, §4 | Welcome, lifecycle, Modules 2–3 |
| AI Director, plan, screenplay, storyboard, consistency | §4 | §5–6 | Modules 5–8, pane lessons |
| Image Studio, multi-model, discovery, validation, regeneration, cache fix | §5–6 | §7–9 | Module 9, sys-models, t-model-missing/t-validation |
| Video | §7 | §10 | Module 10 |
| Voice Studio, consent, engines | §8 | §11 | Module 11, pane voice |
| Piper: runtime, voices, licences, offline, CPU, measurements | §8 table, §8a | §21 | sys-piper, Module 11, Module 17, t-piper, charts piper_speed/piper_size |
| Windows SAPI | §8 table, §9 | §20 | Modules 11–12, Module 17 |
| Audio, editing, final film, approval, export | §4 | §12 | Modules 12–14, 16 |
| Asset Library, Production, Settings, AI Runtime | §4 | §3, §15 | Modules 15–17, pane lessons |
| GPU orchestration | §9 | §13 | Module 17, sys-gpu |
| Theme Studio, tokens, persistence, accessibility | §8b | §22 | Module 18, t-theme, chart theme_contrast |
| Tutorial and help | §4 | §3 | Module 19 |
| Requirements, installation, optional components | §10–11 | §19 | sys-storage, sys-about |
| Privacy and security | §12 | §17 | Settings lessons |
| Troubleshooting | §13 | §23 | 12 troubleshooting lessons |
| Known limitations | §14 | — | relevant lessons |
| Database, API, storage, backup, testing, deployment, task routing, logging | §16 | §14–16, §18–20, §23 | sys-backup |

## 6. Known gaps

- Toolbar Search and Notifications icons have no action; Dashboard tiles other than Total projects show 00.
- Windows SAPI is offered in Audio Studio, not in Voice Studio's Text-to-Voice.
- After regenerating one Piper segment, the performance line shows that run's figures only.
- mermaid brings two low-severity npm audit findings (katex).
