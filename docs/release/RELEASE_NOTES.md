# CineForge AI Studio — Release notes

## 0.20.0 — Voice Studio (release candidate, not yet production-ready)
A shared capability for every workflow: speech in the voice of an **authorised** speaker. Details:
`docs/voice-studio/`.
- **Voice profiles with recorded consent.** One profile per speaker (you, or a person who authorised you). Nothing is
  cloned or generated until the speaker's consent is recorded (statement, scope: cloning/generation, languages,
  uses); uploading audio is never treated as permission. Revoking blocks the voice at once. Every consent, block,
  generation, export and deletion goes to an audit trail (no audio, no text). Versions, compare, export to a folder
  you choose, restore as a new profile, delete after typing the name.
- **Quick Voice Clone** and **Guided Voice Trainer** (microphone choice, level meter, waveform, pause/resume,
  re-record, 14 categories of original EN/HI/GU and mixed-language prompts, coverage). Recordings are checked
  (duration, sample rate, speech, clipping, noise, level) with individual indicators, no invented score; originals are
  kept unchanged and hashed. "Cloning" is reference conditioning: **no model is trained**.
- **Text-to-Voice**: languages offered only where CineForge's own benchmark passed — English and Hindi *supported*,
  Gujarati *experimental*; long scripts split at sentence/paragraph ends, generated in order and stitched; cancel,
  retry, regenerate one segment (old takes kept), pronunciation corrections, WAV/MP3 export (loudness, sample rate,
  channels) to a folder you choose, save to a project.
- **Audio Library**: search, filter, sort, rename, export, delete; items made with an older voice are flagged.
- **Projects**: speakers in Audio Studio can use the speech model `voice-studio`; takes record the voice version and
  show *possibly outdated voice* when the profile changes (never regenerated automatically). Saved audio is an
  ordinary project audio asset (Audio Studio, Editing Studio mix).
- **Engine**: Maya 2 Native (Apache-2.0) in an isolated local runtime (`scripts/windows/voice/install-voice-runtime.ps1`,
  ~35 GB on a data drive, pinned and checksum-verified). Qwen3-TTS was evaluated and is not routed; Indic Parler-TTS
  was not installed (gated, no voice cloning). See MODEL_EVALUATION.md.
- **GPU coordinator**: a third owner, *voice*. Ollama, ComfyUI and the voice engine never hold the GPU together; the
  voice engine is stopped (memory measured) when another engine needs the GPU, and after 10 idle minutes. Measured
  handovers voice ↔ Ollama and voice ↔ ComfyUI on the RTX 3060.
- **Backups** include the voice data folder, also when it is on another drive. Database revision **0014** (additive,
  seven new tables). The speech provider list gains `voice_studio` (unedited `ai_providers.json` files are updated).

Release hardening (acceptance record: docs/voice-studio/ACCEPTANCE_REPORT.md, "0.20.0 release hardening"):
- Measured end to end on the workstation: studio voices → Audio Studio → Editing timeline → rendered film; studio
  backup → restore into an isolated environment (hashes, consents, usable profile); GPU handover Maya → ComfyUI (real
  SDXL image) → Maya and Maya ↔ Ollama with VRAM measured at each step; Voice Studio inside the packaged backend and
  the unpacked portable build (runtime folder, model discovery, relocation, stop/restart).
- Fixed: languages were offered for generation when no engine was installed; the portable zip step of the desktop
  build failed on Windows PowerShell 5.1; the guided trainer recorder now explains refused/missing/busy microphones,
  refreshes on device changes and keeps a take when its upload fails; trainer button to prepare a reference.
- Human acceptance package for listeners (samples, texts, settings, feedback form). Generated speech is never marked
  human-approved by CineForge.
- Dev-only npm advisory (cross-spawn, build tooling; production dependencies: 0 vulnerabilities) left unchanged.

Not tested in 0.20.0: real microphone recording on the workstation, human listening (EN/HI/GU), running the NSIS
installer over an existing installation, a clean standard-user machine.

