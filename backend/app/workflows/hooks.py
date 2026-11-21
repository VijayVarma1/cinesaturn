"""
Named hooks that a workflow definition can reference by name (e.g. director.plan_source). The shared engines
call hooks; domain modules (such as app.lfi) are imported only when a workflow asks for them, so the shared
engines never depend on any one domain.
"""

from importlib import import_module

HOOKS = {
    "learning_narrative": "app.lfi.service:approved_narrative_plan",       # -> DirectorOutput | None
    "lfi_verified_findings": "app.lfi.service:verified_findings_available",  # -> bool
}


def resolve(name: str):
    if name not in HOOKS:
        raise KeyError(f"Unknown workflow hook '{name}'")
    module, attr = HOOKS[name].split(":")
    return getattr(import_module(module), attr)
