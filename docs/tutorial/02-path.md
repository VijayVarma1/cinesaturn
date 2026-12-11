# Learning path: make a film (modules 1–14)

<!-- Generated from frontend/src/tutorial/content.json by scripts/release/export_tutorial_docs.py. Do not edit by hand. -->

From the Workflow Library to the exported film, in production order.

[← Tutorial contents](README.md)

<a id="lesson-m01-workflows"></a>

## 2. Module 1 — Workflow Library: choose the workflow

*About 4 minutes.* Module: **Workflow Library**. Every production starts from a workflow. Learn the eight workflows and pick the one whose rules fit your film.

### 2.1 Open the Workflow Library

Click Workflow Library in the left sidebar. Each card shows the workflow's name, category, description, number of stages and any required inputs ("Needs: …"). "Stages" expands the stage list; a shield marks an approval gate.

*Next:* open **Workflow Library** in the app.

### 2.2 The eight workflows

The table is read from this installation. Seven workflows share the standard 11 stages; Industrial Safety LFI has 15 stages and starts from an incident report.

| Workflow | Choose it when | Special rules | Result |
|---|---|---|---|
| AI Filmmaking | Original fiction with a protagonist, conflict and a distinctive look; dialogue-driven or cinematic films. | Small cast (usually at most four main characters); no real people or existing franchises. | A finished short film. |
| Corporate Films | Company overviews, leadership messages, culture, change and recruitment. | Key messaging stage; only the approved key messages and facts; no real executives depicted; subtitles required. | A professional internal or external company film. |
| Creative Storytelling | Narrated original stories: fables, fairy tales, bedtime and short stories, myths retold, poem films. | Original or public-domain stories; content suited to the audience; at most three main characters; narrator-led. | A narrated story film over illustrated or animated scenes. |
| Documentaries | Factual films that answer a question using listed sources. | Only facts the sources support; no invented quotes; AI imagery labelled as illustration; subtitles required. | A sourced factual film. |
| Education & Training | Instruction with explicit learning objectives and knowledge checks. | Learning design stage; only approved source material; plain language; subtitles burned in. | A training film with recaps and knowledge checks. |
| Industrial Safety LFI | Learning From Incidents films from an incident investigation report. | Requires the report; extraction, discrepancy review and human evidence verification before any creative work; factual review; no blame of individuals. | An evidence-traceable safety learning film. |
| Marketing & Promotional | Campaign and social films with one message and a call to action. | Key messaging; only approved claims; mandatory disclaimers on screen; vertical 9:16 and burned subtitles by default. | A short campaign film. |
| Product Explainer | Explaining a product's features and benefits. | Needs product images; only features and claims in the brief; problem → product → features → benefits → call to action. | A short explainer in the brand's identity. |

### 2.3 Choose by purpose

A workflow fixes the brief's questions, the AI's rules and the approval gates for the whole project. A project cannot be switched to another workflow later.

The tutorial's example, "The Last Sunrise", is a narrated emotional short story: Creative Storytelling fits.

