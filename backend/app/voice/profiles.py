"""
Voice profiles: CRUD, recordings, prepared references, versions, export/restore and deletion.

* Originals are stored once, hashed, and never modified. Removing a recording moves its files to Versions/removed
  (nothing is destroyed until the whole profile is deleted with a typed confirmation).
* Every change to recordings or references bumps the profile version and stores a snapshot, so generated audio
  can tell whether it was made with an older voice ("possibly outdated").
"""
import json
import shutil
import unicodedata
import uuid
import zipfile
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.version import APP_VERSION
from app.models.project import utc_now
from app.models.voice_studio import (VoiceStudioAsset, VoiceStudioConsent, VoiceStudioProfile, VoiceStudioProfileVersion,
                                     VoiceStudioRecording, VoiceStudioReference)
from app.voice import audio_io, consent, storage
from app.voice.consent import audit

STYLES = ("neutral", "conversational", "narration", "formal", "energetic", "calm", "questions", "emotional", "other")
LANG_RE = __import__("re").compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")
EXPORT_FORMAT = "cineforge.voice_profile"


class ProfileError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").strip()


def get(db: Session, profile_id: int) -> VoiceStudioProfile:
    p = db.get(VoiceStudioProfile, profile_id)
    if p is None:
        raise ProfileError("Voice profile not found.", 404)
    return p


def _lang(code: str) -> str:
    code = (code or "").strip()
    if not LANG_RE.match(code):
        raise ProfileError(f"Unknown language code '{code}'.", 422)
    return code


def create(db: Session, data: dict) -> VoiceStudioProfile:
    name, speaker = nfc(data.get("name", ""))[:120], nfc(data.get("speaker_name", ""))[:120]
    if not name or not speaker:
        raise ProfileError("Profile name and speaker name are required.", 422)
    p = VoiceStudioProfile(name=name, speaker_name=speaker, description=nfc(data.get("description", ""))[:4000],
                           default_language=_lang(data.get("default_language") or "en"), folder="pending")
    db.add(p)
    db.flush()
    p.folder = storage.profile_folder(p.id)
    storage.make_profile_dirs(p.id)
    _snapshot(db, p, "created")
    audit(db, "profile_created", p.id)
    db.commit()
    _write_metadata(db, p)
    return p


def update(db: Session, p: VoiceStudioProfile, data: dict) -> VoiceStudioProfile:
    if "name" in data and nfc(data["name"]):
        p.name = nfc(data["name"])[:120]
    if "description" in data:
        p.description = nfc(data["description"])[:4000]
    if "default_language" in data:
        p.default_language = _lang(data["default_language"])
    if "speaker_name" in data and nfc(data["speaker_name"]) != p.speaker_name:
        if consent.active(db, p.id):
            raise ProfileError("The speaker cannot change while a consent is active. Revoke it first.", 409)
        p.speaker_name = nfc(data["speaker_name"])[:120]
    if data.get("status") in ("draft", "archived"):
        p.status = data["status"]
    db.commit()
    _refresh_status(db, p)
    _write_metadata(db, p)
    return p


# ----------------------------------------------------------------- recordings