Known limitations: human listening validation is pending (owner); no recording of a real person has been used yet;
Gujarati stays experimental until a Gujarati-speaking listener validates it; for an installed (non-portable) app the voice data folder defaults to the app data folder on C: (movable in Model & Runtime); no CPU mode for Maya (Qwen English on the CPU
is ~7× slower than real time); speed/emotion controls are unavailable with this engine; the runtime is installed by
script, not from inside the app; the desktop build needs the runtime folder set in Voice Studio → Model & Runtime.

## 0.19.0 — Review that sees what the viewer sees (Phase 11.8)
Patterns from the open-source awesome-llm-apps collection (Apache-2.0), rebuilt on CineForge's own local engines;
no code or dependency was taken from it.
- **Contact sheet** (Final film): one frame per second of the rendered film, with the moments worth a look marked:
  frozen picture, a clip that ended and holds, a still in an animated film, a line spoken over a still, clips the
  automatic checks flagged or disagreed on, film-review findings. Approving a final film now needs you to confirm you
  looked through it. The acceptance runner puts the contact sheet in its report and fails an animated film that
  freezes or holds.
- **Clip check, one frame per second**: clips are sampled every second instead of at start, middle and end.
- **Second, independent reviewer (optional)**: with a local image encoder installed (DINOv2-small, Apache-2.0, CPU;
  `install-image-encoder.ps1`), frames are also compared as numbers. The frame that changed most is the one the
  vision model looks at. When the two reviewers disagree the clip or frame is marked *contested*: a clip is not
  rejected, but you must confirm before approving it. Without the encoder everything works as before.
- **Quality checks on what the AI wrote** (`/api/projects/{id}/quality-checks`, acceptance scenarios): every
  character has presentation and age; every shot describes a picture (B-31: "screen fades to black" is now a
  storyboard warning); every spoken line can be shown on a shot of its speaker.
- **Overnight prompt tuning** (`tune-prompts.ps1`): replays past storyboard or identity requests from your database,
  scores them with those checks, and tries one new rule at a time, keeping only rules that raise the score. It only
  writes a proposal; rules you accept go into `config/prompt_rules.json` and are added to the prompts.
- **Document search** (Documents panel): keyword search (SQLite FTS5) across a project's documents, plus search by
  meaning when the optional local embedding model is pulled (`ollama pull nomic-embed-text`, Apache-2.0, CPU only),
  combined so passages found both ways come first. Optional re-ranking by the local text model. Every result names
  its document and page. Older documents are indexed on first search. Database revision 0013 (additive).

## 0.18.2 — from the Phase 11 stage-1 test (one character, 26 shots, project #24)
- The face reference now starts at 30 % of the image steps (weight 0.85): measured on four shots, the shot's own
  description sets the composition (hands, a shell, a small figure on a long pier) while the character keeps her
  face and clothes. Before, every shot copied the portrait's pose, facing the camera.
- A storyboard shot that mentions a person who is not one of its characters (e.g. "the young girl") is a blocking
  error: make them a character with a portrait, or remove them. The screenplay had added a girl nobody planned,
  and she was drawn as a second copy of the old woman.
- "The fisherwoman's hands" now counts as the character "Old fisherwoman" (last word of the name), so her hands
  are drawn in her own clothes.

