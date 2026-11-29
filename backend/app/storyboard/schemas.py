"""
Storyboard contracts, validation and the provider-independent image spec.

Safeguards
1. Identity is separate from prompts: shots may only *reference* locked
   identities by name (enum in the JSON schema); prompts are assembled
   here from the identities' canonical prompt fragments.
2. Provenance: every shot declares one of the workflow's allowed
   provenance types; non-evidence imagery carries a disclosure label.
3. The hand-off is an `image_spec` dict, not a ComfyUI workflow.
"""

import re
from hashlib import sha1

from pydantic import BaseModel, Field, field_validator

SHOT_TYPES = [
    "establishing", "wide", "full", "medium", "medium_close_up", "close_up", "extreme_close_up",
    "over_the_shoulder", "two_shot", "insert", "pov", "aerial",
    "diagram", "presenter", "screen_capture", "text_card",
]
ANGLES = ["eye_level", "high", "low", "overhead", "dutch", "ground_level"]
MOVEMENTS = ["static", "pan", "tilt", "push_in", "dolly_in", "dolly_out", "tracking", "handheld", "crane", "zoom"]
TRANSITIONS = ["cut", "match_cut", "smash_cut", "dissolve", "fade_in", "fade_out", "fade_to_black", "wipe", "none"]
MAX_SHOTS = 12


def normalise_transition(value: str | None) -> str:
    """Map free-text transitions ('fade in from black', 'smooth cut', 'CUT TO:') onto the fixed vocabulary."""
    v = (value or "").strip().lower().replace("-", " ").replace("_", " ")
    if not v or v in ("none", "no transition", "continuous"):
        return "none" if v else "cut"
    for needle, result in (("match", "match_cut"), ("smash", "smash_cut"), ("dissolve", "dissolve"),
                           ("wipe", "wipe"), ("black", "fade_to_black"), ("fade out", "fade_out"),
                           ("fade", "fade_in")):
        if needle in v:
            return result
    return "cut"
IMAGE_SPEC_VERSION = "1.1"
SPEC_ASSEMBLY = "1.4"   # assembly rules for newly planned storyboards (see migration 0011)
# 1.4 (Phase 11): every character is drawn from an approved reference portrait (face adapter), two or more
# characters are placed left to right in the prompt and each face reference is confined to its part of the frame.
PRESENTATIONS = ["man", "woman", "boy", "girl", "non_human", "other"]

# Prompt assembly budgets (words). SDXL reads prompts in 77-token chunks and follows text beyond the
# first one or two chunks poorly, so each part is trimmed at sentence boundaries to its budget.
BUDGET = {"description": 45, "character": 40, "location": 35, "prop": 15, "lighting": 15,
          "composition": 15, "style": 12}
_NON_VISUAL = re.compile(
    r"\b(sound|sounds|hear|hears|heard|hearing|echo|echoes|echoing|roar|roars|roaring|howl|howls|howling|"
    r"whisper|whispers|whispering|noise|noises|silence|audible|voice|voices)\b", re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.!?])\s+")

ASPECT_SIZES = {  # SDXL-friendly sizes, ~1 megapixel
    "16:9": (1344, 768), "2.39:1": (1536, 640), "9:16": (768, 1344), "1:1": (1024, 1024), "4:3": (1152, 896),
}

# --------------------------------------------------------------- identities

class IdentityProposal(BaseModel):
    kind: str = Field(pattern="^(character|location|prop)$")
    name: str = Field(min_length=1, max_length=80)
    appearance: str = Field(max_length=500)
    details: str = Field(default="", max_length=500)       # wardrobe / spatial layout / material
    palette: str = Field(default="", max_length=200)
    distinguishing_features: str = Field(default="", max_length=300)
    prompt_fragment: str = Field(min_length=5, max_length=600)
    presentation: str = Field(default="", max_length=16)   # Phase 11: characters only (see PRESENTATIONS)
    age: str = Field(default="", max_length=40)             # Phase 11: e.g. "late 70s", "early 20s"


class IdentitySet(BaseModel):
    identities: list[IdentityProposal] = Field(min_length=1, max_length=24)


