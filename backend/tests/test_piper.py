"""Piper runtime manager, voice library and Voice Studio integration.

No network: downloads use file:// URLs to fixtures built here (urllib handles them like the real HTTPS sources), with
real SHA-256/MD5 values. The Windows interpreter is replaced by this Python running a fake worker that writes real
WAV files, so the whole pipeline (process, files, measurements, stitching, library) is exercised."""
import hashlib
import json
import os
import sys
import wave
import zipfile
from pathlib import Path

import pytest

from app.editing import ffmpeg
from app.voice import piper

needs_ffmpeg = pytest.mark.skipif(not ffmpeg.discover().get("path"), reason="FFmpeg not installed")

FAKE_WORKER = r'''
import json, sys, wave, struct, math, time
req = json.load(sys.stdin)
if req.get("selftest"):
    print(json.dumps({"ok": True, "piper": "1.9.0", "onnxruntime": "1.32.0", "providers": ["CPUExecutionProvider"], "python": "3.12.10"}))
    sys.exit(0)
if "CRASH" in req["items"][0]["text"]:
    sys.exit(3)
cfg = json.load(open(req["config"]))
rate = cfg["audio"]["sample_rate"]
out = []
for item in req["items"]:
    secs = max(0.4, len(item["text"]) / 14.0) * float(req["settings"].get("length_scale", 1.0))
    n = int(secs * rate)
    with wave.open(item["out"], "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(i * 0.05))) for i in range(n)))
    out.append({"out": item["out"], "seconds": round(n / rate, 3), "wall_s": 0.01})
print(json.dumps({"ok": True, "load_s": 0.01, "sample_rate": rate, "results": out, "cpu_s": 0.02, "peak_ram_mb": None}))
'''


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


@pytest.fixture
def proot(tmp_path, monkeypatch):
    root = tmp_path / "piper"
    monkeypatch.setattr(piper, "root", lambda: root)
    monkeypatch.setattr(piper, "_legacy_exe", lambda: None)
    # the fake embeddable package holds no real interpreter: its start-up self-test is simulated
    monkeypatch.setattr(piper, "_selftest", lambda py, worker: {"ok": True, "piper": "1.9.0", "onnxruntime": "1.32.0",
                                                               "providers": ["CPUExecutionProvider"], "python": "3.12.10"})
    return root


def _fake_runtime_sources(tmp: Path, monkeypatch):
    """A python 'embeddable' zip and three wheels, served as file:// URLs with their real hashes."""
    src = tmp / "src"
    src.mkdir()
    pyzip = src / "python-embed.zip"
    with zipfile.ZipFile(pyzip, "w") as z:
        z.writestr("python312._pth", "python312.zip\n.\n")
        z.writestr("python.exe", "fake")
    wheels = []
    for name in ("piper_tts", "onnxruntime", "numpy"):
        whl = src / f"{name}-1.0-py3-none-any.whl"
        with zipfile.ZipFile(whl, "w") as z:
            z.writestr(f"{name}/__init__.py", "")
            z.writestr(f"{name}-1.0.dist-info/METADATA", "Name: x\n")
            z.writestr(f"{name}-1.0.data/purelib/{name}_extra.py", "")
        wheels.append((name, "1.0", "TEST", whl.as_uri(), _sha(whl), whl.stat().st_size))
    monkeypatch.setattr(piper, "PYTHON", {**piper.PYTHON, "url": pyzip.as_uri(), "sha256": _sha(pyzip)})
    monkeypatch.setattr(piper, "WHEELS", wheels)
    return pyzip, wheels


def _make_runnable(monkeypatch):
    """Run the runtime's worker with this test's own Python (the fake package has no interpreter) and the fake worker."""
    monkeypatch.setattr(piper, "python_exe", lambda: Path(sys.executable))
    monkeypatch.setattr(piper, "WORKER", FAKE_WORKER)
    (piper.runtime_dir() / "worker.py").write_text(FAKE_WORKER, encoding="utf-8")
    m = piper.runtime_manifest()
    m["validation"] = {"ok": True, "piper": "1.9.0", "at": "now"}
    (piper.runtime_dir() / "runtime.json").write_text(json.dumps(m), encoding="utf-8")


