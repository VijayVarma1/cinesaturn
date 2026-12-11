"""Multi-model image generation: discovery, validation, per-shot model choice, regeneration with a model switch."""

import json
import os
import struct
from pathlib import Path

import httpx
import pytest

from app.ai.providers.comfyui import ComfyUIProvider, forget_reference_graphs
from app.core import config as cfg
from app.images import model_registry as reg
from tests.test_images_gpu import FakeComfy, approved_storyboard_project, engines  # noqa: F401  (fixture)

ROOT = Path(os.environ["CINEFORGE_IMAGE_MODEL_ROOT"])
SDXL_KEYS = ["conditioner.embedders.0.transformer.text_model.x", "conditioner.embedders.1.model.y",
             "model.diffusion_model.label_emb.0.0.weight", "model.diffusion_model.input_blocks.0.0.weight",
             "first_stage_model.decoder.conv_in.weight"]
JUG = "juggernautXL_ragnarok.safetensors"
RV = "RealVisXL_V5.0_fp16.safetensors"


def fake_checkpoint(name, keys=SDXL_KEYS, folder="checkpoints", pad=0, meta=None):
    header = {k: {"dtype": "F16", "shape": [1], "data_offsets": [0, 2]} for k in keys}
    if meta:
        header["__metadata__"] = meta
    raw = json.dumps(header).encode()
    p = ROOT / "models" / folder / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(struct.pack("<Q", len(raw)) + raw + b"\x00\x00" + b"\x00" * pad)
    return p


@pytest.fixture
def models_dir():
    import shutil
    shutil.rmtree(ROOT / "models", ignore_errors=True)
    (cfg.CONFIG_DIR / reg.STATE_FILE).unlink(missing_ok=True)
    reg._LAST_SCAN.update(at=0.0, models=None)
    for f in ("ip-adapter-plus_sdxl_vit-h.safetensors", "ip-adapter-plus-face_sdxl_vit-h.safetensors"):
        fake_checkpoint(f, ["x"], folder="ipadapter")
    fake_checkpoint("CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors", ["x"], folder="clip_vision")
    forget_reference_graphs()
    # the shipped catalogue pins RealVisXL's real SHA-256; these fake files are not it (see the checksum test)
    shipped = json.loads((cfg.BACKEND_DIR / "config" / reg.CATALOG_FILE).read_text(encoding="utf-8"))
    shipped["models"][RV].pop("sha256", None)
    (cfg.CONFIG_DIR / reg.CATALOG_FILE).write_text(json.dumps(shipped), encoding="utf-8")
    yield ROOT / "models"
    (cfg.CONFIG_DIR / reg.CATALOG_FILE).unlink(missing_ok=True)
    shutil.rmtree(ROOT / "models", ignore_errors=True)
    (cfg.CONFIG_DIR / reg.STATE_FILE).unlink(missing_ok=True)
    reg._LAST_SCAN.update(at=0.0, models=None)


def by_key(items):
    return {m["key"]: m for m in items}


def test_discovery_classifies_models_and_never_presents_untested_ones_as_ready(models_dir):
    fake_checkpoint(JUG)
    fake_checkpoint(RV)
    fake_checkpoint("someNewSDXL_v2.safetensors", meta={"modelspec.title": "Some New SDXL"})
    fake_checkpoint("sd15_model.safetensors", ["cond_stage_model.transformer.text_model.x", "model.diffusion_model.input_blocks.0.0.weight"])
    fake_checkpoint("flux_dev.safetensors", ["double_blocks.0.img_attn.qkv.weight"])
    fake_checkpoint("unet_only_sdxl.safetensors", ["model.diffusion_model.label_emb.0.0.weight", "model.diffusion_model.input_blocks.0.0.weight"])
    fake_checkpoint("no_vae_sdxl.safetensors", SDXL_KEYS[:-1])
    (models_dir / "checkpoints" / "downloading.safetensors.partial").write_bytes(b"x")
    (models_dir / "checkpoints" / "junk.safetensors").write_bytes(b"not a model")
    m = by_key(reg.scan())
    assert "downloading.safetensors.partial" not in m
    assert m[RV]["display_name"] == "RealVisXL V5.0" and m[RV]["licence"].startswith("CreativeML Open RAIL++-M")
    assert m[RV]["status"] == reg.AVAILABLE and m[RV]["selectable"] is False          # not trusted before a test
    assert m["someNewSDXL_v2.safetensors"]["display_name"] == "Some New SDXL"         # its own metadata
    assert m["someNewSDXL_v2.safetensors"]["version"] == "Unknown" and m["someNewSDXL_v2.safetensors"]["licence"] == "Unknown"
    assert "not calibrated" in m["someNewSDXL_v2.safetensors"]["settings_source"]
    assert m["sd15_model.safetensors"]["status"] == reg.UNSUPPORTED
    assert m["flux_dev.safetensors"]["status"] == reg.UNSUPPORTED
    assert m["unet_only_sdxl.safetensors"]["status"] == reg.INCOMPATIBLE
    assert m["no_vae_sdxl.safetensors"]["status"] == reg.MISSING_DEPENDENCIES and "vae" in m["no_vae_sdxl.safetensors"]["detail"]
    assert m["junk.safetensors"]["status"] == reg.FAILED
    assert m[JUG]["default"] is True and "ai_providers.json" in m[JUG]["settings_source"]


