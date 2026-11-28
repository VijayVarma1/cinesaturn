# CineForge AI Studio — Phase execution register (Phase 9 onward)

Living document. Baseline: `8bca678` (Phase 8 closed, v0.14.0). Status values: **CLOSED** (all acceptance criteria
met and verified), **IN PROGRESS**, **NOT VERIFIED** (implemented, verification outstanding), **BLOCKED** (reason given).

## Sources of the roadmap
- `PROJECT_COMPLETION_MASTER.md` → "Phase sequence note": … 8 Hardening · 9 Windows deployment. The status table also
  lists "9 End-to-end acceptance" (B-13), which follows deployment.
- `PROJECT_COMPLETION_BACKLOG.md` → B-12 Packaging (Tauri / portable), clean-machine test — Phase 9; B-30 GPL-3.0
  redistribution review before any installer — Phase 9; B-13 end-to-end acceptance project.
- Operator directive 2026-11-22 (master execution prompt): Phase 9 scope items 1–13 and the end-to-end and clean
  Windows 11 Enterprise acceptance sections.
- No phase after end-to-end acceptance is defined in the repository. Unassigned backlog items are listed under
  "Proposed backlog" and are **not** implemented speculatively.

## Phase 9 — Windows desktop deployment and release (B-12, B-30)
| Item | Existing before Phase 9 | Implemented in Phase 9 | Acceptance criteria | Evidence | Status |
|---|---|---|---|---|---|
| Desktop shell | React + TS frontend (Vite) | Tauri 2 shell `frontend/src-tauri` (splash, start-up error page, single instance, clean shutdown) | Installs per user, launches, starts the service, opens the studio | Splash, studio window, single instance and clean shutdown verified on the workstation 2026-11-28 | CLOSED |
| Packaged backend | `uvicorn main:app` in conda | `backend/cineforge_desktop.py` launcher + PyInstaller onedir spec; loopback only; controlled port 38100–38149; single instance per storage root; stdin/parent-PID shutdown; READY/FAILED protocol | Runs with no Python/conda; one instance; never binds 0.0.0.0; clean stop | 5 subprocess tests (dev VM); Windows packaged smoke test passed 2026-11-22 (healthy, schema 0011, 8 workflows, clean stop); 0.16.0/0.16.1 installed service runs with PATH = System32;Windows only (2026-11-28) | CLOSED |
| SQLite production config | SQLite, env-overridable paths | Desktop layout `database/`, `data/`, `backups/`, `config/`, `temp/`, `runtime/` under one storage root | DB created on first run; integrity preserved | launcher tests | CLOSED |
| Configurable storage | env vars only | Storage root (CLI/env/portable/saved location/default), `relocate` with SHA-256 verification (old copy kept), storage report with free space/system-drive warnings, own temp folder with >24 h clean-up | Data can live on any drive; never deleted | tests; live report on the workstation | CLOSED (relocate verified by automated tests; not yet run on Windows: NOT VERIFIED) |
| Local-first / offline | remote providers refused unless allowed | Offline mode (refuses remote providers even if allowed), network inventory endpoint + panel, Google Fonts removed (fonts bundled), strict CSP, no telemetry, no update checks | No hidden outbound connections | tests; build has no external URLs | CLOSED |
| Security | request IDs, safe logs, upload limits | Host-header allow-list (DNS-rebinding), CORS limited to the desktop origin, loopback bind, validated FFmpeg path setting | Foreign Host refused; loopback only | tests (unit + subprocess) | CLOSED |
| Upgrade / backup / restore | backup before migration; studio backups; offline restore tool | Space check, verified backup, interrupted-upgrade marker + automatic recovery, post-upgrade validation, automatic restore on failure (failed DB kept), JSON upgrade report; `restore` in the packaged CLI | No partial upgrades; nothing deleted | 5 upgrade tests + 4 existing | CLOSED (restore `--apply` verified by automated tests; on Windows only the dry run: NOT VERIFIED) |
| Standard / GPU modes | GPU coordinator | Mode detection (auto/standard/gpu, VRAM ≥ 8000 MiB), capability matrix, graceful fallback, Standard Mode refuses image generation with a clear message | Works without a GPU; GPU features gated | tests; live: RTX 3060 → GPU mode | CLOSED (GPU mode live; Standard Mode by tests, live Standard run in Phase 10) |
| FFmpeg | discovered on PATH / render.json | Not bundled (operator decision 2026-11-22); Settings → Renderer validates and saves the path | Clear message when missing | tests | CLOSED |
| Installer / portable | none | NSIS per-user (`installMode: currentUser`, WebView2 `skip`), portable zip with `portable.flag`, SHA256SUMS | No admin rights; no dev tools needed | Installed and tested on the workstation 2026-11-28 (launch, single instance, clean shutdown, backup, uninstall keeps data, reinstall) — PHASE_9_TEST_REPORT.md; in-place upgrade and portable verified 2026-11-28; RC2 0.16.1 installed over the top 2026-11-28 | CLOSED on the workstation; clean machine NOT VERIFIED (BLOCKED, see Phase 10) |
| Licensing (B-30) | IP-Adapter GPL-3.0 noted | ComfyUI + IPAdapter_plus not bundled (optional external runtime); generated THIRD_PARTY_NOTICES (Python, npm, Rust); owner decision 2026-11-28: CineForge proprietary, no open-source licence, used inside and outside the organisation; not code-signed | Nothing redistributed without review | LICENSING_REVIEW.md | CLOSED |
| Documentation | phase docs | `docs/release/`: installation and deployment (incl. runtime dependencies, GPU, storage, CLI), user guide, backup/restore/upgrade/rollback, security and privacy (incl. offline, outbound connections), troubleshooting, release notes + known limitations, clean-machine procedure, licensing review, third-party notices; README, ARCHITECTURE; bundled into the installer as `docs\` | Guides per section 10 of the directive | written 2026-11-28 | DONE (review by operator pending) |

Phase 9 status (2026-11-28): **CLOSED** on the workstation with release 0.16.1. Not verified: clean
standard-user machine (BLOCKED), Windows run of `relocate` and of `restore --apply`.

## Phase 10 — End-to-end production acceptance (B-13)
| Item | Acceptance criteria | Status |
|---|---|---|
| Packaged app, eight workflows | Dedicated `[ACCEPTANCE]` projects; machine verification and human acceptance recorded separately | Machine verification **CLOSED** 2026-11-28 on 0.16.4 (projects #9–#15, #18; backup, export, Standard Mode); human acceptance PENDING (owner); see PHASE_10_ACCEPTANCE_REPORT.md |
| Clean Windows 11 Enterprise | Standard user, no Python/Conda/Node/Git/WebStorm | BLOCKED: no administrator rights for Windows Sandbox (owner, 2026-11-28); needs a separate standard-user computer; procedure in docs/release/CLEAN_MACHINE_ACCEPTANCE.md |

## Proposed backlog (not assigned to a phase; not implemented speculatively)
**Phase 11 — Animated video (owner-approved 2026-11-28; 11.1 FEASIBLE, owner GO; 11.3–11.6 implemented (0.17.0–0.17.3); 11.7 machine verification CLOSED on 0.17.3 (project #22), human acceptance PENDING; see PHASE_11_ANIMATED_VIDEO.md):** local image-to-video and lip-sync models in ComfyUI behind the existing optional Video Generation stage (storyboard frame as first frame, per-clip approval, still-image fallback); starts with a one-shot feasibility test after Phase 10, model download and licence review need owner approval. · B-02 stage sync prompt · B-18/B-19 audio UX (waveform lanes) · B-22 single-project restore · B-24 multi-user reviewer
identity for LFI · B-29 whole-frame conditioning · B-31/B-32/B-33 quality features · API token for the local service
(defence against other local processes; loopback + Host checks are in place) · code signing of the installer
(needs a certificate from the organisation).

## Commits
| Date | Commit | Content |
|---|---|---|
| 2026-11-22 | 7f82a9b | Phase 9 part 1: desktop runtime, upgrade safety, modes, storage, network policy, Tauri shell, packaging scripts, notices |
| 2026-11-22 | cb463d1 | First Windows build: build-script fixes (isolated DLL resolution, DLL check), installer 31.6 MB + portable zip 40.5 MB |
| 2026-11-28 | e4cbce0 | README and ARCHITECTURE; storage writability probe no longer needs delete rights; tests isolate the settings folder |
| 2026-11-28 | d05b548 | v0.15.1: five user-facing fixes from the installed-app test |
| 2026-11-28 | 176d0c6 | v0.15.2: refresh unedited settings on upgrade; Phase 9 test report |
| 2026-11-28 | ae4a486 | Test report: in-place upgrade and portable verified |
| 2026-11-28 | d64c310 | v0.16.0 RC1: release document set, bundled into the installer |
| 2026-11-28 | 4f7681a | Owner decisions recorded (proprietary, external use, no admin rights) |
| 2026-11-28 | 395ba31 | v0.16.1 RC2: SAPI uses the fixed system PowerShell; RC1 results |
