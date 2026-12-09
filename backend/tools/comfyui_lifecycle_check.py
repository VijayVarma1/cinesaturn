"""
Windows acceptance of the ComfyUI lifecycle with the REAL ComfyUI (ai-engine/ComfyUI) and a real CineForge service.

    python tools\\comfyui_lifecycle_check.py --mode packaged --exe <...\\cineforge-backend.exe> --home <test root> --out <dir>
    python tools\\comfyui_lifecycle_check.py --mode source   --home <test root> --out <dir>     (cineforge_desktop.py from source)
    python tools\\comfyui_lifecycle_check.py --mode uvicorn  --home <test root> --out <dir>     (development: uvicorn main:app)

Scenarios: ComfyUI offline -> the service starts it (states, readiness time); GPU coordination with the managed
instance (Ollama text job, measured release); closing the service stops it with its whole tree; restart; a killed
service leaves no ComfyUI behind (Job Object); an external ComfyUI is reused and never stopped; a broken ComfyUI
folder gives a clear diagnostic. Every service uses its own throw-away storage root. Writes <out>/lifecycle_<mode>.json.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
COMFY_URL = "http://127.0.0.1:8188"
RESULTS = []


def record(item, ok, detail=""):
    status = ok if isinstance(ok, str) else ("PASS" if ok else "FAIL")
    RESULTS.append({"item": item, "status": status, "detail": detail})
    print(f"[{status}] {item}: {detail}", flush=True)


def comfy_pids() -> list[int]:
    """python processes running ComfyUI's main.py for port 8188 (managed or external)."""
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*main.py*' "
          "-and $_.CommandLine -like '*8188*' } | ForEach-Object { $_.ProcessId }")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout
    return sorted(int(x) for x in out.split() if x.strip().isdigit())


def comfy_online() -> bool:
    try:
        return "system" in httpx.get(f"{COMFY_URL}/system_stats", timeout=2).json()
    except (httpx.HTTPError, ValueError):
        return False