def add_recording(db: Session, p: VoiceStudioProfile, filename: str, data: bytes, *, language: str, transcript: str = "",
                  style: str = "neutral", source: str = "upload", prompt_id: str | None = None) -> VoiceStudioRecording:
    if len(data) > audio_io.LIMITS["max_upload_bytes"]:
        raise ProfileError("The file is larger than 100 MB.", 413)
    if not data:
        raise ProfileError("The file is empty.", 422)
    if source not in ("upload", "microphone", "trainer"):
        raise ProfileError("Unknown recording source.", 422)
    language = _lang(language)
    root = storage.ensure_layout()
    tmp = root / "Temporary" / f"in_{uuid.uuid4().hex}{Path(filename or '').suffix.lower()[:8]}"
    tmp.write_bytes(data)
    try:
        info = audio_io.probe(tmp)
    except audio_io.AudioError:
        tmp.unlink(missing_ok=True)
        raise
    rec = VoiceStudioRecording(profile_id=p.id, original_name=storage.safe_name(filename, "recording")[:200],
                               original_path="", original_sha256="", language=language,
                               style=style if style in STYLES else "other", transcript=nfc(transcript)[:5000],
                               transcript_source="script" if source == "trainer" and transcript else "user",
                               source=source, prompt_id=(prompt_id or None) and str(prompt_id)[:40],
                               sample_rate=info["sample_rate"], channels=info["channels"], checks={})
    db.add(rec)
    db.flush()
    base = storage.resolve(p.folder)
    orig = base / "OriginalRecordings" / f"rec_{rec.id:05d}_{rec.original_name}"
    shutil.move(str(tmp), orig)
    rec.original_path = storage.relative(orig)
    rec.original_sha256 = storage.sha256_file(orig)
    work = base / "WorkingCopies" / f"rec_{rec.id:05d}.wav"
    audio_io.to_working_wav(orig, work)
    rec.working_path = storage.relative(work)
    m = audio_io.measure(work)
    status, reasons = audio_io.assess(m, info, for_reference=False)
    ref_status, ref_reasons = audio_io.assess(m, info, for_reference=True)
    rec.duration_s, rec.status = m.get("duration_s", 0.0), status
    rec.checks = {"measures": m, "probe": info, "reasons": reasons,
                  "reference_ready": ref_status != "rejected", "reference_reasons": ref_reasons}
    if rec.transcript:
        (base / "Transcripts" / f"rec_{rec.id:05d}.txt").write_text(rec.transcript, encoding="utf-8")
    _bump(db, p, f"recording {rec.id} added")
    audit(db, "recording_added", p.id, recording_id=rec.id, source=source, language=language, status=status,
          seconds=rec.duration_s)
    db.commit()
    return rec


def set_transcript(db: Session, p: VoiceStudioProfile, rec: VoiceStudioRecording, text: str, source: str = "user"):
    rec.transcript, rec.transcript_source = nfc(text)[:5000], source
    (storage.resolve(p.folder) / "Transcripts" / f"rec_{rec.id:05d}.txt").write_text(rec.transcript, encoding="utf-8")
    _bump(db, p, f"transcript of recording {rec.id} changed")
    db.commit()
    return rec


def recording(db: Session, p: VoiceStudioProfile, rec_id: int) -> VoiceStudioRecording:
    r = db.get(VoiceStudioRecording, rec_id)
    if r is None or r.profile_id != p.id or r.status == "removed":
        raise ProfileError("Recording not found.", 404)
    return r


def remove_recording(db: Session, p: VoiceStudioProfile, rec: VoiceStudioRecording) -> None:
    """Moves the files to Versions/removed (kept until the profile is deleted) and deactivates its references."""
    base = storage.resolve(p.folder)
    dest = base / "Versions" / "removed"
    dest.mkdir(parents=True, exist_ok=True)
    for rel in (rec.original_path, rec.working_path):
        if rel:
            src = storage.resolve(rel)
            if src.exists():
                shutil.move(str(src), storage.unique_path(dest, src.name))
    for ref in db.scalars(select(VoiceStudioReference).where(VoiceStudioReference.recording_id == rec.id,
                                                            VoiceStudioReference.active.is_(True))):
        ref.active = False
    rec.status = "removed"
    _bump(db, p, f"recording {rec.id} removed")
    audit(db, "recording_removed", p.id, recording_id=rec.id)
    db.commit()
    _refresh_status(db, p)