def _install_runtime(tmp_path, monkeypatch):
    _fake_runtime_sources(tmp_path, monkeypatch)
    piper.install_runtime()
    _make_runnable(monkeypatch)


def _voice_fixtures(tmp: Path, monkeypatch, card="* License: https://creativecommons.org/licenses/by/4.0/\n"):
    base = tmp / "voices_repo"
    folder = base / "en" / "en_GB" / "testvoice" / "medium"
    folder.mkdir(parents=True)
    onnx = folder / "en_GB-testvoice-medium.onnx"
    onnx.write_bytes(os.urandom(4096))
    cfg = folder / "en_GB-testvoice-medium.onnx.json"
    cfg.write_text(json.dumps({"audio": {"sample_rate": 22050}, "num_speakers": 1, "espeak": {"voice": "en-gb"},
                               "inference": {"length_scale": 1.0, "noise_scale": 0.667, "noise_w": 0.8},
                               "language": {"code": "en_GB"}}), encoding="utf-8")
    mc = folder / "MODEL_CARD"
    mc.write_text("# Model card for testvoice (medium)\n* Language: en_GB\n## Dataset\n" + card, encoding="utf-8")
    rel = "en/en_GB/testvoice/medium/"
    files = {rel + p.name: {"size_bytes": p.stat().st_size, "md5_digest": _md5(p)} for p in (onnx, cfg, mc)}
    catalogue = {"en_GB-testvoice-medium": {
        "key": "en_GB-testvoice-medium", "name": "testvoice", "quality": "medium", "num_speakers": 1,
        "language": {"code": "en_GB", "family": "en", "region": "GB", "name_native": "English",
                     "name_english": "English", "country_english": "Great Britain"},
        "speaker_id_map": {}, "files": files, "aliases": []},
        # catalogue metadata wins over a misleading file name
        "de_DE-misleading-high": {"key": "de_DE-misleading-high", "name": "misleading", "quality": "low",
                                  "num_speakers": 2, "language": {"code": "fr_FR", "family": "fr", "region": "FR",
                                                                  "name_english": "French", "country_english": "France"},
                                  "speaker_id_map": {"a": 0, "b": 1}, "files": {}, "aliases": []}}
    (base / "voices.json").write_text(json.dumps(catalogue), encoding="utf-8")
    monkeypatch.setattr(piper, "VOICES_BASE", base.as_uri() + "/")
    monkeypatch.setattr(piper, "CATALOGUE_URL", (base / "voices.json").as_uri())
    return folder


# ----------------------------------------------------------------- licences

@pytest.mark.parametrize("card,lid,commercial", [
    ("* License: https://creativecommons.org/licenses/by/4.0/", "CC BY", True),
    ("* License: CC BY-NC-SA 4.0", "CC BY-NC-SA (non-commercial, share-alike)", False),
    ("* License: https://creativecommons.org/licenses/by-nc/4.0/", "CC BY-NC (non-commercial)", False),
    ("* License: https://www.cstr.ed.ac.uk/projects/blizzard/2011/lessac_blizzard2011/license.html", "Blizzard Challenge licence (research only)", False),
    ("* License: CC0 (public domain)", "CC0 / public domain", True),
    ("* License: https://creativecommons.org/licenses/by-sa/4.0/", "CC BY-SA", True),
])
def test_licences_are_classified_from_the_model_card(card, lid, commercial):
    lic = piper.classify_licence("# card\n" + card)
    assert lic["id"] == lid and lic["commercial_use"] is commercial and lic["status"] == "recognised"


def test_unknown_or_missing_licence_is_never_guessed():
    assert piper.classify_licence("* License: Some custom terms")["status"] == "not_recognised"
    none = piper.classify_licence("# Model card without terms")
    assert none["status"] == "not_found" and none["commercial_use"] is None