def test_missing_dependency_is_reported(models_dir):
    fake_checkpoint(RV)
    (models_dir / "clip_vision" / "CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors").unlink()
    m = by_key(reg.scan())[RV]
    assert m["status"] == reg.MISSING_DEPENDENCIES and "clip_vision" in m["detail"]


def test_headers_are_cached_and_reread_only_when_the_file_changes(models_dir, monkeypatch):
    p = fake_checkpoint(RV)
    reg.scan()
    calls = []
    real = reg.inspect_header
    monkeypatch.setattr(reg, "inspect_header", lambda path: calls.append(path) or real(path))
    reg.scan()
    assert calls == []
    fake_checkpoint(RV, pad=10)          # the file changed (size)
    os.utime(p, (1, 1))
    reg.scan()
    assert len(calls) == 1


def test_validation_runs_a_real_generation_and_moved_files_are_detected(models_dir, engines):  # noqa: F811
    comfy, _ = engines
    p = fake_checkpoint("someNewSDXL_v2.safetensors")
    result = reg.validate("someNewSDXL_v2.safetensors", sleep=lambda s: None)
    assert result["ok"] and result["checks"] == {"plain": "passed", "reference": "passed"} and len(result["sha256"]) == 64
    ckpts = [g["4"]["inputs"]["ckpt_name"] for g in comfy.prompts[-2:]]
    assert ckpts == ["someNewSDXL_v2.safetensors"] * 2
    assert any(n["class_type"] == "IPAdapterAdvanced" for n in comfy.prompts[-1].values())   # references tested too
    m = reg.get("someNewSDXL_v2.safetensors", refresh=True)
    assert m["status"] == reg.READY and m["selectable"]
    # changed file -> validation no longer applies
    fake_checkpoint("someNewSDXL_v2.safetensors", pad=5)
    os.utime(p, (2, 2))
    assert reg.get("someNewSDXL_v2.safetensors", refresh=True)["status"] == reg.AVAILABLE
    # moved away -> reported missing, not selectable
    p.unlink()
    m = reg.get("someNewSDXL_v2.safetensors", refresh=True)
    assert m["status"] == reg.MISSING and not m["selectable"]


def test_failed_load_is_reported(models_dir, engines):  # noqa: F811
    comfy, _ = engines
    fake_checkpoint(RV)
    comfy.fail_next = True
    result = reg.validate(RV, sleep=lambda s: None)
    assert result["ok"] is False and result["error"]
    assert reg.get(RV, refresh=True)["status"] == reg.FAILED


def test_checksum_mismatch_blocks_validation(models_dir, engines):  # noqa: F811
    (cfg.CONFIG_DIR / reg.CATALOG_FILE).unlink()            # back to the shipped catalogue with the real checksum
    fake_checkpoint(RV)
    result = reg.validate(RV, sleep=lambda s: None)
    assert result["ok"] is False and "Checksum mismatch" in result["error"]
    m = reg.get(RV, refresh=True)
    assert m["status"] == reg.FAILED and m["checksum_matches"] is False


def ready(*names):
    for n in names:
        fake_checkpoint(n)
        assert reg.validate(n, sleep=lambda s: None)["ok"]


def test_models_api_default_and_refresh(client, models_dir, engines):  # noqa: F811
    fake_checkpoint(JUG)
    fake_checkpoint(RV)
    r = client.get("/api/images/models", params={"refresh": True}).json()
    assert r["default"] == JUG and {m["key"] for m in r["models"]} == {JUG, RV}
    assert client.put("/api/images/models/default", json={"key": RV}).status_code == 409   # not validated
    ready(RV)
    assert client.put("/api/images/models/default", json={"key": RV}).json()["default"] is True
    assert client.get("/api/images/models").json()["default"] == RV
    # a model added later is found by Refresh without any code change
    fake_checkpoint("addedLater_XL.safetensors")
    keys = {m["key"] for m in client.post("/api/images/models/rescan").json()["models"]}
    assert "addedLater_XL.safetensors" in keys


