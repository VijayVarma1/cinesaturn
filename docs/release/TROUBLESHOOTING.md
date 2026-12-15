# Troubleshooting

Start with *Settings → Diagnostics*: it lists engines, GPU, disk space and recent failures. The log is in
`data\logs\cineforge.log` in your storage folder (*Settings → Storage locations* shows where that is).

| Symptom | Cause | What to do |
|---|---|---|
| "Cinesaturn could not start its local service" page | The service could not start. The page shows the reason. | Close the window and start Cinesaturn again. If it says *already running*, use the open window. Check the log. |
| …"No free local port in 38100-38149" | Other programs use all 50 ports | Close them, or set another `port` in `settings.json` |
| …"Not enough free disk space to upgrade the database safely" | An upgrade needs room for a verified backup | Free space or relocate your data, then start again. Nothing was changed. |
| …"Database upgrade … failed and the previous database was restored" | An upgrade did not validate | Your data is as it was before. Send the log and the report in `backups\upgrade_reports\`. |
| Starting a second copy only brings the window to the front | Single instance, by design | Use the open window |
| Rendering, QA or export says FFmpeg was not found | FFmpeg is not bundled | Install the approved FFmpeg; set its path in *Settings → Renderer (FFmpeg)* |
| AI Director, screenplay or storyboard buttons fail | Ollama is not running, or the model is missing | Start Ollama. Check that `qwen3:14b` is installed (`ollama list`). |
| Image generation unavailable | Standard Mode, or ComfyUI offline / failed | Image Studio and *Settings → Image engine* show the ComfyUI state and the reason (with the last log lines); *Try again* restarts it. See COMFYUI_LIFECYCLE.md. *Settings → Operating mode* shows the mode. |
| GPU shows "recovery required" | A model did not release GPU memory | *Settings → GPU → Recover* after closing the other engine |
| "Media is on the system drive" warning | Default data folder on C: | Relocate: see INSTALLATION_AND_DEPLOYMENT.md section 4 |
| Windows SmartScreen or application control blocks the installer | The program is not code-signed yet | Ask IT to allow it by hash (`SHA256SUMS.txt`) or sign it |
| Piper shown offline | Optional; no voices installed | Ignore, or place piper.exe and voices and set `piper_path` in `config\audio.json` |
