# Troubleshooting while producing a film (CineForge AI Studio 1.0.0)

Most "unavailable" messages mean an earlier step is not approved yet, or an engine is not running. The studio shows the
reason in words; this table explains what each one needs. For start-up, database, installer and storage problems see
[../release/TROUBLESHOOTING.md](../release/TROUBLESHOOTING.md). For voices see
[../voice-studio/TROUBLESHOOTING.md](../voice-studio/TROUBLESHOOTING.md).

First stop for any engine problem: **Settings → Diagnostics** (engines, GPU, disk, recent failures) and
**Settings → Operating mode** (what each feature needs).

## "Why can't I…?"

| Message or symptom | Why | What to do | Tutorial |
|---|---|---|---|
| A Pipeline stage has no *Start* button | Earlier stages are not finished (approved, completed or skipped) | Finish the earlier stages in order | 3.2 |
| AI Director: "Complete the brief and approve the Creative brief stage first" | The brief is not approved | Creative brief tab → *Save new version*; Pipeline → *Submit for review* → *Approve* | 3.3 |
| AI Director buttons are locked | The story stage is in review or approved | Reopen the stage in the Pipeline to change direction | 4.6 |
| Concept cannot be selected or edited (stale) | The brief changed after the concepts were made | *Generate new concepts* | 4.5 |
| "Accept or reject the pending AI revision of this concept first" | An *Improve with AI* proposal is waiting | Open *Review* on the card; accept or reject it | 4.4 |
| "… changed since you opened it" when saving an edit | The concept got a newer version meanwhile (another save, an accepted revision, a regeneration) | Copy your text, reopen *Edit* and apply it again — nothing was overwritten | 4.3 |
| Card says "Approved: vN. The current vM is newer and not approved" | You edited the concept after approving it | Production keeps using vN; approve vM if you want the change, then generate a new plan | 4.5 |
| Plan shows "Not for the approved concept version" | The plan was made from another version | *Generate plan* again for the approved version | 4.6 |
| Screenplay Studio cannot write | No approved production plan | AI Director → *Approve plan* | 4.6 |
| Storyboards: shot planning disabled | Screenplay not approved, or identities not proposed/locked | Approve the screenplay; lock every identity | 6.1–6.3 |
| Image Studio: "Approve a storyboard in Storyboard Studio first" | No approved storyboard | Storyboards → *Approve storyboard* | 6.4 |
| Image Studio: "ComfyUI: Starting" | CineForge is starting ComfyUI (can take a few minutes the first time) | Wait; other studios keep working | 7.1 |
| Image Studio: "ComfyUI: Failed" | ComfyUI folder or Python not found, port taken, or it crashed | Read the reason and log lines shown; fix in *Settings → Image engine (ComfyUI)*; *Try again* | 7.1, 14.4 |
| GPU "recovery required" | An engine did not release GPU memory | Close the other engine, then *Settings → GPU → Recover GPU* | 7.1, 14.1 |
| Image or video jobs fail with out-of-memory | Another engine holds the GPU | Wait for it, or *Unload* in Settings → GPU | 7.3 |
| Video Studio: "Animated video is not available: …" | Standard Mode, ComfyUI offline or a video model missing | Follow the reason shown; video is optional — skip the stage | 8.1 |
| Lip sync unavailable | No approved speech take for the line | Audio Studio → generate and approve the take | 8.3 |
| Video clip rejected automatically | The clip check saw an extra person or a changing face | Watch it; approve anyway if the check was wrong, or animate again | 8.4 |
| Audio Studio: "Create an edit timeline in Editing Studio first" | The mix is built on the timeline | Editing Studio → *Generate timeline from storyboard* | 9.4 |
| *Approve mix* disabled | The mix has not been rendered | *Render mix*, listen, then approve | 9.4 |
| Take marked "possibly outdated voice" | The Voice Studio profile changed after the take | Make a *New take* if you want the new voice | 9.2 |
| Voice Studio refuses to prepare or generate | No active consent for the speaker, or the runtime is not installed | *Record consent*; see Model & Runtime | 10.2, 10.4 |
| Gujarati voice sounds wrong | Gujarati is experimental in 1.0.0 | Listen to every result; use English or Hindi for production | 10.4 |
| Editing Studio: "FFmpeg unavailable" | FFmpeg is not installed or not found | *Settings → Renderer (FFmpeg)* | 14.4 |
| *Render final film* disabled | Timeline or mix not approved | Approve both | 11.3–11.4 |
| Final film approval blocked | Production QA found a critical problem | Read the QA report and contact sheet; fix and render again | 11.5 |
| *Approve Final Film* disabled: "Still needed: Full-film review" | The complete film has not been watched in the player and confirmed | Play the film to the end (at least 95 % must actually play), tick the statement, *Confirm full-film review* | 11.5 |
| "Spoken-line check did not finish" | The frame check at every spoken line was interrupted (app closed) or failed | *Run the check again*, or watch every spoken line yourself and acknowledge it when approving | 11.5 |
| Stage 11: "no final film approved after watching it" | The newest final render is not approved | Review and approve it in Editing Studio → Final film, then *Complete Render & export stage* | 11.5 |
| "Approval invalidated because a newer render exists" | A render was made after the approval | Review and approve the newest render; the old approval stays in the history | 11.5 |
| Dashboard tiles show 00 | Only *Total projects* is counted in 1.0.0 | Use Production for per-project counts | 1.2 |
| The bell and search icons do nothing | Placeholders in 1.0.0 | Use the tutorial's search and each studio's own status | 1.4 |
| Progress bar did not move after generating | Progress counts finished stages | Approve the work, then complete/approve the stage (or *Bring stages up to date*) | 1.3, 13.1 |

## Where things are

| Looking for | Where |
|---|---|
| Your generated files | The storage root shown in *Settings → Storage locations*; each file's path in Asset Library → details |
| The finished MP4 | Editing Studio → Final film → *Download MP4* |
| A copy of the whole project | Production → *Export package* (or *Manifest only*) |
| Backups | *Settings → Backups* → *Back up now* / *Verify*; copy them to another drive |
| Logs | `data\logs\` in the storage root (ComfyUI's log is `comfyui.log`) |

## The tutorial itself

| Symptom | What to do |
|---|---|
| "Show me" says the control is not on screen | The control is in another module or appears only after a project is chosen. Use *Open <module>*, choose the project, then *Show me* again. |
| Tutorial progress was lost | Progress is stored in the app's local storage on this computer. It is not part of backups, and clearing app data or using another computer starts afresh. Projects are never affected. |
| I want to start over | Tutorial → Home → *Restart the tutorial* (keeps completion marks) or *Reset progress…* (clears them) |