def reprocess(db: Session, p: VoiceStudioProfile, rec: VoiceStudioRecording) -> VoiceStudioRecording:
    orig = storage.resolve(rec.original_path)
    if storage.sha256_file(orig) != rec.original_sha256:
        raise ProfileError("The original recording no longer matches its stored hash.", 409)
    work = storage.resolve(rec.working_path) if rec.working_path else storage.resolve(p.folder) / "WorkingCopies" / f"rec_{rec.id:05d}.wav"
    audio_io.to_working_wav(orig, work)
    info = audio_io.probe(orig)
    m = audio_io.measure(work)
    status, reasons = audio_io.assess(m, info, for_reference=False)
    ref_status, ref_reasons = audio_io.assess(m, info, for_reference=True)
    rec.status, rec.duration_s = status, m.get("duration_s", 0.0)
    rec.checks = {"measures": m, "probe": info, "reasons": reasons,
                  "reference_ready": ref_status != "rejected", "reference_reasons": ref_reasons}
    db.commit()
    return rec


# ----------------------------------------------------------------- references

def prepare_references(db: Session, p: VoiceStudioProfile, language: str, recording_id: int | None = None) -> VoiceStudioReference:
    """Builds the prepared reference for one language (conditioning input; nothing is trained)."""
    language = _lang(language)
    consent.require(db, p, "clone", language)
    recs = [r for r in db.scalars(select(VoiceStudioRecording).where(VoiceStudioRecording.profile_id == p.id,
                                                                    VoiceStudioRecording.language == language))
            if r.status in ("ok", "warning") and r.transcript.strip()]
    if recording_id is not None:
        recs = [r for r in recs if r.id == recording_id]
        if not recs:
            raise ProfileError("That recording cannot be used: it needs a transcript and must pass the checks.", 422)
    usable = [r for r in recs if (r.checks or {}).get("reference_ready")]
    if not usable:
        raise ProfileError(f"No {language} recording is suitable as a reference yet: it needs 3-15 s of clear speech, "
                           "its exact transcript, and must pass the checks.", 422)
    best = max(usable, key=lambda r: ((r.checks.get("measures") or {}).get("snr_estimate_db", 0), r.status == "ok"))
    base = storage.resolve(p.folder)
    _bump(db, p, f"reference {language} prepared from recording {best.id}")
    dst = base / "PreparedReferences" / f"ref_{language}_v{p.version:03d}_rec{best.id:05d}.wav"
    info = audio_io.trim_and_level(storage.resolve(best.working_path), dst)
    if not (audio_io.LIMITS["reference_min_s"] <= info["duration_s"] <= audio_io.LIMITS["reference_max_s"]):
        dst.unlink(missing_ok=True)
        raise ProfileError(f"After trimming silence the clip is {info['duration_s']:.1f} s; a reference needs 3-15 s.", 422)
    for old in db.scalars(select(VoiceStudioReference).where(VoiceStudioReference.profile_id == p.id,
                                                            VoiceStudioReference.language == language,
                                                            VoiceStudioReference.active.is_(True))):
        old.active = False
    ref = VoiceStudioReference(profile_id=p.id, recording_id=best.id, language=language, path=storage.relative(dst),
                               sha256=storage.sha256_file(dst), transcript=best.transcript,
                               duration_s=info["duration_s"], profile_version=p.version)
    db.add(ref)
    db.flush()
    _snapshot(db, p, f"reference {language} prepared")
    audit(db, "reference_prepared", p.id, reference_id=ref.id, language=language, recording_id=best.id)
    db.commit()
    _refresh_status(db, p)
    _write_metadata(db, p)
    return ref


def active_references(db: Session, profile_id: int) -> dict[str, VoiceStudioReference]:
    return {r.language: r for r in db.scalars(select(VoiceStudioReference).where(
        VoiceStudioReference.profile_id == profile_id, VoiceStudioReference.active.is_(True)))}


# ----------------------------------------------------------------- versions

