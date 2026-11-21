# Phase 7.2 — Workflow acceptance testing (v0.13.2)

## Framework
`backend/tools/acceptance/` — one scenario per workflow (`scenarios/*.json`: fictional brief, plan direction, optional
references, expected frame size / render profile / subtitles / disclosure) and `runner.py`, which drives the whole
shared pipeline over the HTTP API and writes a JSON + Markdown report (timings, checks, GPU reading after every step,
acknowledged warnings).

Safety: only projects titled `[ACCEPTANCE] …`; approvals only with `--operator-approves` (the person running it is the
acceptance-test operator); without the flag it stops at the first approval gate. Image and speech approvals are
recorded as made without inspection, and the report lists the assets for human review.

    cd backend
    python -m tools.acceptance.runner tools/acceptance/scenarios/corporate_films.json --operator-approves

The live runs in this phase were driven step for step by an equivalent browser-side runner (the assistant's only
route to the Windows backend), which additionally **paused for a real visual review** after images, for identity
warnings and for reference picks. The Python runner is covered by `tests/test_acceptance_runner.py` (two complete
pipelines with fake engines and real FFmpeg).

## Results (Windows, RTX 3060 12 GB, live models) — all five workflows passed end to end
| Workflow | Project | Frame | Shots / text cards | Film | QA | Notes |
|---|---|---|---|---|---|---|
| Corporate Films | 7 | 16:9 | 16 / 4 | 1920×1080, 73.8 s, soft subs | 14/14 | clean run |
| Education & Training | 8 | **1:1** | 33 / 9 | 1080×1080, 95.3 s, burned subs | 13/13 | 2 unsafe frames rejected; timeline bug fixed |
| Documentaries | 9 | 16:9 | 27 / 6 | 1920×1080, 157.5 s, soft subs, label burned | 14/14 | runaway generation fixed |
| Marketing & Promotional | 10 | **9:16** | 9 / 3 | 1080×1920, 23.3 s, burned subs, disclaimer outro | 13/13 | 4 product fixes |
| Creative Storytelling | 11 | 16:9 | 15 / 0 | 1920×1080, 79.5 s, soft subs | 14/14 | character + location references |

## Defects found live and fixed (all with regression tests)
| # | Found in | Defect | Fix |
|---|---|---|---|
| 1 | 3 of 3 projects | Identity proposals omitted the person's presentation | proposal prompt requires it (verified: 3 later runs needed no edit) |
| 2 | Education | Generated timeline unapprovable: 0.75 s fades next to 0.5 s shots | transitions capped at half the shorter shot |
| 3 | Documentaries | Storyboard scene ran 600 s (timeout), retry hit the output cap | **unbounded arrays in the schema given to constrained decoding**: shot schema carries maxItems/maxLength; Ollama provider bounds every array (60); qwen3 `num_predict` 4096 (= its context) |
| 4 | Marketing | "The Woman" proposed for the plan's "Woman" → storyboard blocked | proposal names matched to plan names ignoring articles/punctuation/case |
| 5 | Marketing | Mandatory disclaimer absent from script and film | `render.disclaimer_field`: approved disclaimer becomes the outro; an outro without it is refused |
| 6 | Marketing | Outro text ran off both edges of 1080×1920 | card/label text sized from the shorter side and wrapped |
| 7 | Marketing (Windows only) | FFmpeg 8.1 drew line breaks as box glyphs (4.4 does not) | multi-line text drawn line by line (also centres lines) |
| 8 | Creative | Presentation check flagged a frog and a paper boat | accepts object/toy/vehicle; prompt allows animal/creature/robot/object |
| 9 | Creative | Reference candidates photographic for a watercolour film; frog posed like a person | references lead with the brief style; animal/object characters get creature framing |
| 10 | Creative | Style ignored (last of 56–127 words); boat lost its identity when the shot list omitted it | **spec 1.3**: style leads; characters named in the description attached |
| 11 | regression check | Specs are assembled on read, so #10 changed the existing AI Filmmaking storyboard's prompts | **migration 0011** `storyboards.spec_assembly` (additive, automatic backup): existing storyboards keep pre-7.2 rules; new ones use 1.3. Verified live: project 4 back to spec 1.1, identical prompt |

Also: an operator error (two good Documentaries images rejected from a wrong contact-sheet index) was corrected with
"reset" and a note; a backend auto-reload caused by editing code during a run interrupted a storyboard — the app marked
the scenes failed and "regenerate failed scenes" recovered it (rule adopted: no backend code edits during live runs).

## Cross-cutting results
- **1:1 square**: native 1024×1024 storyboard/images and a 1080×1080 film (Education).
- **Character and location references** (Creative): girl and frog consistent with their references; references add
  ≈1.1 GB VRAM (image phase peak 9,064 MiB vs ≈7,950 without).
- **GPU stability**: 10+ Ollama↔ComfyUI handovers across the five runs; text phase 10.6–10.9 GB, image phase
  7.9–8.1 GB (no references), no upward drift between runs, every handover verified by the coordinator.
- **Disclosure** (Documentaries): "ILLUSTRATIVE — AI-GENERATED, NOT ARCHIVE FOOTAGE" burned on every labelled shot of
  the final film (checked in frames).

## Limitations (not fixed)
- Drift check with qwen2.5vl:7b is over-strict for stylised art and small subjects (frog shots that look consistent
  scored 50–75; a tiny frog 0). Treat it as a prompt to look, not a verdict, for illustrated films.
- SDXL rarely depicts instructional technique correctly (Education: most frames static; two unsafe frames rejected).
- Storyboard shots can describe transitions instead of pictures ("The screen fades to black") → backlog B-31.
- Round-robin voices ignore identity presentation (a man got a female voice) → B-32.
- Hair/appearance drift without a character reference (Marketing).
- The Product Explainer acceptance film still needs full human playback (user).
