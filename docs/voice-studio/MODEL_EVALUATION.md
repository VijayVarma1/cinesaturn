# Voice Studio — model evaluation

Measured 2026-12-09 on the reference workstation: RTX 3060 12 GB (driver 610.88), i9-12900K, 64 GB RAM, Windows 11,
PowerShell 5.1. Every number below comes from real inference on that machine. The benchmark audio and logs were
removed with the other generated test material in the 1.0.0 clean slate; the numbers are recorded here and the
benchmark can be re-run. Tools: `backend/voice_runtime/benchmark.py`,
`evaluate.py`, `scripts/windows/voice/run-voice-benchmark.ps1`.

## 1. Candidates
| | Maya 2 Native | Qwen3-TTS 12Hz 1.7B Base | Indic Parler-TTS |
|---|---|---|---|
| Source | maya-research/maya2-native @ `87a83efdd655`; code MayaResearch/maya2-native @ `c6b37686` | Qwen/Qwen3-TTS-12Hz-1.7B-Base @ `fd4b25438912`; `qwen-tts` 0.1.1 | ai4bharat/indic-parler-tts |
| Licence | Apache-2.0 (weights + code); Mimi codec CC-BY-4.0; ECAPA Apache-2.0 | Apache-2.0 | Apache-2.0 |
| Download | 5.05 GB + Mimi 0.38 GB + ECAPA 0.08 GB | 4.54 GB | — |
| Publisher languages | as, bn, en, gu, hi, kn, ml, mr, or, pa, ta, te | zh, en, ja, ko, de, fr, ru, pt, es, it (no Hindi, no Gujarati) | 21 Indic + English |
| Cloning | zero-shot from 3–10 s + transcript (`icl_spk`) | 3 s+ + transcript (ICL) | **none** — voices are described in text or chosen from named speakers |
| Key dependencies | torch 2.8.0+cu128, transformers 5.6.2, **Triton** (triton-windows 3.4.0.post21 on Windows), speechbrain 1.1.2 | torch 2.8.0+cu128, transformers 4.57.3, accelerate 1.12.0 (flash-attn optional, not installed) | parler-tts from git |
| Windows | **works** (not documented by the publisher; validated here) | works | not installed |
| CPU | **no** (Triton/CUDA kernels hard-wired) | yes (measured) | — |
| Status | **selected** | evaluated, not routed | not installed (see D-10) |

Indic Parler-TTS was not installed: its weights are gated on Hugging Face (the owner must accept terms with an
account) and it cannot speak in a given person's voice, so it cannot serve a voice profile. It remains a possible
later *descriptive* engine for languages where no cloning engine passes.

## 2. Method
* **References (identical for every engine):** three clips made from Maya 2 Native's built-in **synthetic** voices
  (Apache-2.0): `ref_en` (Malini, 5.4 s), `ref_hi` (Vaidehi, 5.8 s), `ref_gu` (Ahana, 6.4 s), each with its exact
  transcript. No human recording was available and none was cloned. **Bias:** identity scores favour Maya, which made
  the references.
* **Texts** (original, `bench_texts.json`): short EN/HI/GU, English numbers/time/units, EN-HI and EN-GU code-switched
  lines, long EN (670 chars), HI (402), GU (410). Same-language short lines ×3 seeds (reliability).
* **Scores:** Whisper large-v3 (faster-whisper, CPU int8) CER after NFC + punctuation/space removal; Whisper language
  ID; SpeechBrain ECAPA cosine similarity to the reference (scale: the three different reference speakers score
  0.44–0.55 against each other); clipping/silence; characters per second (run-away / cut-off detection).
* Whisper's own CER on the reference clips: EN 0.07, HI 0.05, **GU 0.15** — Gujarati ASR is the weakest judge.

## 3. Results — Maya 2 Native (GPU), 33 generations, 0 errors
| Test | n | CER median (max) | right language | identity, same-language ref | identity, other-language ref |
|---|---|---|---|---|---|
| en_short | 5 | 0.00 (0.00) | 5/5 | 0.79 | 0.78 |
| en_numbers | 3 | 0.00 (0.00) | 3/3 | 0.78 | 0.76 |
| en_long | 3 | 0.00 (0.00) | 3/3 | 0.87 | 0.81 |
| hi_short | 5 | 0.03 (0.08) | 5/5 | 0.84 | 0.76 |
| hi_long | 3 | 0.02 (0.03); VAD re-check 0.04–0.15 | 3/3 | 0.89 | 0.85 |
| gu_short | 5 | 0.06 (0.08) | 5/5 (prob. 0.80–0.91) | 0.82 | 0.81 |
| gu_long | 3 | 0.36 / 0.07 / 0.36 (VAD re-check 0.24 / 0.05 / 0.28) | 3/3 | 0.86 | 0.86 |
| en_hi_mix | 3 | 0.56* | 3/3 (hi) | 0.80 | 0.76 |
| en_gu_mix | 3 | 0.49* | 0/3 (Whisper says hi) | 0.74 | 0.79 |

