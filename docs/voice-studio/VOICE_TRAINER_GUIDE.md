# Voice Studio — recording guide (Guided Voice Trainer)

The trainer helps you record clean, transcribed clips of one speaker in English, Hindi and Gujarati across 14
categories (warm-up, everyday, numbers, questions, narration, instructions, safety, corporate, warm, serious,
energetic, dialogue, names and terms, mixed-language). Good recordings give good **references**; the engine is
conditioned on a reference each time it speaks. **The trainer does not train or fine-tune a model.** The
recordings are kept with their transcripts, language and style as a dataset a future fine-tuning engine could use;
no such engine is installed today.

## Room and microphone
* Quiet room, soft furnishings, no fan or air-conditioner noise; phone on silent.
* 15–25 cm from the microphone, slightly off-axis to avoid breath pops. Keep the same distance for every take.
* Choose the microphone in the recorder. The level meter should peak in the upper half and never turn red
  (too loud = clipping). Speak at your normal pace; read the line once silently first.

## What the checks mean (no invented overall score)
| Indicator | Good | Problem |
|---|---|---|
| duration | recording 1–600 s; reference 3–15 s | shorter → rejected |
| sample rate | 22.05 kHz or more | below 16 kHz → rejected |
| speech | at least 25 % of the clip has speech | mostly silence → rejected |
| clipping | under 0.1 % of samples at full scale | over 1 % → rejected; 0.1–1 % → warning |
| signal-to-noise (estimate) | 20 dB or more | under 10 dB → rejected; 10–20 dB → warning |
| level | peaks above −30 dBFS | very quiet → warning |
Rejected recordings are kept but cannot become references. The **exact transcript** must match what was said
(word for word, in the language's own script); the trainer fills it from the script you read.

## Coverage
Per language: *reference* (≥ 10 s accepted), *good* (≥ 60 s), *extended* (≥ 300 s). One clean 6–10 s clip per
language is enough for a reference; more recordings let you choose the best one and keep spares.
