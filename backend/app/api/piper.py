"""Piper text-to-speech management: runtime, voice library, test synthesis (Settings -> Piper text-to-speech).

Long operations (runtime install/repair/update, voice install) run in the background; GET /api/piper reports the
task's progress. Downloads happen only through these endpoints, i.e. when the user presses the button."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.voice import piper

router = APIRouter(prefix="/api/piper", tags=["Piper"])


def _call(fn, *args):
    try:
        return fn(*args)
    except piper.PiperError as exc:
        raise HTTPException(status_code=exc.status, detail={"code": exc.code, "message": exc.message}) from exc


@router.get("")
def get_status():
    return piper.status()


@router.post("/runtime/install", status_code=202)
def install_runtime():
    return _call(piper.run_in_background, "install", "runtime", piper.install_runtime, False)


@router.post("/runtime/repair", status_code=202)
def repair_runtime():
    return _call(piper.run_in_background, "repair", "runtime", piper.install_runtime, True)


@router.post("/runtime/update", status_code=202)
def update_runtime():
    return _call(piper.run_in_background, "update", "runtime", piper.install_runtime, False)


@router.post("/runtime/validate")
def validate_runtime():
    return _call(piper.validate_runtime)


@router.delete("/runtime")
def uninstall_runtime():
    return _call(piper.uninstall_runtime)


@router.get("/catalogue")
def get_catalogue(q: str = "", language: str = "", quality: str = ""):
    return _call(piper.catalogue, q[:100], language[:16], quality[:10])


@router.post("/catalogue/refresh", status_code=202)
def refresh_catalogue():
    return _call(piper.run_in_background, "catalogue", "voices.json", piper.refresh_catalogue)


@router.get("/voices")
def list_voices():
    return piper.installed_voices()


@router.post("/voices/{key}/install", status_code=202)
def install_voice(key: str):
    return _call(piper.run_in_background, "voice", key, piper.install_voice, key)


@router.post("/voices/{key}/validate")
def validate_voice(key: str):
    return _call(piper.validate_voice, key)


@router.delete("/voices/{key}")
def remove_voice(key: str):
    return _call(piper.remove_voice, key)


class TestIn(BaseModel):
    text: str = Field(default="", max_length=500)
    settings: dict = Field(default_factory=dict)


@router.post("/voices/{key}/test")
def test_voice(key: str, body: TestIn):
    return _call(piper.test_voice, key, body.text, body.settings)


@router.get("/previews/{name}")
def preview_file(name: str):
    return FileResponse(_call(piper.preview_path, name), media_type="audio/wav")
