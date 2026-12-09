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
        "structure (3 to 5 beats); key scenes (3 to 5 short items); characters (the main characters, at most 4, "
        "each with a one-sentence description); brief_alignment (one entry per brief field you addressed, naming "
        "the field and how); risks or open questions (up to 3)."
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
        f"Approved concept (version {concept.get('version', 1)}; follow it faithfully - its story, characters, "
        f"key scenes, tone and visual direction were approved by the producer):\n"
        f"{concept_text(concept)}\n\n"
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


def concept_text(concept: dict) -> str:
    """The full concept as the model should read it (every field a person may have edited)."""
    lines = [
        f"- Title: {concept.get('title', '')}",
        f"- Logline: {concept.get('logline', '')}",
        f"- Narrative: {concept.get('synopsis', '')}",
        f"- Tone: {concept.get('tone', '')}",
        f"- Visual style: {concept.get('visual_style', '')}",
        f"- Structure: {'; '.join(concept.get('structure', []))}",
        f"- Key scenes: {'; '.join(concept.get('key_scenes', []))}",
    ]
    characters = concept.get("characters") or []
    if characters:
        lines.append("- Characters: " + "; ".join(
            f"{c.get('name', '')}: {c.get('description', '')}".strip(": ") for c in characters))
    if concept.get("risks"):
        lines.append(f"- Open questions: {'; '.join(concept['risks'])}")
    return "\n".join(lines)


def refine_prompt(workflow: WorkflowDefinition, project_title: str, brief: dict, concept: dict, instruction: str) -> str:
    return (
        f"Project: {project_title}\n\n"
        f"Approved creative brief:\n{_brief_lines(workflow, brief)}\n\n"
        f"Current concept:\n{concept_text(concept)}\n\n"
        f"The producer asks you to revise this concept: {instruction.strip()}\n\n"
        "Revise the concept accordingly. Keep everything the instruction does not ask you to change (title, "
        "characters, scenes and style stay unless the instruction concerns them). Stay faithful to the brief. "
        "Return the complete revised concept with every field filled, and in revision_summary say in one sentence "
        "what you changed."
    )


def regenerate_prompt(
    workflow: WorkflowDefinition, project_title: str, brief: dict, others: list[dict], replacing: dict, direction: str = ""
) -> str:
    other_lines = "\n".join(f"- {c.get('title', '')}: {c.get('logline', '')}" for c in others) or "- (none)"
    prompt = (
        f"Project: {project_title}\n\n"
        f"Approved creative brief:\n{_brief_lines(workflow, brief)}\n\n"
        f"The producer wants to replace this concept with a new one:\n- {replacing.get('title', '')}: "
        f"{replacing.get('logline', '')}\n\n"
        f"The other concepts, which stay as they are:\n{other_lines}\n\n"
        "Develop one new concept that is faithful to the brief and genuinely different from the concept being "
        "replaced and from the other concepts. Give: title; one-sentence logline; synopsis (at most 150 words); "
        "tone; visual style; structure (3 to 5 beats); key scenes (3 to 5); characters (at most 4, one sentence "
        "each); brief_alignment; risks or open questions (up to 3); and in revision_summary one sentence on how "
        "it differs from the replaced concept."
    )
    if direction.strip():
        prompt += f"\n\nAdditional direction from the producer: {direction.strip()}"
    return prompt
