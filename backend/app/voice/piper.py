"""
Piper: optional, local, CPU text-to-speech managed by Cinesaturn (runtime, voice library, synthesis).

Piper is conventional text-to-speech with pre-trained voices. It is NOT voice cloning: it cannot speak in a person's
voice (that is Voice Studio's consent-gated Maya 2 Native engine).

Runtime (verified 2026-12-11)
  * Engine: piper-tts 1.9.0 from PyPI, the maintained Piper (github.com/OHF-Voice/piper1-gpl, GPL-3.0-or-later;
    the original rhasspy/piper was archived in October 2025). Windows x64 wheel, CPU (onnxruntime).
  * Interpreter: the official Python 3.12.10 embeddable package for Windows x64 from python.org (PSF licence).
  * Every file is pinned to an exact URL with its published SHA-256 (python.org's windows-3.12.10.json, PyPI's
    digests) and refused if the download does not match. Nothing is run before it is verified.
  * Installed under <storage root>\\data\\piper (or "piper_root" in audio.json): per user, no administrator rights,
    nothing outside that folder. Uninstall removes the runtime only; voices are kept unless removed one by one.

Voices
  * Catalogue: voices.json of the official voice repository (huggingface.co/rhasspy/piper-voices), downloaded only
    when the user presses Refresh catalogue, and cached for offline use. Language, region, quality, speakers and file
    sizes come from that catalogue (never from file names); sample rate and speakers are read again from the
    voice's own .onnx.json after download.
  * A voice is downloaded only when the user installs it. Size and MD5 are checked against the catalogue, the
    SHA-256 of each file is recorded, the config is parsed and a test phrase is synthesised; only then is the voice
    selectable. Licence terms come from the voice's MODEL_CARD (dataset licence) and are classified by recognised
    licence identifiers; anything not recognised is shown as "not recognised - read the model card".

Synthesis runs `<runtime>\\python\\python.exe worker.py` with a JSON request on stdin (CPU only; it never touches the
GPU coordinator). After the runtime and a voice are installed, nothing needs the internet.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
import wave
import zipfile
from pathlib import Path

from app.core.config import DATA_DIR
from app.core.logging import get_logger
from app.portability.process import NO_WINDOW as _NO_WINDOW   # 0 outside Windows

_log = get_logger("voice.piper")

PIPER_VERSION = "1.9.0"
RUNTIME_ID = f"piper-tts-{PIPER_VERSION}+cp312-win_amd64"
PYTHON = {"name": "Python embeddable (Windows x64)", "version": "3.12.10", "licence": "PSF-2.0",
          "url": "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embeddable-amd64.zip",
          "sha256": "156c7eea90d58cd7e91a23f28a0056616b13e9f4cf4901b7b99b837b7848c6da",
          "source": "https://www.python.org/ftp/python/3.12.10/windows-3.12.10.json"}
# (name, version, licence as declared on PyPI, url, sha256, size)
WHEELS = [
    ("piper-tts", "1.9.0", "GPL-3.0-or-later", "https://files.pythonhosted.org/packages/6a/49/c4a5386fabe03fb47f7cd27adada5f1446a152debc435d38684f4b6a2101/piper_tts-1.9.0-cp39-abi3-win_amd64.whl",
     "58f34a4fb6e95f9a114edde28c3bce238e241e867ccebae0ac56f760f2e6d0f8", 34797469),
    ("onnxruntime", "1.32.0", "MIT", "https://files.pythonhosted.org/packages/a9/3e/27039badc39a1b01628b6b40b1ff1bf4a886e6dfb2f311c483606b7c86f7/onnxruntime-1.32.0-cp312-cp312-win_amd64.whl",
     "efe7456952c243a05a53d5b8732953625144642c2f3989094277f6217f0c0c40", 16698767),
    ("numpy", "2.5.5", "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0", "https://files.pythonhosted.org/packages/d1/71/b1ce51834c21020d189332979d38ba7350eb6cd7ca8c8ec424a663b0ca6f/numpy-2.5.5-cp312-cp312-win_amd64.whl",
     "919eb420662b0b4ba34889df503f3d5329775b0c1d5f7e5f5af4fba8315b1e30", 12580189),
    ("protobuf", "7.37.0", "BSD-3-Clause", "https://files.pythonhosted.org/packages/2d/4f/8f5e5c666de369b3eb8d4db6419425c7bbc7dd1ff8cddad21b0030960772/protobuf-7.37.0-cp310-abi3-win_amd64.whl",
     "ede61b5c93df06bbb412067ea5b07cd150e1eddafe368a4434186947a4ae4522", 473735),
    ("flatbuffers", "25.12.19", "Apache-2.0", "https://files.pythonhosted.org/packages/e8/2d/d2a548598be01649e2d46231d151a6c56d10b964d94043a335ae56ea2d92/flatbuffers-25.12.19-py2.py3-none-any.whl",
     "7634f50c427838bb021c2d66a3d1168e9d199b0607e6329399f04846d42e20b4", 26661),
    ("packaging", "26.4", "Apache-2.0 OR BSD-2-Clause", "https://files.pythonhosted.org/packages/ba/7b/5504f91c9c2733f693d7759e50ede5d27119d4da7e5836c46d3b5ff81d56/packaging-26.4-py3-none-any.whl",
     "81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2", 140049),
    ("pathvalidate", "3.3.1", "MIT", "https://files.pythonhosted.org/packages/9a/70/875f4a23bfc4731703a5835487d0d2fb999031bd415e7d17c0ae615c18b7/pathvalidate-3.3.1-py3-none-any.whl",
     "5263baab691f8e1af96092fa5137ee17df5bdfbd6cff1fcac4d6ef4bc2e1735f", 24305),
]
RUNTIME_LICENCE = {
    "engine": "piper-tts", "licence": "GPL-3.0-or-later", "source": "https://github.com/OHF-Voice/piper1-gpl",
    "licence_url": "https://www.gnu.org/licenses/gpl-3.0.html",
    "note": "Downloaded by you from PyPI and run as a separate program; not bundled in the Cinesaturn installer. "
            "Speech you generate is not covered by the GPL; the voice model's own licence applies to it.",
}
VOICES_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
CATALOGUE_URL = VOICES_BASE + "voices.json"
VOICES_SOURCE = "https://huggingface.co/rhasspy/piper-voices"
TEST_TEXT = "1 2 3 4 5."
TIMEOUT_S = 60
MAX_TEXT = 20000


class PiperError(Exception):
    def __init__(self, message: str, status: int = 400, code: str = "piper"):
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


# ----------------------------------------------------------------- locations

def _audio_settings() -> dict:
    from app.ai.providers.tts import audio_settings
    return audio_settings()


def root() -> Path:
    custom = (_audio_settings().get("piper_root") or "").strip()
    return Path(custom) if custom else DATA_DIR / "piper"


def runtime_dir() -> Path:
    return root() / "runtime"


def python_exe() -> Path:
    return runtime_dir() / "python" / ("python.exe" if os.name == "nt" else "bin/python3")


def voices_dir() -> Path:
    return root() / "voices"


def _dir_size(p: Path) -> int:
    if not p.exists():
        return 0
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _md5(path: Path) -> str:
    h = hashlib.md5(usedforsecurity=False)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ----------------------------------------------------------------- background tasks (install, voice downloads)

_LOCK = threading.Lock()
_TASK: dict = {}          # the one running or last task: {"kind","target","state","step","done","total","error"}


def task() -> dict:
    return dict(_TASK)


def _begin(kind: str, target: str = "") -> None:
    with _LOCK:
        if _TASK.get("state") == "running":
            raise PiperError(f"Wait for the current task to finish ({_TASK.get('kind')}).", 409, "busy")
        _TASK.clear()
        _TASK.update({"kind": kind, "target": target, "state": "running", "step": "Starting", "done": 0, "total": 0,
                      "error": "", "started": time.time()})


def _step(step: str, done: int = 0, total: int = 0) -> None:
    _TASK.update({"step": step, "done": done, "total": total})


def _finish(error: str = "") -> None:
    _TASK.update({"state": "failed" if error else "done", "error": error, "finished": time.time()})


def run_in_background(kind: str, target: str, fn, *args) -> dict:
    _begin(kind, target)

    def work():
        try:
            fn(*args)
            _finish()
        except PiperError as exc:
            _finish(exc.message)
        except Exception as exc:  # report, never crash the service
            _log.warning("piper %s failed", kind, exc_info=True)
            _finish(f"{type(exc).__name__}: {str(exc)[:300]}")

    threading.Thread(target=work, daemon=True, name=f"piper-{kind}").start()
    return task()


# ----------------------------------------------------------------- downloads (only on explicit user actions)

def _download(url: str, dest: Path, size: int | None = None, sha256: str | None = None, md5: str | None = None,
              label: str = "") -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".partial")
    req = urllib.request.Request(url, headers={"User-Agent": "CineForge-AI-Studio/1.0.0 (piper installer)"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or size or 0)
            done = 0
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                _step(f"Downloading {label or dest.name}", done, total)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        part.unlink(missing_ok=True)
        reason = getattr(exc, "reason", exc)
        raise PiperError(f"Download failed for {label or dest.name}: {reason}. Check the internet connection and try "
                         "again (an installed runtime and installed voices keep working offline).", 502, "network") from exc
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise PiperError(f"Could not write {part}: {exc.strerror or exc}. Check free space and the Piper folder.",
                         507, "storage") from exc
    if size is not None and part.stat().st_size != size:
        got = part.stat().st_size
        part.unlink(missing_ok=True)
        raise PiperError(f"{label or dest.name} is incomplete or not the published file ({got} of {size} bytes).",
                         502, "integrity")
    if sha256 and _sha256(part) != sha256:
        part.unlink(missing_ok=True)
        raise PiperError(f"{label or dest.name} does not match its published SHA-256 and was discarded.", 502, "integrity")
    if md5 and _md5(part) != md5:
        part.unlink(missing_ok=True)
        raise PiperError(f"{label or dest.name} does not match the catalogue's MD5 and was discarded.", 502, "integrity")
    os.replace(part, dest)
    return dest


def _need_space(path: Path, needed: int) -> None:
    path.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(path).free
    if free < needed:
        raise PiperError(f"Not enough free space in {path}: {needed // 2**20} MB needed, {free // 2**20} MB free.",
                         507, "storage")


# ----------------------------------------------------------------- runtime

WORKER = r'''"""CineForge Piper worker: reads one JSON request on stdin, writes WAV files, prints one JSON result."""
import json, sys, time, wave

def main():
    req = json.load(sys.stdin)
    if req.get("selftest"):
        import importlib.metadata as md
        import onnxruntime
        import piper_tts  # noqa: F401
        print(json.dumps({"ok": True, "piper": md.version("piper-tts"), "onnxruntime": onnxruntime.__version__,
                          "providers": onnxruntime.get_available_providers(), "python": sys.version.split()[0]}))
        return
    from piper_tts import PiperVoice, SynthesisConfig
    t0 = time.monotonic()
    voice = PiperVoice.load(req["model"], config_path=req["config"], use_cuda=False)
    load_s = time.monotonic() - t0
    s = req.get("settings") or {}
    cfg = SynthesisConfig(speaker_id=s.get("speaker_id"), length_scale=s.get("length_scale"),
                          noise_scale=s.get("noise_scale"), noise_w_scale=s.get("noise_w_scale"),
                          volume=float(s.get("volume", 1.0)), normalize_audio=True,
                          sentence_silence=float(s.get("sentence_silence", 0.0)))
    out = []
    for item in req["items"]:
        t1 = time.monotonic()
        with wave.open(item["out"], "wb") as w:
            voice.synthesize_wav(item["text"], w, syn_config=cfg)
        with wave.open(item["out"], "rb") as w:
            secs = w.getnframes() / float(w.getframerate())
        out.append({"out": item["out"], "seconds": round(secs, 3), "wall_s": round(time.monotonic() - t1, 3)})
    print(json.dumps({"ok": True, "load_s": round(load_s, 3), "sample_rate": voice.config.sample_rate, "results": out,
                      "cpu_s": round(time.process_time(), 3), "peak_ram_mb": _safe_peak()}))


def _safe_peak():
    try:
        return _peak_ram_mb()
    except Exception:
        return None


def _peak_ram_mb():
    """Peak working set of this worker process (Windows); None elsewhere."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes as wt

    class PMC(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    k32 = ctypes.WinDLL("kernel32")
    psapi = ctypes.WinDLL("psapi")
    k32.GetCurrentProcess.restype = wt.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(PMC), wt.DWORD]
    psapi.GetProcessMemoryInfo.restype = wt.BOOL
    if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        return round(pmc.PeakWorkingSetSize / 2**20, 1)
    return None

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"[:800]}))
        sys.exit(1)
