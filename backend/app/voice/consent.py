"""
Consent: a voice profile may be cloned (references prepared) or used for generation only while an active
consent record covers the action and the language. Uploading audio never implies authorisation.
Every decision that changes what a profile may do is written to the audit trail.
"""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.project import utc_now
from app.models.voice_studio import VoiceStudioAudit, VoiceStudioConsent, VoiceStudioProfile

ACTIONS = ("clone", "generate")
USES = ("personal", "internal_training", "corporate", "public_release", "commercial")
METHODS = ("typed_attestation", "signed_document", "recorded_statement")
RELATIONSHIPS = ("self", "authorised")
MIN_STATEMENT = 40


class ConsentError(Exception):
    def __init__(self, message: str, status: int = 403, code: str = "consent_required"):
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


def audit(db: Session, action: str, profile_id: int | None, **detail) -> None:
    db.add(VoiceStudioAudit(action=action, profile_id=profile_id, detail=detail))


def _aware(t: datetime | None) -> datetime | None:
    if t is None:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def active(db: Session, profile_id: int) -> VoiceStudioConsent | None:
    now = utc_now()
    for c in db.scalars(select(VoiceStudioConsent).where(VoiceStudioConsent.profile_id == profile_id)
                        .order_by(VoiceStudioConsent.granted_at.desc())):
        if c.revoked_at is None and (c.expires_at is None or _aware(c.expires_at) > now):
            return c
    return None


def covers(c: VoiceStudioConsent | None, action: str, language: str | None = None, use: str | None = None) -> str | None:
    """None if covered, else the reason it is not."""
    if c is None:
        return "No active consent is recorded for this voice."
    sc = c.scope or {}
    if not sc.get(action):
        return f"The consent does not allow {'voice cloning' if action == 'clone' else 'speech generation'}."
    langs = sc.get("languages") or []
    if language and "*" not in langs and language not in langs:
        return f"The consent does not cover language '{language}'."
    if use and sc.get("uses") and use not in sc["uses"]:
        return f"The consent does not cover use '{use}'."
    return None


def require(db: Session, profile: VoiceStudioProfile, action: str, language: str | None = None,
            use: str | None = None) -> VoiceStudioConsent:
    c = active(db, profile.id)
    reason = covers(c, action, language, use)
    if reason:
        audit(db, "blocked", profile.id, attempted=action, language=language, reason=reason)
        db.commit()
        raise ConsentError(reason)
    return c


def record(db: Session, profile: VoiceStudioProfile, data: dict) -> VoiceStudioConsent:
    speaker = (data.get("speaker_name") or "").strip()
    relationship = data.get("relationship")
    statement = (data.get("statement") or "").strip()
    method = data.get("method") or "typed_attestation"
    recorded_by = (data.get("recorded_by") or "").strip()
    scope = data.get("scope") or {}
    problems = []
    if not speaker:
        problems.append("speaker name is required")
    if relationship not in RELATIONSHIPS:
        problems.append("relationship must be 'self' or 'authorised'")
    if not recorded_by:
        problems.append("the name of the person recording the consent is required")
    if len(statement) < MIN_STATEMENT:
        problems.append(f"the consent statement must be at least {MIN_STATEMENT} characters")
    if method not in METHODS:
        problems.append("unknown consent method")
    if not data.get("confirm"):
        problems.append("tick the confirmation that the speaker gave this consent")
    langs = [str(x).strip() for x in scope.get("languages") or [] if str(x).strip()]
    if not langs:
        problems.append("choose the languages the consent covers")
    uses = [u for u in scope.get("uses") or [] if u in USES]
    if not (scope.get("clone") or scope.get("generate")):
        problems.append("the consent must allow cloning, generation or both")
    if speaker and profile.speaker_name and speaker.casefold() != profile.speaker_name.casefold():
        problems.append("the consent must be given by the profile's speaker")
    if problems:
        raise ConsentError("; ".join(problems).capitalize() + ".", 422, "invalid_consent")
    expires = data.get("expires_at")
    c = VoiceStudioConsent(profile_id=profile.id, speaker_name=speaker, relationship=relationship,
                           recorded_by=recorded_by, statement=statement[:4000], method=method,
                           scope={"clone": bool(scope.get("clone")), "generate": bool(scope.get("generate")),
                                  "languages": langs, "uses": uses},
                           evidence_path=data.get("evidence_path"),
                           expires_at=datetime.fromisoformat(expires) if expires else None)
    db.add(c)
    db.flush()
    audit(db, "consent_recorded", profile.id, consent_id=c.id, relationship=relationship, method=method,
          languages=langs, clone=c.scope["clone"], generate=c.scope["generate"])
    db.commit()
    return c


def revoke(db: Session, profile: VoiceStudioProfile, consent_id: int, reason: str) -> VoiceStudioConsent:
    c = db.get(VoiceStudioConsent, consent_id)
    if c is None or c.profile_id != profile.id:
        raise ConsentError("Consent record not found.", 404, "not_found")
    if c.revoked_at is None:
        c.revoked_at, c.revoked_reason = utc_now(), (reason or "")[:500]
        audit(db, "consent_revoked", profile.id, consent_id=c.id)
        db.commit()
    return c


def serialize(c: VoiceStudioConsent | None) -> dict | None:
    if c is None:
        return None
    now = utc_now()
    state = ("revoked" if c.revoked_at else "expired" if c.expires_at and _aware(c.expires_at) <= now else "active")
    return {"id": c.id, "speaker_name": c.speaker_name, "relationship": c.relationship, "recorded_by": c.recorded_by,
            "statement": c.statement, "method": c.method, "scope": c.scope, "granted_at": c.granted_at,
            "expires_at": c.expires_at, "revoked_at": c.revoked_at, "revoked_reason": c.revoked_reason, "state": state}
