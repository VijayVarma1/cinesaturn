# Licence compatibility

Technical guidance for contributors and redistributors. Not legal advice.

## Cinesaturn's own code — Apache License 2.0

| You may | You must | You may not |
|---|---|---|
| use for any purpose, including commercial | keep `LICENSE` and `NOTICE` | use the Cinesaturn name or logo as your own brand (no trademark grant) |
| modify, fork, redistribute, sublicense | mark files you changed significantly | hold contributors liable (no warranty) |
| combine with other code under compatible terms | keep third-party notices | |

Apache-2.0 includes an explicit patent licence from contributors, which ends for anyone who starts patent litigation
over the work.

## Including third-party code

| Source licence | Copy code into Cinesaturn? | Conditions |
|---|---|---|
| MIT, BSD-2/3-Clause, ISC, Zlib, Apache-2.0 | yes | keep the copyright and licence text; record in `docs/release/THIRD_PARTY_NOTICES.md` |
| MPL-2.0 | only as separate, unmodified-or-MPL files | MPL files stay MPL; record in notices |
| LGPL | only as a separately linked library | users must be able to replace the library |
| GPL-2.0/3.0, AGPL-3.0 | **no** | would require the combined work to be (A)GPL |
| SSPL, Elastic, BSL, "Sustainable Use", Commons Clause, other source-available | **no** | not open source |
| No licence file | **no** | all rights reserved |
| CC BY-NC / NC-SA (assets, voices) | **never bundle** | non-commercial |

## Components Cinesaturn works with but does not distribute

ComfyUI and its custom nodes (GPL-3.0), the Piper engine `piper-tts` (GPL-3.0-or-later), FFmpeg (LGPL/GPL depending
on the build), Ollama (MIT), the Voice Studio runtime and all model weights and voices are **installed separately by
the user**. Cinesaturn talks to them over loopback HTTP or runs them as separate processes and does not copy their
code. Keep it that way: do not vendor these components or their code into this repository or the installer.

## Model and voice licences

A model's or voice's licence is independent of the code that runs it. Before using a model or voice commercially,
read its model card. Cinesaturn displays the licence it knows (Piper voices, validated image models) and flags
unrecognised terms; it does not give legal advice.
