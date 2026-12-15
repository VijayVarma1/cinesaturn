# Learning path: make a film (modules 1–19)

<!-- Generated from frontend/src/tutorial/content.json by scripts/release/export_tutorial_docs.py. Do not edit by hand. -->

From the Workflow Library to the exported film, in production order.

[← Tutorial contents](README.md)

<a id="lesson-m01-start"></a>

## 2. Module 1 — Getting started: workspace, Dashboard, navigation and toolbar

*About 5 minutes.* Module: **Dashboard**. Find your way around the Cinesaturn window before the first project.

### 2.1 The window

The left sidebar lists Dashboard, My Projects, Workflow Library, the studios in production order (AI Director, Screenplay Studio, Storyboards, Image Studio, Video Studio, Audio Studio, Voice Studio, Editing Studio), Asset Library and Production; "LFI workspace" appears when an Industrial Safety project exists. Settings is at the bottom, under the Studio storage card.

The top toolbar holds the Theme palette (Theme & Colour Palette Studio), Tutorial, the Search and Notifications icons (no action in 1.0.0) and the profile badge ("Studio Creator · Personal workspace": Cinesaturn has no user accounts).

**The Cinesaturn window**

```mermaid
flowchart TD
    W[Cinesaturn window] --> SB[Left sidebar<br/>Dashboard · My Projects · Workflow Library · studios · Asset Library · Production · Settings]
    W --> TB[Top toolbar]
    TB --> TH[Theme palette<br/>Theme & Colour Palette Studio]
    TB --> TU[Tutorial<br/>Help & Tutorial]
    TB --> SN[Search · Notifications icons<br/>no action in 1.0.0]
    TB --> AV[Profile badge]
    W --> MAIN[Main area: the open page or project]
    TH -. opens beside .-> MAIN
    TU -. opens beside .-> MAIN
```

*The left sidebar holds the studios in production order; the top toolbar holds the Theme & Colour Palette Studio and the Tutorial, which open beside your work without leaving it.*

*Next:* open **Dashboard** in the app.

### 2.2 Dashboard and storage

The Dashboard shows recent projects with their production progress, and "Total projects". The other tiles show 00 in 1.0.0. The Studio storage card shows how much of the data drive is used.

Settings → Storage locations tells you where everything is kept.

*Next:* open **Settings** in the app.

### 2.3 Work is never lost by opening panels

The Tutorial and the Theme Studio open beside the page you are on and never navigate away or discard edits. "Open …" buttons in lessons switch the main screen like the sidebar does — save an open edit first.

