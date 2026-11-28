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

## Run 2 on 0.16.2 (2026-11-28 16:58–18:23)
All seven film workflows passed end to end in the installed app: every runner check and every final-render QA
check passed, no warnings, no failed jobs; 1 h 25 min in total. Approvals inside these projects were given by the
runner without visual or aural inspection; human acceptance is pending.

## Industrial Safety LFI: two defects found while preparing its run, fixed in 0.16.3
The LFI run is driven through the same API the screens use (`run-acceptance.ps1 -Only industrial_safety_lfi`),
with the fictional report `tools/acceptance/scenarios/documents/INC-2026-117_fictional_report.pdf`. Rehearsing it
against the real backend (stand-in AI engines) found:

| Defect | Effect | Fix (0.16.3) |
|---|---|---|
| Record approval required saved discrepancy rows as proof that the analysis ran | A consistent report (no discrepancies) could never be approved | analysis run is recorded; old projects still recognised by their rows |
| Screenplay stage condition required a selected AI Director concept | LFI projects (plan derived from the narrative) stuck at 40% | condition follows the workflow's plan source, as the screenplay engine does |

Both are locked in by the end-to-end test `test_industrial_safety_lfi_end_to_end_from_a_report` (253 backend tests pass).

## LFI run on 0.16.3 (project #17) and fixes in 0.16.4
0.16.3's fixes held in the real app (a consistent report's record was approved; stages advanced). The storyboard was
then blocked by the app's own rules: one shot described an injury (LFI visual-safety rule, working as designed) and
shots showed an "Operator" with no locked look. Cause of the second: the narrative-derived plan looked up evidence
categories on a field that does not exist, so it never cast the anonymous Operator — fixed in 0.16.4. The runner now
also acts as a reviewer when a storyboard is blocked (records each action). Project #17 is left as it is.

Installed-app checks: the first attempt failed in the test script itself (Windows PowerShell 5.1 returns a JSON list as
one object; `--home` placed after the command). Fixed; the re-run passed. The app also now writes backups under a
temporary name so an unfinished backup is never listed (0.16.4).

## Phase 10 machine verification: complete (2026-11-28, release 0.16.4)
All eight workflows pass end to end in the installed app; backup, export and Standard Mode pass. The seven unfinished
projects of run 1 (#2–#8) are archived (not deleted). Remaining: human acceptance of the eight films (owner), and the
clean standard-user machine test (BLOCKED).

## Results
| # | Workflow | Project | Machine verification | Human acceptance |
|---|---|---|---|---|
| 1 | AI Filmmaking | #9 | **CLOSED** — run 2 passed (12 checks), 75 s 1920×1080, final QA 14/14, 12.5 min | PENDING (owner to watch) |
| 2 | Corporate Films | #10 | **CLOSED** — passed (13 checks), 76.5 s 1920×1080, QA 14/14, 12.2 min | PENDING (owner to watch) |
| 3 | Creative Storytelling | #11 | **CLOSED** — passed (12 checks, character + location references), 71.75 s 1920×1080, QA 14/14, 17.2 min | PENDING (owner to watch) |
| 4 | Documentaries | #12 | **CLOSED** — passed (14 checks), 157 s 1920×1080, QA 15/15, 15.8 min | PENDING (owner to watch) |
| 5 | Education & Training | #13 | **CLOSED** — passed (13 checks), 121.75 s 1080×1080, burned subtitles, QA 13/13, 14.3 min | PENDING (owner to watch) |
| 6 | Marketing & Promotional | #14 | **CLOSED** — passed (13 checks), 35 s 1080×1920, burned subtitles, QA 14/14, 5.9 min | PENDING (owner to watch) |
| 7 | Product Explainer | #15 | **CLOSED** — passed (13 checks), 43.25 s 1920×1080, QA 14/14, 6.5 min | PENDING (owner to watch) |
| 8 | Industrial Safety LFI | #18 | **CLOSED** — 0.16.4, passed (22 checks): fictional report → 25 evidence items verified, 0 discrepancies, record + narrative approved, Operator cast, 38 shots (12 text cards), 143.5 s 1920×1080, QA 15/15, 100 %, 17.7 min | PENDING (owner to watch) |

## Installed-app operations
| Check | Status |
|---|---|
| Backup of the installed data after the runs, verified | **CLOSED** — 0.16.4: 436 files, no hash mismatch, database integrity ok, 18 projects |
| Export / download of a finished film | **CLOSED** — project #9 package: 28 files, 38.5 MB, final film + manifest |
| Standard Mode run (`CINEFORGE_MODE=standard`): app works, image generation refused clearly | **CLOSED** — second service on a separate test data folder: mode standard, image generation refused (409, clear message), clean stop |
| Clean standard-user Windows 11 machine | BLOCKED: no admin rights for Windows Sandbox; no second computer arranged |
