# Left-pane reference

<!-- Generated from frontend/src/tutorial/content.json by scripts/release/export_tutorial_docs.py. Do not edit by hand. -->

Every sidebar item in its order: what it shows, what you can do, mistakes and next steps.

[← Tutorial contents](README.md)

<a id="lesson-dashboard"></a>

## 21. Dashboard

*About 6 minutes.* Module: **Dashboard**. Your starting screen: a quick view of the workspace, recent projects and storage, and the fastest way to create a project.

### 21.1 Open the Dashboard

Click Dashboard at the top of the left sidebar. It opens every time Cinesaturn starts.

The header shows "Workspace / Dashboard". The large card offers "Start creating", and "New Project" at the top right creates a project with any workflow.

### 21.2 Production overview

"Total projects" counts the active projects in your workspace.

In version 1.0.0 the other three tiles (Scenes created, Production time, AI generations) are not yet counted and always show 00. Use Production for real counts per project (stages, assets, jobs, renders).

### 21.3 Recent projects and their progress

Each project card shows its workflow, genre, status and a "Production progress" bar: the share of the workflow's stages that are done.

"Open" (or the ••• button) opens the project's detail window with its Pipeline, Creative brief and Documents, the same window you get from My Projects.

Progress moves when stages are completed or approved in the Pipeline, not when you merely generate something.

### 21.4 Storage and warnings

The "Studio storage" card at the bottom of the sidebar shows how full the drive with your data is.

Warnings do not collect in the bell icon in 1.0.0; each studio shows its own warnings where they matter (for example "ComfyUI: Failed" in Image Studio, "FFmpeg unavailable" in Editing Studio, "GPU: recovery required").

Settings → Diagnostics lists every engine and recent failures in one place.

### 21.5 Before you start a project