*Next:* read [Workflow Library — choose the right workflow](03-pane.md#lesson-workflows).

<a id="lesson-m02-project"></a>

## 3. Module 2 — Create the project

*About 3 minutes.* Module: **Workflow Library**. Create the project from the workflow card, give it a name and understand its status and progress.

### 3.1 Start project

On the workflow's card click "Start project". The "Create a film project" window opens with the workflow selected and its default genre. Enter the Project title (and optionally a description) and create it.

**You should see:** The project opens at its Pipeline; it appears on the Dashboard and in My Projects at 0 %.

### 3.2 Project status and progress

"Production progress" is the share of the workflow's stages that are done. It moves only when stages are completed or approved in the Pipeline, not when you merely generate something.

The status label follows the pipeline: "In production" while work remains, "Completed" when every stage is done (it returns to "In production" if a stage is reopened).

*Next:* open **My Projects** in the app; read [My Projects — the project, its pipeline and its brief](03-pane.md#lesson-projects).

<a id="lesson-m03-brief"></a>

## 4. Module 3 — Creative Brief

*About 3 minutes.* Module: **My Projects**. Write and approve the brief that every later AI step depends on.

### 4.1 Fill in the brief

In the project window click Start on Creative brief in the Pipeline, then open the Creative brief tab. The questions come from the workflow (for example story idea, audience, duration, tone, visual style, aspect ratio); required ones must be filled.

Supporting documents (PDF, DOCX) go into the Documents tab. Documentaries and Education & Training use them as the only allowed sources; Industrial Safety LFI starts from the incident report there.

### 4.2 Save and approve

Click "Save new version" (each save is kept in History). Back in the Pipeline click "Submit for review", then "Approve". The AI Director works only from an approved brief.

**You should see:** Creative brief shows Approved in the Pipeline.

*Next:* read [My Projects — the project, its pipeline and its brief](03-pane.md#lesson-projects).

<a id="lesson-m04-director"></a>

## 5. Module 4 — AI Director: concepts

*About 4 minutes.* Module: **AI Director**. Generate concepts from the approved brief, make one yours and approve one exact version.

### 5.1 Generate concepts

Open AI Director and choose the project. Start the Story development stage in the Pipeline (Key messaging or Learning design in some workflows). Under Concepts choose how many to propose (three by default) and an optional direction, then generate.

**AI Director: from brief to approved plan**

```mermaid
flowchart TD
    BR[Approved creative brief] --> GEN[Generate concepts<br/>Qwen3 14B via Ollama]
    GEN --> C1[Concept C1 v1] & C2[Concept C2 v1] & C3[Concept C3 v1]
    C1 --> ED{Make it yours}
    ED -- Edit --> UE[user_edited version]
    ED -- Improve with AI --> PR[proposed ai_refined version]
    PR -- Accept --> AR[current version]
    PR -- Reject --> RJ[kept as rejected]
    ED -- Regenerate --> RG[ai_regenerated version<br/>this concept only]
    UE & AR & RG --> AP[Select this concept<br/>approve version vN]
    AP --> PL[Generate plan<br/>from the approved version]
    PL --> PA[Approve plan]
    PA --> ST[Pipeline: Story development<br/>Submit for review → Approve]
```

*Concepts are versioned. Only one exact approved version reaches the production plan; a plan made from any other version cannot be approved.*

*Next:* open **AI Director** in the app.

### 5.2 Review, edit, refine

Each concept card offers View, Edit, Improve with AI, Regenerate, Duplicate and Versions. Every change is a new version; the original AI concept is always recoverable. "Improve with AI" returns a proposal you Accept or Reject.

*Next:* read [AI Director — concepts, editing and the production plan](03-pane.md#lesson-director).

### 5.3 Approve one version

"Select this concept (approve vN)" approves that exact version. Editing it later creates a newer version that is not approved until you approve it again.

**You should see:** The concept card shows "Approved vN".

<a id="lesson-m05-plan"></a>

## 6. Module 5 — Production Plan

*About 3 minutes.* Module: **AI Director**. Turn the approved concept version into a stage-by-stage production plan and approve the story stage.

### 6.1 Generate and approve the plan

Under Production plan click Generate plan (optionally with a direction). The plan is written from the approved concept version and records which version it came from; a plan for any other version cannot be approved.

Blocking problems must be fixed by regenerating; warnings can be acknowledged. Click "Approve plan".

### 6.2 Close the stage

In the Pipeline, Submit Story development for review and Approve it. Concepts and plan are then locked; reopen the stage to change them. Stages can only start when the stages before them are done.

**The complete production lifecycle**

```mermaid
flowchart TD
    WL[Workflow Library<br/>choose a workflow] --> P[Create project]
    P --> B["1 Creative brief 🛡"]
    B --> D["2 Story development 🛡<br/>(Key messaging / Learning design)<br/>AI Director: concept + production plan"]
    D --> S["3 Screenplay 🛡"]
    S --> C["4 Characters & locations<br/>identities locked"]
    C --> SB["5 Storyboard & shot plan 🛡"]
    SB --> I["6 Image generation<br/>one approved frame per shot"]
    I --> V["7 Video generation<br/>(optional)"]
    V --> A["8 Audio production<br/>approved takes + mix"]
    A --> E["9 Editing & assembly<br/>approved timeline"]
    E --> Q["10 Quality review 🛡"]
    Q --> X["11 Render & export<br/>final film approved"]
    X --> DONE([Project Completed])
```

*The stages of a standard workflow (11 stages). Shields mark the Pipeline approval gates; the studios add their own approvals of the work itself. Video generation is the only optional stage.*

**You should see:** Screenplay Studio shows the approved production plan.

<a id="lesson-m06-screenplay"></a>

## 7. Module 6 — Screenplay Studio

*About 3 minutes.* Module: **Screenplay Studio**. Write the screenplay scene by scene from the approved plan, revise it and approve it.

### 7.1 Write

Open Screenplay Studio, Start the Screenplay stage and click the write button. The local model writes one scene at a time; a failed scene can be retried on its own.

*Next:* open **Screenplay Studio** in the app.

### 7.2 Revise and approve

"Revise with notes" asks the AI to rewrite one scene; "Edit" lets you change the text yourself. Every change is a new version. Speaker names matter: Audio Studio gives each speaker a voice.

Approve the screenplay, then Submit for review → Approve the Screenplay stage.

**Screenplay to storyboard**

```mermaid
flowchart TD
    PLAN[Approved production plan] --> SC[Write screenplay<br/>one scene per request]
    SC --> REV[Revise with notes / Edit<br/>every change = new version]
    REV --> APS[Approve screenplay]
    APS --> ID[Propose identities<br/>characters · locations · props]
    ID --> LOCK[Lock identities<br/>+ reference images]
    LOCK --> SHOT[Plan shots<br/>type · lens · movement · duration · text]
    SHOT --> APSB[Approve storyboard]
    APSB --> IMG[Image Studio:<br/>one frame per shot]
```

*Each approved screenplay scene becomes planned shots; each shot gets one approved frame and, optionally, one clip.*

*Next:* read [Screenplay Studio — scenes, narration and dialogue](03-pane.md#lesson-screenplay).

<a id="lesson-m07-storyboard"></a>

## 8. Module 7 — Storyboard Studio

*About 3 minutes.* Module: **Storyboards**. Lock how characters, locations and props look, give them reference images, then plan and approve every shot.

### 8.1 Identities and references

In Storyboards click "Propose identities". For each character, location and prop: edit the description, upload a reference image or generate candidates and choose "Use as reference" ("Remove reference" takes it away). Lock each identity when it is right.

Every character needs an approved reference portrait before its shots can be drawn, so each person looks the same in every shot.

**Keeping characters and locations consistent**

```mermaid
flowchart TD
    ID[Visual identity<br/>description] --> REF[Reference image<br/>uploaded or generated candidate<br/>→ Use as reference]
    REF --> LK[Lock identity]
    LK --> SPEC[Shot specification<br/>names the identities it shows]
    SPEC --> IPA[IPAdapter Plus in ComfyUI<br/>face adapter for characters<br/>plus adapter for locations and props]
    IPA --> IMG[Generated frame]
    IMG --> CHK[Check consistency<br/>Qwen2.5-VL compares frame and reference<br/>advisory]
    CHK --> HUM[Person reviews and approves]
```

*Locked identities and their approved reference images are applied to every shot that shows them. The consistency check is advisory; a person decides.*

*Next:* open **Storyboards** in the app.

### 8.2 Plan shots and approve

Start the Storyboard stage and plan shots: shot type, lens, camera movement, duration, characters, location and on-screen text per scene. Re-plan a scene with notes if needed. Approve the storyboard, then Submit for review → Approve the stage.

**You should see:** Image Studio lists every shot.

*Next:* read [Storyboards — visual identities and shot planning](03-pane.md#lesson-storyboard).

<a id="lesson-m08-images"></a>

## 9. Module 8 — Image Studio: models, generation and approval

*About 11 minutes.* Module: **Image Studio**. Generate one approved frame per shot, choosing the image model and quality for each shot, and approve only images you have looked at.

### 9.1 The model selector

Every shot card has its own Model and Quality selectors and a "Generate this shot" button. The line below shows the model's status, the aspect ratio and resolution, the measured or estimated GPU memory, and the shot's characters, locations and props.

Juggernaut XL is the default. RealVisXL V5.0 is the alternative (calibrated, about twice as slow). Other models found in ComfyUI's checkpoint folders appear once they are validated (for example SDXL 1.0 Base, which uses generic, uncalibrated settings). "Default (…)" means the shot follows the studio default.

A choice is saved for that shot only; changing the default in Settings never changes a shot's own choice.

**Multi-model image generation**

```mermaid
flowchart TD
    SHOT[Storyboard shot] --> SEL{Shot's own model?}
    SEL -- yes --> M1[Saved model + quality profile]
    SEL -- no --> M2[Studio default model<br/>Juggernaut XL unless changed]
    M1 & M2 --> GATE{Model Ready?<br/>validated on the GPU}
    GATE -- no --> STOP[Refused with the reason]
    GATE -- yes --> CFG[Model's own settings<br/>sampler · steps · CFG<br/>+ quality profile]
    CFG --> RES{Different checkpoint or<br/>reference set than last image?}
    RES -- yes --> FREE[ComfyUI cache reset /free<br/>previous model unloaded]
    RES -- no --> GEN
    FREE --> GEN[ComfyUI generates<br/>with reference images]
    GEN --> TECH[Technical check]
    TECH --> REC[New version saved<br/>model · settings · workflow · seed · SHA-256]
```

*Each shot uses its own saved model and quality profile, or the studio default. Every model brings its own validated settings; every image records exactly which model made it.*

*Next:* open **Image Studio** in the app.

### 9.2 Quality profiles

Standard (about ¾ of the model's steps), GPU Production (the model's calibrated settings, the default) and High Quality (a second refining pass at 2016×1152, slower). Profiles change how finely a shot is rendered, not what it shows.

**Quality profiles: time per image with Juggernaut XL** (seconds per image)

| | Standard | GPU Production | High Quality |
|---|---|---|---|
| A portrait | 26.4 | 23.4 | 38.8 |
| B full body | 29.9 | 24.5 | 39.0 |
| C control room | 25.7 | 23.5 | 37.0 |
| D walkway | 28.9 | 24.7 | 38.0 |
| E prop | 25.7 | 23.5 | 36.9 |
| F char+loc+prop | 33.0 | 25.6 | 40.0 |
| G sunrise | 25.7 | 23.5 | 36.8 |
| H close-up | 29.8 | 24.6 | 38.9 |
| I char+loc | 29.9 | 24.7 | 38.1 |

*Conditions:* RTX 3060; Standard 22 steps, GPU Production 30 steps, High Quality 30 steps + 20-step refining pass at 2016×1152. Standard ran first in every test and includes the cache reset.  
*Measured data:* `backend/data/test_output/imagecal/suite_20261211_105708 (11 Dec 2026)`

### 9.3 Generate

"Generate n missing" makes a frame for every shot without one, each with its own model and profile (shots are grouped by model so the GPU switches model as rarely as possible). "Generate this shot" makes a new version of one shot. Prompts come from the approved storyboard; you do not type them.

Juggernaut XL and RealVisXL measured on the RTX 3060:

**Generation time per image: Juggernaut XL vs RealVisXL V5.0** (seconds per image)

| | Juggernaut XL (dpmpp_2m, 30 steps, CFG 4.5) | RealVisXL V5.0 (dpmpp_sde, 30 steps, CFG 5) |
|---|---|---|
| A portrait | 33.8 | 60.1 |
| B full body | 38.9 | 66.3 |
| C control room | 33.7 | 60.2 |
| D walkway | 37.9 | 66.2 |
| E prop | 33.8 | 60.2 |
| F char+loc+prop | 43.1 | 71.4 |
| G sunrise | 33.8 | 59.4 |
| H close-up | 37.8 | 65.4 |
| I char+loc | 38.0 | 66.3 |

*Conditions:* RTX 3060 12 GB, 1344×768, GPU Production profile, same prompts, seeds and Sunrise reference images; each image preceded by a ComfyUI cache reset because its reference set differs from the previous one.  
*Measured data:* `backend/data/test_output/imagecal/compare_20261211_143202 (11 Dec 2026)`

### 9.4 Read a version

Each version shows its number, model, seed and size, a state badge (Generated, Technically validated, Awaiting your review, Approved, Rejected, Technical check failed), "Technical: passed / warning / failed", the references used and the reference consistency results (advisory).

"Details" lists the model and checkpoint, sampling settings, seed, time, reference weights, the validation measurements and, once approved, who approved which file.

**Image quality and approval lifecycle**

```mermaid
stateDiagram-v2
    [*] --> Generated
    Generated --> TechnicalCheckFailed: noise, blank or unreadable
    Generated --> TechnicallyValidated: technical check passed or warning
    TechnicallyValidated --> AwaitingYourReview: reference consistency checked (advisory)
    TechnicallyValidated --> Approved: person approves (acknowledges warnings)
    AwaitingYourReview --> Approved: person approves (acknowledges problems)
    TechnicallyValidated --> Rejected
    AwaitingYourReview --> Rejected
    TechnicalCheckFailed --> Rejected
    Approved --> Candidate: another version of the shot approved
    Rejected --> [*]: kept in history
    Approved --> [*]: SHA-256 and reviewer recorded
```

*States as Image Studio shows them. A failed technical check blocks approval; reference problems must be acknowledged by the person approving; approval binds to the exact file.*

### 9.5 Regenerate and switch models

"Regenerate" asks "What is wrong?" (corrupted, distorted face or hands, doesn't match a reference, framing, lighting, something else) and lets you keep the model or "Switch to" another Ready model and change quality.

Only settings related to the problem change; a new seed is always used; switching model uses that model's own settings and keeps the references. The earlier version stays in history.

**Regeneration and model switching**

```mermaid
flowchart TD
    IMG[Image version vN] --> RG[Regenerate]
    RG --> R{What is wrong?}
    R -- Corrupted --> C[new seed<br/>cache reset automatically<br/>if references or model change]
    R -- Distorted face/hands --> A[+6 steps · CFG −0.5 · lighter location]
    R -- Doesn't match a reference --> ID[that reference +0.1, max 0.9<br/>face applied earlier]
    R -- Framing --> CO[lighter location reference · new seed]
    R -- Lighting / other --> O[new seed only]
    C & A & ID & CO & O --> M{Model}
    M -- Keep --> K[same model's settings]
    M -- Switch --> S[new model's validated settings<br/>references and weights carried over]
    K & S --> NV[New version vN+1<br/>vN stays in history]
```

*A regeneration always creates a new version with a new seed. The reviewer's reason decides which settings change; switching model loads the new model's own settings.*

### 9.6 Compare, approve, reject

Tick Compare on two versions to see them side by side with model, seed, size, quality, time and checks. Approve one per shot; if the image has warnings or unfinished checks you confirm "I looked at it — approve". A failed technical check cannot be approved: regenerate instead. Reject keeps the version in history.

Technically valid does not mean cinematically good: the checks only prove the file is a sound picture. You judge faces, hands, identity and mood.

**You should see:** Every shot has an approved frame; the Image generation stage can be completed.

*Next:* read [Image Studio — frames, models and approval](03-pane.md#lesson-images).

<a id="lesson-m09-video"></a>

## 10. Module 9 — Video Studio

*About 3 minutes.* Module: **Video Studio**. Optionally animate approved frames and lip-sync speaking shots; approve only clips you have watched.

### 10.1 Movement and lip sync

Edit a shot's motion description, then animate it (Wan 2.2 TI2V 5B, about 4–6 minutes per clip on an RTX 3060). For speaking shots "Lip-sync clip" makes the character in the approved frame speak an approved speech take (Wan 2.2 S2V 14B), so approve speech in Audio Studio first.

**Video-generation workflow**

```mermaid
flowchart TD
    F[Approved frame] --> K{Kind of clip}
    K -- Movement --> MV[Motion description → Wan 2.2 TI2V 5B<br/>about 4–6 min per clip on an RTX 3060]
    K -- Lip sync --> LS[Approved frame + approved speech take<br/>→ Wan 2.2 S2V 14B]
    MV & LS --> CR[Automatic clip review<br/>start · middle · end frames:<br/>extra person or changed face?]
    CR -- flagged --> RJ[Rejected with the reason<br/>a person may still approve]
    CR -- ok --> CA[Candidate]
    CA & RJ --> HU{Person watches}
    HU -- I watched it — approve --> AP[Approved clip → used by the timeline]
    HU -- Reject --> X[Rejected · shot stays a still]
```

*Video is optional. Shots without an approved clip stay stills with camera motion in the edit.*

*Next:* open **Video Studio** in the app.

### 10.2 Review and limits

An automatic check compares start, middle and end frames for an extra person or a changed face and rejects such clips with the reason; you can still watch and approve ("I watched it — approve").

Clips are a few seconds long; faces can drift and lip sync is approximate. Video is optional: skip the stage and shots stay stills with camera motion.

*Next:* read [Video Studio — animated shots and lip sync](03-pane.md#lesson-video).

<a id="lesson-m10-voice"></a>

## 11. Module 10 — Voice Studio

*About 3 minutes.* Module: **Voice Studio**. Create speech in the voice of an authorised speaker, with recorded consent.

### 11.1 Profile and consent

Voice Profiles → create a profile, then "Record consent" (who, scope, languages, uses). Uploading audio is never consent; without an active consent, preparing references and generating are refused. Revoke blocks the voice at once.

**Voice Studio workflow**

```mermaid
flowchart TD
    PR[Create voice profile] --> CO[Record consent<br/>who · scope · languages · uses]
    CO --> Q{How to capture the voice}
    Q -- Quick Voice Clone --> QC[one 3–15 s clip + exact transcript<br/>checks]
    Q -- Guided Voice Trainer --> GT[read prompts into the microphone<br/>use the good takes]
    QC & GT --> REF[Prepare reference]
    REF --> TTV[Text-to-Voice<br/>Maya 2 Native · long text in segments]
    TTV --> LIB[Audio Library]
    LIB --> EXP[Export WAV / MP3]
    LIB --> SAVE[Save to project]
    REF --> AS[Audio Studio speaker voice: voice-studio]
    CO -. Revoke .-> BLK[voice blocked at once<br/>audited]
```

*Consent comes first. Without an active consent covering the action and language, preparing a reference and generating are refused.*

*Next:* open **Voice Studio** in the app.

### 11.2 Clone, train, generate

Quick Voice Clone: one clear 3–15 s clip with its exact transcript. Guided Voice Trainer: read prompts into the microphone and use the good takes. Then prepare the reference and use Text-to-Voice.

Languages measured by CineForge: English and Hindi supported, Gujarati experimental. Listen to every result.

The Audio Library lists everything generated: export WAV/MP3 or save to a project.

*Next:* read [Voice Studio — authorised voices and narration](03-pane.md#lesson-voice).

<a id="lesson-m11-audio"></a>

## 12. Module 11 — Audio Studio

*About 2 minutes.* Module: **Audio Studio**. Give every speaker a voice, generate and approve speech, add licensed music and approve the mix.

### 12.1 Speech

Set up a voice for each speaker (Windows speech, Piper if installed, or an authorised Voice Studio profile), then "Generate missing lines". Approve or Reject each take; "New take" makes another.

*Next:* open **Audio Studio** in the app.

### 12.2 Music and the mix

Import music and effects with their licence basis (Import). The mix is placed on the edit timeline, so build it after Module 12's timeline: generate the mix, adjust, Save as version, Render mix, listen and approve.

*Next:* read [Audio Studio — voices, speech, music and the mix](03-pane.md#lesson-audio).

<a id="lesson-m12-editing"></a>

## 13. Module 12 — Editing Studio

*About 3 minutes.* Module: **Editing Studio**. Assemble approved images and clips into a timed edit, preview it and approve the timeline.

### 13.1 Timeline

Start Editing & assembly, choose the format and generate the timeline from the storyboard: only approved, unchanged files of the current approved storyboard are used. Adjust order, duration, motion, focus and transitions; Save as version.

**Editing and rendering workflow**

```mermaid
flowchart TD
    AA[Approved frames,<br/>clips and takes] --> TL[Generate timeline<br/>from storyboard]
    TL --> ARR[Arrange: order · duration ·<br/>motion · transitions]
    ARR --> SV[Save as version]
    SV --> PV[Render preview 640 px]
    PV --> AT[Approve timeline]
    AT --> MX[Audio Studio: mix on the timeline<br/>render · approve]
    MX --> FR[Render final film<br/>profile · codec · subtitles]
    FR --> QA[Production QA]
```

*The edit uses only approved, unchanged files. Encoding runs on the CPU (libx264 by default), so the GPU stays free.*

*Next:* open **Editing Studio** in the app.

### 13.2 Preview and approve

"Render preview (640 px)" for a quick check, then "Approve timeline". Next build and approve the mix in Audio Studio (Module 11).

*Next:* read [Editing Studio — timeline, preview and the final film](03-pane.md#lesson-editing).

<a id="lesson-m13-final"></a>

## 14. Module 13 — Final Film: render, QA, review and approval

*About 3 minutes.* Module: **Editing Studio**. Render the final film, read Production QA, watch the whole film and approve that exact render.

### 14.1 Render and QA

In Editing Studio's Final film panel choose profile, codec (H.264 or H.265) and subtitles, then render. Production QA checks black frames, freezes, silence, loudness, duration, frame rate and text fit; critical problems block approval.

*Next:* open **Editing Studio** in the app.

### 14.2 Three reviews, then approval

1. Contact-sheet review. 2. Full-film review: play the complete film; at least 95 % must actually play before you can confirm. 3. The spoken-line check must be done or acknowledged. Then approve the Final Film.

The approval records the render version, file SHA-256 and reviewer. A newer render supersedes it (kept in history) and needs its own review and approval.

**Final-film review and approval**

```mermaid
flowchart TD
    R[Render final film vN] --> QA{Production QA<br/>black · freeze · silence ·<br/>loudness · duration · text fit}
    QA -- critical problem --> FIX[Fix and render again]
    QA -- ok / warnings --> CS[Contact-sheet review<br/>tick that you looked through it]
    CS --> FW[Full-film review in the player<br/>≥ 95 % actually played + confirmation]
    FW --> SL{Spoken-line check<br/>done or acknowledged}
    SL --> AP[Approve Final Film<br/>render version + SHA-256 + reviewer]
    AP --> ST[Complete Render & export stage]
    ST --> DL[Download MP4 · Production → Export package]
    AP -. newer render .-> SUP[approval superseded, kept in history]
```

*Three separate reviews, none counts for another. Approval binds to the exact render file; a newer render supersedes it.*

**You should see:** "Final Film Approved" with the render version and time.

<a id="lesson-m14-export"></a>

## 15. Module 14 — Export and archive

*About 3 minutes.* Module: **Production**. Complete the last stage, download the film and the project package, back up and archive.

### 15.1 Complete and download

"Complete Render & export stage" completes the last stage; "Download MP4" saves the film. In Production, "Export package" downloads the project with its media ("Manifest only" without media).

*Next:* open **Production** in the app.

### 15.2 Project completion, backup, archive

The project shows Completed and 100 % when every stage is done. Settings → Backups → "Back up now" protects the whole studio; copy backups to another drive. "Archive" makes a project read-only; nothing is deleted.

**Backup and restore**

```mermaid
flowchart TD
    BN[Settings → Backups → Back up now] --> Z[Zip: database consistent copy<br/>+ media + voice data<br/>+ SHA-256 for every file]
    Z --> VF[Verify: re-check every hash]
    Z --> CP[Copy to another drive yourself]
    CP --> RS[cineforge-backend restore zip<br/>checks every hash]
    RS --> AP[--apply: restore<br/>replaced data kept as *_before_restore_*]
    UP[New version starts] --> MB[automatic verified backup<br/>before a database migration]
    MB --> MG{Migration ok?}
    MG -- no --> RB[automatic restore]
```

*Backups are verified zips; a restore keeps what it replaces. Database upgrades are always preceded by an automatic verified backup.*

*Next:* read [Production — overview, completion and export](03-pane.md#lesson-production); read [Backup and restore](04-system.md#lesson-sys-backup).
