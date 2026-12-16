# Free and open-source policy

## The application

- Cinesaturn's own source code is licensed under the **Apache License 2.0** ([LICENSE](../../LICENSE)).
- You may **use, study, modify, fork and redistribute** it under that licence, including for **personal,
  educational, commercial, industrial and organisational** purposes, subject to the licence's conditions (keep the
  licence and NOTICE, state significant changes; no trademark rights are granted).
- **No subscription, paid account, registration, credits or usage limits** are required to use the core application.
  The project will not add advertisements, paid tiers, account gates or artificial restrictions.
- **No mandatory cloud generation and no paid API.** Every supported production workflow runs with local engines on
  your own computer. No component in the "optional paid service" category may ever become mandatory, and Cinesaturn
  never switches you from a local engine to a paid service.
- **No telemetry and no update checks.** The application makes network requests only when you start a download
  (Piper runtime or voices) — see Settings → Network and privacy.
- **Your choice of engines and models.** Local engines and compatible open models are preferred; you choose which
  ones you install. Model discovery and validation tell you whether a model works on your hardware.

## What the Apache licence does *not* cover

The Apache License 2.0 applies to Cinesaturn's code only. **Third-party components keep their own terms**:

- **Models and voices** (for example SDXL checkpoints, Wan 2.2, Qwen models, Piper voices) have their own licences.
  Some restrict commercial use (for example CC BY-NC-SA voices) or attach use-based restrictions (for example
  CreativeML Open RAIL++-M). Cinesaturn shows the licence it knows for each Piper voice and each image model and marks
  unrecognised terms as not verified. **Check the licence before professional or commercial work.**
- **Runtimes** (ComfyUI and its custom nodes, the Piper engine, FFmpeg builds, Ollama, the Voice Studio runtime) are
  installed separately and are governed by their own licences, some of them copyleft (GPL-3.0).
- **Fonts** bundled for the Poster & Banner Studio are under the SIL Open Font License 1.1.

The full inventory, with the free/paid and local/online status of every component, is in
[COMPONENT_INVENTORY.md](COMPONENT_INVENTORY.md).

## Optional paid or account-based services

Cinesaturn 1.0.0 contains **no** integration with a paid or account-based service. If one is ever added, it must be
optional, opt-in, clearly labelled with its costs and data flows, and never required by a workflow.