def identity_json_schema(required_names: list[str]) -> dict:
    item = {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": ["character", "location", "prop"]},
            "name": {"type": "string", "maxLength": 80},
            "appearance": {"type": "string", "maxLength": 500},
            "details": {"type": "string", "maxLength": 500},
            "palette": {"type": "string", "maxLength": 200},
            "distinguishing_features": {"type": "string", "maxLength": 300},
            "prompt_fragment": {"type": "string", "maxLength": 600},
            "presentation": {"type": "string", "enum": PRESENTATIONS + [""]},
            "age": {"type": "string", "maxLength": 40},
        },
        "required": ["kind", "name", "appearance", "details", "palette", "distinguishing_features", "prompt_fragment",
                     "presentation", "age"],
    }
    return {
        "type": "object",
        "properties": {"identities": {"type": "array", "minItems": max(1, len(required_names)), "items": item}},
        "required": ["identities"],
    }


# --------------------------------------------------------------- shots

class Shot(BaseModel):
    shot_type: str
    camera_angle: str
    framing: str = Field(default="", max_length=200)
    movement: str = "static"
    lens: str = Field(default="", max_length=60)
    lighting: str = Field(default="", max_length=300)
    composition: str = Field(default="", max_length=300)
    description: str = Field(min_length=3, max_length=600)  # action only - no appearance
    duration_seconds: float = Field(gt=0, le=120)
    transition: str = "cut"
    characters: list[str] = Field(default_factory=list, max_length=8)
    location: str = Field(default="", max_length=80)
    props: list[str] = Field(default_factory=list, max_length=8)
    provenance: str = "creative"
    on_screen_text: str = Field(default="", max_length=200)

    @field_validator("transition", mode="before")
    @classmethod
    def _transition(cls, v) -> str:
        return normalise_transition(v if isinstance(v, str) else None)

    @field_validator("shot_type")
    @classmethod
    def _shot_type(cls, v: str) -> str:
        v = v.strip().lower().replace("-", "_").replace(" ", "_")
        if v not in SHOT_TYPES:
            raise ValueError(f"unknown shot type '{v}'")
        return v

    @field_validator("camera_angle")
    @classmethod
    def _angle(cls, v: str) -> str:
        v = v.strip().lower().replace("-", "_").replace(" ", "_")
        if v not in ANGLES:
            raise ValueError(f"unknown camera angle '{v}'")
        return v

    @field_validator("movement")
    @classmethod
    def _movement(cls, v: str) -> str:
        v = (v or "static").strip().lower().replace("-", "_").replace(" ", "_")
        if v not in MOVEMENTS:
            raise ValueError(f"unknown camera movement '{v}'")
        return v


class ShotList(BaseModel):
    shots: list[Shot] = Field(min_length=1, max_length=MAX_SHOTS)


def shot_json_schema(shot_types: list[str], provenance: list[str], characters: list[str],
                     locations: list[str], props: list[str]) -> dict:
    def enum_or_str(values: list[str]) -> dict:
        return {"type": "string", "enum": values} if values else {"type": "string"}

    item = {
        "type": "object",
        "properties": {
            "shot_type": {"type": "string", "enum": shot_types},
            "camera_angle": {"type": "string", "enum": ANGLES},
            "framing": {"type": "string", "maxLength": 200},
            "movement": {"type": "string", "enum": MOVEMENTS},
            "lens": {"type": "string", "maxLength": 60},
            "lighting": {"type": "string", "maxLength": 300},
            "composition": {"type": "string", "maxLength": 300},
            "description": {"type": "string", "maxLength": 600},
            "duration_seconds": {"type": "number"},
            "transition": {"type": "string", "enum": TRANSITIONS},
            "characters": {"type": "array", "items": enum_or_str(characters), "maxItems": 8},
            "location": enum_or_str(locations + [""]),
            "props": {"type": "array", "items": enum_or_str(props), "maxItems": 8},
            "provenance": {"type": "string", "enum": provenance},
            "on_screen_text": {"type": "string", "maxLength": 200},
        },
        "required": list(Shot.model_fields.keys()),
    }
    # Bounds the validator enforces are also given to the model: constrained decoding then cannot run away
    # (Phase 7.2 live: an unbounded shot list ran 600 s, then past the 4096-token output cap).
    return {"type": "object", "properties": {"shots": {"type": "array", "items": item, "minItems": 1,
                                                       "maxItems": MAX_SHOTS}}, "required": ["shots"]}


# --------------------------------------------------------------- validation

def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text.lower()).split())


