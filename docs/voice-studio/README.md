# Voice Studio

Voice Studio (CineForge 0.20.0) gives every workflow, Audio Studio and Editing Studio the voices of **authorised**
speakers — your own voice and voices of people who gave you their consent — in English, Hindi, Gujarati and the
other languages that passed CineForge's own tests. Everything runs on this computer.

| Document | For |
|---|---|
| [USER_GUIDE.md](USER_GUIDE.md) | using Voice Studio: profiles, consent, quick clone, trainer, text-to-voice, library, projects |
| [VOICE_TRAINER_GUIDE.md](VOICE_TRAINER_GUIDE.md) | recording good reference audio; what the quality indicators mean |
| [PRIVACY_AND_CONSENT.md](PRIVACY_AND_CONSENT.md) | consent rules, what is stored where, deletion, what is never done |
| [INSTALLATION.md](INSTALLATION.md) | installing / removing the optional voice runtime |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | common problems |
| [MODEL_EVALUATION.md](MODEL_EVALUATION.md) | the benchmark: engines, measurements, language matrix |
| [ACCEPTANCE_REPORT.md](ACCEPTANCE_REPORT.md) | what was validated on Windows, with PASS / PARTIAL / NOT TESTED |
| [ARCHITECTURE.md](ARCHITECTURE.md) · [DECISIONS.md](DECISIONS.md) · [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) · [TEST_STRATEGY.md](TEST_STRATEGY.md) | engineering |

**What "cloning" means here:** the engine listens to a short prepared reference clip of the speaker each time it
speaks (reference conditioning). No model is trained or fine-tuned on your recordings, and Voice Studio never claims
otherwise. The Guided Voice Trainer collects better recordings; it does not train a model.
