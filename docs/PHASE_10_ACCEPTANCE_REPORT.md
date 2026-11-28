# Phase 10 — End-to-end production acceptance (B-13)

Release under test: **0.16.1** (RC2), installed per user on the development workstation (Windows 11, RTX 3060).
Started 2026-11-28.

Rules
- One dedicated `[ACCEPTANCE]` project per workflow, created in the installed app. No other project is touched;
  the six films accepted on 2026-11-21 stay as they are.
- **Machine verification** and **human acceptance** are recorded separately. Machine approvals inside the test
  projects are given by the acceptance runner on the operator's instruction and are marked "without visual or aural
  inspection". Human acceptance means the owner has watched the film and accepts it; it is never inferred.
- Status values: CLOSED · NOT VERIFIED · BLOCKED (reason) · PENDING.

How the seven film workflows are run (operator, Windows)
1. Start CineForge AI Studio, Ollama and ComfyUI (`.\scripts\windows\start-comfyui.ps1`).
2. `.\scripts\windows\run-acceptance.ps1 -OperatorApproves`
   (reads the running app's address from `%LOCALAPPDATA%\CineForgeStudio\runtime\runtime.json`; reports in
   `backend\data\test_output\acceptance\phase10\`, not committed).

Industrial Safety LFI uses a document pipeline (report ingestion, evidence, discrepancy review) that the runner does
not cover; it is run through the installed app's screens with a fictional incident report.

## Run 1 on 0.16.1 (2026-11-28 13:39–15:38): stopped by two defects, fixed in 0.16.2
All seven film workflows got through brief, concepts, plan, screenplay, identities and storyboard; four through
images and speech; marketing through the mix. No run finished. Test projects #2–#8 are left as they are.

| Defect | Effect | Fix (0.16.2) |
|---|---|---|
| FFmpeg inherited the shell's control pipe (stdin); on Windows it blocked on the pipe while the service's watcher read it | Mix loudness check hung 600 s (projects 2, 6, 8); final render hung (project 7) | Service keeps a private copy of the pipe; stdin of the process and every child is the null device; subprocess test |
| Service keep-alive 5 s = runner poll 5 s | "Connection aborted/reset" during image generation (projects 3, 4, 5); generation itself completed | keep-alive 60 s; runner retries reads once; test |

Development runs (Phase 7.2) could not show either defect: the development service has no control pipe and
the runner had not been used with the packaged service.

## Results
| # | Workflow | Project | Machine verification | Human acceptance |
|---|---|---|---|---|
| 1 | AI Filmmaking | — | PENDING | PENDING |
| 2 | Corporate Films | — | PENDING | PENDING |
| 3 | Creative Storytelling | — | PENDING | PENDING |
| 4 | Documentaries | — | PENDING | PENDING |
| 5 | Education & Training | — | PENDING | PENDING |
| 6 | Marketing & Promotional | — | PENDING | PENDING |
| 7 | Product Explainer | — | PENDING | PENDING |
| 8 | Industrial Safety LFI | — | PENDING | PENDING |

## Installed-app operations
| Check | Status |
|---|---|
| Backup of the installed data after the runs, verified | PENDING |
| Export / download of a finished film | PENDING |
| Standard Mode run (`CINEFORGE_MODE=standard`): app works, image generation refused clearly | PENDING |
| Clean standard-user Windows 11 machine | BLOCKED: no admin rights for Windows Sandbox; no second computer arranged |