*Next:* read [Module 19 — Tutorial and Help](02-path.md#lesson-m19-help); read [Module 18 — Theme & Colour Palette Studio](02-path.md#lesson-m18-theme).

<a id="lesson-m02-workflows"></a>

## 3. Module 2 — Workflow Library: choose the workflow

*About 5 minutes.* Module: **Workflow Library**. Every production starts from a workflow. Learn the eight workflows and pick the one whose rules fit your film.

### 3.1 Open the Workflow Library

Click Workflow Library in the left sidebar. Each card shows the workflow's name, category, description, number of stages and any required inputs ("Needs: …"). "Stages" expands the stage list; a shield marks an approval gate.

*Next:* open **Workflow Library** in the app.

### 3.2 The eight workflows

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

### 3.3 Choose by purpose

A workflow fixes the brief's questions, the AI's rules and the approval gates for the whole project. A project cannot be switched to another workflow later.

The tutorial's example, "The Lighthouse at Dawn", is a narrated emotional short story: Creative Storytelling fits.

*Next:* read [Workflow Library — choose the right workflow](03-pane.md#lesson-workflows).

<a id="lesson-m03-projects"></a>

## 4. Module 3 — My Projects: create and manage the project

*About 4 minutes.* Module: **Workflow Library**. Create the project from the workflow card, give it a name and understand its status and progress.

### 4.1 Start project

On the workflow's card click "Start project". The "Create a film project" window opens with the workflow selected and its default genre. Enter the Project title (and optionally a description) and create it.

**You should see:** The project opens at its Pipeline; it appears on the Dashboard and in My Projects at 0 %.

### 4.2 Project status and progress

"Production progress" is the share of the workflow's stages that are done. It moves only when stages are completed or approved in the Pipeline, not when you merely generate something.

The status label follows the pipeline: "In production" while work remains, "Completed" when every stage is done (it returns to "In production" if a stage is reopened).

*Next:* open **My Projects** in the app; read [My Projects — the project, its pipeline and its brief](03-pane.md#lesson-projects).

<a id="lesson-m04-brief"></a>

## 5. Module 4 — Creative Brief

*About 4 minutes.* Module: **My Projects**. Write and approve the brief that every later AI step depends on.

### 5.1 Fill in the brief

In the project window click Start on Creative brief in the Pipeline, then open the Creative brief tab. The questions come from the workflow (for example story idea, audience, duration, tone, visual style, aspect ratio); required ones must be filled.

Supporting documents (PDF, DOCX) go into the Documents tab. Documentaries and Education & Training use them as the only allowed sources; Industrial Safety LFI starts from the incident report there.

### 5.2 Save and approve

Click "Save new version" (each save is kept in History). Back in the Pipeline click "Submit for review", then "Approve". The AI Director works only from an approved brief.

**You should see:** Creative brief shows Approved in the Pipeline.

*Next:* read [My Projects — the project, its pipeline and its brief](03-pane.md#lesson-projects).

<a id="lesson-m05-director"></a>

## 6. Module 5 — AI Director: concepts

*About 5 minutes.* Module: **AI Director**. Generate concepts from the approved brief, make one yours and approve one exact version.

### 6.1 Generate concepts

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

### 6.2 Review, edit, refine

Each concept card offers View, Edit, Improve with AI, Regenerate, Duplicate and Versions. Every change is a new version; the original AI concept is always recoverable. "Improve with AI" returns a proposal you Accept or Reject.

*Next:* read [AI Director — concepts, editing and the production plan](03-pane.md#lesson-director).

### 6.3 Approve one version

"Select this concept (approve vN)" approves that exact version. Editing it later creates a newer version that is not approved until you approve it again.

**You should see:** The concept card shows "Approved vN".

<a id="lesson-m06-plan"></a>

## 7. Module 6 — Production Plan

*About 4 minutes.* Module: **AI Director**. Turn the approved concept version into a stage-by-stage production plan and approve the story stage.

### 7.1 Generate and approve the plan

Under Production plan click Generate plan (optionally with a direction). The plan is written from the approved concept version and records which version it came from; a plan for any other version cannot be approved.

Blocking problems must be fixed by regenerating; warnings can be acknowledged. Click "Approve plan".

### 7.2 Close the stage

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

<a id="lesson-m07-screenplay"></a>

## 8. Module 7 — Screenplay Studio

*About 4 minutes.* Module: **Screenplay Studio**. Write the screenplay scene by scene from the approved plan, revise it and approve it.

### 8.1 Write

Open Screenplay Studio, Start the Screenplay stage and click the write button. The local model writes one scene at a time; a failed scene can be retried on its own.

*Next:* open **Screenplay Studio** in the app.

### 8.2 Revise and approve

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

<a id="lesson-m08-storyboard"></a>

## 9. Module 8 — Storyboards: shots, identities and references

*About 4 minutes.* Module: **Storyboards**. Lock how characters, locations and props look, give them reference images, then plan and approve every shot.

### 9.1 Identities and references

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

### 9.2 Plan shots and approve

Start the Storyboard stage and plan shots: shot type, lens, camera movement, duration, characters, location and on-screen text per scene. Re-plan a scene with notes if needed. Approve the storyboard, then Submit for review → Approve the stage.

**You should see:** Image Studio lists every shot.

*Next:* read [Storyboards — visual identities and shot planning](03-pane.md#lesson-storyboard).

<a id="lesson-m09-images"></a>

## 10. Module 9 — Image Studio: models, generation and approval

*About 9 minutes.* Module: **Image Studio**. Generate one approved frame per shot, choosing the image model and quality for each shot, and approve only images you have looked at.

### 10.1 The model selector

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

### 10.2 Quality profiles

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

### 10.3 Generate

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

### 10.4 Read a version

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

### 10.5 Regenerate and switch models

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

### 10.6 Compare, approve, reject

Tick Compare on two versions to see them side by side with model, seed, size, quality, time and checks. Approve one per shot; if the image has warnings or unfinished checks you confirm "I looked at it — approve". A failed technical check cannot be approved: regenerate instead. Reject keeps the version in history.

Technically valid does not mean cinematically good: the checks only prove the file is a sound picture. You judge faces, hands, identity and mood.

**You should see:** Every shot has an approved frame; the Image generation stage can be completed.

*Next:* read [Image Studio — frames, models and approval](03-pane.md#lesson-images).

<a id="lesson-m10-video"></a>

## 11. Module 10 — Video Studio

*About 4 minutes.* Module: **Video Studio**. Optionally animate approved frames and lip-sync speaking shots; approve only clips you have watched.

### 11.1 Movement and lip sync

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

### 11.2 Review and limits

An automatic check compares start, middle and end frames for an extra person or a changed face and rejects such clips with the reason; you can still watch and approve ("I watched it — approve").

Clips are a few seconds long; faces can drift and lip sync is approximate. Video is optional: skip the stage and shots stay stills with camera motion.

*Next:* read [Video Studio — animated shots and lip sync](03-pane.md#lesson-video).

<a id="lesson-m11-voice"></a>

## 12. Module 11 — Voice Studio: voice profiles, Piper and engines

*About 6 minutes.* Module: **Voice Studio**. Make speech: in an authorised person's voice with a consent-gated profile (Maya 2 Native), or with Piper's standard voices on the CPU.

### 12.1 Profile and consent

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

### 12.2 Clone, train, generate

Quick Voice Clone: one clear 3–15 s clip with its exact transcript. Guided Voice Trainer: read prompts into the microphone and use the good takes. Then prepare the reference and use Text-to-Voice.

Languages measured by Cinesaturn: English and Hindi supported, Gujarati experimental. Listen to every result.

The Audio Library lists everything generated: export WAV/MP3 or save to a project.

*Next:* read [Voice Studio — authorised voices and narration](03-pane.md#lesson-voice).

### 12.3 Piper: standard voices, not cloning

Text-to-Voice → choose "Piper". Pick a validated Piper voice (its language and licence are shown), type the text, adjust speed, variation, rhythm variation and volume, and Generate with Piper. Long text is split at sentence ends and stitched in order.

Piper does not imitate anyone and needs no consent record; it cannot speak in a person's voice. Check the voice's licence before commercial use (some are non-commercial).

**Which speech engine?**

```mermaid
flowchart TD
    Q{What do you need?} -->|a particular person's voice| MAYA[Voice Studio profile<br/>Maya 2 Native · consent required<br/>NVIDIA GPU · en / hi · gu experimental]
    Q -->|good offline narration, many languages| PIPER[Piper<br/>pre-trained voices · CPU · offline after install<br/>licence per voice]
    Q -->|nothing to install| SAPI[Windows SAPI<br/>voices built into Windows · CPU]
    MAYA --> VS[Voice Studio Text-to-Voice]
    PIPER --> VS
    PIPER --> AU[Audio Studio speaker voice]
    SAPI --> AU
    MAYA --> AU
    VS --> LIB[Audio Library → Save to project → Audio Studio / Editing]
```

*Piper and Windows SAPI are conventional text-to-speech with ready-made voices. Only Maya 2 Native, in a consent-gated Voice Studio profile, speaks in a particular person's voice.*

*Next:* open **Voice Studio** in the app; read [Piper text-to-speech: install, voices, licences](04-system.md#lesson-sys-piper).

### 12.4 Into the film

Every take lands in the Audio Library: play it, export WAV or MP3, or Save to project. A saved take is a project audio asset that Audio Studio's mix and Editing Studio's timeline use.

**Speech with Piper into the film**

```mermaid
flowchart TD
    TXT[Text in Voice Studio → Text-to-Voice → Piper] --> SEG[split at sentence ends<br/>order kept]
    SEG --> P[Piper process · CPU · voice loaded once per batch]
    P --> W[one WAV per segment, measured]
    W --> ST[stitched in order with pauses]
    ST --> LIB[Audio Library: play · export WAV/MP3]
    LIB --> PRJ[Save to project → project audio asset]
    PRJ --> AS[Audio Studio mix]
    AS --> ED[Editing Studio timeline → final film]
```

*Piper runs on the CPU in its own process, never on the GPU. The result follows the same path as every other take.*

<a id="lesson-m12-audio"></a>

## 13. Module 12 — Audio Studio

*About 4 minutes.* Module: **Audio Studio**. Give every speaker a voice, generate and approve speech, add licensed music and approve the mix.

### 13.1 Speech

Set up a voice for each speaker: Windows speech (SAPI), Piper (validated voices, CPU) or an authorised Voice Studio profile; then "Generate missing lines". Approve or Reject each take; "New take" makes another.

*Next:* open **Audio Studio** in the app.

### 13.2 Music and the mix

Import music and effects with their licence basis (Import). The mix is placed on the edit timeline, so build it after Module 13's timeline: generate the mix, adjust, Save as version, Render mix, listen and approve.

*Next:* read [Audio Studio — voices, speech, music and the mix](03-pane.md#lesson-audio).

<a id="lesson-m13-editing"></a>

## 14. Module 13 — Editing Studio

*About 4 minutes.* Module: **Editing Studio**. Assemble approved images and clips into a timed edit, preview it and approve the timeline.

### 14.1 Timeline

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

### 14.2 Preview and approve

"Render preview (640 px)" for a quick check, then "Approve timeline". Next build and approve the mix in Audio Studio (Module 12).

*Next:* read [Editing Studio — timeline, preview and the final film](03-pane.md#lesson-editing).

<a id="lesson-m14-final"></a>

## 15. Module 14 — Final Film: render, QA, review, approval and export

*About 5 minutes.* Module: **Editing Studio**. Render the final film, read Production QA, watch the whole film and approve that exact render.

### 15.1 Render and QA

In Editing Studio's Final film panel choose profile, codec (H.264 or H.265) and subtitles, then render. Production QA checks black frames, freezes, silence, loudness, duration, frame rate and text fit; critical problems block approval.

*Next:* open **Editing Studio** in the app.

### 15.2 Three reviews, then approval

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

### 15.3 Complete and download

"Complete Render & export stage" completes the last stage; "Download MP4" saves the film. QA passed, contact-sheet review, full-film review and final-film approval are four different things: only the last one completes the film, and only after the other three.

*Next:* open **Production** in the app.

<a id="lesson-m15-assets"></a>

## 16. Module 15 — Asset Library

*About 4 minutes.* Module: **Asset Library**. Find every image, clip and audio file of a project, with where it came from.

### 16.1 What is listed

Every generated or imported image, video clip and audio file (including Voice Studio and Piper takes saved to the project), with status (candidate, approved, rejected), its SHA-256 fingerprint and the exact settings that made it.

Documents are not here: they live in the project's Documents tab.

*Next:* open **Asset Library** in the app.

### 16.2 Reuse and storage

Review and approval happen in the studios, not here. Files stay in the studio's data folder; do not edit them by hand — a changed file no longer matches its fingerprint and is refused at render time.

*Next:* read [Asset Library — every file and where it came from](03-pane.md#lesson-assets).

<a id="lesson-m16-production"></a>

## 17. Module 16 — Production: status, deliverables and archive

*About 4 minutes.* Module: **Production**. Complete the last stage, download the film and the project package, back up and archive.

### 17.1 Complete and download

"Complete Render & export stage" completes the last stage; "Download MP4" saves the film. In Production, "Export package" downloads the project with its media ("Manifest only" without media).

*Next:* open **Production** in the app.

### 17.2 Project completion, backup, archive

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

<a id="lesson-m17-settings"></a>

## 18. Module 17 — Settings and AI Runtime

*About 6 minutes.* Module: **Settings**. Check the engines, the GPU, the models and storage, and install optional components such as Piper.

### 18.1 Engines and health

Settings → Providers lists every engine with its health: Ollama (writing and vision), ComfyUI (images and video, started and stopped by Cinesaturn), Windows SAPI and Piper (speech), the Voice Studio runtime (Maya 2 Native). Optional providers stay offline until installed.

*Next:* open **Settings** in the app.

### 18.2 GPU and resource coordination

One engine owns the GPU at a time; Cinesaturn hands it over and measures that memory came back. Piper and Windows SAPI run on the CPU and never take the GPU. If a release fails: GPU → Recover GPU.

**GPU orchestration and runtime handover**

```mermaid
flowchart TD
    JOB[GPU job requested<br/>text · image · voice] --> LOCK[GPU_LOCK: one job at a time<br/>others wait in order]
    LOCK --> REC{State recovery_required?}
    REC -- yes --> ERR[Refused: Settings → GPU → Recover GPU]
    REC -- no --> OWN{Current owner}
    OWN -- voice --> RV[stop the voice worker]
    OWN -- text --> RT[unload Ollama models]
    OWN -- image --> RI[ComfyUI /free]
    RV & RT & RI --> MEAS{VRAM released?<br/>nvidia-smi + runtime reports}
    OWN -- same engine / idle --> SET
    MEAS -- yes --> SET[New owner recorded in gpu_state]
    MEAS -- no --> RR[recovery_required]
    SET --> RUN[Run the job]
```

*One GPU owner at a time. Every handover releases the previous owner and measures that the memory came back.*

### 18.3 Image models, storage, diagnostics

Image models: validate before use, set the default. Storage locations and Storage clean-up show where data is and what can be freed. Diagnostics and Backups protect the studio.

*Next:* read [Image models: discovery, validation and the default](04-system.md#lesson-sys-models); read [Storage locations and clean-up](04-system.md#lesson-sys-storage); read [Backup and restore](04-system.md#lesson-sys-backup).

### 18.4 Piper text-to-speech

Install Piper and its voices in Settings → Piper text-to-speech (only when you press Install). See the Piper lesson for licences and limits.

*Next:* read [Piper text-to-speech: install, voices, licences](04-system.md#lesson-sys-piper).

<a id="lesson-m18-theme"></a>

## 19. Module 18 — Theme & Colour Palette Studio

*About 6 minutes.* Change the whole application's colours: 200+ themes, Dark, Light and AMOLED, your own themes, and accessibility checks.

### 19.1 Open and browse

Click the palette icon beside Tutorial in the top toolbar. 200 built-in themes in 20 categories plus the default Cinesaturn Violet; each card shows the theme's real backgrounds, surfaces, text, buttons, status and chart colours. Search by name, category, colour ("gold", "ocean") or mode; filter Dark / Light / AMOLED; Recommended, Favourites, Recently used and Custom collections.

**Choosing a theme**

```mermaid
flowchart TD
    O[Palette icon in the toolbar] --> B[browse 200+ themes<br/>search · category · Dark / Light / AMOLED]
    B --> P[Preview: the whole app changes]
    P -->|Apply| A[active theme saved on this computer]
    P -->|Cancel preview| R[back to the active theme]
    B --> SH[Shuffle: preview a random theme]
    B --> FAV[star favourites · compare up to 4]
    A --> RS[Restore previous · Restore default]
    A --> RESTART[still active after restart]
```

*Preview changes the whole application immediately; nothing is saved until you press Apply. Cancel preview returns to the active theme.*

*Next:* open **Theme Studio** in the app.

### 19.2 Preview, apply, restore

Preview changes the whole application at once — sidebar, toolbar, cards, buttons, inputs, tables, charts, dialogs and diagrams — without saving. Apply keeps it on this computer, also after a restart. Cancel preview, Restore previous and Restore default undo. Shuffle previews a random theme without applying it.

Status colours keep their meaning in every theme (green success, amber warning, red error, blue information), and statuses are also shown with words and icons.

**How themes colour the application**

```mermaid
flowchart TD
    TH[Theme: one value per token] --> T[semantic tokens --cf-*<br/>backgrounds · text · accents · status · borders · charts]
    T --> CSS[every stylesheet colour:<br/>var token, original colour]
    T --> SVG[tutorial charts and diagrams]
    T --> CAN[voice waveform]
    STAT[status hues fixed:<br/>green success · amber warning · red error · blue info] --> T
    A11Y[WCAG 2.2 AA check of text and controls] -.-> TH
```

*Every colour in the interface is a named token. A theme is one value per token; the default theme leaves the original Cinesaturn Violet colours in place.*

### 19.3 Compare and customise

Add up to four themes to Compare to see them side by side with their contrast ratios. Customise copies any theme into the builder: change colours with the picker or HEX, see the live preview, Save, Save as new, Duplicate or Delete your themes (built-in themes cannot be deleted).

**Custom theme lifecycle**

```mermaid
flowchart TD
    B[any theme → Customise] --> E[edit colours: picker or HEX]
    E --> PV[live preview on the whole app]
    PV --> AC{contrast check}
    AC -- issues --> SUG[failing token + suggested colour<br/>Use suggestion is your choice]
    SUG --> E
    AC -- ok --> SV[Save / Save as new]
    SV --> AP[Apply]
    SV --> DUP[Duplicate · rename · delete]
    AP --> DEF[Restore default any time]
```

*Custom themes start from any theme. Contrast problems are reported with a suggested colour; the theme is never changed for you.*

### 19.4 Accessibility

Every built-in theme meets WCAG 2.2 AA (4.5:1) for the checked text and control colours. For a custom theme the builder lists each failing pair with its ratio and a suggested colour; nothing is changed until you choose "Use suggestion".

**Themes: lowest contrast of muted text, per category** (contrast ratio (WCAG; 4.5 = AA for body text))

| | lowest ratio |
|---|---|
| Premium Dark | 4.62 |
| Modern Light | 5.84 |
| Luxury | 5.18 |
| Minimalist | 5.23 |
| Professional Corporate | 5.23 |
| Cinematic | 5.19 |
| Futuristic | 5.27 |
| Neon | 5.47 |
| AMOLED Black | 5.84 |
| Nature Inspired | 5.17 |
| Ocean & Coastal | 5.21 |
| Earth & Organic | 5.15 |
| Warm & Sunset | 5.15 |
| Cool & Arctic | 5.18 |
| Royal & Elegant | 5.19 |
| Monochromatic | 5.2 |
| Pastel | 5.97 |
| Vibrant | 5.2 |
| Industrial | 5.2 |
| Creative Studio | 5.18 |

*Conditions:* For each category, the lowest ratio of the muted and hint text colours against card surfaces among its themes. Every built-in theme passes 4.5:1.  
*Measured data:* `backend/data/test_output/frontend/src/theme/themes.json (generated by scripts/release/make_themes.py; computed contrast)`

**You should see:** The palette icon shows the studio; Apply changes the whole window and survives a restart.

<a id="lesson-m19-help"></a>

## 20. Module 19 — Tutorial and Help

*About 4 minutes.* Use the tutorial as a reference while you work.

### 20.1 Find answers

Search the tutorial (for example "How do I render a film?") or use Quick reference. Browse modules shows the five groups: Start here, the learning path (modules 1–19), the left-pane reference, Settings & system and Troubleshooting.

### 20.2 Progress and navigation

Previous and Next move through a lesson; Mark complete records it. Continue returns to where you stopped. Progress is kept on this computer only and never changes a project, a stage or an approval. Restart the tutorial or Reset progress… start again.

"Show me" outlines the real control on screen; "Open …" buttons switch to the right page; "Read: …" opens a related lesson.
