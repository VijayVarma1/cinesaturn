# Start here

<!-- Generated from frontend/src/tutorial/content.json by scripts/release/export_tutorial_docs.py. Do not edit by hand. -->

What Cinesaturn is, how to learn it, and the whole lifecycle.

[← Tutorial contents](README.md)

<a id="lesson-welcome"></a>

## 0. Welcome: what Cinesaturn is and how to learn it

*About 7 minutes.* Cinesaturn is a local-first studio for making complete films on your own Windows PC: one shared production engine, eight workflows, and a person who approves every creative step.

### 0.1 What you will build

Cinesaturn 1.0.0 turns an idea, a brief or a source document into a finished, rendered film. Local AI models draft the concept, screenplay, storyboard, images, motion and speech on this computer; you review and approve each step.

In this tutorial you produce one complete short film, "The Lighthouse at Dawn", from an empty project to an exported MP4.

The film uses the Creative Storytelling workflow: a narrated short story over illustrated (or animated) scenes, about a person rediscovering hope after a difficult period in life.

Every lesson uses the same example, so each module builds on the previous one exactly as it would in a real production.

> **In "The Lighthouse at Dawn":** Project: The Lighthouse at Dawn · Workflow: Creative Storytelling · About 3 minutes · 16:9 · English narration. Main character: Mira, a painter. Locations: her cottage, the coastal path, the cliff top at dawn. All fictional.

### 0.2 One engine, eight workflows

All eight workflows (AI Filmmaking, Corporate Films, Creative Storytelling, Documentaries, Education & Training, Industrial Safety LFI, Marketing & Promotional, Product Explainer) use the same studios: AI Director, Screenplay, Storyboards, Image, Video, Audio, Voice, Editing and the final render.

A workflow decides what the brief asks for, the stages and their approval gates, the rules the AI must follow (for example, documentaries may only use facts from the listed sources) and defaults such as subtitles and frame format.

So once you have learned the studios with one workflow, you can produce any of the other seven.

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

### 0.3 AI proposes, you decide

The local AI drafts concepts, scenes, shots, images, clips and speech. Nothing moves into the film until a person approves it.

Approvals happen at two levels: inside a studio you approve the work itself (a plan, a screenplay, an image, a clip, a take, a mix, the final film); in the project's Pipeline you sign off the stage (Submit for review → Approve).

Automatic checks (technical image check, reference consistency, clip review, production QA) are evidence for the reviewer. They never approve anything on their own; the technical check can only block approval of a broken image file.

### 0.4 Recommended learning path

1. Learning path (modules 1–19): make one complete film in production order, from the Workflow Library to the exported film. Start here if you are new.

2. Left-pane reference: one lesson for every item in the sidebar, in its order — what it shows, what you can do there, common mistakes and where to go next.

3. Settings & system: image models, engines, storage, GPU, backups — and which settings to leave alone.

4. Troubleshooting: what to do when something is offline, refused or fails.

**From the Workflow Library to the final film**

```mermaid
flowchart TD
    WL[Workflow Library] --> MP[My Projects<br/>Pipeline · Creative brief · Documents]
    MP --> AD[AI Director<br/>concepts · plan]
    AD --> SS[Screenplay Studio]
    SS --> SB[Storyboards<br/>identities · shots]
    SB --> IS[Image Studio<br/>frames]
    IS --> VS[Video Studio<br/>clips · lip sync]
    VoS[Voice Studio<br/>authorised voices] -.-> AU
    IS --> ED
    VS --> ED[Editing Studio<br/>timeline]
    ED --> AU[Audio Studio<br/>speech · music · mix]
    AU --> FF[Editing Studio<br/>Final film]
    FF --> PR[Production<br/>export · archive]
```

*Which module you use for each part of the journey. Dashboard and Settings support the whole journey; Asset Library and Production give the overview.*

### 0.5 How to use this tutorial

Use Next and Previous to move through the steps. "Show me" highlights the real control on screen; "Open module" switches to that module, exactly like clicking it in the left sidebar.

Opening or closing the tutorial never changes the screen you are on, so it never discards unsaved edits. Before you use "Open module", save any open edit (Editing Studio and Audio Studio show "Unsaved changes" when there is something to save).

Your progress is stored on this computer only and has no effect on projects. You can browse any lesson without changing your progress, search for a task, and restart or reset at any time.

<a id="lesson-lifecycle"></a>

## 1. The complete production lifecycle

*About 4 minutes.* How the modules connect, in order, with the approval gates that hold the film together.

### 1.1 Recommended sequence

Workflow Library → My Projects (project, Pipeline, Creative brief) → AI Director → Screenplay Studio → Storyboards → Image Studio → Video Studio → Audio Studio → Voice Studio → Editing Studio → Asset Library → Production → final film export.

Dashboard and Settings support you throughout. This is the recommended learning and production order, not a rule: you can return to any earlier stage (reopening it marks later started stages as needing revision).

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

### 1.2 Real dependencies to remember

Approved brief before the AI Director; approved concept and plan before the screenplay; approved screenplay before shot planning; locked identities and an approved storyboard before normal image generation; reviewed images (and clips) before editing.

If you want a Voice Studio narrator, create it before generating speech lines in Audio Studio. The mix is built on the edit timeline, so: speech lines → timeline → mix → final render.

Final QA and your approval of the watched film come before release.

### 1.3 What you have produced

"The Lighthouse at Dawn": an approved brief, concept and plan, screenplay, locked identities, storyboard, a frame per shot, a few animated sunrise clips, narration in an authorised voice, a licensed music bed, an approved mix and timeline, and a QA-checked, approved MP4 exported with its project package.

The same path produces a film in any of the eight workflows; only the brief, rules and gates change.
