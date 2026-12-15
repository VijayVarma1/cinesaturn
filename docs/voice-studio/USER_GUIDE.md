# Voice Studio — user guide

Open **Voice Studio** in the left navigation. Six screens:

## 1. Voice Profiles
One profile per speaker (you, or a person who authorised you). Create it with a profile name, the speaker's name and
the main language. Then:
1. **Record the consent** (required). See PRIVACY_AND_CONSENT.md. Without it the profile cannot be cloned or used.
2. **Add recordings**: upload a file (WAV, MP3, FLAC, OGG, M4A, WebM) or record with the microphone; give the language
   and the *exact* transcript. Each recording is checked (duration, level, clipping, silence, noise, speech). The
   original file is stored unchanged and hashed.
3. **Prepare a reference** per language (3–15 s of clean speech with its transcript). This is what the engine listens
   to; nothing is trained.
4. The profile is **ready** when it has an active consent and at least one reference.
Also here: edit, versions (every change of recordings/references creates a new version), export as a package to a
folder you choose, restore a package (as a new profile), delete (type the name to confirm).

## 2. Quick Voice Clone
Guided path for one clip: profile → consent → upload or record → checks → prepare reference → generate a short
preview → saved.

## 3. Guided Voice Trainer
Choose profile and language, pick the microphone, read each prompt (14 categories, EN/HI/GU and mixed-language
lines), pause/resume/stop, play back, re-record, then *Use this take*. Progress shows prompts recorded, seconds and
missing categories. Correct the transcript of a take before using it if the reading differed from the prompt. When
you have enough takes, press **Prepare <language> reference from these recordings**: the best checked take becomes the
reference used for generation. If an upload fails the take stays in the recorder so you can try again. Microphone
problems (access refused, no device, device busy) are explained on screen — see TROUBLESHOOTING.md. See
VOICE_TRAINER_GUIDE.md.

## Listening acceptance
Cinesaturn never approves a voice by itself. Before using studio voices for real productions, a listener (for
Gujarati, a Gujarati speaker) should go through a human acceptance package (built with `backend/tools/voice_listening_pack.py`: README.md, samples, FEEDBACK.csv) and
record their decision in LANGUAGE_DECISIONS.md.

## 4. Text-to-Voice
Choose a ready voice and a language. Only languages that passed Cinesaturn's tests *and* are inside the speaker's
consent are listed, each with its status (supported / experimental). Type or paste the script (up to 20,000
characters; counts and segment preview shown), optionally add pronunciation corrections ("SOP" → "S O P"), then
**Generate**. Long scripts are split into sentences, generated in order, and stitched with short pauses (longer at
paragraph ends). You can cancel (stops after the current segment), retry failed segments, play each segment, edit and
**regenerate one segment** (a new take; the old one is kept), export WAV or MP3 to a folder you choose, and **save to a
project** (it appears in that project's Audio Studio list and can be placed on the narration track in Editing).
Delivery controls are shown only where the engine supports them; speed and emotion are *unavailable* with the current
engine — the style follows the reference recording.

If the voice has no reference in the chosen language, generation is allowed but marked *cross-language*: the voice
identity may drift. Record a reference in that language for best results.

## 5. Audio Library
Every generated item: search title/text, filter by voice and language, sort, play, rename, export WAV/MP3, delete
(confirm). Items made with an older version of a voice are marked *possibly outdated*; nothing is regenerated
automatically.

## 6. Model & Runtime
Installed engines, model revisions and licences, the measured language table, the engine process (with **Stop and
free the GPU**), the voice data folder and the runtime folder.

## Using studio voices in a workflow
In **Audio Studio**, a speaker (narrator or character) can use the speech model **voice-studio**; the voice list then
shows ready, consented profiles. Lines are spoken in that voice (language from the text's script, else the profile's
main language). Each take records the voice version; if the profile changes later, the take shows *possibly outdated
voice* — regenerate it yourself when you want the new voice. This works the same in all eight workflows.

## GPU
Voice generation uses the GPU through Cinesaturn's GPU coordinator: Ollama, ComfyUI and the voice engine never hold the
GPU at the same time. The voice engine is stopped automatically when another engine needs the GPU, or after 10 idle
minutes.