Check three things once: Settings → Operating mode says GPU Production Mode (needed for images, video and Voice Studio's engine); Settings → Renderer (FFmpeg) says Ready (needed for editing and rendering); Settings → Image engine (ComfyUI) says Online or Starting (Cinesaturn starts it for you).

Ollama must be running for the AI Director, screenplay and storyboard writing; Settings → Providers shows it Online.

Then go to Workflow Library to choose the right workflow.

> **In "The Lighthouse at Dawn":** For "The Lighthouse at Dawn" you need all four: Ollama (writing), ComfyUI (frames and clips), a voice engine (narration) and FFmpeg (rendering).

### 21.6 Common mistakes and where to go next

Common mistakes: New Project from the header but no workflow chosen deliberately; expecting the bell icon or the Scenes/Production time/AI generations tiles to show activity (they are not counted in 1.0.0).

Next: Workflow Library to start a project, or My Projects to resume one.

<a id="lesson-projects"></a>

## 22. My Projects — the project, its pipeline and its brief

*About 7 minutes.* Module: **My Projects**. Find, open and resume projects; work through the project's Pipeline and write the Creative brief that every later stage depends on.

### 22.1 The project list

Click My Projects. Every production is listed with its Workflow, Current stage and Progress.

Filter by workflow with "All workflows", tick "Show archived" to include archived projects, and click Refresh after changes made elsewhere.

"Open" opens a project's detail window. Active projects have a current stage; a finished project shows its final stage as done (100 %). Archived projects are read-only.

> **In "The Lighthouse at Dawn":** Find "The Lighthouse at Dawn" (workflow Creative Storytelling, current stage Creative brief) and click Open.

### 22.2 The project window: Pipeline

The detail window has three tabs: Pipeline, Creative brief and Documents.

Pipeline lists the workflow's stages in order with their status (not started, in progress, in review, approved/completed, skipped, needs revision) and the conditions each stage must meet.

Buttons follow the stage status: Start → (Mark complete, or Submit for review → Approve / Request changes) → Reopen. Optional stages also offer "Skip (optional)". A stage can only start when the stages before it are done.

Reopening an approved stage marks later stages that had started as "needs revision", so nothing builds on changed work by accident.

### 22.3 Write the Creative brief

In the Pipeline, click Start on Creative brief, then open the Creative brief tab. The questions come from the workflow; required ones must be filled.

Click "Save new version" (an optional revision note is kept in History). The brief shows Complete when every required field is filled.

Back in Pipeline, click "Submit for review" and then "Approve". The AI Director only works from an approved brief.

> **In "The Lighthouse at Dawn":** Story idea: Mira, a lighthouse painter who stopped painting after a hard year, climbs the coastal path one last time before moving away and watches the sunrise she used to paint. The light changes her mind. Form: Short story · Audience: Adults · Themes: hope; starting again; small daily courage Visual style: Cinematic realism · Duration: 3 minutes · Frame format: 16:9 · Language: English

**You should see:** Creative brief shows Approved in the Pipeline; progress rises.

### 22.4 Documents

The Documents tab stores source files (PDF, DOCX) for the project. Text is extracted and can be searched with page citations.

Creative Storytelling needs no documents; workflows such as Documentaries or Education & Training use them as the only allowed sources, and Industrial Safety LFI starts from the incident report uploaded here.

### 22.5 Resume, duplicate or archive

To resume, open the project: the Pipeline shows the current stage. Every studio has a project selector at the top; choose the project there and carry on where it stopped.

Archiving and duplicating are in Production ("Archive", "Duplicate setup"). Archiving makes a project read-only and hides it from active lists; nothing is deleted and it can be restored. Generated files always stay with their project.

### 22.6 Common mistakes and where to go next

Common mistakes: Generating in a studio before starting the stage in the Pipeline; forgetting Submit for review → Approve; expecting archived projects to be editable.

Next: AI Director once the brief is approved.

<a id="lesson-workflows"></a>

## 23. Workflow Library — choose the right workflow

*About 6 minutes.* Module: **Workflow Library**. The starting point of every production. Pick the workflow whose rules fit your film, then start the project from it.

### 23.1 Open the Workflow Library

Click Workflow Library in the sidebar. Each card shows the workflow's name, category, description, number of stages and any required inputs ("Needs: …").

"Stages" expands the full stage list; a shield icon marks an approval gate where a person must sign off.

### 23.2 The eight workflows at a glance

The table below is read live from this installation, with guidance on when to choose each workflow.

Seven workflows share the standard 11 stages: Creative brief → Story development (or Key messaging / Learning design) → Screenplay → Characters & locations → Storyboard & shot plan → Image generation → Video generation (optional) → Audio production → Editing & assembly → Quality review → Render & export.

Industrial Safety LFI has 15 stages: it begins with report ingestion, incident intelligence, discrepancy review and evidence verification, builds a learning narrative from verified facts, and adds a factual review before quality review. Once an LFI project exists, an extra "LFI workspace" item appears in the sidebar.

### 23.3 Why the choice matters

The workflow fixes the brief's questions, the AI's rules and the approval gates for the whole project. You cannot switch a project to another workflow later; you would start a new project.

Choose by purpose: a factual film from sources is a Documentary; a film that must teach measurable objectives is Education & Training; one message with a call to action is Marketing & Promotional; a product's features and benefits is a Product Explainer; an incident report is Industrial Safety LFI.

Our example is a narrated, emotional short story with a small cast: Creative Storytelling fits (AI Filmmaking would also work for a more cinematic, dialogue-driven film).

### 23.4 Start the example project

On the Creative Storytelling card, click "Start project". The "Create a film project" window opens with the workflow already selected and the genre set to the workflow's default.

Fill in the Project title and, optionally, the Project description, then create the project. Cinesaturn opens the project's detail window at its Pipeline.

> **In "The Lighthouse at Dawn":** Project title: The Lighthouse at Dawn Project description: A short cinematic film about a person rediscovering hope after a difficult period in life. Production workflow: Creative Storytelling (pre-selected).

**You should see:** The project appears on the Dashboard and in My Projects with progress 0 %.

### 23.5 Common mistakes and where to go next

Common mistakes: Picking a workflow by its name rather than its rules; expecting to switch workflow later.

Next: My Projects (the new project's Pipeline and Creative brief).

<a id="lesson-director"></a>

## 24. AI Director — concepts, editing and the production plan

*About 9 minutes.* Module: **AI Director**. Turn the approved brief into concepts, make them yours (edit, improve with AI, regenerate, compare versions), approve one exact version, and approve the production plan made from it.

### 24.1 Open the AI Director

Click AI Director and choose the project in the selector. The approved creative brief is shown at the top, locked to its version.

If you see "Complete the brief and approve the Creative brief stage first", go back to the project's Pipeline.

Also click Start on the Story development stage in the Pipeline (Key messaging or Learning design in some workflows): generating only needs the approved brief, but the stage must be in progress before you can submit it for review.

### 24.2 Generate concepts

Under Concepts, choose how many concepts to propose and, optionally, a direction (for example "one concept should be told without dialogue"). Click "Generate concepts".

Each concept shows its logline, structure, key scenes, visual style, the AI's own assessment of the fit with the brief, and risks and open questions.

The workflow's rules are applied: Creative Storytelling asks for original stories, a simple arc, at most three main characters and content suited to the audience.

> **In "The Lighthouse at Dawn":** Ask for 3 concepts. Direction: "Keep it quiet and hopeful; most of the story is told by a narrator over images."

### 24.3 Review and edit a concept

Each concept card shows its current version (for example "C1 · v2 · User-edited") and the actions View, Edit, Improve with AI, Regenerate, Duplicate and Versions.

Edit opens a full-width editor for every field: title, short summary, the full narrative, tone, visual style, structure, key scenes, characters, risks and fit with the brief. Lists take one item per line.

"Save as new version" keeps the earlier versions; the original AI concept is always recoverable. If the concept changed since you opened the editor, the save is refused instead of overwriting.

> **In "The Lighthouse at Dawn":** Open C1, rename it, rewrite the narrative in your own words, set the tone to quiet pride and warmth, and save: C1 becomes version 2 (User-edited).

### 24.4 Improve with AI or regenerate one concept

"Improve with AI" takes an instruction such as "Make the ending more impactful" or "Rewrite the concept for a five-minute film". The AI's answer arrives as a proposed version: nothing changes until you open Review, read the differences and accept or reject it. Rejected revisions stay in the history.

"Regenerate" replaces just that concept with a new AI version; the other concepts are untouched and the replaced one stays in its history. "Duplicate" starts a new concept (C4, C5…) from a version to try a variation.

> **In "The Lighthouse at Dawn":** Ask the AI to make C1's ending more impactful, review the proposed version 3 and accept it. Regenerate C2 if you dislike it; C1 and C3 stay as they are.

### 24.5 Compare versions and approve one

Versions lists every version with its number, date and time, source (AI-generated, User-edited, AI-refined, AI-regenerated, Restored, Duplicated), summary and status. Tick two to compare them word by word; Restore brings an older version back as a new version.

"Select this concept (approve vN)" approves that exact version. Only an approved version reaches the production plan; if you edit it afterwards, the card warns that the newer version is not approved and production keeps using the approved one until you approve again.

If none of the concepts fits, "Generate new concepts" with a sharper direction makes a new set. If the brief changes, the set becomes stale and read-only.

**You should see:** The card shows "Approved v3" and the production plan section says it is for C1, approved version 3.

### 24.6 Generate and approve the production plan

Click "Generate plan" (optionally with a direction). The plan is written from the approved version's full content — narrative, characters, key scenes, tone and visual direction — and records which version it was made from.

A plan made from another version is marked "Not for the approved concept version" and cannot be approved. Blocking problems must be fixed by regenerating; warnings can be acknowledged with the checkbox. Click "Approve plan".

Then, in the Pipeline, Submit the story stage for review and Approve it. Once approved, concepts and plan are locked; reopen the stage to change them. Every generation and version is kept.

**You should see:** Story development shows Approved; Screenplay Studio shows the approved production plan.

### 24.7 Common mistakes and where to go next

Common mistakes: Editing a concept after approving it and assuming production follows the edit (it follows the approved version); approving a plan made from an older concept version (refused).

Next: Screenplay Studio.

<a id="lesson-screenplay"></a>

## 25. Screenplay Studio — scenes, narration and dialogue

*About 5 minutes.* Module: **Screenplay Studio**. Write the screenplay scene by scene from the approved plan, revise it, and approve it before any shot planning.

### 25.1 Write the screenplay

Click Screenplay Studio, choose the project, Start the Screenplay stage in the Pipeline, and click "Write screenplay".

The local model writes one scene at a time ("Writing scene by scene… n/N done"). A failed scene can be retried alone with "Retry n failed scene(s)".

### 25.2 Read and revise

Each scene has a heading and elements: action, narration, character and dialogue lines.

"Revise with notes" asks the AI to rewrite one scene from your notes; "Edit" lets you change the text yourself (Add element, Save scene). Every change creates a new version; older versions stay under Versions.

Speaker names in dialogue and narration matter: Audio Studio later gives each speaker a voice, and lip-sync uses them.

> **In "The Lighthouse at Dawn":** Scene 1 — Cottage, before dawn: the narrator introduces Mira and the unused easel. Scene 2 — Coastal path: Mira climbs; a short line of dialogue to herself. Scene 3 — Cliff top, sunrise: the light returns; the narrator closes on hope.

### 25.3 Warnings and approval

Validation warnings (for example a scene far longer than planned) are shown before approval and must be acknowledged; errors block approval.

Click "Approve screenplay", then Submit for review → Approve the Screenplay stage in the Pipeline. The screenplay is locked while the stage is in review or approved.

"Export .fountain" downloads the screenplay in the Fountain format used by screenwriting software.

**You should see:** The Screenplay stage is approved.

### 25.4 Why approve before storyboarding

Shots, images, speech lines and timings are all derived from the approved screenplay. Approving it first means every later step works from a fixed text; if you change the screenplay later, storyboards and speech made from the older version are flagged as made from an older version.

### 25.5 Common mistakes and where to go next

Common mistakes: Changing speaker names late (voices and lip sync are tied to them); editing after approval without reopening the stage.

Next: Storyboards.

<a id="lesson-storyboard"></a>

## 26. Storyboards — visual identities and shot planning

*About 5 minutes.* Module: **Storyboards**. Lock how characters and places look, then plan every shot (framing, camera, duration, text) and approve the storyboard that Image Studio draws from.

### 26.1 Propose visual identities

Click Storyboards and choose the project. Under Visual identities, click "Propose identities": the AI describes each character, location and prop as a reusable visual description.

This is the Characters & locations stage: Start it in the Pipeline. When every identity is locked, click Mark complete (or use Production → Bring stages up to date).

> **In "The Lighthouse at Dawn":** Identities for the example: Mira (character), Cottage interior, Coastal path, Cliff top at dawn.

### 26.2 Reference images and locking

For each identity you can edit the description, upload a reference image, or generate reference candidates and pick one. Image Studio uses references to keep a character and a place looking the same across shots.

When an identity is right, Lock it. "Still to lock: …" lists what remains. If you change a locked identity later, the storyboard shows that an identity changed since planning (a stale identity).

### 26.3 Plan shots

In the Pipeline, Start the Storyboard stage. Under Shot lists, click "Plan shots". The AI plans shots scene by scene: shot type, lens, camera movement, duration, characters, location and any on-screen text.

Per scene, "Re-plan scene" with revision notes changes only that scene; "Retry this scene" re-plans a failed one.

Each shot carries an image-ready specification (the frozen prompt Image Studio uses). Downloads: "Image specs (JSON)" and "Shot list (CSV)".

> **In "The Lighthouse at Dawn":** Scene 3, shot 2: medium close-up, Mira's face lit by the first sun, slow push-in, 5 s.

### 26.4 Approve the storyboard

Click "Approve storyboard" (acknowledge warnings if shown), then Submit for review → Approve the Storyboard stage in the Pipeline.

An approved storyboard is required for normal image generation: Image Studio shows "Approve a storyboard in Storyboard Studio first" until then.

The chain is: screenplay scene → storyboard shots → one image (and optionally one clip) per shot.

**You should see:** Storyboard approved; Image Studio lists every shot.

### 26.5 Common mistakes and where to go next

Common mistakes: Planning shots before every identity is locked; characters without an approved reference portrait (their shots are refused in Image Studio).

Next: Image Studio.

<a id="lesson-images"></a>

## 27. Image Studio — frames, models and approval

*About 5 minutes.* Module: **Image Studio**. Generate a frame for each approved shot with the image model chosen for that shot, review versions with their checks and approve one per shot.

### 27.1 ComfyUI starts by itself

Image Studio shows "ComfyUI: Starting / Online / Offline / Failed". Cinesaturn starts ComfyUI automatically when it starts (and reuses one you started yourself); other studios stay usable meanwhile.

If it says Failed, the reason and the last lines of the ComfyUI log are shown, with "Try again". The ComfyUI folder and Python are set in Settings → Image engine (ComfyUI).

Image generation also needs GPU Production Mode. The GPU badge shows which engine owns the GPU; if it says "recovery required", use Settings → GPU → Recover GPU once the cause is solved.

### 27.2 Generate frames

Start the Image generation stage in the Pipeline. Each shot card has Model and Quality selectors and "Generate this shot"; "Generate n missing" makes a frame for every shot without one with each shot's own choice. "Refresh models" rescans the model folders.

The prompt is built from the storyboard's frozen shot specification and the locked identities with their reference images. Text-card shots are drawn legibly with the storyboard's exact words.

"Check consistency" compares frames with the identities' references using the local vision model; it is advice only.

### 27.3 Review: versions, checks and approval

Generated images are candidates. Each version shows model, seed, state, technical check and references; Details and Compare help you decide. Approve one per shot, Reject the rest, or Regenerate with a reason and, if you like, another model.

A failed technical check blocks approval; warnings and unfinished reference checks need "I looked at it — approve". Approvals are tied to the exact file.

**You should see:** Every shot has an approved frame; the Image generation stage can be completed.

*Next:* read [Module 9 — Image Studio: models, generation and approval](02-path.md#lesson-m09-images).

### 27.4 Common mistakes and where to go next

Common mistakes: Approving a frame because it rendered (look at faces, hands and identity); choosing a model per shot that is not Ready; expecting the default change to alter shots that have their own model.

Next: Video Studio (optional) or Audio Studio.

<a id="lesson-video"></a>

## 28. Video Studio — animated shots and lip sync

*About 5 minutes.* Module: **Video Studio**. Optionally bring approved frames to life: movement clips, and lip-synced clips for shots where a character speaks.

### 28.1 Still image or animated clip

A still image is shown in the film with gentle camera motion (zoom/pan) set in Editing Studio. An animated clip is a few seconds of real movement made from that image.

Video is optional: not every shot needs animation, and the Video generation stage can be skipped ("Skip (optional)" in the Pipeline). Shots without an approved clip simply stay stills.

Video needs GPU Production Mode, ComfyUI and the Wan 2.2 video models. If anything is missing the page says "Animated video is not available: …" with the reason.

### 28.2 Make movement clips

Choose the project and click "Animate n shot(s)", or tick selected shots. Each shot has a Motion description you can edit before generating.

Each clip takes several minutes on the GPU (about 4–6 min on an RTX 3060); text and image work wait meanwhile. Queue a batch and come back later.

> **In "The Lighthouse at Dawn":** Animate only the cliff-top sunrise shots (waves, wind in Mira's hair). Keep the cottage scenes as stills.

### 28.3 Lip sync for speaking shots

When a character speaks on screen, "Lip-sync clip" (per shot) or "Lip-sync every line" makes the character in the approved frame speak the approved speech take. Dialogue coverage shows which lines have a lip-synced clip.

Lip sync needs approved speech takes from Audio Studio first, and the speaker's voice should suit the character.

### 28.4 Review clips

Every clip is checked automatically: frames from the start, middle and end are compared for extra people or changing faces. A clip that fails is rejected with the reason; you can still watch it and approve it if the check was wrong.

Approve or Reject each clip after watching it. After the final render, the contact sheet and the frozen-frame check show any still picture where movement was expected.

**You should see:** Approved clips are used by the edit; Editing Studio shows "Animated clip" on those shots.

### 28.5 Common mistakes and where to go next

Common mistakes: Lip-syncing before the speech take is approved; queuing many clips while expecting text work to run (the GPU is busy).

Next: Audio Studio, then Editing Studio.

<a id="lesson-audio"></a>

## 29. Audio Studio — voices, speech, music and the mix

*About 5 minutes.* Module: **Audio Studio**. Give every speaker a voice, generate and approve the speech lines, import licensed music and effects, then build, render and approve the mix that the final film uses.

### 29.1 Voices for each speaker

Click Audio Studio and choose the project. Start the Audio production stage in the Pipeline.

Under Voices, click "Set up a voice for each speaker". For each speaker choose a speech model and voice: Windows speech (SAPI), Piper if installed, or "voice-studio" to use an authorised Voice Studio profile.

If you want a studio voice (for example your own narrator voice), prepare it in Voice Studio first (next lesson) and come back.

> **In "The Lighthouse at Dawn":** NARRATOR → voice-studio, profile "Narrator"; MIRA → a female SAPI or Piper voice, or a second authorised profile.

### 29.2 Speech lines from the screenplay

Click "Generate missing lines". Each narration and dialogue line becomes a take with exactly the screenplay's text.

Listen, then Approve or Reject each take; "New take" makes another version of one line. A take made with a Voice Studio profile that has changed since is marked "possibly outdated voice"; it is never regenerated automatically.

### 29.3 Music, ambience and effects

Under "Music, ambience & effects", choose a file, its category and the licence basis, and record its source. Import only audio you have the right to use; the licence is stored with the file and cannot be skipped.

Approve the imports you want to use.

> **In "The Lighthouse at Dawn":** Import a self-composed or licensed light orchestral piece as Music; a sea-and-wind ambience as Ambience.

### 29.4 The mix (after the timeline exists)

Speech is placed against the edit's scenes, so the mix needs an edit timeline: create it in Editing Studio first, then return here.

Click "Generate mix from approved lines", add approved music or effects ("Add to mix"), adjust start, trim, length, gain, fades and looping, edit subtitles (or import an SRT), and "Save as v…".

"Render mix", listen, then "Approve mix". "Preview with picture & subtitles" uses the latest preview from Editing Studio. Complete the Audio production stage when the mix is approved.

**You should see:** An approved mix exists; Editing Studio's Final film panel can render.

### 29.5 Common mistakes and where to go next

Common mistakes: Building the mix before the timeline exists; importing music without a licence basis.

Next: Editing Studio (timeline), then back for the mix.

<a id="lesson-voice"></a>

## 30. Voice Studio — authorised voices and narration

*About 8 minutes.* Module: **Voice Studio**. Make speech: in an authorised speaker's voice (consent-based profiles, Maya 2 Native) or with Piper's standard voices on the CPU; keep, export and save every take.

### 30.1 The six tabs

Voice Profiles (speakers, consent, recordings, references), Quick Voice Clone (one clip, guided), Guided Voice Trainer (read prompts into a microphone), Text-to-Voice (turn a script into speech), Audio Library (everything generated), Model & Runtime (engines, languages, storage).

Voice Studio is optional. Without its runtime installed you can still create profiles and record consent; generation needs the runtime and an NVIDIA GPU.

### 30.2 Consent first

Create a profile under Voice Profiles (New profile: name, speaker's name, main language).

Click "Record consent": who agreed, what they agreed to (cloning, generation), which languages and uses. Uploading a recording alone never counts as consent; without an active consent, preparing a reference and generating are refused.

"Revoke" ends the consent at once and blocks the voice; every consent, block, generation, export and deletion is logged (without audio or text).

> **In "The Lighthouse at Dawn":** Profile "Narrator" for your own voice, speaker: you, language English, consent recorded by you for cloning and generation in English.

### 30.3 Quick clone or guided training

Quick Voice Clone: upload or record one clip of 3–15 s of clear speech with its exact transcript, run the checks, "Prepare reference", "Generate preview".

Guided Voice Trainer: choose a language and microphone, read prompts, pause/resume/stop, play back, re-record, "Use this take", then "Prepare <language> reference from these recordings". More and better recordings give a more reliable reference.

Either way, "cloning" here means the engine listens to your prepared reference each time it speaks; no model is trained on your recordings.

### 30.4 Languages and quality

Only languages that passed Cinesaturn's own tests are offered: English and Hindi are supported, Gujarati is experimental. Quality differs between languages and engines; listen to every result.

Model & Runtime shows the engines, their status, the measured language table, the runtime folder and the voice data folder.

### 30.5 Text-to-Voice and the Audio Library

In Text-to-Voice choose the profile and language, paste the script (long scripts are split into sentences and stitched in order), add pronunciation corrections if needed, and click Generate. A single segment can be regenerated.

The Audio Library lists every result: play, rename, Export (WAV or MP3 to a folder you choose) or "Save to project" to make it a project audio asset.

For the film itself, the simplest path is to select the profile as the NARRATOR's voice in Audio Studio; the screenplay's narration lines are then spoken in that voice.

> **In "The Lighthouse at Dawn":** Generate a test paragraph of Mira's narration, listen, then set NARRATOR → voice-studio / Narrator in Audio Studio.

**You should see:** Narration takes in Audio Studio are made with the Voice Studio profile.

### 30.6 Engines in Voice Studio

Text-to-Voice offers two engines: Voice profile (Maya 2 Native, consent required, GPU) and Piper (standard voices, CPU). Model & Runtime shows the voice runtime; Piper is managed in Settings → Piper text-to-speech.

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

*Next:* read [Piper text-to-speech: install, voices, licences](04-system.md#lesson-sys-piper).

### 30.7 Common mistakes and where to go next

Common mistakes: Treating an uploaded recording as consent; using Gujarati for final narration without listening checks.

Next: Audio Studio (choose the studio voice for a speaker).

<a id="lesson-editing"></a>

## 31. Editing Studio — timeline, preview and the final film

*About 8 minutes.* Module: **Editing Studio**. Assemble approved images and clips into a timed edit, preview it, and render, check and approve the final film.

### 31.1 Generate the timeline

Click Editing Studio and choose the project. The header shows "FFmpeg ready" (or the reason it is unavailable).

Start the Editing & assembly stage, choose the format (or the brief's default) and click "Generate timeline from storyboard". The timeline uses only approved images and clips of the current approved storyboard, in shot order.

### 31.2 Arrange and adjust

For each clip: order (Move up / Move down), Duration, Motion and Strength for stills, Focus, transition ("Then" and "Over (s)"); remove a clip from the edit if needed.

"Animated clip" is ticked where Video Studio has an approved clip; untick it to keep the still with camera motion.

Whole-edit settings: Format (16:9, 9:16, 1:1), Framing (Fit = letterbox, Fill = crop to focus), Frame rate and Fade. "Save as v…" with a note; "Discard" drops unsaved changes.

### 31.3 Preview, then approve the timeline

"Render preview (640 px)" renders the whole film or one scene quickly for checking.

When the edit is right, "Approve timeline". Then go to Audio Studio to build, render and approve the mix on this timeline (lesson 9).

Editing assets means arranging approved material; rendering the final film means encoding the approved timeline with the approved mix into one MP4.

### 31.4 Render the final film

In the Final film panel (bottom of Editing Studio), choose the Profile (resolution, or match the timeline), Codec (H.264 or H.265) and Subtitles (Soft, Burned into the picture, None), then "Render final film". Encoding uses the CPU, so the GPU stays free.

Production QA checks black frames, freezes, silence, loudness, duration, frame rate and text fit; critical problems block approval. A failed render can be retried; the error says why (missing FFmpeg, a changed or missing file).

### 31.5 Review and approve the final film

Each final render is numbered (render v1, v2 …) and shows its state: Render completed — awaiting full-film review, Ready for approval, Final Film Approved, QA failed, or Approval invalidated because a newer render exists.

Three separate steps, none of which counts for another: 1. Contact-sheet review — open the contact sheet (one frame per second, marked moments) and tick that you looked through it. 2. Full-film review — play the complete film in the player; Cinesaturn follows how much has actually played (skipping ahead does not count) and, at 95 % or more, lets you confirm "I have watched the complete final film and reviewed it for visual quality, audio, continuity and content." 3. Approve Final Film — the button below the player approves this exact render and records the render, its file fingerprint, the time, the reviewer and the QA result.

Critical QA problems block approval. QA warnings and spoken-line findings must be acknowledged. If the spoken-line check did not finish, "Run the check again" re-runs it. Then "Complete Render & export stage" completes stage 11; "Download MP4" saves the film.

A new render always needs its own full-film review and approval; the earlier approval stays in the history but no longer counts.

**You should see:** "Final Film Approved" with the render version and time; stage 11 completed and progress at 100 % when every other stage is done.

### 31.6 Common mistakes and where to go next

Common mistakes: Expecting a new render to keep the previous approval; approving without playing the whole film.

Next: Production (export) and Settings → Backups.

<a id="lesson-posters"></a>

## 32. Poster & Banner Studio — posters, banners and social designs

*About 6 minutes.* Module: **Poster & Banner Studio**. Make posters, banners and social-media designs from a plain request: text-free artwork from your image models, exact editable text in any Indian language, checks, versions and exports.

### 32.1 What the screen shows

The design list (thumbnail, size, latest version and its status) and New design. Show filters by project; standalone designs belong to no project.

Opening a design shows three columns: Brief, Artwork and Layers on the left, the canvas in the middle (the same picture the export produces), and Properties, Checks, Versions and Export on the right.

*Next:* open **Poster & Banner Studio** in the app.

### 32.2 How it works

The image model paints the picture without any text. Every word is a text layer that Cinesaturn draws itself with bundled fonts, so spelling is exactly what you typed — including Hindi, Gujarati, Bengali, Tamil, Telugu, Kannada, Malayalam, Punjabi and Odia.

Nothing is approved automatically: you save versions, run the checks and approve one.

**Poster & Banner Studio pipeline**

```mermaid
flowchart TD
    R[Your request] --> B["Brief<br/>(AI organises, fact guard)"]
    B --> P[Picture description<br/>no text]
    P --> G["Image model in ComfyUI<br/>(GPU, Image Studio engine)"]
    G --> U{Quality level}
    U -->|SD| A[Artwork]
    U -->|HD / Super HD / Ultra HD| E[Real-ESRGAN x4plus] --> A
    B --> T["Text layers<br/>HarfBuzz shaping, OFL fonts"]
    A --> S[Design document]
    T --> S
    S --> Q[Checks] --> V[Versions and approval] --> X["Export PNG / JPEG / WebP / PDF"]
    X --> L[Asset Library]
```

*Artwork comes from the Image Studio engine without text; words are drawn by Cinesaturn from bundled fonts. The editor preview and every export use the same SVG.*

*Next:* read [Topic 1 — Opening Poster & Banner Studio](06-design.md#lesson-ps01-open); read [Topic 7 — Generating artwork](06-design.md#lesson-ps07-artwork).

### 32.3 Common mistakes

Typing the headline into the picture description: the model is told not to paint text, so put words in the brief or a text layer.

Exporting the working copy for print: export an approved version, and read the resolution note in Checks first.

<a id="lesson-assets"></a>

## 33. Asset Library — every file and where it came from

*About 4 minutes.* Module: **Asset Library**. Browse every generated or imported image, clip and audio file across projects, with its exact provenance.

### 33.1 Find assets

Click Asset Library. Filter by project and by status (all, approved, candidates, rejected), search by shot ID or text, and "Load more" for long lists.

Images, video clips, speech takes and imported audio of a project all appear here; Voice Studio results become project assets when you save them to a project or use a studio voice in Audio Studio.

> **In "The Lighthouse at Dawn":** Choose "The Lighthouse at Dawn" to see its frames, sunrise clips and narration takes.

### 33.2 Provenance and integrity

Click an asset to see its project, storyboard, size, seed, model, settings, render time, review note and its file path under the data folder.

"Prompt (frozen)" shows the exact specification that produced an image. "Verify file integrity" checks the file against its recorded SHA-256 fingerprint.

Review decisions (approve/reject) are made in the studios, not here. Approved assets are used by their own project; to reuse a setup in a new project, use Production → "Duplicate setup".

### 33.3 Storage

Files live in the data folder shown in Settings → Storage locations; do not edit them by hand (Cinesaturn checks fingerprints and refuses changed files).

Settings → Storage clean-up moves superseded renders and duplicates you select into a recycle folder; nothing is deleted.

### 33.4 Common mistakes and where to go next

Common mistakes: Editing files in the data folder by hand (fingerprints then refuse them); looking for approve buttons here (review happens in the studios).

Next: The studio where the asset is reviewed.

<a id="lesson-production"></a>

## 34. Production — overview, completion and export

*About 4 minutes.* Module: **Production**. See a project's whole state in one place, bring its stages up to date, and export or archive it.

### 34.1 Project overview

Click Production and choose the project. You see Stages (with progress and the current stage), Pending approvals, Assets & storage, jobs, Renders and the Production history.

"Bring stages up to date" marks stages done, in order, where the approved work already meets their exit conditions — useful after approving work in the studios.

### 34.2 Where rendering happens

In Cinesaturn 1.0.0 the final render settings (profile/resolution, aspect via the timeline format, frame rate via the timeline, codec, subtitles) are chosen in Editing Studio → Final film; the audio comes from the approved mix.

Production lists every render with its status and approval. An approved production asset (an image, clip or take), an editing timeline (the arrangement) and a final rendered film (one encoded MP4 with QA and approval) are three different things.

### 34.3 Export and finish

"Export package" downloads the project with its media; "Manifest only" downloads the record without media. The film itself is downloaded from Editing Studio → Final film → "Download MP4".

"Duplicate setup" starts a new project from this one's setup; "Archive" makes the project read-only (nothing is deleted; it can be restored).

A project is complete when every stage, including Quality review and Render & export, is approved or completed (progress 100 %).

> **In "The Lighthouse at Dawn":** Export "The Lighthouse at Dawn" package as your archive copy and keep the MP4 for viewing.

**You should see:** Progress 100 %; the film and the package are on your disk.

### 34.4 Common mistakes and where to go next

Common mistakes: Forgetting "Bring stages up to date" after approving work in the studios; confusing Archive with deletion.

Next: Dashboard for the next project.

<a id="lesson-lfi"></a>

## 35. LFI workspace — Industrial Safety incident evidence

*About 3 minutes.* Module: **LFI workspace**. The extra sidebar item that appears once an Industrial Safety LFI project exists: documents, evidence, discrepancies, the incident intelligence record, the learning narrative and the approval history.

### 35.1 When it appears

"LFI workspace" is shown in the sidebar (below Production) only when at least one Industrial Safety LFI project exists. It works on the incident report uploaded to the project's Documents.

*Next:* open **LFI workspace** in the app.

### 35.2 Tabs

Documents (the source register), Evidence register (verify, edit or reject extracted items; Verify selected), Discrepancies (resolve or dismiss conflicts; open ones can block), Incident intelligence (Approve record), Learning narrative, and Approval history (audit trail).

Every evidence item links to its source page. The learning narrative is built only from verified facts and a factual review stage follows before quality review.

### 35.3 Common mistakes and where to go next

Common mistakes: approving the record with unresolved blocking discrepancies (refused); using real incident material for training or tests (use synthetic material).

Next: AI Director and Screenplay Studio, as in every workflow.

<a id="lesson-settings"></a>

## 36. Settings — engines, storage, backups and diagnostics

*About 7 minutes.* Module: **Settings**. Every setting that affects production, all on this computer.

### 36.1 AI runtime: providers, GPU and models

Settings opens on AI Runtime. Providers lists each local engine (Ollama, ComfyUI, Windows speech, Piper, Voice Studio, and disabled LM Studio / llama.cpp) with Online/Offline and "local".

GPU shows memory use, which models are loaded, "Unload" (free Ollama's memory) and "Recover GPU" when the coordinator says recovery is required.

Models & task routing shows which model does which task (for example qwen3-14b for the screenplay, juggernaut-xl for storyboard frames). Models and routing come from the ai_providers.json configuration file; "Test text generation" checks Ollama.

### 36.2 Diagnostics and operating mode

Diagnostics lists engines, GPU, disk and recent failures. Operating mode shows GPU Production Mode or Standard Mode and, for every feature, whether it is available and what it needs.

### 36.3 Storage locations and privacy

Storage locations shows every folder (projects and media, database, backups, settings), its free space and a warning if media is on the system drive. All your generated data is in this storage root.

Network and privacy lists every connection Cinesaturn makes: all to this computer (127.0.0.1); no telemetry, no cloud.

### 36.4 Image engine and renderer

Image engine (ComfyUI): status, "Start ComfyUI automatically when Cinesaturn starts", the ComfyUI folder, its Python, the start-up time-out, and Stop (only for a ComfyUI that Cinesaturn started).

Image models (below the image engine): every model found in ComfyUI's checkpoint folders with its status, Refresh models, Validate, Set as default and Details. See the Settings & system lessons.

Renderer (FFmpeg): must say Ready; set the path to an approved ffmpeg.exe if it is not found.

### 36.5 Backups and clean-up

Backups: "Back up now" writes a zip of the database, media and voice data with a fingerprint for every file; "Verify" checks it. Copy backups to another drive yourself.

Storage clean-up finds superseded renders and duplicates and moves what you select to a recycle folder.

Voice runtime settings are not here: they are in Voice Studio → Model & Runtime.

### 36.6 Piper text-to-speech

Install, validate, repair, update or uninstall the Piper runtime and manage Piper voices (catalogue, licences, test). Nothing is downloaded until you press a button.

*Next:* read [Piper text-to-speech: install, voices, licences](04-system.md#lesson-sys-piper).

### 36.7 Common mistakes and where to go next

Common mistakes: changing ai_providers.json or the ComfyUI folder without need; keeping backups on the same drive as the data; expecting Voice Studio runtime settings here (they are in Voice Studio → Model & Runtime).

Next: the Settings & system lessons.

*Next:* read [Image models: discovery, validation and the default](04-system.md#lesson-sys-models).