def _snapshot(db: Session, p: VoiceStudioProfile, reason: str) -> None:
    recs = db.scalars(select(VoiceStudioRecording).where(VoiceStudioRecording.profile_id == p.id)).all()
    refs = db.scalars(select(VoiceStudioReference).where(VoiceStudioReference.profile_id == p.id,
                                                        VoiceStudioReference.active.is_(True))).all()
    snap = {"recordings": [{"id": r.id, "sha256": r.original_sha256, "language": r.language, "status": r.status,
                            "seconds": r.duration_s} for r in recs],
            "references": [{"id": r.id, "language": r.language, "sha256": r.sha256, "recording_id": r.recording_id}
                           for r in refs]}
    existing = db.scalar(select(VoiceStudioProfileVersion).where(VoiceStudioProfileVersion.profile_id == p.id,
                                                                 VoiceStudioProfileVersion.version == p.version))
    if existing:
        existing.snapshot, existing.reason = snap, reason[:300]
    else:
        db.add(VoiceStudioProfileVersion(profile_id=p.id, version=p.version, reason=reason[:300], snapshot=snap))


def _bump(db: Session, p: VoiceStudioProfile, reason: str) -> None:
    p.version = (p.version or 1) + 1
    db.flush()
    _snapshot(db, p, reason)


def versions(db: Session, p: VoiceStudioProfile) -> list[dict]:
    return [{"version": v.version, "reason": v.reason, "created_at": v.created_at, "snapshot": v.snapshot}
            for v in db.scalars(select(VoiceStudioProfileVersion).where(VoiceStudioProfileVersion.profile_id == p.id)
                                .order_by(VoiceStudioProfileVersion.version))]


def compare(db: Session, p: VoiceStudioProfile, a: int, b: int) -> dict:
    vs = {v["version"]: v["snapshot"] for v in versions(db, p)}
    if a not in vs or b not in vs:
        raise ProfileError("Version not found.", 404)

    def ids(s, k):
        return {x["id"] for x in s.get(k, [])}

    return {"from": a, "to": b,
            "recordings_added": sorted(ids(vs[b], "recordings") - ids(vs[a], "recordings")),
            "recordings_removed": sorted(ids(vs[a], "recordings") - ids(vs[b], "recordings")),
            "references_added": sorted(ids(vs[b], "references") - ids(vs[a], "references")),
            "references_removed": sorted(ids(vs[a], "references") - ids(vs[b], "references"))}


def _refresh_status(db: Session, p: VoiceStudioProfile) -> None:
    if p.status == "archived":
        return
    p.status = "ready" if consent.active(db, p.id) and active_references(db, p.id) else "draft"
    db.commit()


def refresh_status(db: Session, p: VoiceStudioProfile) -> None:
    _refresh_status(db, p)


# ----------------------------------------------------------------- views

def coverage(db: Session, p: VoiceStudioProfile) -> dict:
    out: dict[str, dict] = {}
    for r in db.scalars(select(VoiceStudioRecording).where(VoiceStudioRecording.profile_id == p.id,
                                                          VoiceStudioRecording.status != "removed")):
        c = out.setdefault(r.language, {"recordings": 0, "usable": 0, "seconds": 0.0, "reference": None})
        c["recordings"] += 1
        c["seconds"] = round(c["seconds"] + (r.duration_s or 0), 1)
        if r.status in ("ok", "warning") and r.transcript:
            c["usable"] += 1
    for lang, ref in active_references(db, p.id).items():
        out.setdefault(lang, {"recordings": 0, "usable": 0, "seconds": 0.0, "reference": None})["reference"] = {
            "id": ref.id, "seconds": ref.duration_s, "version": ref.profile_version}
    return out


