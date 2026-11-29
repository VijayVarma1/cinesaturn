"""Prompts for scene-by-scene screenplay writing."""

from app.quality.prompt_rules import extra_rules
from app.director.prompts import system_prompt as director_system_prompt
from app.screenplay.schemas import SPOKEN_WORDS_PER_SECOND
from app.workflows.registry import WorkflowDefinition

SCREENWRITER_RULES = [
    "Write exactly one scene: the one described under 'Scene to write'.",
    "Start with a scene heading in the form 'INT. LOCATION - TIME' or 'EXT. LOCATION - TIME'.",
    "Use element types: action (what we see, present tense), dialogue (a named character speaks), "
    "narration (voice-over), transition (e.g. 'CUT TO:'). Use transitions sparingly.",
    "Only characters listed under 'Characters' may speak. Use their names exactly as written there.",
    "Every element has 'character' and 'parenthetical' fields. Every dialogue element MUST name its speaker in "
    "'character'. For narration use 'NARRATOR'. For action and transition use empty strings.",
    "Narration is voice-over the audience hears, not a description of the picture. Anything that happens on "
    "screen (sounds, light, movement) is action. Use narration only if the plan's narration style calls for it.",
    "Dialogue text is only the spoken words: no speaker name and no stage direction inside it; put a short "
    "direction such as 'quietly' in 'parenthetical'.",
    "A transition is only the transition itself, e.g. 'CUT TO:' - never the next scene's title.",
    "Show, don't tell: keep action lines short and visual; let subtext carry the emotion.",
    "Stay consistent with the previous scene and set up the next one. Continue from where it ended; never "
    "repeat its lines.",
]


def system_prompt(workflow: WorkflowDefinition) -> str:
    return (
        director_system_prompt(workflow).replace(
            "You are the AI Director of CineForge AI Studio",
            "You are the screenwriter of CineForge AI Studio",
        )
        + "\n\nScreenwriting rules:\n"
        + "\n".join(f"- {rule}" for rule in [*SCREENWRITER_RULES, *extra_rules("screenplay")])
        + ("\n\nConventions for this workflow:\n" + "\n".join(f"- {c}" for c in workflow.screenplay.conventions)
           if workflow.screenplay.conventions else "")
    )


def _scene_line(scene: dict) -> str:
    return f"Scene {scene['number']}: {scene['title']} — {scene['purpose']}"


def scene_prompt(
    *,
    title: str,
    concept: dict,
    plan: dict,
    scene: dict,
    previous_scene: dict | None,
    previous_ending: str | None,
    next_scene: dict | None,
    language: str | None,
    revision_notes: str | None = None,
    current_text: str | None = None,
) -> str:
    characters = "\n".join(f"- {c['name']}: {c['role']}. {c['description']}" for c in plan.get("characters", [])) or "- (none)"
    locations = "\n".join(f"- {l['name']}: {l['description']}" for l in plan.get("locations", [])) or "- (none)"
    target_words = max(20, round(scene["duration_seconds"] * SPOKEN_WORDS_PER_SECOND * 0.6))

    parts = [
        f"Film: {title}",
        f"Logline: {concept.get('logline', '')}",
        f"Tone: {concept.get('tone', '')} | Visual style: {concept.get('visual_style', '')}",
        f"Narration style: {plan.get('audio', {}).get('narration_style', '') or 'none specified'}",
        f"Language: {language or 'English'}",
        f"\nCharacters:\n{characters}",
        f"\nLocations:\n{locations}",
        "\nPrevious scene: " + (_scene_line(previous_scene) if previous_scene else "(this is the opening scene)"),
    ]
    if previous_ending:
        parts.append(f"The previous scene ended with: {previous_ending}")
    parts.append("Next scene: " + (_scene_line(next_scene) if next_scene else "(this is the final scene)"))
    parts.append(
        f"\nScene to write — {_scene_line(scene)}\n"
        f"Setting: {scene['setting']}\n"
        f"Characters present: {', '.join(scene.get('characters', [])) or 'none'}\n"
        f"Visual notes: {scene.get('visual_notes', '')}\n"
        f"Audio notes: {scene.get('audio_notes', '')}\n"
        f"Running time: {scene['duration_seconds']} seconds. Aim for roughly {target_words} spoken words "
        f"(dialogue plus narration) and brief action lines, so the scene plays in that time."
    )
    if revision_notes:
        parts.append(
            f"\nThis is a REVISION of the existing scene below. Apply these notes from the producer and keep "
            f"everything else that works:\n{revision_notes}\n\nCurrent version:\n{current_text}"
        )
    return "\n".join(parts)


def scene_as_text(content: dict) -> str:
    lines = [content.get("heading", "")]
    for e in content.get("elements", []):
        if e["type"] in ("dialogue", "narration"):
            lines.append(f"{e.get('character') or 'NARRATOR'}: {e['text']}")
        else:
            lines.append(e["text"])
    return "\n".join(lines)