# Phase 11 rework (stage-1 live run, project #24): the screenplay added "a young girl" no one had planned; she had
# no identity and no portrait, so she would have looked different in every shot.
_PERSON_WORDS = {"girl": "girl", "boy": "boy", "man": "man", "woman": "woman", "lady": "woman", "gentleman": "man",
                 "mother": "woman", "father": "man", "daughter": "girl|woman", "son": "boy|man",
                 "grandmother": "woman", "grandfather": "man", "child": "boy|girl", "kid": "boy|girl",
                 "baby": "boy|girl", "toddler": "boy|girl", "granddaughter": "girl|woman", "grandson": "boy|man",
                 "wife": "woman", "husband": "man", "sister": "girl|woman", "brother": "boy|man", "aunt": "woman",
                 "uncle": "man", "stranger": "", "visitor": "", "passerby": ""}


_GENERIC_PEOPLE = {"girl", "boy", "man", "woman", "lady", "gentleman", "child", "kid", "baby", "toddler"}


def unplanned_people(shot: "Shot", people: dict[str, str]) -> list[str]:
    """Person words in a shot that none of its characters can be (a 'girl' when the shot only shows a woman)."""
    text = re.sub(r"\b(" + "|".join(re.escape(n.lower()) for n in sorted(people, key=len, reverse=True)) + r")\b", " ",
                  f"{shot.description} {shot.composition}".lower()) if people else f"{shot.description} {shot.composition}".lower()
    shown = {people.get(c, "") for c in shot.characters}
    names = " ".join(c.lower() for c in shot.characters)
    found = []
    for word, kinds in _PERSON_WORDS.items():
        if not re.search(rf"\b{word}s?\b", text):
            continue
        if word in _GENERIC_PEOPLE:          # 'the woman' can be the woman on screen
            if not (kinds and shown & set(kinds.split("|"))):
                found.append(word)
        elif not re.search(rf"\b{word}\b", names):   # 'her granddaughter' is someone else unless that is her name
            found.append(word)
    return found


def check_shots(
    shots: list[Shot],
    *,
    target_seconds: float | None,
    speaking_characters: set[str],
    identities: dict[str, set[str]],          # kind -> names (locked identities)
    allowed_shot_types: list[str],
    allowed_provenance: list[str],
    evidence_available: bool,
    previous_last_shot: Shot | None = None,
    forbidden_terms: list[str] | None = None,
    reconstruction_allowed: bool = True,
    people: dict[str, str] | None = None,     # Phase 11 (spec 1.4): character name -> presentation; None = no check
) -> dict:
    errors: list[str] = []
    warnings: list[str] = []

    for i, shot in enumerate(shots, start=1):
        if shot.shot_type not in allowed_shot_types:
            errors.append(f"Shot {i}: '{shot.shot_type}' is not a shot type this workflow allows.")
        if shot.provenance not in allowed_provenance:
            errors.append(f"Shot {i}: provenance '{shot.provenance}' is not allowed in this workflow.")
        if shot.provenance == "evidence_reference" and not evidence_available:
            errors.append(f"Shot {i}: marked as incident evidence, but no verified evidence records exist yet.")
        if shot.provenance == "verified_reconstruction" and not reconstruction_allowed:
            errors.append(f"Shot {i}: 'verified reconstruction' needs an approved, current verified findings record.")
        shot_text = f"{shot.description} {shot.composition} {shot.lighting}".lower()
        hits = [t for t in (forbidden_terms or []) if re.search(rf"\b{re.escape(t.lower())}", shot_text)]
        if hits:
            errors.append(f"Shot {i}: must not depict {', '.join(hits)} (workflow visual-safety rule).")
        unknown_chars = [c for c in shot.characters if c not in identities.get("character", set())]
        if unknown_chars:
            errors.append(f"Shot {i}: characters without a locked visual identity: {', '.join(unknown_chars)}.")
        if shot.location and shot.location not in identities.get("location", set()):
            errors.append(f"Shot {i}: location '{shot.location}' has no locked visual identity.")
        unknown_props = [p for p in shot.props if p not in identities.get("prop", set())]
        if unknown_props:
            warnings.append(f"Shot {i}: props without a visual identity: {', '.join(unknown_props)}.")
        if not shot.location and shot.shot_type not in ("diagram", "text_card", "screen_capture"):
            warnings.append(f"Shot {i}: no location set.")
        if people is not None:
            for word in unplanned_people(shot, people):
                errors.append(f"Shot {i}: '{word}' appears in the shot but is not one of its characters, so nobody can "
                              "keep their look consistent. Make them a character (it then gets a portrait) and list "
                              "them in the shot, or remove them from the shot.")

    seen: dict[str, int] = {}
    for i, shot in enumerate(shots, start=1):
        key = _norm(shot.description)
        if key in seen:
            warnings.append(f"Shot {i} repeats the description of shot {seen[key]}.")
        seen.setdefault(key, i)
    for i in range(1, len(shots)):
        a, b = shots[i - 1], shots[i]
        if (a.shot_type, a.camera_angle, a.movement, sorted(a.characters)) == (b.shot_type, b.camera_angle, b.movement, sorted(b.characters)):
            warnings.append(f"Shots {i} and {i + 1} use an identical setup; consider varying the coverage.")
    if previous_last_shot is not None and shots and _norm(shots[0].description) == _norm(previous_last_shot.description):
        warnings.append("The first shot repeats the previous scene's last shot.")

    from app.quality.checks import not_a_picture   # B-31 (Phase 11.8)

    for i, shot in enumerate(shots, 1):
        effect = None if shot.shot_type == "text_card" else not_a_picture(shot.description)
        if effect:
            warnings.append(f"Shot {i}: '{shot.description[:80]}' describes a transition ('{effect}'), not a picture. "
                            "Describe what is visible and set the effect as the shot's transition.")

    on_screen = {c for shot in shots for c in shot.characters}
    missing_speakers = sorted(s for s in speaking_characters if s not in on_screen)
    if missing_speakers:
        warnings.append(f"Speaking characters never shown in this scene: {', '.join(missing_speakers)}.")

    total = sum(shot.duration_seconds for shot in shots)
    if target_seconds and not (0.75 * target_seconds <= total <= 1.25 * target_seconds):
        warnings.append(f"Shots total {total:.0f}s; the scene runs about {target_seconds:.0f}s.")

    return {"errors": errors, "warnings": warnings, "total_seconds": round(total, 1)}


