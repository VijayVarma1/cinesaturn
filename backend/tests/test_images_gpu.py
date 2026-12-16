"""GPU coordinator and image engine tests against simulated Ollama + ComfyUI."""

import json
import re
import struct
import zlib

import httpx
import pytest

from app.ai import gpu
from app.ai.providers.comfyui import ComfyUIProvider
from app.ai.providers.ollama import OllamaProvider
from app.ai.registry import set_provider_instance
from app.core.config import DATA_DIR
from app.core.database import SessionLocal
from tests.test_storyboard import SBOllama, lock_all, screenplay_approved_project

GB = 1024**3


def png(width=1536, height=640) -> bytes:
    row = b"\x00" + b"".join(bytes((x * 255 // width, 60, 120)) for x in range(width))
    raw = row * height  # complete, decodable image (a horizontal gradient)
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class FakeComfy:
    def __init__(self):
        self.online = True
        self.torch_vram_total = 32 * 1024 * 1024  # cudaMallocAsync: stays tiny even with a model loaded
        self.vram_free = 10 * GB
        self.queue_running = 0
        self.free_works = True
        self.prompts: list[dict] = []
        self.free_calls = 0
        self.fail_next = False
        self.native_size = False      # opt-in: return images at the size the graph asked for
        self.size = (1536, 640)
        self.ipadapter = True         # IPAdapter Plus nodes + models installed (Phase 11: always used)
        self.uploads: list[tuple[str, bytes]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if not self.online:
            raise httpx.ConnectError("refused", request=request)
        path = request.url.path
        if path == "/system_stats":
            return httpx.Response(200, json={"system": {"comfyui_version": "0.46.0"}, "devices": [{
                "name": "cuda:0 NVIDIA GeForce RTX 3060", "type": "cuda", "vram_total": 12 * GB,
                "vram_free": self.vram_free, "torch_vram_total": self.torch_vram_total, "torch_vram_free": 0}]})
        if path == "/queue":
            return httpx.Response(200, json={"queue_running": [1] * self.queue_running, "queue_pending": []})
        if path == "/free":
            self.free_calls += 1
            if self.free_works:
                self.torch_vram_total = 32 * 1024 * 1024
                self.vram_free = 10 * GB
            return httpx.Response(200)
        if path == "/prompt":
            body = json.loads(request.content)
            self.prompts.append(body["prompt"])
            latent = body["prompt"].get("5", {}).get("inputs", {})
            self.size = (latent.get("width", 1536), latent.get("height", 640))
            self.vram_free = 3 * GB  # checkpoint loaded; torch counter does not move (as measured live)
            return httpx.Response(200, json={"prompt_id": f"p{len(self.prompts)}", "number": 1, "node_errors": {}})
        if path.startswith("/history/"):
            pid = path.rsplit("/", 1)[1]
            if self.fail_next:
                self.fail_next = False
                return httpx.Response(200, json={pid: {"status": {"status_str": "error", "messages": [
                    ["execution_error", {"exception_message": "CUDA out of memory"}]]}, "outputs": {}}})
            return httpx.Response(200, json={pid: {"status": {"status_str": "success"}, "outputs": {
                "9": {"images": [{"filename": f"{pid}.png", "subfolder": "cineforge", "type": "output"}]}}}})
        if path.startswith("/object_info/"):
            node = path.rsplit("/", 1)[1]
            options = {"IPAdapterAdvanced": ("weight_type", ["linear"]),
                       "IPAdapterModelLoader": ("ipadapter_file", ["ip-adapter-plus_sdxl_vit-h.safetensors",
                                                                   "ip-adapter-plus-face_sdxl_vit-h.safetensors"]),
                       "CLIPVisionLoader": ("clip_name", ["CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"])}
            if node in options and (self.ipadapter or node == "CLIPVisionLoader"):
                field, values = options[node]
                return httpx.Response(200, json={node: {"input": {"required": {field: [values]}}}})
            return httpx.Response(200, json={})
        if path == "/upload/image":
            body = request.content
            name = re.search(rb'filename="([^"]+)"', body).group(1).decode()
            self.uploads.append((name, body))
            return httpx.Response(200, json={"name": name, "subfolder": "cineforge_refs", "type": "input"})
        if path == "/view":
            return httpx.Response(200, content=png(*self.size) if self.native_size else png())
        return httpx.Response(404)


class GpuOllama(SBOllama):
    def __init__(self):
        super().__init__()
        self.loaded: list[str] = []
        self.unload_works = True

    def __call__(self, request):
        path = request.url.path
        if path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": n, "size_vram": 9 * GB} for n in self.loaded]})
        if path == "/api/generate":
            if self.unload_works:
                self.loaded = []
            return httpx.Response(200, json={"done": True})
        if path == "/api/chat":
            self.loaded = ["qwen3:14b"]
        return super().__call__(request)


@pytest.fixture
def engines():
    comfy, ollama = FakeComfy(), GpuOllama()
    set_provider_instance("comfyui", ComfyUIProvider("comfyui", "http://127.0.0.1:8188", 30, transport=httpx.MockTransport(comfy)))
    set_provider_instance("ollama", OllamaProvider("ollama", "http://127.0.0.1:11434", 30, transport=httpx.MockTransport(ollama)))
    with SessionLocal() as db:
        gpu._set(db, gpu.GPU_IDLE, "test reset", {})
    yield comfy, ollama
    set_provider_instance("comfyui", None)
    set_provider_instance("ollama", None)


def no_sleep(_):
    return None


# ------------------------------------------------------------------ coordinator

def test_owner_derived_from_live_readings(engines):
    comfy, ollama = engines
    with SessionLocal() as db:
        assert gpu.reconcile(db).state == "idle"
        ollama.loaded = ["qwen3:14b"]
        assert gpu.reconcile(db).state == "text"
        comfy.torch_vram_total = 7 * GB
        row = gpu.reconcile(db)
        assert row.state == "recovery_required" and "both hold" in row.detail


def test_image_acquire_unloads_ollama_and_verifies(engines):
    comfy, ollama = engines
    ollama.loaded = ["qwen3:14b"]
    with SessionLocal() as db:
        r = gpu.acquire(db, "image", required_bytes=8 * GB, sleep=no_sleep)
        assert r["ollama_loaded"] == [] and gpu.current(db)["state"] == "image"


def test_unload_response_is_not_proof(engines):
    comfy, ollama = engines
    ollama.loaded, ollama.unload_works = ["qwen3:14b"], False  # API says ok, model stays loaded
    with SessionLocal() as db:
        with pytest.raises(gpu.GpuUnavailable):
            gpu.acquire(db, "image", required_bytes=8 * GB, sleep=no_sleep, timeout=0.01)
        state = gpu.current(db)
        assert state["state"] == "recovery_required" and "still reports loaded" in state["detail"]
        with pytest.raises(gpu.GpuUnavailable, match="needs recovery"):  # nothing acquires until recovered
            gpu.acquire(db, "text", sleep=no_sleep)
        ollama.unload_works = True
        gpu.recover(db, sleep=no_sleep)
        assert gpu.current(db)["state"] == "idle"


def test_text_acquire_frees_comfyui_and_verifies(engines):
    comfy, ollama = engines
    comfy.torch_vram_total = 7 * GB
    with SessionLocal() as db:
        gpu.acquire(db, "text", sleep=no_sleep)
        assert comfy.free_calls == 1 and gpu.current(db)["state"] == "text"
        comfy.torch_vram_total, comfy.free_works = 7 * GB, False
        ollama.loaded = []
        with pytest.raises(gpu.GpuUnavailable):
            gpu.acquire(db, "text", sleep=no_sleep, timeout=0.01)
        assert "did not release GPU memory" in gpu.current(db)["detail"]


def test_release_proven_by_measured_vram_not_torch_counter(engines):
    """Live finding (Sprint 5): with cudaMallocAsync ComfyUI reports ~32 MiB of torch memory while a
    7 GB checkpoint is loaded. The coordinator once trusted that, skipped /free and reported 'released'."""
    comfy, _ = engines
    with SessionLocal() as db:
        gpu.acquire(db, "image", required_bytes=7 * GB, sleep=no_sleep)
        comfy.vram_free = 3 * GB                         # model loaded, torch counter unchanged
        assert gpu.reconcile(db).state == "image"         # recorded ownership survives reconcile/restart
        comfy.free_works = False                          # /free answers 200 but nothing is freed
        with pytest.raises(gpu.GpuUnavailable):
            gpu.release(db, sleep=no_sleep, timeout=0.01)
        state = gpu.current(db)
        assert comfy.free_calls == 1                      # free was actually sent
        assert state["state"] == "recovery_required" and "did not release GPU memory" in state["detail"]
        comfy.free_works = True
        gpu.recover(db, sleep=no_sleep)
        state = gpu.current(db)
        assert state["state"] == "idle" and "released 7168 MiB" in state["detail"]


def test_comfyui_exit_clears_recorded_ownership(engines):
    comfy, _ = engines
    with SessionLocal() as db:
        gpu.acquire(db, "image", required_bytes=7 * GB, sleep=no_sleep)
        comfy.online = False                              # ComfyUI closed: its memory is gone
        assert gpu.reconcile(db).state == "idle"


def test_insufficient_free_vram_measured_not_assumed(engines):
    comfy, _ = engines
    comfy.vram_free = 5 * GB  # e.g. a game is using the GPU
    with SessionLocal() as db:
        with pytest.raises(gpu.GpuUnavailable):
            gpu.acquire(db, "image", required_bytes=8 * GB, sleep=no_sleep)
        assert "Not enough free VRAM" in gpu.current(db)["detail"]


# ------------------------------------------------------------------ images

def portrait_png(shade: int = 128) -> bytes:
    import io

    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (448, 576), (shade, shade - 20, shade - 40)).save(buf, format="PNG")
    return buf.getvalue()


def approve_portraits(client, pid):
    """Phase 11 (spec 1.4): every character needs an approved reference portrait before its shots are drawn.
    The test acts as the person who picks it (here: an uploaded portrait)."""
    for n, identity in enumerate(client.get(f"/api/projects/{pid}/storyboard").json()["identities"]):
        if identity["kind"] == "character" and not identity.get("reference"):
            r = client.post(f"/api/projects/{pid}/storyboard/identities/{identity['id']}/reference/upload",
                            files={"file": (f"portrait_{n}.png", portrait_png(100 + 20 * n), "image/png")})
            assert r.status_code == 200, r.text


def approved_storyboard_project(client, make_project, title, portraits=True):
    pid = screenplay_approved_project(client, make_project, title)
    client.post(f"/api/projects/{pid}/storyboard/identities/propose")
    lock_all(client, pid)
    if portraits:
        approve_portraits(client, pid)
    client.post(f"/api/projects/{pid}/storyboard/generate")
    sb = client.get(f"/api/projects/{pid}/storyboard").json()["storyboard"]
    r = client.post(f"/api/projects/{pid}/storyboard/{sb['id']}/approve", json={"acknowledge_warnings": True})
    assert r.status_code == 200, r.text
    return pid


def as_pre_phase11_storyboard(pid):
    """A storyboard planned before Phase 11 (spec assembly 1.3), like every finished project: it keeps its rules."""
    from app.core.database import SessionLocal
    from app.models import Storyboard
    with SessionLocal() as db:
        for sb in db.query(Storyboard).filter(Storyboard.project_id == pid):
            sb.spec_assembly = "1.3"
        db.commit()


def test_requires_approved_storyboard(client, make_project, engines):
    pid = make_project("No Board")["id"]
    r = client.post(f"/api/projects/{pid}/images/generate", json={})
    assert r.status_code == 409 and "approved, current storyboard" in r.json()["detail"]


def test_generate_review_and_gate(client, make_project, engines):
    comfy, ollama = engines
    pid = approved_storyboard_project(client, make_project, "Images")
    assert ollama.loaded == ["qwen3:14b"]  # left loaded by the text work above

    r = client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    assert r.status_code == 202 and r.json()["queued"] == 9
    state = client.get(f"/api/projects/{pid}/images").json()
    assert ollama.loaded == []                       # Ollama unloaded before images
    assert state["gpu"]["state"] == "image"
    assert state["image_count"] == 9 and state["active_jobs"] == 0

    graph = comfy.prompts[0]
    shot = state["shots"][0]
    assert graph["6"]["inputs"]["text"] == shot["prompt"]                   # exact spec prompt
    assert graph["5"]["inputs"]["width"] == shot["width"]
    assert graph["4"]["inputs"]["ckpt_name"] == "juggernautXL_ragnarok.safetensors"
    asset = shot["assets"][0]
    assert asset["width"] == 1536 and asset["height"] == 640 and asset["spec_version"] == "1.1"
    assert (DATA_DIR / "assets" / f"project_{pid}").exists()
    assert client.get(f"/api/assets/{asset['id']}/file").content.startswith(b"\x89PNG")

    # nothing missing -> nothing to do; selected variants get new deterministic seeds
    assert client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"}).status_code == 409
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "selected", "shot_ids": [shot["shot_id"]]})
    variants = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"]
    assert [a["variant"] for a in variants] == [0, 1] and variants[0]["seed"] != variants[1]["seed"]

    # stage gate: every shot needs an approved image (earlier stages completed first)
    for key, steps in (("story_development", ("in_progress", "in_review", "approved")),
                       ("screenplay", ("in_progress", "in_review", "approved")),
                       ("characters_locations", ("in_progress", "completed")),
                       ("storyboard", ("in_progress", "in_review", "approved"))):
        for status in steps:
            r = client.patch(f"/api/projects/{pid}/stages/{key}", json={"status": status})
            assert r.status_code == 200, (key, status, r.text)
    assert client.patch(f"/api/projects/{pid}/stages/image_generation", json={"status": "in_progress"}).status_code == 200
    for s in client.get(f"/api/projects/{pid}/images").json()["shots"][1:]:
        client.post(f"/api/assets/{s['assets'][0]['id']}/approve")
    blocked = client.patch(f"/api/projects/{pid}/stages/image_generation", json={"status": "completed"})
    assert blocked.status_code == 409 and "1 of 9 shots have no approved image" in blocked.json()["detail"]
    client.post(f"/api/assets/{variants[1]['id']}/approve", json={"note": "Better light"})
    client.post(f"/api/assets/{variants[0]['id']}/reject")
    assert client.patch(f"/api/projects/{pid}/stages/image_generation", json={"status": "completed"}).status_code == 200


def test_text_after_images_frees_comfyui(client, make_project, engines):
    comfy, ollama = engines
    pid = approved_storyboard_project(client, make_project, "Swap Back")
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    assert comfy.vram_free == 3 * GB
    job = client.post("/api/ai/jobs", json={"task": "diagnostic", "prompt": "hi"}).json()
    assert client.get(f"/api/ai/jobs/{job['id']}").json()["status"] == "succeeded"
    assert comfy.free_calls >= 1 and comfy.vram_free == 10 * GB


def test_comfy_errors_and_gpu_failure_reported(client, make_project, engines):
    comfy, ollama = engines
    pid = approved_storyboard_project(client, make_project, "Errors")
    comfy.fail_next = True
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    shots = client.get(f"/api/projects/{pid}/images").json()["shots"]
    assert shots[0]["job"]["status"] == "failed" and "CUDA out of memory" in shots[0]["job"]["error"]
    assert all(s["assets"] for s in shots[1:])  # other shots continue

    comfy.vram_free = 2 * GB
    comfy.torch_vram_total = 0  # ComfyUI not holding; something else uses the card
    ollama.loaded = []
    with SessionLocal() as db:
        gpu._set(db, gpu.GPU_IDLE, "reset", {})
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    shot = client.get(f"/api/projects/{pid}/images").json()["shots"][0]
    assert shot["job"]["status"] == "failed" and "Not enough free VRAM" in shot["job"]["error"]
    assert client.get("/api/ai/gpu").json()["state"] == "recovery_required"


def test_comfy_graph_matches_verified_workflow():
    spec = {"prompt": "p", "negative_prompt": "n", "width": 1344, "height": 768, "seed": 42}
    graph = ComfyUIProvider.build_graph(spec, "ckpt.safetensors", {"steps": 30, "cfg": 4.5}, "cineforge/x")
    assert {n["class_type"] for n in graph.values()} == {
        "CheckpointLoaderSimple", "CLIPTextEncode", "EmptyLatentImage", "KSampler", "VAEDecode", "SaveImage"}
    assert graph["3"]["inputs"]["seed"] == 42 and graph["3"]["inputs"]["positive"] == ["6", 0]


def test_asset_library_lists_details_and_verifies(client, make_project, engines):
    pid = approved_storyboard_project(client, make_project, "Library")
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    shots = client.get(f"/api/projects/{pid}/images").json()["shots"]
    client.post(f"/api/assets/{shots[0]['assets'][0]['id']}/approve")
    client.post(f"/api/assets/{shots[1]['assets'][0]['id']}/reject", json={"note": "Extra person"})

    lib = client.get("/api/assets", params={"project_id": pid, "kind": "image"}).json()
    assert lib["total"] == 9 and lib["counts"] == {"candidate": 7, "approved": 1, "rejected": 1}
    assert lib["items"][0]["project_title"] == "Library"
    rejected = client.get("/api/assets", params={"project_id": pid, "status": "rejected", "kind": "image"}).json()
    assert rejected["total"] == 1 and rejected["items"][0]["review_note"] == "Extra person"
    assert rejected["counts"]["approved"] == 1  # counts describe the project/search filter, not the status tab
    one = client.get("/api/assets", params={"project_id": pid, "search": shots[2]["shot_id"]}).json()
    assert one["total"] == 1
    assert client.get("/api/assets", params={"status": "bogus"}).status_code == 422

    asset_id = shots[0]["assets"][0]["id"]
    detail = client.get(f"/api/assets/{asset_id}", params={"verify": True}).json()
    assert detail["file_exists"] and detail["integrity"]["ok"] is True
    assert detail["spec"]["prompt"] == shots[0]["prompt"] and detail["generation"]["checkpoint"] == "juggernautXL_ragnarok.safetensors"
    (DATA_DIR / detail["relative_path"]).write_bytes(png(8, 8))  # file replaced outside Cinesaturn
    tampered = client.get(f"/api/assets/{asset_id}", params={"verify": True}).json()
    assert tampered["integrity"]["ok"] is False and "differs" in tampered["integrity"]["detail"]
    assert client.get("/api/assets/999999").status_code == 404


def test_character_identity_without_presentation_is_flagged(client, make_project, engines):
    """Live finding: 'Lighthouse Keeper' never stated a gender; SDXL rendered a woman in some close-ups."""
    from app.models.storyboard import VisualIdentity
    from app.storyboard.service import identity_warnings

    vague = VisualIdentity(kind="character", name="Keeper", prompt_fragment="KEEPER: Middle-aged, wiry build, graying hair")
    clear = VisualIdentity(kind="character", name="Keeper", prompt_fragment="KEEPER: Middle-aged man, wiry build")
    place = VisualIdentity(kind="location", name="Tower", prompt_fragment="TOWER: stone walls")
    assert identity_warnings(vague) and "man, woman" in identity_warnings(vague)[0]
    assert identity_warnings(clear) == [] and identity_warnings(place) == []
    pronoun_only = VisualIdentity(kind="character", name="Ana", prompt_fragment="ANA: tall, in her red coat")
    assert identity_warnings(pronoun_only)  # pronouns are not enough for SDXL
    live = VisualIdentity(kind="character", name="Keeper", prompt_fragment=(
        "LIGHTHOUSE KEEPER: Middle-aged, wiry build, lined face, graying hair tied back in a loose knot, weathered skin, "
        "tired but alert eyes. Wears a heavy wool coat with a frayed collar, thick wool socks, and sturdy boots. "
        "Carries a leather satchel with old maps and journals. Wears a brass pendant around his man-made neck."))
    assert identity_warnings(live)  # the only cue lies beyond the 40-word prompt budget


def test_rejected_images_never_count_as_approved(client, make_project, engines):
    pid = approved_storyboard_project(client, make_project, "Rejected Guard")
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    shots = client.get(f"/api/projects/{pid}/images").json()["shots"]
    for s in shots:
        client.post(f"/api/assets/{s['assets'][0]['id']}/reject")
    state = client.get(f"/api/projects/{pid}/images").json()
    assert state["approved_count"] == 0 and all(s["approved_asset_id"] is None for s in state["shots"])
    # a missing-only run regenerates shots whose only images are rejected; rejected files are retained
    assert client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"}).json()["queued"] == len(shots)
    lib = client.get("/api/assets", params={"project_id": pid, "kind": "image"}).json()
    assert lib["counts"]["rejected"] == len(shots) and lib["total"] == 2 * len(shots)
