"""
Screenplay scene contract and deterministic checks.

A scene is a heading plus an ordered list of elements:
  action      - what we see
  dialogue    - a character speaks (character required)
  narration   - voice-over (character optional, defaults to NARRATOR)
  transition  - CUT TO:, FADE OUT. etc.
"""

import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ElementType = Literal["action", "dialogue", "narration", "transition"]

MAX_ELEMENTS = 60
SPOKEN_WORDS_PER_SECOND = 2.5   # ~150 words per minute
ACTION_WORDS_PER_SECOND = 4.0   # action lines play faster than they read aloud
TIMING_LOW, TIMING_HIGH = 0.5, 1.5

NARRATOR_ALIASES = {"narrator", "narration", "voice-over", "voice over", "voiceover", "v.o.", "vo"}

TRANSITIONS = [
    "SMASH CUT TO:", "MATCH CUT TO:", "JUMP CUT TO:", "CUT TO BLACK.", "CUT TO:",
    "DISSOLVE TO:", "FADE TO BLACK.", "FADE OUT.", "FADE IN:", "FADE TO:", "INTERCUT WITH:",
]
_LEADING_PAREN = re.compile(r"^\(([^)]{1,120})\)\s*")

_HEADING = re.compile(r"^(INT\.|EXT\.|INT\./EXT\.|I/E\.?)\s+\S.*\s[-–—]\s+\S+", re.IGNORECASE)


class ScreenplayElement(BaseModel):
    type: ElementType
    character: str | None = Field(default=None, max_length=80)
    parenthetical: str | None = Field(default=None, max_length=120)
    text: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def _normalise(self):
        self.text = self.text.strip()
        if self.character is not None:
            self.character = self.character.strip() or None
        if self.parenthetical is not None:
            self.parenthetical = self.parenthetical.strip().strip("()").strip() or None
        if self.type == "dialogue" and not self.character:
            raise ValueError("dialogue needs a character")
        if self.type == "narration" and (not self.character or self.character.lower() in NARRATOR_ALIASES):
            self.character = "NARRATOR"
        if self.type in ("dialogue", "narration") and self.character:
            # Models often repeat the speaker inside the line: "Mara: (quietly) Hello."
            prefix = re.match(rf"^\s*{re.escape(self.character)}\s*(\(V\.?O\.?\))?\s*:\s*", self.text, re.IGNORECASE)
            if prefix:
                self.text = self.text[prefix.end():]
            paren = _LEADING_PAREN.match(self.text)
            if paren and self.type == "dialogue":
                self.parenthetical = self.parenthetical or paren.group(1).strip()
                self.text = self.text[paren.end():]
        if self.type == "transition":
            upper = self.text.upper()
            known = next((t for t in TRANSITIONS if upper.startswith(t)), None)
            self.text = known or upper  # drop trailing extras such as "SCENE 2: TITLE"
        if self.type in ("action", "transition"):
            self.character = None
            self.parenthetical = None
        if not self.text:
            raise ValueError("text cannot be empty")
        return self


class SceneContent(BaseModel):
    heading: str = Field(min_length=3, max_length=200)
    elements: list[ScreenplayElement] = Field(min_length=1, max_length=MAX_ELEMENTS)

    @model_validator(mode="after")
    def _heading(self):
        self.heading = self.heading.strip().upper()
        return self


def scene_json_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "heading": {"type": "string", "maxLength": 200},
            "elements": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "type": {"type": "string", "enum": ["action", "dialogue", "narration", "transition"]},
                        "character": {"type": "string", "maxLength": 80},
                        "parenthetical": {"type": "string", "maxLength": 120},
                        "text": {"type": "string", "maxLength": 2000},
                    },
                    # Every field is required so the model never omits a speaker;
                    # it writes "" where a field does not apply.
                    "required": ["type", "character", "parenthetical", "text"],
                },
            },
        },
        "required": ["heading", "elements"],
    }


def base_name(name: str) -> str:
    return re.sub(r"\s*\(.*?\)\s*", " ", name).strip().lower()


def estimate_seconds(content: SceneContent) -> int:
    spoken = sum(len(e.text.split()) for e in content.elements if e.type in ("dialogue", "narration"))
    action = sum(len(e.text.split()) for e in content.elements if e.type == "action")
    return max(1, round(spoken / SPOKEN_WORDS_PER_SECOND + action / ACTION_WORDS_PER_SECOND))


def _norm_line(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text.lower()).split())


def repeated_lines(content: SceneContent, previous: SceneContent | None) -> list[str]:
    """Spoken lines copied from the previous scene (the model is shown its ending for continuity)."""
    if previous is None:
        return []
    earlier = {_norm_line(e.text) for e in previous.elements if e.type in ("dialogue", "narration")}
    return [
        e.text for e in content.elements
        if e.type in ("dialogue", "narration") and len(e.text.split()) >= 4 and _norm_line(e.text) in earlier
    ]


def check_scene(
    content: SceneContent,
    planned_seconds: int,
    known_characters: set[str],
    previous: SceneContent | None = None,
) -> dict:
    """Deterministic checks. Errors block approval; warnings need acknowledgement."""
    errors: list[str] = []
    warnings: list[str] = []

    if not any(e.type in ("action", "dialogue", "narration") for e in content.elements):
        errors.append("The scene has no action, dialogue or narration.")

    if not _HEADING.match(content.heading):
        warnings.append(f"Heading '{content.heading}' is not in the form 'INT./EXT. LOCATION - TIME'.")

    known = {base_name(name) for name in known_characters} | {"narrator"}
    unknown = sorted({
        e.character for e in content.elements
        if e.type in ("dialogue", "narration") and e.character and base_name(e.character) not in known
    })
    if unknown:
        warnings.append(f"Speaking characters not in the production plan: {', '.join(unknown)}.")

    for line in repeated_lines(content, previous):
        warnings.append(f"Repeats a line from the previous scene: \"{line[:80]}\"")

    estimate = estimate_seconds(content)
    if planned_seconds and not (TIMING_LOW * planned_seconds <= estimate <= TIMING_HIGH * planned_seconds):
        warnings.append(f"Estimated running time {estimate}s; the plan allows {planned_seconds}s for this scene.")

    return {"errors": errors, "warnings": warnings, "estimated_seconds": estimate}


# ------------------------------------------------------------- Fountain export

def to_fountain(title: str, scenes: list[tuple[int, SceneContent]], credit: str = "") -> str:
    """Plain-text screenplay in the open Fountain format (fountain.io)."""
    lines = [f"Title: {title}"]
    if credit:
        lines.append(f"Credit: {credit}")
    lines += ["Source: CineForge AI Studio", ""]

    for _, scene in scenes:
        heading = scene.heading if _HEADING.match(scene.heading) else f".{scene.heading}"
        lines += [heading, ""]
        for element in scene.elements:
            if element.type == "action":
                lines += [element.text, ""]
            elif element.type == "transition":
                text = element.text.upper()
                lines += [text if text.endswith("TO:") else f"> {text}", ""]
            else:
                name = element.character.upper()
                if element.type == "narration" and "(V.O.)" not in name:
                    name = f"{name} (V.O.)"
                lines.append(name)
                if element.parenthetical:
                    lines.append(f"({element.parenthetical})")
                lines += [element.text, ""]
    return "\n".join(lines).rstrip() + "\n"
