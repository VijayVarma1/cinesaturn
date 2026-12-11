"""Image-quality root cause (Dec 2026): ComfyUI's node cache made IPAdapter patches stack from image to image.

The provider resets ComfyUI's cache before a graph whose reference (IPAdapter) part differs from the previous
graph sent to that ComfyUI, waits until the reset is applied, and never resets for seed-only or prompt-only changes.
"""

import json

import httpx
import pytest

from app.ai.base import ProviderError
from app.ai.providers import comfyui
from app.ai.providers.comfyui import ComfyUIProvider, forget_reference_graphs, reference_signature
from tests.test_images_gpu import FakeComfy

GB = 1024 ** 3
SETTINGS = {"steps": 30, "cfg": 4.5, "reference": {
    "ipadapter_model": "ip-adapter-plus_sdxl_vit-h.safetensors", "clip_vision_model": "CLIP-ViT-H.safetensors",
    "face": {"ipadapter_model": "ip-adapter-plus-face_sdxl_vit-h.safetensors", "start_at": 0.3}}}


def spec(seed=1, prompt="a control room", refs=(("Engineer", "face", "a" * 64, 0.85), ("Vest", "plus", "b" * 64, 0.6))):
    return {"prompt": prompt, "negative_prompt": "", "width": 1344, "height": 768, "seed": seed,
            "references": [{"name": n, "adapter": a, "sha256": h, "weight": w} for n, a, h, w in refs]}


@pytest.fixture
def comfy():
    forget_reference_graphs()
    fake = FakeComfy()
    provider = ComfyUIProvider("comfyui", "http://127.0.0.1:8188", 30, transport=httpx.MockTransport(fake))
    yield fake, provider
    forget_reference_graphs()


def generate(provider, s):
    return provider.generate_image(s, "juggernautXL_ragnarok.safetensors", SETTINGS, "t",
                                   reference_images=[b"png"] * len(s["references"]), sleep=lambda _s: None)


def test_signature_ignores_seed_and_prompt_but_not_references():
    g = lambda s: ComfyUIProvider.build_graph(s, "ck", SETTINGS, "p", [f"r{i}.png" for i in range(len(s["references"]))])
    base = reference_signature(g(spec()))
    assert base and base == reference_signature(g(spec(seed=99, prompt="another shot")))
    assert base != reference_signature(g(spec(refs=(("Engineer", "face", "a" * 64, 0.85),))))
    assert base != reference_signature(g(spec(refs=(("Engineer", "face", "a" * 64, 0.85), ("Vest", "plus", "b" * 64, 0.5)))))
    assert reference_signature(g(spec(refs=()))) == ""


def test_reset_before_a_different_reference_graph_only(comfy):
    fake, provider = comfy
    first = generate(provider, spec())
    assert first["cache_reset"] is not None and fake.free_calls == 1        # unknown cache state: reset first
    assert generate(provider, spec(seed=2))["cache_reset"] is None             # seed-only: cached adapters are safe
    assert generate(provider, spec(seed=3, prompt="close-up"))["cache_reset"] is None
    assert fake.free_calls == 1
    other = generate(provider, spec(refs=(("Engineer", "face", "a" * 64, 0.85), ("Room", "plus", "c" * 64, 0.35))))
    assert other["cache_reset"]["model_was_loaded"] and other["cache_reset"]["release_confirmed"]
    assert fake.free_calls == 2
    # the reset is sent before the prompt it protects
    assert len(fake.prompts) == 4


def test_graphs_without_references_never_reset(comfy):
    fake, provider = comfy
    for seed in range(3):
        assert generate(provider, spec(seed=seed, refs=()))["cache_reset"] is None
    assert fake.free_calls == 0


def test_free_elsewhere_means_next_reference_graph_starts_clean(comfy):
    fake, provider = comfy
    generate(provider, spec())
    provider.free()                                   # e.g. the GPU coordinator switching engines
    assert generate(provider, spec())["cache_reset"] is not None


def test_reset_waits_while_comfyui_is_busy(comfy, monkeypatch):
    fake, provider = comfy
    calls = {"n": 0}
    original = fake.__call__

    def busy_then_idle(request):
        if request.url.path == "/queue":
            calls["n"] += 1
            fake.queue_running = 1 if calls["n"] < 4 else 0
        return original(request)

    p = ComfyUIProvider("comfyui", "http://127.0.0.1:8188", 30, transport=httpx.MockTransport(busy_then_idle))
    forget_reference_graphs()
    result = generate(p, spec())
    assert result["cache_reset"] is not None and calls["n"] >= 4


def test_reset_that_never_settles_fails_instead_of_running_on_a_stale_cache(comfy, monkeypatch):
    fake, provider = comfy
    fake.queue_running = 1                            # ComfyUI never becomes idle
    clock = {"t": 0.0}
    monkeypatch.setattr(comfyui.time, "monotonic", lambda: clock["t"])

    def tick(_s):
        clock["t"] += 5

    with pytest.raises(ProviderError) as err:
        provider.generate_image(spec(), "ck", SETTINGS, "t", reference_images=[b"png"] * 2, sleep=tick)
    assert err.value.code == "cache_reset_timeout" and fake.prompts == []


def test_generation_returns_the_exact_workflow(comfy):
    fake, provider = comfy
    result = generate(provider, spec())
    assert result["graph"] == fake.prompts[0]
    assert json.dumps(result["graph"])                  # serialisable for the asset's metadata
