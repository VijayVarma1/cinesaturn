# Cinesaturn 1.0.0 — User guide and tutorial

Cinesaturn has a built-in, interactive **Help & Tutorial**. Open it with the **Tutorial** button (graduation cap) at the
top right of every screen, next to the search icon. This folder is the written version of the same material.

| Document | What it covers |
|---|---|
| [../tutorial/README.md](../tutorial/README.md) | Every lesson of the in-app tutorial — learning path Modules 1–19, every screen in the left pane, Settings and system, troubleshooting — with its diagrams ([../diagrams/](../diagrams/README.md)). Generated from the tutorial itself, so the two always match. |
| [PROJECT_LIFECYCLE.md](PROJECT_LIFECYCLE.md) | How the modules connect, from choosing a workflow to exporting the finished film; dependencies and approval gates. |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | "Why is this unavailable?" — what each studio needs before it can work, and what to do. |

Shorter reference material: [../release/USER_GUIDE.md](../release/USER_GUIDE.md) (first start and the stages),
[../release/TROUBLESHOOTING.md](../release/TROUBLESHOOTING.md) (start-up, database and installation problems),
[../voice-studio/USER_GUIDE.md](../voice-studio/USER_GUIDE.md) (Voice Studio in depth).

## The in-app tutorial

| You want to… | Use |
|---|---|
| Learn Cinesaturn from scratch | **Start from the beginning** — 57 lessons in five groups (Getting started; Learning path, Modules 1–19; every screen in the left pane; Settings and system; Troubleshooting), about 4 hours in total, each with an estimated time |
| Pick up where you stopped | **Continue: …** — the guided position is saved on this computer and survives restarts |
| Look something up | **Search** (for example "How do I render a film?") or the **Quick reference** questions |
| Read about one module | **Modules** — reading from here does not move your saved position |
| See the whole production at once | **Lifecycle** |
| See where a control is | **Show me** — outlines the real control on screen with *what / why / next*; Escape or *Exit highlight* closes it |
| Go to the module | **Open <module>** — switches the main screen, like the sidebar. Save any open edit first. |

Opening and closing the tutorial never changes the screen you are on, so it never loses unsaved work. Each lesson can be
marked complete; **Restart the tutorial** goes back to lesson 0 and **Reset progress…** clears completion and position
(after confirmation). Progress is kept in the app's local storage on this computer, separate from your projects: no
project, database or file is changed by the tutorial. Everything works offline.

## The example project: "The Lighthouse at Dawn"

All lessons follow one fictional film so each module builds on the previous one:

- **Workflow:** Creative Storytelling (narrated short story over illustrated or animated scenes)
- **Concept:** a short cinematic film about a person rediscovering hope after a difficult period in life
- **Story:** Mira, a painter who stopped painting after a hard year, climbs the coastal path one last time before moving
  away and watches the sunrise she used to paint.
- **Brief:** Short story · Adults · Cinematic realism · 3 minutes · 16:9 · English

**Practice mode.** The tutorial never creates or changes a project by itself. If you want to follow along, create the
project yourself (*Workflow Library → Creative Storytelling → Start project*, title "The Lighthouse at Dawn"). It is an ordinary
project: the tutorial's home page then offers to open it, and you can remove it from the active lists at any time with
*Production → Archive* (read-only, nothing deleted, can be restored).

## One engine, eight workflows

AI Filmmaking, Corporate Films, Creative Storytelling, Documentaries, Education & Training, Industrial Safety LFI,
Marketing & Promotional and Product Explainer all use the same studios. A workflow decides the brief's questions, the
stages and approval gates, the rules the AI follows and defaults such as subtitles and frame format. Lesson 2 compares
them; once you know the studios with one workflow, you can produce with any of them.

## What 1.0.0 does not do (so the tutorial does not claim it)

- The header's search and bell icons are placeholders; use the tutorial's search, and each studio's own status messages.
- On the Dashboard only *Total projects* is counted; the other three tiles show 00.
- Final render settings live in *Editing Studio → Final film*; *Production* shows renders and exports packages.
- Voice Studio: English and Hindi are supported; Gujarati is experimental. Cloning always needs recorded consent.
- Images, video and Voice Studio generation need an NVIDIA GPU (GPU Production Mode).