def serialize(db: Session, p: VoiceStudioProfile, detail: bool = False) -> dict:
    from app.voice import registry
    c = consent.active(db, p.id)
    refs = active_references(db, p.id)
    out = {"id": p.id, "name": p.name, "speaker_name": p.speaker_name, "description": p.description,
           "default_language": p.default_language, "status": p.status, "version": p.version, "folder": p.folder,
           "created_at": p.created_at, "updated_at": p.updated_at, "last_backup_at": p.last_backup_at,
           "consent": consent.serialize(c), "coverage": coverage(db, p),
           "engines": registry.compatibility(sorted(refs))}
    if detail:
        out["recordings"] = [serialize_recording(r) for r in db.scalars(
            select(VoiceStudioRecording).where(VoiceStudioRecording.profile_id == p.id,
                                               VoiceStudioRecording.status != "removed").order_by(VoiceStudioRecording.id))]
        out["references"] = [{"id": r.id, "language": r.language, "recording_id": r.recording_id,
                              "seconds": r.duration_s, "version": r.profile_version, "transcript": r.transcript,
                              "created_at": r.created_at} for r in refs.values()]
        out["consents"] = [consent.serialize(x) for x in db.scalars(
            select(VoiceStudioConsent).where(VoiceStudioConsent.profile_id == p.id).order_by(VoiceStudioConsent.id))]
        out["generated"] = db.scalar(select(func.count()).select_from(VoiceStudioAsset)
                                     .where(VoiceStudioAsset.profile_id == p.id)) or 0
    return out


def serialize_recording(r: VoiceStudioRecording) -> dict:
    return {"id": r.id, "name": r.original_name, "language": r.language, "style": r.style, "transcript": r.transcript,
            "transcript_source": r.transcript_source, "source": r.source, "prompt_id": r.prompt_id,
            "seconds": r.duration_s, "sample_rate": r.sample_rate, "channels": r.channels, "status": r.status,
            "checks": r.checks, "sha256": r.original_sha256, "created_at": r.created_at}


def _write_metadata(db: Session, p: VoiceStudioProfile) -> None:
    try:
        meta = storage.resolve(p.folder) / "Metadata" / "profile.json"
        meta.write_text(json.dumps(serialize(db, p), default=str, ensure_ascii=False, indent=1), encoding="utf-8")
    except (OSError, storage.StorageError):
        pass


# ----------------------------------------------------------------- export / restore / delete

