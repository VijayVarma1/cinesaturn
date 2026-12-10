# CineForge AI Studio 1.0.0 — Final-film approval and Storyboard card layout: acceptance

Version **1.0.0** (unchanged). No database migration. Commits `327d09d` (both fixes), `4323251` (project status
follows the pipeline). Status per item: PASS = executed and passed; PENDING = not yet executed.

## A. Final-film approval

**Root cause (backend, found in the Sunrise log and data).** For an animated film, `run_final` marked the spoken-line
film review "running", committed, and then read the render after its database session had closed
(`DetachedInstanceError`, `final.py` line 397, logged as "final render crashed" on 10 Dec at 23:58 and 00:09). The
render itself had already been saved as succeeded with QA passed, but the review was never started and stayed
"running" for ever. The Final film panel hides the approval while the review runs, and the backend refuses approval
then — so the action never appeared. Contributing gaps: a review that failed was never recorded as failed, a review
cut off by a restart was never recovered, the contact-sheet review existed only in the browser, there was no record
of a full-film review, and approving another render erased the previous approval. Existing tests used still films,
which never take that path; the new test reproduces the exact error on the old code.

**Fix.** The review decision is made inside the session; any review error is stored as `failed`; a stale `running` is
reported as `interrupted` (and recovered at start-up) and can be run again. Three separately recorded activities:
contact-sheet review, full-film review (player-reported playback ≥ 95 % of the film plus the explicit statement, or
the statement alone when the player cannot report playback), and *Approve Final Film* for the exact newest render.
Approval stores project, render id and version, file and SHA-256, time, reviewer (Windows account in the personal
workspace; CineForge has no user accounts), QA result, both reviews and timeline/mix provenance; earlier approvals stay
in the history and never carry over to a newer render; stage 11's condition requires the newest render to be approved.
Project status becomes "Completed" when every stage is done.

| Check | Result |
|---|---|
| Backend `test_final_approval.py` (8): crash path, failed/interrupted review + re-run, sequence and record, critical QA blocks, stage 11 + 100 % + project status, new render needs new approval + history, restart persistence, legacy approvals | PASS |
| Updated `test_final`, `test_contact_sheet`, `test_hardening`, `test_review_gates`, acceptance runner | PASS |
| Frontend `FinalRenderPanel.test.tsx` (10): states, three steps, playback tracking, tracking unavailable, approve, refused approval, acknowledgements + re-run, QA failed, approved + stage 11, invalidated | PASS |
| Windows full suites (build `327d09d`): backend 377 passed, 1 skipped; frontend 100 passed | PASS |
| Installed app (`327d09d`): Sunrise's stuck review shown as "did not finish" with *Run the check again* | PASS |
| **Sunrise live**: the owner reviewed render v2 in the installed app — contact sheet 03:53:52; full-film review 03:57:17 with the player reporting 189.9 of 189.9 s played; approved 03:57:27 (studio-user, SHA-256 matches the file, QA passed, timeline v1 / mix v2); stage 11 completed 03:57:31; every stage done (100 %). Render v1 has no approval. | PASS (read from a copy of the database) |
| Sunrise project status "Completed" | fix committed (`4323251`); PENDING in the installed app |
| Restart CineForge and confirm the approval persists | PENDING (next run of `run_step.cmd`; covered by an automated restart test) |
| New render in a separate test project cannot inherit an approval | PASS in the automated tests with real FFmpeg renders (Windows and VM); not repeated in the installed app |

## B. Storyboard Studio identity cards

**Root cause (CSS).** The identity action rows reused `.cf-sp-actions`, a Screenplay row that never wraps, and
`.cf-stage-btn` is `white-space: nowrap`; three reference buttons (~420 px) were wider than the 300 px grid track, and
grid/flex children kept their min-content width, so "Remove reference" spilled out (and under the next card).
Candidate tiles were a fixed 110 px with `overflow: hidden`, which clipped "Use as reference".

**Fix (scoped to identity cards).** Wrapping action rows, `min-width: 0` on cards and their children, a grid track that
never exceeds the window, candidate tiles in a responsive grid, images at full width with their aspect ratio kept.

| Check | Result |
|---|---|
| Installed app before the fix: "Remove reference" overflows on Engineer, Control Room, Pipeline Corridor, Refinery Exterior, Refinery Walkway, Control Panel, High-Visibility Vest, Steel Grating | captured (screenshots A1, A2) |
| `frontend/tools/identity_layout_check.py` in Chromium with the app's stylesheets and the nine Sunrise identities (references, candidates, missing references, an unlocked card), widths 1024 / 1280 / 1440 / 1920: before — 6 buttons overflow by 70–95 px at 1024, 1440 and 1920, horizontal scroll at 1024 | reproduced |
| Same check after the fix: no element outside its card, no overlap, no horizontal scroll, no distorted image, all four widths | PASS |
| Installed app after the fix at several window widths (screenshots) | PENDING (computer use was stopped before these were taken) |

## Data preserved

Sunrise and all other data untouched by the changes; no migration; installs kept the data root
`G:\CineForgeData` (database 3.1 MB before the install, project and its 9 identities, renders, approved plan intact).
Nothing was deleted.
