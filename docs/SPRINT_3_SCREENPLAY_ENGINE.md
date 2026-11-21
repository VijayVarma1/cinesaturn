# Sprint 3 — Screenplay Engine (v0.5.0)

## 1. Approval integrity (carried over from Sprint 2 review)
- Plans and screenplays now distinguish **blocking errors** (cannot be approved; regenerate) from **warnings**
  (approval requires an explicit "I have reviewed these warnings" — API returns 428 otherwise).
- The acknowledged warnings and the time are stored with the approval.
- Plan blocking errors: scene total > 50% away from the brief's target; scenes use characters but no profiles exist.

## 2. Screenplay Engine (shared, workflow-independent)
- Input: the **approved production plan** + selected concept + approved brief. LFI screenplays therefore wait for
  evidence verification (Sprint 9) automatically — no LFI-specific code.
- **One scene per model request**: fits Qwen3's 4K context, any scene can be revised alone, continuity is carried by
  giving each scene the plan, characters, locations, the previous scene's ending and the next scene's purpose.
- Element model: `action`, `dialogue` (speaker required), `narration` (V.O.), `transition`.
- Draft operations: **revise a scene with notes** (model rewrites it; failed revisions keep the previous version),
  **edit by hand** (validated), **retry failed scenes**. Up to 10 earlier versions of each scene are kept.
- **Approval**: all scenes written, no blocking errors, warnings acknowledged; freezes the version and gates the
  Screenplay stage (`screenplay_approved`). A screenplay from an older plan/brief is stale and cannot be approved.
- **Export**: Fountain (`.fountain`, open plain-text screenplay format, opens in Highland, Fade In, WriterDuet, Beat).
- Restart recovery: scenes left pending/writing are marked failed with a clear message.

## Deterministic checks per scene
Blocking: no action/dialogue/narration. Warnings: non-standard heading; speaking characters not in the plan
(annotations like "(in vision)" and narrator aliases tolerated); estimated running time outside 50–150% of the
planned slot (spoken words ÷ 2.5/s + action words ÷ 4/s).

## Normalisation of common model mistakes (applied on read, so older scenes benefit too)
Speaker name repeated inside the line, stage direction inside dialogue → moved to parenthetical, "Narration"/"V.O."
→ NARRATOR, transitions trimmed to the transition itself ("CUT TO: SCENE 2: …" → "CUT TO:").

## Live verification (RTX 3060, Qwen3 14B, 2026-11-21)
| Run | Result |
|---|---|
| 10-scene screenplay | 116 s; ~31–32 tok/s per scene; 8/10 first pass |
| Failures | 2 scenes: dialogue without speaker → rejected, not guessed. Fixed by requiring all element fields in the schema |
| Retry failed | 34 s; 10/10 written, 0 errors, 0 warnings; estimate 5:11 vs 5:10 planned |
| Export | Valid Fountain after normalisation |
| Scene 1 revision #1 ("narration only for voice-over") | Partly fixed: one line moved to action, the whisper stayed narration |
| Scene 1 revision #2 (specific note) | Fixed; heading, character and hand-off to scene 2 preserved |
| **Version 2 (all fixes)** | **143 s, 10/10 first pass**, 0 errors; est. 4:53 vs 5:10; narration now genuine voice-over (14 lines) |
| New finding | Two narration lines copied from the previous scene (continuity prompt feeds its ending). Added a "repeats a line from the previous scene" warning + prompt rule; live v2 now shows exactly those 2 warnings |
| Approval integrity (live) | Unacknowledged warnings → 428; approving the superseded v1 → 409 |

## API
`GET /api/projects/{id}/screenplay` · `POST …/generate` · `POST …/{sid}/scenes/{n}/revise {notes}` ·
`PUT …/{sid}/scenes/{n}` · `POST …/{sid}/regenerate-failed` · `POST …/{sid}/approve {acknowledge_warnings}` ·
`GET …/{sid}/export.fountain` · Director: `POST …/director/plan/{id}/approve {acknowledge_warnings}`

## Tests: 101 (was 86)