## 0.18.1
- The length limits the app checks (character roles, titles, descriptions...) are now given to the text model when it
  writes concepts, production plans, identities and screenplays, so its answer cannot exceed them. Found in the
  Phase 11 stage-1 run (project #23): one over-long character role failed the whole production plan.

## 0.18.0 — Characters, voices and dialogue (Phase 11 rework after the owner's review of project #22)
Fixes the causes, not the symptoms, of a film where the keeper changed face and gender between shots, spoke with a
man's voice, and two thirds of the picture stood still. Films planned before this version are unchanged.
- **Characters**: each character records man / woman / boy / girl and age, and must have an approved reference
  portrait (waist-up, generated candidates you pick from, or an upload) before any of their shots can be drawn.
  Every shot is drawn from it with IP-Adapter Plus Face (Apache-2.0, 0.8 GB, `download-face-adapter.ps1`); in shots
  with two or more people each face is confined to that person's side of the frame, and the prompt says who stands
  where.
- **Voices**: each voice is linked to its character and matched to them (a woman gets a female voice), never handed
  out in turn. Language, accent and speaking style are stored and editable; a voice you choose is kept and any
  mismatch is shown. Each recorded line's pitch is measured, so a male-sounding take on a woman is flagged.
- **Dialogue coverage** (Video Studio): every line is mapped to a shot that shows its speaker (close and alone
  preferred), or is voice-over (narration, V.O./O.S., or your choice). The report lists each line's speaker, voice,
  shot and lip-sync status; an animated film cannot be rendered or approved while a line is uncovered, a lip-sync
  clip is missing, failed or waiting for review. "Lip-sync every line" makes one clip per speaking shot with all
  its lines.
- **Animation**: movement clips are as long as the shot allows (up to 5 s, at most 1.25x stretch; the shot is
  shortened rather than frozen), lip-sync shots are as long as their lines, stills get a gentle push-in, text cards
  are intentional holds. The final QA reports animated / camera-motion / held / frozen seconds and fails an
  animated film on any unexplained frozen stretch over 1 s (a freeze running to the very end was missed before).
- **Review**: every clip is checked automatically (start, middle and end frames by the local vision model): a clip
  where someone new appears or a face changes is rejected with the reason; nothing is ever approved
  automatically, and a flagged clip can only be approved by someone confirming they watched it. After the final
  render the film itself is checked at every lip-synced line (someone visibly speaking, the right man/woman, a
  voice that fits); findings must be acknowledged to approve the film.

## 0.17.3 — Lip-sync shots fit their line
- A shot that plays an approved lip-sync clip is made long enough for the whole clip (plus the line's lead-in and
  the transition) when the timeline is generated. Found in the Phase 11.7 run (project #21): a 2.3 s line on a
  2.0 s shot, so the speaker would have been cut off mid-line.

## 0.17.2 — Lip sync in step with the voice
- The audio mix starts a line that has an approved lip-sync clip when that clip's shot appears, so the voice and
  the moving lips play together. Before, the line kept its usual place (start of the scene) and the lips could move
  seconds later, silently; the render QA cannot see this. Found in the Phase 11.7 run (project #20: 3.5 s apart).
- The mix check warns when a lip-synced line and its shot are out of step (e.g. after the timeline was edited).

## 0.17.1 — Animated video fixes (found in the Phase 11.7 installed run)
- Video Studio now knows who is on screen in each shot (the cast is read from the shot's character references),
  so dialogue lines can be lip-synced onto the speaker's shot. In 0.17.0 every shot showed no characters.
- "Bring stages up to date" completes the optional Video generation stage when animated clips are approved, and
  only skips it when none are (it said "no engine for it yet").
- Acceptance runner: lip sync goes onto the speaker's best shot (alone, close-up first).

## 0.17.0 — Animated video (Phase 11)
- New **Video Studio**: turns approved storyboard frames into short moving clips with the local Wan2.2 TI2V-5B
  model (motion description written from the shot's camera move, editable), and makes lip-sync clips for dialogue
  shots from an approved narration take with Wan2.2 S2V-14B. Clips go through the same approve/reject review.
  Requires GPU mode, ComfyUI and the video models (`scripts/windows/download-video-models.ps1`, about 33 GB on G:).
- Timeline and render: an approved clip replaces the still frame for its shot (stretched up to 1.25× or held on
  its last frame to fill the shot); lip-sync clips start in step with their line in the approved mix. Every other
  shot keeps the still frame with camera motion. The Editing Studio shows an *Animated clip* switch per shot.
- Video generation runs alone on the GPU (never with the text engine) and is refused in Standard Mode.
- Environment check lists "Animated video (movement, lip sync)".

## 0.16.4 — Release candidate 5
- Industrial Safety LFI: the production plan derived from the learning narrative now casts the anonymous
  "Operator" when the story shows what people did (the evidence category was looked up on a field that does not
  exist, so the plan never had a character and storyboards showing a worker were blocked).
- Studio backups are written under a temporary name and appear in the list only when complete; verifying a
  backup that was still being written answered "Backup not found".
- Acceptance runner: when the app blocks a storyboard, it acts as a reviewer would (locks an anonymous look for a
  role character, sends a scene with a blocking shot back for revision) and records each action.

## 0.16.3 — Release candidate 4
- Industrial Safety LFI: an incident record built from a consistent report (the discrepancy analysis finds
  nothing) can now be approved. The check looked for saved discrepancies instead of whether the analysis ran.
- Industrial Safety LFI: the Screenplay and later stages now accept the production plan derived from the
  approved learning narrative (they asked for an AI Director concept, which this workflow does not use), so LFI
  projects can reach 100%.
- Acceptance runner: Industrial Safety LFI scenario (fictional report INC-2026-117) from upload to final film.

## 0.16.2 — Release candidate 3
- Installed app: audio mixes and final films longer than a few seconds no longer hang. FFmpeg (and PowerShell,
  Piper) inherited the desktop shell's control pipe and blocked on it; they now get the null device and only the
  service keeps the pipe. Found in the Phase 10 end-to-end runs.
- The local service keeps idle connections open for 60 s (was 5 s), so a client polling every 5 s is never
  disconnected mid-request; the acceptance runner also retries a read once if the connection drops.

## 0.16.1 — Release candidate 2
- Windows speech (SAPI) uses PowerShell at its fixed system location, so narration works on computers with a
  trimmed PATH, and a powershell.exe placed elsewhere on PATH is never used.

## 0.16.0 — Release candidate 1 (Windows desktop)

First installable Windows desktop release of CineForge AI Studio, a local-first AI filmmaking and video production
studio with eight workflows over shared engines.

### Highlights
- **Desktop app:** a per-user installer (no administrator rights) and a portable zip. No Python, Node.js or
  development tools needed.
- **Local service:** starts with the window and stops when it closes. Loopback only, one copy per data folder, safe
  shutdown.
- **Safe upgrades:** the database is backed up and verified before every schema change, with automatic rollback and
  recovery from interrupted upgrades. Unedited settings are refreshed; edited ones are kept.
- **Storage:** one data folder, relocatable to any drive with verified copying (the old folder is kept). The storage
  report warns about the system drive and low space.
- **Standard and GPU Production modes:** automatic detection, with a feature list that says what needs which runtime.
- **Privacy:** no telemetry, no update checks, bundled fonts, an offline mode, a list of every connection, and a strict
  content security policy.
- **Settings:** new Operating mode, Storage locations, Network and privacy, and Renderer (FFmpeg) panels.

### Changes since the 0.14 development builds
- 0.15.0: desktop runtime, Tauri shell, packaging, notices
- 0.15.1: fixes from the first installed-app test: helper text case, desktop restore command, developer wording,
  sticky sidebar, duplicate pipeline conditions
- 0.15.2: unedited default settings are refreshed on upgrade
- 0.16.0: release documents bundled with the app

### Verified on Windows 11 (development workstation)
Install, launch, Settings, project creation, backup and verify, single instance, clean shutdown, uninstall keeps
data, reinstall, in-place upgrade, and the portable copy. See `docs/PHASE_9_TEST_REPORT.md`.

## Known limitations
- **Not code-signed** (no signing certificate). On computers that download the installer, Windows SmartScreen shows
  "Windows protected your PC": choose *More info → Run anyway* after checking the SHA-256. Corporate application
  control may block it until IT allows it by hash.
- **Clean-machine test pending:** so far tested only on the development workstation. Windows Sandbox needs
  administrator rights to enable, which are not available, so the test waits for a separate computer with a
  standard user account.
- **FFmpeg, Ollama, ComfyUI and models are not bundled** and must be installed separately (FFmpeg is required for
  rendering).
- **Image generation** needs an NVIDIA GPU (about 8 GB of VRAM or more) and ComfyUI. **Video generation** is not
  available yet; the stage is skipped.
- **Single user per data folder.** There is no multi-user review or sign-off yet (LFI sign-off by named reviewers is
  in the backlog).
- **Loopback access:** other programs of the same user on the same computer can reach the local service port.
- **Restore** is a command-line step (`cineforge-backend restore`). There is no button in the app yet.
- **Studio backup file names** use UTC time; the list in Settings shows local time.
- **Windows 10** is untested.
- **CineForge is proprietary** (no open-source licence). Third-party notices are included.
