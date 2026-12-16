# Voice Studio — privacy and consent

## Consent is required
* A voice profile can be **cloned** (a reference prepared) or **used** (speech generated) only while an active consent
  record covers that action and that language. Uploading or recording audio never counts as authorisation.
* A consent record holds: the speaker (must be the profile's speaker), whether it is your own voice or a person who
  authorised you, who recorded the consent, the speaker's statement (at least 40 characters), how it was given
  (typed statement, signed document kept separately, recorded spoken statement), what is allowed (cloning,
  generation), languages, uses (personal, internal training, corporate, public release, commercial), optional expiry,
  and an explicit confirmation that the speaker gave it and that the voice will not be used to deceive or impersonate.
* **Revoking** takes effect immediately: preparing references and generating are refused (also for project speakers
  using that voice), and the profile returns to *draft*. Consent is checked again when each job starts.
* Every consent, block, clone, generation, export and deletion is written to an audit trail (ids and counts only).

## What is never done
* No cloud service, no cloud fallback, no telemetry. Audio, transcripts and profiles are never sent anywhere.
* No impersonation or deceptive use: Voice Studio will not prepare or generate a voice without the speaker's
  recorded consent. Do not use generated speech to make anyone believe a person said something they did not.
* Logs never contain audio or full transcripts.

## Where data lives
| What | Where |
|---|---|
| Profiles, consents, recording metadata, audit | Cinesaturn database |
| Original recordings (never modified), working copies, prepared references, transcripts, versions | voice data folder `Profiles\Profile_<id>\` |
| Generated audio (segments, stitched takes) | voice data folder `GeneratedAudio\` |
| Exports | only the folder you choose |
The voice data folder defaults to `<data folder>\voice_studio` and can be placed on any drive (Model & Runtime).
It is included in Cinesaturn studio backups even when it is on another drive.

## Deleting
* **Remove a recording**: its files move to the profile's `Versions\removed` folder (recoverable until the profile is deleted).
* **Delete a profile**: type the profile name to confirm. Its folder (recordings, references) is deleted; the audit
  keeps a line that it happened. Generated audio stays in the library marked *voice deleted*; copies saved to projects
  stay with the projects. Other profiles and projects are never touched.
* **Delete library audio**: confirm; only that item's folder is removed.

## Human approval is never automatic
Generated speech is never marked as human-approved by Cinesaturn. Benchmark scores (character error rate, speaker
similarity) are measurements, not approval. Acceptance of a voice or a language is recorded only by a person, in the
human acceptance package's FEEDBACK.csv / LANGUAGE_DECISIONS.md, and Gujarati stays *experimental* until a
Gujarati-speaking listener has validated it.
