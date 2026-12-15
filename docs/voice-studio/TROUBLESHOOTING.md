# Voice Studio — troubleshooting

| Symptom | Cause / fix |
|---|---|
| "The voice runtime is not installed" | Run `scripts\windows\voice\install-voice-runtime.ps1`; in the desktop app set the Runtime folder (Model & Runtime). |
| A language is missing from the list | Only languages that passed Cinesaturn's tests are offered (MODEL_EVALUATION.md). It is not a setting. |
| "No active consent" / 403 | Record the speaker's consent in Voice Profiles (and include the language). Revoked or expired consent blocks the voice. |
| Recording rejected | See VOICE_TRAINER_GUIDE.md: silence, clipping, noise, too short or low sample rate. The original is kept. |
| "No recording is suitable as a reference" | A reference needs 3–15 s of clear speech after trimming, its exact transcript, and must pass the checks. |
| Generation waits, then "Not enough free VRAM" | Another program holds the GPU. Close it, then Settings → GPU → Recover. Voice uses the GPU coordinator like Ollama and ComfyUI. |
| GPU state "recovery required" | Two engines held memory at once. Use Recover; the voice engine is stopped and memory is measured. |
| Generated speech cut short / very slow | The segment is flagged (characters per second). Regenerate that segment or edit its text. |
| Identity drifts in another language | Cross-language generation without a reference in that language. Record a reference in the target language. |
| CPU mode refused | Maya 2 Native is CUDA-only. No CPU fallback is offered for it (see MODEL_EVALUATION). |
| Worker log | `<voice data folder>\Temporary\worker_<engine>.log` (no audio or text is logged). |
| FFmpeg missing | Settings → Renderer: set the FFmpeg path. Voice Studio uses it to decode and export audio. |
| "Microphone access was refused" | Windows Settings → Privacy & security → Microphone: allow microphone access and desktop apps, then press Record again. |
| "No microphone was found" | Connect a microphone; the list refreshes when a device is plugged in. |
| "The microphone is in use by another program" | Close the other recording/call program and try again. |
| "Upload failed — the take is kept here; try again" | The take stays in the recorder; fix the cause (e.g. backend restarting) and press Use this take again. |
| Model & Runtime shows "engine not installed" next to a language | The language is validated but its engine is not installed or the runtime folder is not set; nothing is offered for generation until it is. |