def wait(pred, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(1)
    return False


class Service:
    def __init__(self, mode, exe, home, port=38190):
        self.mode, self.exe, self.home, self.port = mode, exe, Path(home), port
        self.proc, self.url = None, None

    def start(self):
        flags = subprocess.CREATE_NO_WINDOW
        if self.mode == "uvicorn":
            env = dict(os.environ, CINEFORGE_DATABASE_URL=f"sqlite:///{(self.home / 'cineforge.db').as_posix()}",
                       CINEFORGE_DATA_DIR=str(self.home / "data"), CINEFORGE_BACKUP_DIR=str(self.home / "backups"),
                       CINEFORGE_CONFIG_DIR=str(self.home / "config"))
            self.log = open(self.home / "uvicorn.log", "ab")
            self.proc = subprocess.Popen([sys.executable, "-s", "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(self.port)],
                                         cwd=str(BACKEND), env=env, stdout=self.log, stderr=subprocess.STDOUT,
                                         creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            self.url = f"http://127.0.0.1:{self.port}"
            if not wait(lambda: self._up() or self.proc.poll() is not None, 120) or self.proc.poll() is not None:
                raise RuntimeError(f"uvicorn did not start (exit {self.proc.poll()}); see {self.home / 'uvicorn.log'}")
            return self
        cmd = [self.exe] if self.mode == "packaged" else [sys.executable, "-s", str(BACKEND / "cineforge_desktop.py")]
        # -s: ignore the per-user site-packages (an old websockets there breaks uvicorn on this machine)
        self.proc = subprocess.Popen(cmd + ["--home", str(self.home), "serve", "--watch-stdin"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, creationflags=flags,
                                     cwd=str(BACKEND) if self.mode == "source" else None)
        seen = []
        end = time.monotonic() + 240
        while time.monotonic() < end:
            line = self.proc.stdout.readline()
            seen.append(line)
            if line.startswith("CINEFORGE_READY"):
                self.url = json.loads(line[len("CINEFORGE_READY"):].strip())["url"]
                import threading
                threading.Thread(target=lambda: [None for _ in self.proc.stdout], daemon=True).start()  # keep draining
                return self
            if not line or line.startswith("CINEFORGE_FAILED"):
                rest = "" if line else self.proc.stdout.read()
                raise RuntimeError(f"service did not start (exit {self.proc.poll()}): {''.join(seen)[-1500:]}{rest[-1500:]}")
        raise RuntimeError("service start timeout")

    def _up(self):
        try:
            return httpx.get(f"{self.url}/api/health", timeout=2).status_code == 200
        except httpx.HTTPError:
            return False

    def api(self, method, path, **kw):
        return httpx.request(method, f"{self.url}{path}", timeout=kw.pop("timeout", 60), **kw)

    def stop(self):
        """Graceful: stdin 'shutdown' (desktop launcher) or CTRL+BREAK (uvicorn, like closing its console)."""
        t = time.monotonic()
        if self.mode == "uvicorn":
            self.proc.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            try:
                self.proc.stdin.write("shutdown\n")
                self.proc.stdin.flush()
                self.proc.stdin.close()
            except OSError:
                pass
        try:
            self.proc.wait(60)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        return time.monotonic() - t

    def kill(self):
        self.proc.kill()   # TerminateProcess: no shutdown code runs in the service
        self.proc.wait(30)


def status(svc):
    return svc.api("GET", "/api/ai/comfyui").json()


def wait_state(svc, states, timeout):
    end, st = time.monotonic() + timeout, {}
    while time.monotonic() < end:
        st = status(svc)
        if st["state"] in states:
            return st
        time.sleep(1)
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("packaged", "source", "uvicorn"), required=True)
    ap.add_argument("--exe", default="")
    ap.add_argument("--home", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--comfy-dir", default=str(BACKEND.parent / "ai-engine" / "ComfyUI"))
    ap.add_argument("--gpu-stage", action="store_true",
                    help="also run the real Maya -> SDXL image -> Maya handover against the CineForge-managed ComfyUI")
    a = ap.parse_args()
    home, out = Path(a.home), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tag = a.mode
    if comfy_online() or comfy_pids():
        record(f"{tag}: precondition - no ComfyUI running", False, f"pids {comfy_pids()}")
        (out / f"lifecycle_{tag}.json").write_text(json.dumps({"results": RESULTS}, indent=1), encoding="utf-8")
        return 1
    cfgdir = home / "config"
    cfgdir.mkdir(parents=True, exist_ok=True)
    if a.mode == "uvicorn":    # development run with its own settings folder: start from the shipped defaults
        import shutil
        for f in (BACKEND / "config").glob("*.json"):
            if f.name not in ("comfyui.json", "voice_studio.json"):
                shutil.copy2(f, cfgdir / f.name)
    if a.mode == "packaged":   # a packaged app has no default ComfyUI folder: configure it as a user would
        (cfgdir / "comfyui.json").write_text(json.dumps({"comfyui_dir": a.comfy_dir, "auto_start": True}), encoding="utf-8")

    # A. ComfyUI offline -> CineForge starts it, without blocking the app
    t0 = time.monotonic()
    svc = Service(a.mode, a.exe, home).start()
    up = time.monotonic() - t0
    st = status(svc)
    health = svc.api("GET", "/api/health").json()
    vs = svc.api("GET", "/api/voice/status").status_code
    record(f"{tag}: service ready while ComfyUI starts (UI not blocked)", st["state"] in ("starting", "online") and health["status"] == "healthy"
           and vs == 200, f"service ready in {up:.1f} s; ComfyUI {st['state']}; python {st.get('python')} ({st.get('python_source')})")
    st = wait_state(svc, ("online", "failed"), 300)
    pids = comfy_pids()
    record(f"{tag}: ComfyUI started automatically and online", st["state"] == "online" and st["managed"] and len(pids) == 1,
           f"{st['state']}, managed {st['managed']}, started in {st.get('startup_seconds')} s, version {st.get('version')}, pids {pids}")
    img = svc.api("GET", "/api/ai/providers").json()
    comfy_h = next((p["health"] for p in img if p["id"] == "comfyui"), {})
    record(f"{tag}: image engine health reports online", (comfy_h or {}).get("status") == "online" and comfy_h.get("managed") is True,
           json.dumps(comfy_h)[:200])

    # B. GPU coordination with the managed ComfyUI: a text job makes Ollama the owner (ComfyUI freed and measured)
    job = svc.api("POST", "/api/ai/jobs", json={"task": "diagnostic", "prompt": "Reply with the word ready."}).json()
    jid = job.get("id")
    end = time.monotonic() + 300
    j = job
    while jid and time.monotonic() < end:
        j = svc.api("GET", f"/api/ai/jobs/{jid}").json()
        if j.get("status") in ("succeeded", "failed", "cancelled"):
            break
        time.sleep(2)
    gpu = svc.api("GET", "/api/ai/gpu").json()
    record(f"{tag}: GPU handover with the managed ComfyUI (Ollama text job)", j.get("status") == "succeeded" and gpu.get("state") in ("text", "idle"),
           f"job {j.get('status')} {j.get('error_code') or ''}; GPU {gpu.get('state')}: {str(gpu.get('detail'))[:160]}")
    record(f"{tag}: ComfyUI still online after the handover", comfy_online(), "")
    if a.gpu_stage:   # real image job + Maya voice against the ComfyUI that CineForge started
        gout = out / f"gpu_{tag}"
        r = subprocess.run([sys.executable, "-s", str(BACKEND / "tools" / "voice_release_acceptance.py"), "gpu", "--out", str(gout),
                            "--runtime", str(BACKEND.parent / "ai-engine" / "voice"),
                            "--bench", str(BACKEND / "data" / "test_output" / "voice" / "bench")],
                           cwd=str(BACKEND), capture_output=True, text=True, timeout=1800)
        lines = [ln for ln in r.stdout.splitlines() if ln.startswith("[")]
        (out / f"gpu_{tag}.log").write_text(r.stdout + r.stderr[-4000:], encoding="utf-8")
        ok = r.returncode == 0 and lines and all(ln.startswith("[PASS]") for ln in lines)
        record(f"{tag}: Maya / SDXL image / Ollama handover with the CineForge-managed ComfyUI", ok, " | ".join(lines)[:900])
        st = status(svc)
        record(f"{tag}: managed ComfyUI still managed and online after the GPU stage", st["state"] == "online" and st["managed"], st["state"])

    # C. closing CineForge stops its ComfyUI and the whole tree
    secs = svc.stop()
    gone = wait(lambda: not comfy_pids() and not comfy_online(), 30)
    record(f"{tag}: closing CineForge stops its own ComfyUI (no orphaned python)", gone, f"service stopped in {secs:.1f} s; pids left {comfy_pids()}")

    # D. restart, then a hard kill of the service: the Job Object ends ComfyUI too
    svc = Service(a.mode, a.exe, home).start()
    st = wait_state(svc, ("online", "failed"), 300)
    record(f"{tag}: restart starts ComfyUI again", st["state"] == "online" and st["managed"], f"{st['state']} in {st.get('startup_seconds')} s")
    if a.mode != "uvicorn":
        svc.kill()
        gone = wait(lambda: not comfy_pids() and not comfy_online(), 30)
        record(f"{tag}: service killed without shutdown -> no orphaned ComfyUI (Job Object)", gone, f"pids left {comfy_pids()}")
    else:
        svc.stop()
        wait(lambda: not comfy_pids(), 30)

    # E. an external ComfyUI is reused and survives CineForge
    from app.ai import comfyui_runtime as rt
    py, how = rt.resolve_python({**rt.DEFAULTS, "comfyui_dir": a.comfy_dir}, Path(a.comfy_dir))
    ext = subprocess.Popen([str(py), "main.py", "--port", "8188", "--disable-auto-launch"], cwd=a.comfy_dir,
                           env=rt._child_env(py), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
    try:
        ok = wait(comfy_online, 300)
        svc = Service(a.mode, a.exe, home).start()
        st = wait_state(svc, ("online", "failed"), 60)
        pids_before = comfy_pids()
        record(f"{tag}: external ComfyUI reused (no second instance)", ok and st["state"] == "online" and not st["managed"] and len(pids_before) == 1,
               f"{st['state']}, managed {st['managed']}, pids {pids_before}")
        r = svc.api("POST", "/api/ai/comfyui/stop").json()
        record(f"{tag}: CineForge refuses to stop an external ComfyUI", r.get("stopped") is False and comfy_online(), r.get("reason", ""))
        svc.stop()
        time.sleep(3)
        record(f"{tag}: closing CineForge leaves the external ComfyUI running", comfy_online() and comfy_pids() == pids_before, f"pids {comfy_pids()}")
    finally:
        subprocess.run(["taskkill", "/PID", str(ext.pid), "/T", "/F"], capture_output=True)
        wait(lambda: not comfy_pids(), 30)

    # F. a broken ComfyUI folder: clear diagnostic, nothing left running
    broken = home / "broken_comfyui"
    broken.mkdir(exist_ok=True)
    (broken / "main.py").write_text("import sys\nprint('Traceback (most recent call last):')\nprint(\"ModuleNotFoundError: No module named 'comfy_missing_test'\")\nsys.exit(3)\n", encoding="utf-8")
    svc = Service(a.mode, a.exe, home).start()
    wait_state(svc, ("online", "failed", "offline"), 300)
    svc.api("POST", "/api/ai/comfyui/stop")
    r = svc.api("PUT", "/api/ai/comfyui/settings", json={"comfyui_dir": str(broken)})
    svc.api("POST", "/api/ai/comfyui/start")
    st = wait_state(svc, ("failed", "online"), 120)
    record(f"{tag}: start-up failure gives a clear diagnostic", r.status_code == 200 and st["state"] == "failed" and "exit code 3" in (st.get("error") or "")
           and "comfy_missing_test" in (st.get("log_tail") or ""), f"{st.get('error')} | log: {(st.get('log_tail') or '')[-120:]}")
    svc.api("PUT", "/api/ai/comfyui/settings", json={"comfyui_dir": a.comfy_dir if a.mode == "packaged" else None})
    svc.stop()
    record(f"{tag}: no ComfyUI or orphaned python left at the end", wait(lambda: not comfy_pids() and not comfy_online(), 30), f"pids {comfy_pids()}")
    (out / f"lifecycle_{tag}.json").write_text(json.dumps({"results": RESULTS}, indent=1), encoding="utf-8")
    return 0 if all(x["status"] == "PASS" for x in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