# --------------------------------------------------------------- image spec

def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(text or "") if s.strip()]


def visual_only(text: str) -> tuple[str, list[str]]:
    """Drop sentences about sound; an image cannot show them. Keeps the first sentence if all would go."""
    sentences = _sentences(text)
    kept = [s for s in sentences if not _NON_VISUAL.search(s)]
    removed = [s for s in sentences if _NON_VISUAL.search(s)]
    if not kept and sentences:
        return sentences[0], removed[1:]
    return " ".join(kept), removed


def fit(text: str, words: int) -> str:
    """Trim to a word budget, preferring whole sentences."""
    out: list[str] = []
    for sentence in _sentences(text):
        if len(" ".join(out + [sentence]).split()) <= words:
            out.append(sentence)
        else:
            break
    if not out:  # first sentence alone is too long
        return " ".join((text or "").split()[:words]).rstrip(",;:")
    return " ".join(out)


def _mentioned(name: str, *texts: str) -> bool:
    haystack = " ".join(texts).lower()
    keywords = [w for w in re.findall(r"[a-z]+", name.lower()) if len(w) > 3]
    return any(w in haystack for w in keywords) if keywords else name.lower() in haystack


def _person(identity: dict) -> str:
    """'the woman (late 70s)' from a character's presentation and age; the name when neither is known."""
    noun = {"man": "man", "woman": "woman", "boy": "boy", "girl": "girl"}.get(identity.get("presentation") or "")
    if not noun:
        return identity.get("name") or "the person"
    age = (identity.get("age") or "").strip()
    return f"the {noun} ({age})" if age else f"the {noun}"