\* Code-switched lines: the transcripts contain **every word** (e.g. "मीटिंग … न्यू सेफ्टी प्रोसीजर डिसकस …
हेलमेट"), but Whisper writes the English words in Devanagari/Gujarati script, which CER counts as errors. For
EN-GU, Whisper transcribed in Gujarati script but labelled the short lines Hindi; its Gujarati language ID is unreliable
on short mixed lines. Human listening decides.

Gujarati long text: the three audio files have the same length (32–35 s), but Whisper stopped early on two of them;
the complete one (0.07 CER) contains every sentence. Most likely an ASR limitation, not missing speech — **not
proven**; a Gujarati listener must confirm. Hence Gujarati is offered as **experimental**.

**Identity:** same-speaker scores 0.74–0.89 versus 0.44–0.55 between different speakers: the voice is kept, also when
the reference is in another language (0.76–0.86). Inflated by the reference bias above.

**Speed and resources (Maya, GPU):** real-time factor **0.37** (22 s of compute per minute of speech), load 39 s
(first run, includes CUDA graph capture), peak torch-reserved 7.2 GB, ~7.5 GB used by the process on the card;
reference preparation 0.2–2.3 s. In-process unload left 2.9 GB reserved → Cinesaturn releases the GPU by stopping the
process (D-7). Repeated generation: 33/33 succeeded; acceptance runs added ~20 more (0 failures).

## 4. Results — Qwen3-TTS 1.7B Base
| Reference | Result |
|---|---|
| English or Hindi reference, English text | CER 0.00 median (one take 0.30, numbers 0.25–0.45), right language 5/6 |
| Hindi or Gujarati text (any reference) | not intelligible: CER 0.23–2.0, language ID wrong or random (publisher does not support these languages) |
| **Gujarati reference, English text** | **fails**: CER 0.98–1.21, takes ran to the length cap |
| Speed | GPU real-time factor **2.0–4.3** (5–10× slower than Maya; flash-attn not available on Windows here); CPU **6.6–6.8** (3.6 s of speech in 25 s) |
| Memory | peak torch-reserved 5.4 GB; load 5.5 s |

## 5. Decisions (language matrix shipped in `config/voice_engines.json`)
| Language | Status in Cinesaturn | Engine | Why |
|---|---|---|---|
| English | **supported** | Maya 2 Native | CER 0.00 incl. numbers and 670-char text, language 100 % |
| Hindi | **supported** | Maya 2 Native | CER 0.02–0.08, language 100 %, EN words in HI lines spoken |
| Gujarati | **experimental** | Maya 2 Native | short lines CER 0.06–0.08 and recognised as Gujarati; long and mixed EN-GU need a Gujarati listener |
| EN-HI code-switching | works (note) | Maya | every word present |
| EN-GU code-switching | experimental (note) | Maya | words present; language ID unreliable |
| Other Maya languages (as, bn, kn, ml, mr, or, pa, ta, te) | **untested → not offered** | — | not measured |
| Qwen3-TTS | English *experimental* (manual choice only, never default); Hindi/Gujarati *unsupported* | — | slower, fails with non-English references |

No fallback to another engine happens unless the user allows it and that engine is validated for the language.
There is no cloud engine. **CPU mode:** none for the selected engine; Qwen runs on the CPU for English only, about 7×
slower than real time — offered only as a manual, experimental choice.

## 6. Not measured / open
* **Human listening** (naturalness, identity, pronunciation) — the acceptance criterion; not done by Cinesaturn and
  never marked approved automatically. `backend/tools/voice_listening_pack.py` builds a human acceptance package
  (every clip with its text, language, profile, reference, engine revision and settings and what to listen for;
  FEEDBACK.csv; LANGUAGE_DECISIONS.md). Status:
  English and Hindi *supported, human validation pending*; Gujarati *experimental* until a Gujarati-speaking listener
  validates naturalness, pronunciation and long-form output.
* **The owner's own voice** — no human recording was used; record one through Quick Voice Clone or the Guided Trainer.
* Integration on the workstation (real ComfyUI ↔ Maya handover, Maya speech in a rendered film, Maya through the
  packaged backend): see [../release/ACCEPTANCE_REPORT.md](../release/ACCEPTANCE_REPORT.md).
* Peak system RAM and exact disk use of the environments (models: 13.1 GB, verified).
* Other Maya languages; Indic Parler-TTS.
