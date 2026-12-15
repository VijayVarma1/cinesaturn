# Diagrams (Mermaid sources)

<!-- Generated from frontend/src/tutorial/content.json by scripts/release/export_tutorial_docs.py. Do not edit by hand. -->

Each file is the source of a diagram shown in the in-app tutorial and in the documentation. Render with any Mermaid 11 viewer (GitHub renders them inline in the Markdown documents).

| File | Diagram | What it shows |
|---|---|---|
| [lifecycle.mmd](lifecycle.mmd) | The complete production lifecycle | The stages of a standard workflow (11 stages). Shields mark the Pipeline approval gates; the studios add their own approvals of the work itself. Video generation is the only optional stage. |
| [workflow_to_film.mmd](workflow_to_film.mmd) | From the Workflow Library to the final film | Which module you use for each part of the journey. Dashboard and Settings support the whole journey; Asset Library and Production give the overview. |
| [director.mmd](director.mmd) | AI Director: from brief to approved plan | Concepts are versioned. Only one exact approved version reaches the production plan; a plan made from any other version cannot be approved. |
| [screenplay_storyboard.mmd](screenplay_storyboard.mmd) | Screenplay to storyboard | Each approved screenplay scene becomes planned shots; each shot gets one approved frame and, optionally, one clip. |
| [consistency.mmd](consistency.mmd) | Keeping characters and locations consistent | Locked identities and their approved reference images are applied to every shot that shows them. The consistency check is advisory; a person decides. |
| [multimodel.mmd](multimodel.mmd) | Multi-model image generation | Each shot uses its own saved model and quality profile, or the studio default. Every model brings its own validated settings; every image records exactly which model made it. |
| [discovery.mmd](discovery.mmd) | Automatic model discovery and validation | Discovery finds files that are already in ComfyUI's checkpoint folders; Cinesaturn never downloads models. A model becomes selectable only after a real test generation passes. |
| [regeneration.mmd](regeneration.mmd) | Regeneration and model switching | A regeneration always creates a new version with a new seed. The reviewer's reason decides which settings change; switching model loads the new model's own settings. |
| [image_approval.mmd](image_approval.mmd) | Image quality and approval lifecycle | States as Image Studio shows them. A failed technical check blocks approval; reference problems must be acknowledged by the person approving; approval binds to the exact file. |
| [comfyui.mmd](comfyui.mmd) | ComfyUI startup and shutdown | Cinesaturn reuses a ComfyUI that is already running (and leaves it running); it only stops a ComfyUI it started itself. |
| [gpu.mmd](gpu.mmd) | GPU orchestration and runtime handover | One GPU owner at a time. Every handover releases the previous owner and measures that the memory came back. |
| [voice.mmd](voice.mmd) | Voice Studio workflow | Consent comes first. Without an active consent covering the action and language, preparing a reference and generating are refused. |
| [video.mmd](video.mmd) | Video-generation workflow | Video is optional. Shots without an approved clip stay stills with camera motion in the edit. |
| [editing.mmd](editing.mmd) | Editing and rendering workflow | The edit uses only approved, unchanged files. Encoding runs on the CPU (libx264 by default), so the GPU stays free. |
| [final_film.mmd](final_film.mmd) | Final-film review and approval | Three separate reviews, none counts for another. Approval binds to the exact render file; a newer render supersedes it. |
| [backup.mmd](backup.mmd) | Backup and restore | Backups are verified zips; a restore keeps what it replaces. Database upgrades are always preceded by an automatic verified backup. |
| [architecture.mmd](architecture.mmd) | System architecture | Components of the desktop application and the local runtimes it calls. All connections are on this computer. |
| [image_sequence.mmd](image_sequence.mmd) | Generating one shot image (sequence) | What happens between clicking Generate and approving the image. |
| [startup.mmd](startup.mmd) | Application startup and shutdown | The desktop shell owns the backend process; the backend owns only the ComfyUI it started. |
| [workflow_engine.mmd](workflow_engine.mmd) | Shared workflow architecture | Every workflow is a JSON definition interpreted by the same stage engine; domain modules are attached by named hooks. |
| [toolbar.mmd](toolbar.mmd) | The Cinesaturn window | The left sidebar holds the studios in production order; the top toolbar holds the Theme & Colour Palette Studio and the Tutorial, which open beside your work without leaving it. |
| [voice_engines.mmd](voice_engines.mmd) | Which speech engine? | Piper and Windows SAPI are conventional text-to-speech with ready-made voices. Only Maya 2 Native, in a consent-gated Voice Studio profile, speaks in a particular person's voice. |
| [piper.mmd](piper.mmd) | Piper: installation and voices | Downloads happen only when you press Install or Refresh. Every file is checked before use; a voice becomes selectable only after a real test phrase. |
| [piper_speech.mmd](piper_speech.mmd) | Speech with Piper into the film | Piper runs on the CPU in its own process, never on the GPU. The result follows the same path as every other take. |
| [theme_flow.mmd](theme_flow.mmd) | Choosing a theme | Preview changes the whole application immediately; nothing is saved until you press Apply. Cancel preview returns to the active theme. |
| [theme_tokens.mmd](theme_tokens.mmd) | How themes colour the application | Every colour in the interface is a named token. A theme is one value per token; the default theme leaves the original Cinesaturn Violet colours in place. |
| [custom_theme.mmd](custom_theme.mmd) | Custom theme lifecycle | Custom themes start from any theme. Contrast problems are reported with a suggested colour; the theme is never changed for you. |
| [poster_pipeline.mmd](poster_pipeline.mmd) | Poster & Banner Studio pipeline | Artwork comes from the Image Studio engine without text; words are drawn by Cinesaturn from bundled fonts. The editor preview and every export use the same SVG. |
| [glass_layers.mmd](glass_layers.mmd) | Theme, appearance and glass tokens | The theme gives the colours; the appearance turns surfaces into glass with a contrast guard. |
| [about_viewer.mmd](about_viewer.mmd) | About menu and document viewer | Three entries, one document window, links stay inside the viewer. |
| [storage_layout.mmd](storage_layout.mmd) | Storage locations | What Cinesaturn keeps in its storage root, and what lives outside it. |
| [storage_setup.mmd](storage_setup.mmd) | Storage recommendations | Existing installations are kept; a move is a separate, verified step with a rollback. |
| [components.mmd](components.mmd) | Components and what they enable | The installer is only the application; each component adds features. |