def build_image_spec(
    *,
    shot: Shot,
    shot_id: str,
    identities: dict[str, dict],      # name -> {id, version, kind, prompt_fragment}
    style: str,
    aspect_ratio: str,
    negative_prompt: str,
    disclosure_labels: dict[str, str],
    generated_image_label: str = "",
    composition_guidance: str = "",
    assembly: str = SPEC_ASSEMBLY,
) -> dict:
    """
    Deterministic, provider-independent image-generation specification (assembly v1.1).

    Order = priority: camera, what is visible, the shot's own lighting, then the identities that are
    actually in frame, then a short project style. Shot lighting comes before identity text so a
    shot-specific state (e.g. "beam dark") outweighs a location's general description.
    Props are included only when the shot's description or composition mentions them.
    """
    width, height = ASPECT_SIZES.get(aspect_ratio, ASPECT_SIZES["16:9"])
    description, removed = visual_only(shot.description)
    characters = [identities[n] for n in shot.characters if n in identities]
    current = assembly >= "1.3"      # storyboards planned before Phase 7.2 keep their exact prompts
    # a locked character named in the description is in frame even if the shot list forgot it
    # (Phase 7.2 live: "the vibrant paper boat" without the boat's identity came out orange)
    characters += [{**i, "name": n} for n, i in identities.items() if current and i["kind"] == "character"
                   and n not in shot.characters and re.search(rf"\b{re.escape(n.lower())}\b", shot.description.lower())]
    if assembly >= "1.4":
        # 1.4: "the fisherwoman's hands" is the character "Old fisherwoman" (stage-1 live run: her hands came out in
        # another person's sleeves). The name's last word counts when it is specific, not "man" or "woman".
        named = {c["name"] for c in characters} | set(shot.characters)
        for n, i in identities.items():
            head = n.lower().split()[-1] if n.split() else ""
            if (i["kind"] == "character" and n not in named and len(head) >= 5 and head not in _PERSON_WORDS
                    and re.search(rf"\b{re.escape(head)}(?:'s|s)?\b", shot.description.lower())):
                characters.append({**i, "name": n})
                named.add(n)
    location = identities.get(shot.location) if shot.location else None
    props_in_frame = [n for n in shot.props if n in identities and _mentioned(n, shot.description, shot.composition)]
    omitted_props = [n for n in shot.props if n not in props_in_frame]
    props = [identities[n] for n in props_in_frame]
    refs = [*characters, *([location] if location else []), *props]

    camera = ", ".join(filter(None, [
        f"{shot.shot_type.replace('_', ' ')} shot",
        f"{shot.camera_angle.replace('_', ' ')} angle",
        shot.framing, shot.lens and f"{shot.lens} lens",
    ]))
    native = aspect_ratio in ("9:16", "1:1") and composition_guidance
    # spec 1.3: a project style leads the prompt. At the end of 56-127-word prompts it barely registered
    # (Phase 7.2 live: a "Storybook watercolour" fable came out largely photographic).
    lead_style = current and style and f"{fit(style, BUDGET['style'])} style"
    parts = [
        lead_style,
        camera,
        native and fit(composition_guidance, 26),   # vertical/square: composed for the frame, not cropped later
        fit(description, BUDGET["description"]),
        shot.lighting and f"lighting: {fit(shot.lighting, BUDGET['lighting'])}",
        *[fit(r["prompt_fragment"], BUDGET["character"]) for r in characters],
        location and fit(location["prompt_fragment"], BUDGET["location"]),
        *[fit(r["prompt_fragment"], BUDGET["prop"]) for r in props],
        shot.composition and f"composition: {fit(shot.composition, BUDGET['composition'])}",
        not current and style and fit(style, BUDGET["style"]),      # pre-1.3: style last (unchanged)
    ]
    layout = []
    if assembly >= "1.4" and len(characters) >= 2:
        # 1.4: say who stands where, so each face reference can be confined to that part of the frame
        sides = ["on the left", "on the right"] if len(characters) == 2 else \
            ["on the left", *(["in the centre"] * (len(characters) - 2)), "on the right"]
        layout = [c.get("name") for c in characters]
        parts.append(", ".join(f"{_person(c)} {side}" for c, side in zip(characters, sides)))
    prompt = ". ".join(p.strip().rstrip(".") for p in parts if p and p.strip())
    seed = int(sha1(shot_id.encode()).hexdigest()[:8], 16)
    return {
        # 1.3 = style-led; 1.2 = native vertical/square composition; 1.1 = base assembly
        "spec_version": "1.3" if lead_style else ("1.2" if native else IMAGE_SPEC_VERSION),
        # Phase 11: the storyboard's assembly rules (1.4 = drawn from approved portraits, see SPEC_ASSEMBLY)
        "assembly": assembly,
        "character_layout": layout,
        "shot_id": shot_id,
        "prompt": prompt,
        "prompt_words": len(prompt.split()),
        "omitted_props": omitted_props,
        "removed_non_visual": removed,
        "negative_prompt": negative_prompt,
        "width": width,
        "height": height,
        "aspect_ratio": aspect_ratio if aspect_ratio in ASPECT_SIZES else "16:9",
        "seed": seed,
        "identity_refs": [{"id": r["id"], "kind": r["kind"], "name": n, "version": r["version"]}
                          for n, r in ((r["name"], r) for r in refs)],
        "reference_asset_ids": sorted({a for r in refs for a in r.get("reference_asset_ids", [])}),
        "provenance": shot.provenance,
        # every generated image gets a label when the workflow asks for one: an AI image is never real footage
        "disclosure_label": disclosure_labels.get(shot.provenance) or (generated_image_label or None),
        "on_screen_text": shot.on_screen_text or None,
    }