'''


def _ensure_worker() -> None:
    """The worker script ships with Cinesaturn: refresh it in an installed runtime when this version's differs."""
    w = runtime_dir() / "worker.py"
    try:
        if runtime_dir().exists() and (not w.exists() or w.read_text(encoding="utf-8") != WORKER):
            w.write_text(WORKER, encoding="utf-8")
    except OSError:
        pass


def _manifest_path() -> Path:
    return runtime_dir() / "runtime.json"


def runtime_manifest() -> dict:
    try:
        return json.loads(_manifest_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _legacy_exe() -> str | None:
    """A piper.exe configured by hand (piper_path in audio.json, older setups) is still honoured."""
    exe = (_audio_settings().get("piper_path") or "").strip()
    return exe if exe and Path(exe).exists() else None


def _extract_wheel(whl: Path, site: Path) -> None:
    with zipfile.ZipFile(whl) as z:
        for info in z.infolist():
            name = info.filename
            if name.endswith("/"):
                continue
            # wheel .data/purelib|platlib go to site-packages; scripts/headers are not needed
            m = re.match(r"^[^/]+\.data/(purelib|platlib)/(.+)$", name)
            if m:
                name = m.group(2)
            elif re.match(r"^[^/]+\.data/", name):
                continue
            target = (site / name).resolve()
            if site.resolve() not in target.parents:
                raise PiperError(f"Refusing unsafe path in {whl.name}: {info.filename}", 502, "integrity")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)


def install_runtime(repair: bool = False) -> dict:
    """Download (or re-verify), verify and install the pinned runtime. Repair reuses verified downloads."""
    rt = runtime_dir()
    dl = root() / "downloads"
    needed = PYTHON_SIZE + sum(w[5] for w in WHEELS)
    _need_space(root(), needed * 4)
    files = [("python", PYTHON["url"], PYTHON["sha256"], None, "Python embeddable")]
    files += [(n, url, sha, size, f"{n} {v}") for n, v, _l, url, sha, size in WHEELS]
    local = {}
    for key, url, sha, size, label in files:
        dest = dl / url.rsplit("/", 1)[1]
        if dest.exists() and _sha256(dest) == sha:
            local[key] = dest
            continue
        local[key] = _download(url, dest, size, sha256=sha, label=label)
    _step("Installing")
    staging = root() / "runtime.new"
    if staging.exists():
        shutil.rmtree(staging)
    py = staging / "python"
    py.mkdir(parents=True)
    with zipfile.ZipFile(local["python"]) as z:
        z.extractall(py)
    site = py / "site-packages"
    site.mkdir()
    for n, *_ in WHEELS:
        _extract_wheel(local[n], site)
    pth = next(py.glob("python*._pth"), None)
    if pth is None:
        raise PiperError("The Python embeddable package has no ._pth file (unexpected layout).", 502, "integrity")
    lines = [ln for ln in pth.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    pth.write_text("\n".join(lines + ["site-packages"]) + "\n", encoding="utf-8")
    (staging / "worker.py").write_text(WORKER, encoding="utf-8")
    manifest = {"runtime_id": RUNTIME_ID, "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "python": {k: PYTHON[k] for k in ("version", "sha256", "url")},
                "packages": [{"name": n, "version": v, "licence": lic, "sha256": sha, "url": url}
                             for n, v, lic, url, sha, _s in WHEELS],
                "licence": RUNTIME_LICENCE, "repair": repair}
    (staging / "runtime.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    _step("Validating")
    probe = _selftest(staging / "python" / "python.exe", staging / "worker.py") if os.name == "nt" else {"ok": True}
    if not probe.get("ok"):
        shutil.rmtree(staging, ignore_errors=True)
        raise PiperError(_explain_probe(probe), 500, "runtime_invalid")
    old = root() / "runtime.old"
    if rt.exists():
        if old.exists():
            shutil.rmtree(old, ignore_errors=True)
        os.replace(rt, old)
    os.replace(staging, rt)
    shutil.rmtree(old, ignore_errors=True)
    manifest["validation"] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), **probe}
    _manifest_path().write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    shutil.rmtree(dl, ignore_errors=True)   # downloads were verified and are no longer needed
    return manifest


PYTHON_SIZE = 11_133_606


def _explain_probe(probe: dict) -> str:
    err = probe.get("error", "")
    if "DLL load failed" in err or "msvcp140" in err.lower() or "vcruntime" in err.lower():
        return ("The Piper engine could not load a Microsoft Visual C++ runtime library. Install the "
                "'Microsoft Visual C++ Redistributable 2015-2022 (x64)' from Microsoft, then use Repair. " + err[:200])
    return f"The installed runtime did not start: {err[:400] or 'no output'}"


def _selftest(py: Path, worker: Path) -> dict:
    try:
        out = subprocess.run([str(py), str(worker)], input=json.dumps({"selftest": True}), capture_output=True,
                             text=True, timeout=120, creationflags=_NO_WINDOW, encoding="utf-8")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": str(exc)}
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "error": (out.stderr or out.stdout or f"exit code {out.returncode}").strip()[-600:]}


def validate_runtime() -> dict:
    if not python_exe().exists():
        raise PiperError("The Piper runtime is not installed.", 409, "not_installed")
    _ensure_worker()
    probe = _selftest(python_exe(), runtime_dir() / "worker.py")
    m = runtime_manifest()
    m["validation"] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), **probe}
    try:
        _manifest_path().write_text(json.dumps(m, indent=1), encoding="utf-8")
    except OSError:
        pass
    if not probe.get("ok"):
        raise PiperError(_explain_probe(probe), 500, "runtime_invalid")
    return m["validation"]


def verify_runtime_files() -> list[str]:
    """Problems found without running anything: missing interpreter, worker or packages."""
    problems = []
    if not python_exe().exists():
        problems.append("python.exe is missing")
    if not (runtime_dir() / "worker.py").exists():
        problems.append("worker.py is missing")
    site = runtime_dir() / "python" / "site-packages"
    for pkg in ("piper_tts", "onnxruntime", "numpy"):
        if not (site / pkg).exists():
            problems.append(f"package {pkg} is missing")
    return problems


def uninstall_runtime() -> dict:
    rt = runtime_dir()
    if not rt.exists():
        return {"removed": False}
    size = _dir_size(rt)
    shutil.rmtree(rt)
    shutil.rmtree(root() / "downloads", ignore_errors=True)
    return {"removed": True, "freed_bytes": size}


def runtime_status() -> dict:
    m = runtime_manifest()
    installed = python_exe().exists() and bool(m)
    problems = verify_runtime_files() if installed else []
    val = m.get("validation") or {}
    state = ("not_installed" if not installed else "damaged" if problems else
             "ready" if val.get("ok") else "not_validated" if not val else "failed")
    return {"state": state, "installed": installed, "runtime_id": m.get("runtime_id"),
            "piper_version": val.get("piper") or (PIPER_VERSION if installed else None),
            "onnxruntime": val.get("onnxruntime"), "python": val.get("python"),
            "providers": val.get("providers"), "validated_at": val.get("at"), "validation_error": val.get("error"),
            "update_available": installed and m.get("runtime_id") != RUNTIME_ID,
            "path": str(runtime_dir()), "root": str(root()), "size_bytes": _dir_size(runtime_dir()),
            "problems": problems, "execution": "CPU (onnxruntime CPUExecutionProvider); does not use the GPU",
            "licence": RUNTIME_LICENCE, "download_bytes": PYTHON_SIZE + sum(w[5] for w in WHEELS),
            "legacy_exe": _legacy_exe()}


# ----------------------------------------------------------------- licences of voices

_LICENCES = [  # (pattern in the MODEL_CARD licence text, id, commercial, attribution, share_alike, note)
    (r"by-nc|non-?commercial|\bnc\b", "CC BY-NC (non-commercial)", False, True, False, "Non-commercial use only."),
    (r"blizzard|research purposes", "Blizzard Challenge licence (research only)", False, True, False,
     "Dataset licence limits use to research; not for commercial use."),
    (r"by-sa|sharealike|share-alike", "CC BY-SA", True, True, True, "Credit the dataset; adaptations under the same licence."),
    (r"cc0|publicdomain|public domain|zero/1\.0", "CC0 / public domain", True, False, False, "No conditions."),
    (r"creativecommons\.org/licenses/by/|cc[- ]by\b|cc-by|attribution 4\.0", "CC BY", True, True, False,
     "Commercial use allowed with credit to the dataset."),
    (r"\bmit\b", "MIT", True, True, False, "Keep the copyright notice."),
    (r"apache", "Apache-2.0", True, True, False, "Keep the licence and notices."),
]


def classify_licence(card: str) -> dict:
    """Licence of a voice from its MODEL_CARD. Recognised identifiers only; nothing is guessed."""
    lines = [ln.strip() for ln in (card or "").splitlines()]
    found = [ln for ln in lines if re.search(r"licen[cs]e", ln, re.I)]
    text = " ".join(found)
    urls = re.findall(r"https?://\S+", text)
    out = {"text": text[:600], "url": urls[0].rstrip(").,") if urls else None, "source": "MODEL_CARD",
           "id": None, "commercial_use": None, "attribution_required": None, "share_alike": None,
           "redistribution": None, "status": "not_found", "note": ""}
    if not found:
        out["note"] = "The model card states no licence. Do not use the voice commercially before checking its source."
        return out
    low = text.lower()
    for pat, lid, commercial, attribution, sa, note in _LICENCES:
        if re.search(pat, low):
            sa = sa or bool(re.search(r"by-nc-sa|-sa\b|sharealike|share-alike", low))
            if lid.startswith("CC BY-NC") and sa:
                lid = "CC BY-NC-SA (non-commercial, share-alike)"
            out.update({"id": lid, "commercial_use": commercial, "attribution_required": attribution,
                        "share_alike": sa, "redistribution": "allowed under the same licence" if commercial or sa
                        else "restricted - see the licence", "status": "recognised", "note": note})
            return out
    out.update({"status": "not_recognised",
                "note": "Licence not recognised by Cinesaturn - read the model card and the licence before use."})
    return out


# ----------------------------------------------------------------- catalogue

def _catalogue_path() -> Path:
    return root() / "catalogue.json"


def refresh_catalogue() -> dict:
    dest = _catalogue_path()
    _download(CATALOGUE_URL, dest.with_suffix(".download"), label="voice catalogue")
    try:
        data = json.loads(dest.with_suffix(".download").read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not data:
            raise ValueError("empty")
    except ValueError as exc:
        dest.with_suffix(".download").unlink(missing_ok=True)
        raise PiperError("The downloaded voice catalogue is not valid JSON.", 502, "integrity") from exc
    wrapped = {"fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "source": CATALOGUE_URL,
               "sha256": _sha256(dest.with_suffix(".download")), "voices": data}
    dest.write_text(json.dumps(wrapped), encoding="utf-8")
    dest.with_suffix(".download").unlink(missing_ok=True)
    return {"fetched_at": wrapped["fetched_at"], "voices": len(data)}


def _catalogue_raw() -> dict:
    try:
        return json.loads(_catalogue_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _entry(key: str, v: dict) -> dict:
    lang = v.get("language") or {}
    files = v.get("files") or {}
    onnx = next((p for p in files if p.endswith(".onnx")), None)
    return {"key": key, "name": v.get("name"), "quality": v.get("quality"),
            "language_code": lang.get("code"), "language_family": lang.get("family"), "region": lang.get("region"),
            "language_name": lang.get("name_english"), "language_native": lang.get("name_native"),
            "country": lang.get("country_english"), "speakers": v.get("num_speakers"),
            "speaker_names": list((v.get("speaker_id_map") or {}).keys())[:50],
            "size_bytes": sum(int(f.get("size_bytes") or 0) for f in files.values()),
            "model_bytes": int((files.get(onnx) or {}).get("size_bytes") or 0) if onnx else 0,
            "files": sorted(files), "aliases": v.get("aliases") or []}


def catalogue(q: str = "", language: str = "", quality: str = "") -> dict:
    raw = _catalogue_raw()
    voices = raw.get("voices") or {}
    installed = {v["key"] for v in installed_voices()}
    rows = []
    for key, v in sorted(voices.items()):
        e = _entry(key, v)
        e["installed"] = key in installed
        hay = " ".join(str(x) for x in (key, e["name"], e["language_name"], e["language_native"], e["country"],
                                        e["language_code"], e["quality"])).lower()
        if q and not all(w in hay for w in q.lower().split()):
            continue
        if language and not (e["language_code"] == language or e["language_family"] == language):
            continue
        if quality and e["quality"] != quality:
            continue
        rows.append(e)
    languages = sorted({(e["language_code"], e["language_name"], e["country"])
                        for e in (_entry(k, v) for k, v in voices.items())}, key=lambda x: (x[1] or "", x[0] or ""))
    return {"fetched_at": raw.get("fetched_at"), "source": VOICES_SOURCE, "total": len(voices), "voices": rows,
            "languages": [{"code": c, "name": n, "country": ct} for c, n, ct in languages],
            "qualities": ["x_low", "low", "medium", "high"]}


# ----------------------------------------------------------------- installed voices

def _voice_meta_path(key: str) -> Path:
    return voices_dir() / key / "voice.json"


def _safe_key(key: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_\-.]{3,120}", key or "") or ".." in key:
        raise PiperError("Invalid voice id.", 422)
    return key


def installed_voices() -> list[dict]:
    out = []
    if not voices_dir().exists():
        return out
    for meta in sorted(voices_dir().glob("*/voice.json")):
        if meta.parent.name.startswith("."):
            continue   # an install in progress
        try:
            v = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        folder = meta.parent
        missing = [f for f in (v.get("model_file"), v.get("config_file")) if not f or not (folder / f).exists()]
        v["missing_files"] = missing
        v["selectable"] = bool(v.get("validation", {}).get("ok")) and not missing
        v["state"] = "missing_files" if missing else ("ready" if v["selectable"] else
                                                       "failed" if v.get("validation") else "not_validated")
        v["size_bytes"] = _dir_size(folder)
        out.append(v)
    return out


def voice(key: str) -> dict:
    _safe_key(key)
    v = next((x for x in installed_voices() if x["key"] == key), None)
    if v is None:
        raise PiperError("This Piper voice is not installed.", 404, "voice_missing")
    return v


def install_voice(key: str) -> dict:
    _safe_key(key)
    raw = (_catalogue_raw().get("voices") or {}).get(key)
    if raw is None:
        raise PiperError("Voice not in the catalogue. Refresh the catalogue first.", 404, "not_in_catalogue")
    entry = _entry(key, raw)
    files = raw.get("files") or {}
    _need_space(voices_dir(), entry["size_bytes"] * 2 + 2**20)
    folder = voices_dir() / key
    staging = voices_dir() / f".{key}.new"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    hashes = {}
    try:
        for rel, info in files.items():
            name = rel.rsplit("/", 1)[-1]
            if not re.fullmatch(r"[A-Za-z0-9_\-.]+", name) or not (name.endswith((".onnx", ".onnx.json")) or name == "MODEL_CARD"):
                continue   # samples and other files are not needed
            dest = _download(VOICES_BASE + rel, staging / name, int(info.get("size_bytes") or 0) or None,
                             md5=info.get("md5_digest"), label=name)
            hashes[name] = _sha256(dest)
        model = next((n for n in hashes if n.endswith(".onnx")), None)
        config = next((n for n in hashes if n.endswith(".onnx.json")), None)
        if not model or not config:
            raise PiperError("The catalogue entry has no model or config file.", 502, "integrity")
        card = (staging / "MODEL_CARD").read_text(encoding="utf-8", errors="replace") if (staging / "MODEL_CARD").exists() else ""
        meta = {**entry, "model_file": model, "config_file": config, "sha256": hashes,
                "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "source": VOICES_SOURCE,
                "source_files": [VOICES_BASE + r for r in files if r.rsplit("/", 1)[-1] in hashes],
                "licence": classify_licence(card), "model_card": card[:4000]}
        meta.update(_read_config(staging / config, entry))
        (staging / "voice.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        if folder.exists():
            shutil.rmtree(folder)
        os.replace(staging, folder)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    if runtime_status()["state"] == "ready":
        try:
            validate_voice(key)
        except PiperError:
            pass   # recorded in voice.json; the voice stays installed but not selectable
    return voice(key)


def _read_config(path: Path, entry: dict) -> dict:
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PiperError("The voice's .onnx.json config is not valid JSON.", 502, "integrity") from exc
    rate = (cfg.get("audio") or {}).get("sample_rate")
    speakers = cfg.get("num_speakers")
    if not isinstance(rate, int) or rate < 8000:
        raise PiperError("The voice config has no valid sample rate.", 502, "integrity")
    inference = cfg.get("inference") or {}
    return {"sample_rate": rate, "speakers": speakers or entry.get("speakers") or 1,
            "speaker_id_map": cfg.get("speaker_id_map") or {},
            "espeak_voice": (cfg.get("espeak") or {}).get("voice"),
            "defaults": {"length_scale": inference.get("length_scale", 1.0),
                         "noise_scale": inference.get("noise_scale", 0.667),
                         "noise_w_scale": inference.get("noise_w", 0.8)},
            "config_language": (cfg.get("language") or {}).get("code")}


def _write_meta(key: str, meta: dict) -> None:
    clean = {k: v for k, v in meta.items() if k not in ("missing_files", "selectable", "state", "size_bytes")}
    _voice_meta_path(key).write_text(json.dumps(clean, indent=1), encoding="utf-8")


def validate_voice(key: str) -> dict:
    v = voice(key)
    folder = voices_dir() / key
    problems = list(v["missing_files"])
    for name, sha in (v.get("sha256") or {}).items():
        p = folder / name
        if p.exists() and _sha256(p) != sha:
            problems.append(f"{name} changed since it was installed")
    result: dict = {"at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if problems:
        result.update({"ok": False, "error": "; ".join(problems)})
    else:
        out = folder / "_validation.wav"
        try:
            info = synthesize_items(key, [{"text": TEST_TEXT, "out": str(out)}], {})
            secs = info["results"][0]["seconds"]
            silent = _is_silent(out)
            result.update({"ok": secs >= 0.3 and not silent, "seconds": secs, "load_s": info.get("load_s"),
                           "wall_s": info["results"][0]["wall_s"], "sample_rate": info.get("sample_rate")})
            if not result["ok"]:
                result["error"] = "The test phrase produced silence." if silent else "The test phrase was too short."
            if info.get("sample_rate") and info["sample_rate"] != v.get("sample_rate"):
                result.update({"ok": False, "error": "Sample rate differs from the voice config."})
        except PiperError as exc:
            result.update({"ok": False, "error": exc.message})
        finally:
            out.unlink(missing_ok=True)
    v["validation"] = result
    _write_meta(key, v)
    if not result["ok"]:
        raise PiperError(f"Voice validation failed: {result.get('error')}", 422, "voice_invalid")
    return voice(key)


def _is_silent(path: Path) -> bool:
    from array import array
    with wave.open(str(path), "rb") as w:
        frames = w.readframes(w.getnframes())
        width = w.getsampwidth()
    if width != 2 or not frames:
        return not frames
    s = array("h", frames)
    return max((abs(x) for x in s), default=0) < 64


def remove_voice(key: str) -> dict:
    _safe_key(key)
    folder = voices_dir() / key
    if not folder.exists():
        raise PiperError("This Piper voice is not installed.", 404)
    if voices_dir().resolve() not in folder.resolve().parents:
        raise PiperError("Refusing to delete outside the Piper voices folder.", 500)
    size = _dir_size(folder)
    shutil.rmtree(folder)
    return {"removed": key, "freed_bytes": size}


# ----------------------------------------------------------------- synthesis

_SYNTH_LOCK = threading.Lock()   # one Piper process at a time keeps CPU use predictable


def clean_settings(v: dict, settings: dict) -> dict:
    d = v.get("defaults") or {}
    speed = float(settings.get("speed") or 1.0)
    speed = min(max(speed, 0.5), 2.0)
    out = {"length_scale": round(float(d.get("length_scale", 1.0)) / speed, 4),
           "noise_scale": min(max(float(settings.get("noise_scale", d.get("noise_scale", 0.667))), 0.0), 1.5),
           "noise_w_scale": min(max(float(settings.get("noise_w_scale", d.get("noise_w_scale", 0.8))), 0.0), 1.5),
           "volume": min(max(float(settings.get("volume", 1.0)), 0.1), 2.0), "speed": speed}
    spk = settings.get("speaker")
    if v.get("speakers", 1) > 1:
        if isinstance(spk, str) and spk in (v.get("speaker_id_map") or {}):
            out["speaker_id"] = int(v["speaker_id_map"][spk])
        elif isinstance(spk, int) and 0 <= spk < int(v["speakers"]):
            out["speaker_id"] = spk
        else:
            out["speaker_id"] = 0
    return out


def synthesize_items(key: str, items: list[dict], settings: dict, timeout: int = 900) -> dict:
    """Synthesize several texts with one voice in one worker process (the voice is loaded once)."""
    v = voice(key)
    if v["missing_files"]:
        raise PiperError(f"Voice files are missing: {', '.join(v['missing_files'])}. Reinstall the voice.", 409, "voice_missing")
    if _legacy_exe() and not python_exe().exists():
        return _synthesize_legacy(v, items, settings)
    if not python_exe().exists():
        raise PiperError("The Piper runtime is not installed. Install it in Settings -> Piper text-to-speech.", 409,
                         "not_installed")
    _ensure_worker()
    folder = voices_dir() / key
    req = {"model": str(folder / v["model_file"]), "config": str(folder / v["config_file"]),
           "settings": clean_settings(v, settings), "items": items}
    with _SYNTH_LOCK:
        started = time.monotonic()
        try:
            out = subprocess.run([str(python_exe()), str(runtime_dir() / "worker.py")], input=json.dumps(req),
                                 capture_output=True, text=True, timeout=timeout, creationflags=_NO_WINDOW,
                                 encoding="utf-8")
        except subprocess.TimeoutExpired as exc:
            raise PiperError("Piper took too long and was stopped.", 504, "timeout") from exc
        except OSError as exc:
            raise PiperError(f"Piper could not be started: {exc}. Use Repair in Settings.", 500, "runtime_invalid") from exc
    try:
        res = json.loads(out.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError) as exc:
        raise PiperError(f"Piper stopped unexpectedly (exit code {out.returncode}). "
                         f"{(out.stderr or '').strip()[-300:]}", 500, "crashed") from exc
    if not res.get("ok"):
        raise PiperError(f"Piper failed: {res.get('error', '')[:400]}", 500, "provider_error")
    res["process_s"] = round(time.monotonic() - started, 3)
    for r in res["results"]:
        if not Path(r["out"]).exists() or Path(r["out"]).stat().st_size < 100:
            raise PiperError("Piper produced no audio.", 500, "invalid_output")
    return res


def _synthesize_legacy(v: dict, items: list[dict], settings: dict) -> dict:
    exe = _legacy_exe()
    s = clean_settings(v, settings)
    folder = voices_dir() / v["key"]
    results = []
    for item in items:
        t0 = time.monotonic()
        args = [exe, "--model", str(folder / v["model_file"]), "--output_file", item["out"],
                "--length_scale", str(s["length_scale"])]
        if "speaker_id" in s:
            args += ["--speaker", str(s["speaker_id"])]
        out = subprocess.run(args, input=item["text"], capture_output=True, text=True, timeout=300,
                             creationflags=_NO_WINDOW, encoding="utf-8")
        if out.returncode != 0 or not Path(item["out"]).exists():
            raise PiperError(f"Piper failed: {out.stderr.strip()[-300:]}", 500, "provider_error")
        with wave.open(item["out"], "rb") as w:
            secs = w.getnframes() / float(w.getframerate())
        results.append({"out": item["out"], "seconds": round(secs, 3), "wall_s": round(time.monotonic() - t0, 3)})
    return {"ok": True, "results": results, "sample_rate": v.get("sample_rate"), "legacy": True}


def test_voice(key: str, text: str, settings: dict) -> dict:
    text = (text or "").strip()[:500] or TEST_TEXT
    out_dir = root() / "previews"
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in sorted(out_dir.glob("*.wav"))[:-20]:
        old.unlink(missing_ok=True)
    out = out_dir / f"{_safe_key(key)}_{int(time.time() * 1000)}.wav"
    res = synthesize_items(key, [{"text": text, "out": str(out)}], settings)
    r = res["results"][0]
    return {"file": out.name, "seconds": r["seconds"], "wall_s": r["wall_s"], "load_s": res.get("load_s"),
            "cpu_s": res.get("cpu_s"), "peak_ram_mb": res.get("peak_ram_mb"),
            "process_s": res.get("process_s"), "sample_rate": res.get("sample_rate"),
            "real_time_factor": round(r["wall_s"] / r["seconds"], 3) if r["seconds"] else None}


def preview_path(name: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_\-.]+\.wav", name or ""):
        raise PiperError("Invalid file name.", 422)
    p = root() / "previews" / name
    if not p.exists():
        raise PiperError("Preview not found.", 404)
    return p


def status() -> dict:
    raw = _catalogue_raw()
    vs = installed_voices()
    return {"runtime": runtime_status(), "task": task(), "voices": vs,
            "voices_ready": sum(1 for v in vs if v["selectable"]),
            "voices_bytes": _dir_size(voices_dir()),
            "catalogue": {"fetched_at": raw.get("fetched_at"), "count": len((raw.get("voices") or {})),
                          "source": VOICES_SOURCE},
            "network_note": "Installing the runtime, refreshing the catalogue and installing voices download from "
                            "python.org, PyPI and Hugging Face when you press the button. Generating speech is offline."}