def export(db: Session, p: VoiceStudioProfile, folder: str) -> Path:
    """A self-contained package (zip) in a folder the user chose: metadata, consents, originals, transcripts,
    prepared references. Generated audio is not included (it is in the library and the studio backup)."""
    dest = storage.export_target(folder)
    out = storage.unique_path(dest, f"VoiceProfile_{storage.safe_name(p.name, 'profile')}_v{p.version}.cfvoice.zip")
    base = storage.resolve(p.folder)
    files = []
    tmp = out.with_name(out.name + ".part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(base.rglob("*")):
            if f.is_file() and "removed" not in f.parts:
                rel = f.relative_to(base).as_posix()
                z.write(f, f"profile/{rel}")
                files.append({"path": rel, "sha256": storage.sha256_file(f)})
        z.writestr("manifest.json", json.dumps({
            "format": EXPORT_FORMAT, "format_version": 1, "app_version": APP_VERSION, "exported_at": utc_now().isoformat(),
            "profile": serialize(db, p, detail=True), "files": files}, default=str, ensure_ascii=False, indent=1))
    tmp.replace(out)
    p.last_backup_at = utc_now()
    audit(db, "profile_exported", p.id, files=len(files))
    db.commit()
    return out


def restore(db: Session, package: Path) -> VoiceStudioProfile:
    """Re-creates a profile from an export package as a NEW profile (never overwrites an existing one)."""
    try:
        z = zipfile.ZipFile(package)
    except zipfile.BadZipFile as exc:
        raise ProfileError("Not a voice profile package.", 422) from exc
    with z:
        try:
            m = json.loads(z.read("manifest.json"))
        except (KeyError, ValueError) as exc:
            raise ProfileError("The package has no manifest.", 422) from exc
        if m.get("format") != EXPORT_FORMAT:
            raise ProfileError("Not a voice profile package.", 422)
        src = m["profile"]
        p = create(db, {"name": src["name"] + " (restored)", "speaker_name": src["speaker_name"],
                        "description": src.get("description", ""), "default_language": src.get("default_language", "en")})
        base = storage.resolve(p.folder)
        hashes = {f["path"]: f["sha256"] for f in m.get("files", [])}
        for info in z.infolist():
            if not info.filename.startswith("profile/") or info.is_dir():
                continue
            rel = info.filename[len("profile/"):]
            target = (base / rel).resolve()
            if base.resolve() not in target.parents:
                raise ProfileError("The package contains an unsafe path.", 422)
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as fh, open(target, "wb") as out:
                shutil.copyfileobj(fh, out)
            if hashes.get(rel) and storage.sha256_file(target) != hashes[rel]:
                raise ProfileError(f"File {rel} is damaged in the package.", 422)
    idmap = {}
    for r in src.get("recordings", []):
        old = r["id"]
        orig = next((f for f in (base / "OriginalRecordings").glob(f"rec_{old:05d}_*")), None)
        work = base / "WorkingCopies" / f"rec_{old:05d}.wav"
        if orig is None:
            continue
        rec = VoiceStudioRecording(profile_id=p.id, original_name=r["name"], original_path=storage.relative(orig),
                                   original_sha256=r["sha256"], working_path=storage.relative(work) if work.exists() else None,
                                   language=r["language"], style=r["style"], transcript=r["transcript"],
                                   transcript_source=r["transcript_source"], source=r["source"], prompt_id=r.get("prompt_id"),
                                   duration_s=r["seconds"], sample_rate=r["sample_rate"], channels=r["channels"],
                                   checks=r["checks"], status=r["status"])
        db.add(rec)
        db.flush()
        idmap[old] = rec.id
    for ref in src.get("references", []):
        path = next((f for f in (base / "PreparedReferences").glob(f"ref_{ref['language']}_v{ref['version']:03d}_*")), None)
        if path:
            db.add(VoiceStudioReference(profile_id=p.id, recording_id=idmap.get(ref["recording_id"]), language=ref["language"],
                                        path=storage.relative(path), sha256=storage.sha256_file(path),
                                        transcript=ref["transcript"], duration_s=ref["seconds"], profile_version=p.version))
    for c in src.get("consents", []):
        db.add(VoiceStudioConsent(profile_id=p.id, speaker_name=c["speaker_name"], relationship=c["relationship"],
                                  recorded_by=c["recorded_by"], statement=c["statement"], method=c["method"],
                                  scope=c["scope"],
                                  revoked_at=utc_now() if c.get("revoked_at") else None,
                                  revoked_reason=c.get("revoked_reason") or ""))
    _bump(db, p, "restored from package")
    audit(db, "profile_restored", p.id, recordings=len(idmap))
    db.commit()
    _refresh_status(db, p)
    return p


def delete(db: Session, p: VoiceStudioProfile, confirm_name: str) -> dict:
    """Deletes the profile's folder and records. Generated audio keeps its files (marked 'voice deleted');
    project audio, other profiles and projects are never touched."""
    if (confirm_name or "").strip() != p.name:
        raise ProfileError("Type the profile name exactly to confirm deletion.", 422)
    base = storage.resolve(p.folder)
    root = storage.data_dir().resolve()
    if base.parent != (root / "Profiles").resolve():
        raise ProfileError("Refusing to delete a folder outside the profiles folder.", 500)
    pid, name = p.id, p.name
    n_files = sum(1 for f in base.rglob("*") if f.is_file()) if base.exists() else 0
    db.delete(p)
    audit(db, "profile_deleted", pid, files=n_files)
    db.commit()
    if base.exists():
        shutil.rmtree(base)
    return {"deleted": pid, "name": name, "files_removed": n_files}