# ----------------------------------------------------------------- runtime

def test_runtime_install_verifies_hashes_and_keeps_to_its_folder(proot, tmp_path, monkeypatch):
    pyzip, wheels = _fake_runtime_sources(tmp_path, monkeypatch)
    assert piper.runtime_status()["state"] == "not_installed"
    m = piper.install_runtime()
    site = piper.runtime_dir() / "python" / "site-packages"
    assert (site / "piper_tts" / "__init__.py").exists() and (site / "numpy_extra.py").exists()
    assert "site-packages" in (piper.runtime_dir() / "python" / "python312._pth").read_text()
    assert m["runtime_id"] == piper.RUNTIME_ID and len(m["packages"]) == 3
    assert not (proot / "downloads").exists()          # verified downloads removed
    assert all(proot in p.parents for p in proot.rglob("*"))


def test_runtime_download_with_wrong_hash_is_refused(proot, tmp_path, monkeypatch):
    _fake_runtime_sources(tmp_path, monkeypatch)
    monkeypatch.setattr(piper, "PYTHON", {**piper.PYTHON, "sha256": "0" * 64})
    with pytest.raises(piper.PiperError) as exc:
        piper.install_runtime()
    assert exc.value.code == "integrity"
    assert not piper.runtime_dir().exists()
    assert not list(proot.rglob("*.partial"))


def test_network_failure_is_reported_clearly(proot, monkeypatch):
    monkeypatch.setattr(piper, "PYTHON", {**piper.PYTHON, "url": "http://127.0.0.1:9/none.zip"})
    monkeypatch.setattr(piper, "TIMEOUT_S", 2)
    with pytest.raises(piper.PiperError) as exc:
        piper.install_runtime()
    assert exc.value.code == "network" and "offline" in exc.value.message


def test_damaged_runtime_is_detected_and_repair_restores_it(proot, tmp_path, monkeypatch):
    _install_runtime(tmp_path, monkeypatch)
    import shutil
    shutil.rmtree(piper.runtime_dir() / "python" / "site-packages" / "onnxruntime")
    st = piper.runtime_status()
    assert st["state"] == "damaged" and "onnxruntime" in " ".join(st["problems"])
    piper.install_runtime(repair=True)
    _make_runnable(monkeypatch)
    assert piper.runtime_status()["state"] == "ready"


def test_uninstall_removes_the_runtime_only(proot, tmp_path, monkeypatch):
    _install_runtime(tmp_path, monkeypatch)
    _voice_fixtures(tmp_path, monkeypatch)
    piper.refresh_catalogue()
    piper.install_voice("en_GB-testvoice-medium")
    res = piper.uninstall_runtime()
    assert res["removed"] and not piper.runtime_dir().exists()
    assert piper.installed_voices()[0]["key"] == "en_GB-testvoice-medium"


# ----------------------------------------------------------------- catalogue and voices

def test_catalogue_metadata_comes_from_the_catalogue_not_file_names(proot, tmp_path, monkeypatch):
    _voice_fixtures(tmp_path, monkeypatch)
    assert piper.catalogue()["total"] == 0          # nothing until the user refreshes
    piper.refresh_catalogue()
    cat = piper.catalogue()
    v = next(x for x in cat["voices"] if x["key"] == "de_DE-misleading-high")
    assert v["language_code"] == "fr_FR" and v["quality"] == "low" and v["speakers"] == 2
    assert [x["key"] for x in piper.catalogue(language="en")["voices"]] == ["en_GB-testvoice-medium"]
    assert [x["key"] for x in piper.catalogue(q="great britain")["voices"]] == ["en_GB-testvoice-medium"]
    assert piper.catalogue(quality="high")["voices"] == []


