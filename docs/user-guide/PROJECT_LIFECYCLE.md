# The complete production lifecycle (Cinesaturn 1.0.0)

This is the order in which a film is produced, using the tutorial's example project **"The Lighthouse at Dawn"**
(Creative Storytelling). The in-app tutorial shows the same sequence under **Lifecycle** and in lesson 15.

```
Workflow Library ─► My Projects ─► AI Director ─► Screenplay Studio ─► Storyboards ─► Image Studio
   (choose,           (Pipeline,     (concept,       (screenplay           (identities,    (one approved
    start project)     brief)         plan)           approved)             storyboard)     frame per shot)
                                                                                                │
       ┌────────────────────────────────────────────────────────────────────────────────────────┘
       ▼
 Video Studio ─► Audio Studio ─► Voice Studio ─► Editing Studio ─► Asset Library ─► Production ─► Final film export
 (optional        (voices,         (optional        (timeline,        (provenance,      (stages up      (MP4 and
  clips,           speech,          authorised       mix, final        integrity)        to date,        project
  lip sync)        music, mix)      narrator)        film, QA)                           package)        package)

 Supporting the whole journey: Dashboard (overview, recent projects) and Settings (engines, storage, backups).
```

This is the **recommended** order, not a rule. You can go back to any earlier step. In the project's Pipeline,
*Reopen* on an approved stage marks later stages that had already started as *needs revision*, so nothing silently builds
on changed work.

## Step by step, with the real dependencies

| # | Where | What you do | Needs first | Approval |
|---|---|---|---|---|
| 1 | Workflow Library | Choose Creative Storytelling → *Start project*; title "The Lighthouse at Dawn" | — | — |
| 2 | My Projects → project → Creative brief | Fill the brief, *Save new version* | project | Pipeline: Creative brief → *Submit for review* → *Approve* (gate) |
| 3 | AI Director | *Generate concepts* → review → *Edit* / *Improve with AI* (accept or reject the proposal) / *Regenerate* one concept → compare *Versions* → *Select this concept (approve vN)* → *Generate plan* (made from that exact version) → *Approve plan* | approved brief | the exact concept version; Pipeline: Story development (gate) |
| 4 | Screenplay Studio | *Write screenplay*, revise, *Approve screenplay* | approved plan | Pipeline: Screenplay (gate) |
| 5 | Storyboards | *Propose identities*, references, lock; *Plan shots*; *Approve storyboard* | approved plan (identities), approved screenplay (shots) | Characters & locations: *Mark complete* once every identity is locked; Pipeline: Storyboard & shot plan (gate) |
| 6 | Image Studio | *Generate n missing*; approve one frame per shot | approved storyboard, ComfyUI online, GPU Production Mode | per image; Image generation stage |
| 7 | Video Studio (optional) | *Animate n shot(s)*, lip sync for speaking shots; approve clips | approved frames; for lip sync, approved speech takes | per clip; or *Skip (optional)* |
| 8 | Voice Studio (optional) | Profile, consent, reference, test generation | consent recorded | — (consent is the gate) |
| 9 | Audio Studio | Voices per speaker; *Generate missing lines*; approve takes; import licensed music | approved screenplay; a Voice Studio profile if used | per take / import |
| 10 | Editing Studio | *Generate timeline from storyboard*; arrange; preview; *Approve timeline* | approved frames (and clips) | timeline |
| 11 | Audio Studio | *Generate mix from approved lines*; add music; *Render mix*; *Approve mix* | edit timeline, approved takes | mix; Audio production stage |
| 12 | Editing Studio → Final film | *Render final film*; Production QA; 1. contact-sheet review; 2. full-film review (play the whole film, confirm); 3. *Approve Final Film*; *Complete Render & export stage* | approved timeline **and** approved mix, FFmpeg | the exact render (a newer render needs its own review and approval) |
| 13 | Pipeline / Production | Quality review → *Submit for review* → *Approve* (gate); Render & export; *Bring stages up to date* | approved final film | project at 100 % |
| 14 | Editing Studio / Production | *Download MP4*; *Export package* | — | — |
| — | Asset Library | Check any file's provenance, *Verify file integrity* | — | (review decisions are made in the studios) |

Approval gates for Creative Storytelling (a person must *Submit for review* and *Approve* in the Pipeline): Creative
brief, Story development, Screenplay, Storyboard & shot plan, Quality review. Other workflows add their own gates —
Industrial Safety LFI has discrepancy review, evidence verification, learning narrative and factual review as well.

## Three kinds of "approved"

- **An approved production asset** — an image, clip, speech take or imported audio that a person accepted in a studio.
- **An editing timeline** — the arrangement of approved images and clips, with durations, motion and transitions.
- **A final rendered film** — one encoded MP4 made from the approved timeline and the approved mix, checked by Production
  QA and approved by a person who watched it.

## The same path for every workflow

All eight workflows use these modules in this order. What changes is the brief, the AI's rules (for example
documentaries may only use facts from the listed sources), the stages and gates, and defaults such as burned subtitles
for training films or vertical 9:16 for marketing. See Module 3 (Creative Brief) in the [tutorial](../tutorial/02-path.md).
