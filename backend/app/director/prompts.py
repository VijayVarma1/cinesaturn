"""
Prompt construction for the AI Director.

The platform-wide rules live here; workflow-specific direction comes
from the workflow definition's `director` block (guidance and
constraints), so adding a workflow does not require editing prompts.
"""

from app.quality.prompt_rules import extra_rules
from app.workflows.registry import WorkflowDefinition

CORE_RULES = [
    "Work only from the creative brief provided. Where the brief is silent, make reasonable creative choices and say so in 'risks'.",
    "Do not present invented facts about real people, real organisations, real incidents or real products as true.",
    "Respect the target duration: the amount of story must be achievable in that running time.",
    "Write in the language requested in the brief; if none is given, write in English.",
    "Return only JSON that matches the requested schema. No commentary outside the JSON.",
]


def _brief_lines(workflow: WorkflowDefinition, data: dict) -> str:
    labels = {field.key: field.label for field in workflow.brief_fields}
    lines = []
    for key, value in data.items():
        if isinstance(value, list):
            value = "; ".join(value)
        lines.append(f"- {labels.get(key, key)}: {value}")
    return "\n".join(lines) or "- (empty)"


def system_prompt(workflow: WorkflowDefinition) -> str:
    director = workflow.director
    parts = [
        "You are the AI Director of CineForge AI Studio, a professional film and video production platform.",
        f"Workflow: {workflow.name} ({workflow.category}).",
    ]
    if director and director.guidance:
        parts.append(director.guidance)
    rules = CORE_RULES + (director.constraints if director else []) + extra_rules("director")
    parts.append("Rules:\n" + "\n".join(f"{i}. {rule}" for i, rule in enumerate(rules, start=1)))
    audio = workflow.audio
    if audio.narration_style or audio.music_direction:
        parts.append("Audio conventions: " + " ".join(filter(None, [
            audio.narration_style and f"Narration: {audio.narration_style}",
            audio.music_direction and f"Music: {audio.music_direction}"])))
    return "\n\n".join(parts)


def concepts_prompt(
    workflow: WorkflowDefinition,
    project_title: str,
    brief: dict,
    count: int,
    direction: str = "",
) -> str:
    prompt = (
        f"Project: {project_title}\n\n"
        f"Approved creative brief:\n{_brief_lines(workflow, brief)}\n\n"
        f"Develop {count} distinct concepts for this production. Make them genuinely different, not variations "
        "of one idea: each concept must differ from the others in at least two of these - the explanation behind "
        "the central situation, the protagonist's goal, the narrative structure or point of view, and the ending. "
        "Keep every concept faithful to the brief's story concept.\n"
        "For each concept give: title; one-sentence logline; synopsis (at most 120 words); tone; visual style; "
        "structure (3 to 5 beats); key scenes (3 to 5 short items); brief_alignment (one entry per brief field "
        "you addressed, naming the field and how); risks or open questions (up to 3)."
    )
    if direction.strip():
        prompt += f"\n\nAdditional direction from the producer: {direction.strip()}"
    return prompt


def plan_prompt(
    workflow: WorkflowDefinition,
    project_title: str,
    brief: dict,
    concept: dict,
    target_seconds: int | None,
    stages: list[tuple[str, str]],
    direction: str = "",
) -> str:
    stage_lines = "\n".join(f"- {key}: {label}" for key, label in stages)
    duration = (
        f"{target_seconds} seconds ({target_seconds // 60} min {target_seconds % 60} s)"
        if target_seconds else "as stated in the brief"
    )
    prompt = (
        f"Project: {project_title}\n\n"
        f"Approved creative brief:\n{_brief_lines(workflow, brief)}\n\n"
        f"Selected concept:\n"
        f"- Title: {concept.get('title')}\n"
        f"- Logline: {concept.get('logline')}\n"
        f"- Synopsis: {concept.get('synopsis')}\n"
        f"- Tone: {concept.get('tone')}\n"
        f"- Visual style: {concept.get('visual_style')}\n"
        f"- Structure: {'; '.join(concept.get('structure', []))}\n\n"
        f"Create a production plan for this concept.\n"
        f"Target running time: {duration}. Scene durations must add up to this, and total_duration_seconds "
        f"must equal the sum of the scene durations.\n"
        f"Use at most 10 scenes, numbered from 1. Keep every text field to one or two sentences. "
        f"List every character who appears in a scene under 'characters'.\n"
        f"In 'stage_plan', give the objective and deliverables for these production stages, using exactly "
        f"these stage keys:\n{stage_lines}"
    )
    if direction.strip():
        prompt += f"\n\nAdditional direction from the producer: {direction.strip()}"
    return prompt