def test_each_shot_keeps_its_own_model(client, make_project, models_dir, engines):  # noqa: F811
    comfy, _ = engines
    ready(JUG, RV)
    pid = approved_storyboard_project(client, make_project, "Two models")
    shots = client.get(f"/api/projects/{pid}/images").json()["shots"]
    s1, s2 = shots[0]["shot_id"], shots[1]["shot_id"]
    r = client.put(f"/api/projects/{pid}/images/shots/{s2}/settings", json={"model": RV, "profile": "high_quality"})
    assert r.status_code == 200, r.text
    state = {s["shot_id"]: s for s in client.get(f"/api/projects/{pid}/images").json()["shots"]}
    assert state[s2]["generation_settings"]["model_key"] == RV
    assert state[s1]["generation_settings"]["model_key"] is None and state[s1]["generation_settings"]["effective_model"] == JUG
    # changing the default never changes a shot's own choice
    client.put("/api/images/models/default", json={"key": RV})
    client.put("/api/images/models/default", json={"key": JUG})
    assert client.get(f"/api/projects/{pid}/images").json()["shots"][1]["generation_settings"]["model_key"] == RV
    before = len(comfy.prompts)
    assert client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"}).status_code == 202
    graphs = comfy.prompts[before:]
    ckpts = [g["4"]["inputs"]["ckpt_name"] for g in graphs]
    assert RV in ckpts and JUG in ckpts
    assert ckpts == sorted(ckpts, key=lambda c: ckpts.index(c))       # grouped: one switch, not one per shot
    state = {s["shot_id"]: s for s in client.get(f"/api/projects/{pid}/images").json()["shots"]}
    a1, a2 = state[s1]["assets"][0], state[s2]["assets"][0]
    assert a1["model_key"] == JUG and a1["model_name"] == "Juggernaut XL"
    assert a2["model_key"] == RV and a2["model_name"] == "RealVisXL V5.0"
    assert a2["generation"]["settings"]["quality_profile"] == "high_quality"
    assert a2["generation"]["model_record"]["key"] == RV
    # an unvalidated model cannot be chosen for a shot
    fake_checkpoint("untested_XL.safetensors")
    assert client.put(f"/api/projects/{pid}/images/shots/{s1}/settings", json={"model": "untested_XL.safetensors"}).status_code == 409


def test_regeneration_switches_model_and_keeps_history(client, make_project, models_dir, engines):  # noqa: F811
    comfy, _ = engines
    ready(JUG, RV)
    pid = approved_storyboard_project(client, make_project, "Switch")
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    first = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"][0]
    assert first["model_key"] == JUG
    client.post(f"/api/assets/{first['id']}/reject")
    r = client.post(f"/api/assets/{first['id']}/regenerate", json={"reason": "identity", "model": RV})
    assert r.status_code == 202, r.text
    assert comfy.prompts[-1]["4"]["inputs"]["ckpt_name"] == RV
    versions = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"]
    v0, v1 = versions
    assert v0["id"] == first["id"] and v0["status"] == "rejected" and v0["model_key"] == JUG      # untouched
    assert v1["model_key"] == RV and v1["seed"] != v0["seed"]
    regen = v1["regeneration"]
    assert regen["from_model"] == JUG and regen["to_model"] == RV
    assert any("not transferred" in n for n in regen["adjustments"])
    # and back: a RealVisXL image regenerated with Juggernaut
    r = client.post(f"/api/assets/{v1['id']}/regenerate", json={"reason": "other", "model": JUG})
    assert r.status_code == 202 and comfy.prompts[-1]["4"]["inputs"]["ckpt_name"] == JUG
    versions = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"]
    assert [a["model_key"] for a in versions] == [JUG, RV, JUG]
    # approval stays tied to the exact file of the version approved
    assert client.post(f"/api/assets/{versions[1]['id']}/approve").status_code == 200
    approved = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"][1]
    assert approved["review"]["approval"]["sha256"] and approved["model_key"] == RV


def test_model_switch_unloads_before_loading_the_next_checkpoint(models_dir):
    fake = FakeComfy()
    p = ComfyUIProvider("comfyui", "http://127.0.0.1:8188", 30, transport=httpx.MockTransport(fake))
    forget_reference_graphs()
    spec = {"prompt": "p", "negative_prompt": "", "width": 1344, "height": 768, "seed": 1}
    s = {"steps": 30, "cfg": 4.5}
    assert p.generate_image(spec, JUG, s, "t", sleep=lambda _: None)["cache_reset"] is None
    assert p.generate_image({**spec, "seed": 2}, JUG, s, "t", sleep=lambda _: None)["cache_reset"] is None
    switched = p.generate_image(spec, RV, s, "t", sleep=lambda _: None)["cache_reset"]
    assert switched["reason"] == "model switch" and switched["previous_checkpoint"] == JUG and fake.free_calls == 1


def test_existing_images_keep_their_recorded_model(client, make_project, models_dir, engines):  # noqa: F811
    """Images made before the registry show the checkpoint they recorded, never today's default."""
    ready(JUG, RV)
    pid = approved_storyboard_project(client, make_project, "Legacy model")
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    a = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"][0]
    from app.core.database import SessionLocal
    from app.models.gpu_asset import Asset
    with SessionLocal() as db:
        asset = db.get(Asset, a["id"])
        gen = {k: v for k, v in asset.generation.items() if k not in ("model_key", "model_display_name", "model_record")}
        asset.generation = gen
        db.commit()
    client.put("/api/images/models/default", json={"key": RV})
    after = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"][0]
    assert after["model_key"] == JUG and after["model_name"] == "Juggernaut XL"
    client.put("/api/images/models/default", json={"key": JUG})