def test_voice_install_validates_before_it_is_selectable(proot, tmp_path, monkeypatch):
    _voice_fixtures(tmp_path, monkeypatch)
    piper.refresh_catalogue()
    v = piper.install_voice("en_GB-testvoice-medium")       # no runtime yet: installed, not validated
    assert v["state"] == "not_validated" and not v["selectable"]
    assert v["sample_rate"] == 22050 and v["licence"]["id"] == "CC BY" and v["licence"]["commercial_use"] is True
    assert set(v["sha256"]) == {"en_GB-testvoice-medium.onnx", "en_GB-testvoice-medium.onnx.json", "MODEL_CARD"}
    _install_runtime(tmp_path, monkeypatch)
    v = piper.validate_voice("en_GB-testvoice-medium")
    assert v["selectable"] and v["validation"]["ok"] and v["validation"]["sample_rate"] == 22050


def test_corrupt_or_missing_voice_files_are_rejected(proot, tmp_path, monkeypatch):
    folder = _voice_fixtures(tmp_path, monkeypatch)
    piper.refresh_catalogue()
    good = (folder / "en_GB-testvoice-medium.onnx").read_bytes()
    (folder / "en_GB-testvoice-medium.onnx").write_bytes(b"x" * len(good))    # same size, wrong MD5
    with pytest.raises(piper.PiperError) as exc:
        piper.install_voice("en_GB-testvoice-medium")
    assert exc.value.code == "integrity" and piper.installed_voices() == []
    (folder / "en_GB-testvoice-medium.onnx").write_bytes(good)
    _install_runtime(tmp_path, monkeypatch)
    piper.install_voice("en_GB-testvoice-medium")
    installed = piper.voices_dir() / "en_GB-testvoice-medium"
    (installed / "en_GB-testvoice-medium.onnx").write_bytes(b"tampered")
    with pytest.raises(piper.PiperError):
        piper.validate_voice("en_GB-testvoice-medium")
    assert not piper.voice("en_GB-testvoice-medium")["selectable"]
    (installed / "en_GB-testvoice-medium.onnx").unlink()
    assert piper.voice("en_GB-testvoice-medium")["state"] == "missing_files"
    assert piper.remove_voice("en_GB-testvoice-medium")["removed"]
    assert piper.installed_voices() == []


def test_invalid_voice_ids_are_refused(proot):
    for bad in ("../x", "a/b", ""):
        with pytest.raises(piper.PiperError):
            piper.remove_voice(bad)


# ----------------------------------------------------------------- synthesis

def _ready_voice(tmp_path, monkeypatch):
    _install_runtime(tmp_path, monkeypatch)
    _voice_fixtures(tmp_path, monkeypatch)
    piper.refresh_catalogue()
    return piper.install_voice("en_GB-testvoice-medium")


def test_test_synthesis_works_offline_and_reports_timing(proot, tmp_path, monkeypatch):
    _ready_voice(tmp_path, monkeypatch)
    import urllib.request

    def no_network(*a, **k):
        raise AssertionError("network used")
    monkeypatch.setattr(urllib.request, "urlopen", no_network)
    r = piper.test_voice("en_GB-testvoice-medium", "Hello from Cinesaturn.", {"speed": 1.0})
    assert r["seconds"] > 0.3 and r["sample_rate"] == 22050 and r["real_time_factor"] is not None
    assert piper.preview_path(r["file"]).exists()


def test_crashed_worker_is_reported(proot, tmp_path, monkeypatch):
    _ready_voice(tmp_path, monkeypatch)
    with pytest.raises(piper.PiperError) as exc:
        piper.test_voice("en_GB-testvoice-medium", "CRASH", {})
    assert exc.value.code == "crashed"


def test_speech_provider_uses_validated_voices_only(proot, tmp_path, monkeypatch):
    from app.ai.providers.tts import PiperProvider
    prov = PiperProvider.__new__(PiperProvider)
    assert prov.health()["status"] == "offline"
    _ready_voice(tmp_path, monkeypatch)
    assert prov.health()["status"] == "online"
    assert prov.voices() == [{"id": "en_GB-testvoice-medium", "name": "testvoice (English, medium)",
                              "culture": "en-GB", "gender": ""}]
    out = tmp_path / "line.wav"
    info = prov.synthesize("A line of dialogue.", "en_GB-testvoice-medium", {"speed": 1.0}, out)
    assert out.exists() and info["engine"] == "piper"


