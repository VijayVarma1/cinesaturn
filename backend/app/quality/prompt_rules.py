"""Phase 11.8: extra prompt rules a person has approved (config/prompt_rules.json).

The overnight prompt-tuning tool (tools/prompt_tuning) only PROPOSES rules; it writes them to its report folder and
never changes this file. A person reads the proposal and copies the rules they accept here:

    {"storyboard": ["..."], "visual_identity": ["..."], "screenplay": ["..."], "director": ["..."]}

Missing file or a bad entry = no extra rules (the built-in prompts are unchanged).
"""

import json
import logging

from app.core.config import CONFIG_DIR

_log = logging.getLogger(__name__)
TASKS = ("director", "screenplay", "visual_identity", "storyboard")
FILE = "prompt_rules.json"
MAX_RULES, MAX_CHARS = 12, 300


def load(path=None) -> dict[str, list[str]]:
    path = path or CONFIG_DIR / FILE
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        _log.warning("%s ignored: %s", path, exc)
        return {}
    return {task: [str(r).strip()[:MAX_CHARS] for r in (data.get(task) or []) if str(r).strip()][:MAX_RULES]
            for task in TASKS if isinstance(data.get(task), list)}


def extra_rules(task: str) -> list[str]:
    return load().get(task, [])