@needs_ffmpeg
def test_voice_studio_generates_long_text_with_piper_on_the_cpu(client, proot, tmp_path, monkeypatch):
    from app.ai import gpu
    from app.core.database import SessionLocal
    from app.voice import generation, library
    from app.models.project import Project

    _ready_voice(tmp_path, monkeypatch)
    monkeypatch.setattr(gpu, "acquire", lambda *a, **k: (_ for _ in ()).throw(AssertionError("GPU used")))
    sentences = [f"This is sentence number {i}, with punctuation; it must stay in order." for i in range(1, 31)]
    text = " ".join(sentences[:15]) + "\n\n" + " ".join(sentences[15:])
    with SessionLocal() as db:
        p = Project(title="Piper test", genre="Story", description="", status="Draft")
        db.add(p)
        db.commit()
        a = generation.create(db, {"engine_id": "piper", "text": text, "language": "en",
                                   "settings": {"piper_voice": "en_GB-testvoice-medium", "speed": 1.0}})
        assert a.profile_id is None and a.engine_id == "piper" and a.status == "queued"
        aid, pid = a.id, p.id
    generation.run(aid)
    with SessionLocal() as db:
        a = generation.get(db, aid)
        assert a.status == "ready", a.error
        assert a.checks["order_ok"] is True
        joined = " ".join(s["text"] for s in a.segments)
        assert joined.replace("\n", " ").split() == text.replace("\n", " ").split()   # nothing missing or doubled
        assert a.checks["performance"]["device"] == "cpu"
        ser = generation.serialize(db, a)
        assert ser["engine_label"].startswith("Piper") and ser["profile_deleted"] is False
        asset = library.save_to_project(db, a, pid)
        assert asset.kind == "audio" and asset.generation["provider"] == "piper"
        assert "dataset licence" in asset.spec["licence_meaning"]
    r = client.get("/api/voice/library", params={"q": "sentence number"})
    assert r.status_code == 200 and any(x["id"] == aid for x in r.json())


def test_piper_generation_refuses_unvalidated_voices(client, proot, tmp_path, monkeypatch):
    from app.core.database import SessionLocal
    from app.voice import generation
    _voice_fixtures(tmp_path, monkeypatch)
    piper.refresh_catalogue()
    piper.install_voice("en_GB-testvoice-medium")
    with SessionLocal() as db, pytest.raises(generation.GenerationError):
        generation.create(db, {"engine_id": "piper", "text": "Hello.", "language": "en",
                               "settings": {"piper_voice": "en_GB-testvoice-medium"}})


def test_api_status_and_validation_errors(client, proot):
    r = client.get("/api/piper")
    assert r.status_code == 200
    body = r.json()
    assert body["runtime"]["state"] == "not_installed" and body["voices"] == []
    assert "CPU" in body["runtime"]["execution"]
    assert client.post("/api/piper/runtime/validate").status_code == 409
    assert client.delete("/api/piper/voices/..%2Fx").status_code in (404, 422)
    assert client.post("/api/piper/voices/unknown-voice/install").status_code == 202   # background; fails cleanly
    import time
    for _ in range(50):
        t = client.get("/api/piper").json()["task"]
        if t["state"] != "running":
            break
        time.sleep(0.05)
    assert t["state"] == "failed" and "catalogue" in t["error"]


def test_worker_script_is_refreshed_in_an_installed_runtime(proot, tmp_path, monkeypatch):
    _install_runtime(tmp_path, monkeypatch)
    (piper.runtime_dir() / "worker.py").write_text("old", encoding="utf-8")
    piper._ensure_worker()
    assert (piper.runtime_dir() / "worker.py").read_text(encoding="utf-8") == piper.WORKER


def test_real_worker_script_is_valid_python():
    import ast
    monkey_free = piper.__dict__["WORKER"] if "FAKE" not in piper.WORKER else None
    ast.parse(monkey_free or "")
