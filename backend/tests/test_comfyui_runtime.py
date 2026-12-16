"""ComfyUI lifecycle: managed start, reuse of an external instance, failure diagnostics, time-out, shutdown of the
whole process tree, configuration and Python discovery. A small fake ComfyUI (`main.py` in a temporary folder) stands
in for the real one, so these tests run anywhere; the real ComfyUI is exercised by the Windows acceptance runs."""

import http.server
import json
import os
import socket
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

from app.ai import comfyui_runtime as rt
from app.core import config as cfg

FAKE_MAIN = textwrap.dedent('''
    import json, os, subprocess, sys, time
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    port = int(sys.argv[sys.argv.index("--port") + 1])
    mode = os.environ.get("FAKE_COMFY_MODE", "ok")
    print("fake ComfyUI starting", mode, flush=True)
    if mode == "crash":
        print("Traceback (most recent call last):", flush=True)
        print("ModuleNotFoundError: No module named 'torch'", flush=True)
        sys.exit(1)
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
    open(os.environ["FAKE_COMFY_CHILD"], "w").write(str(child.pid))
    if mode == "hang":
        time.sleep(600)
    time.sleep(float(os.environ.get("FAKE_COMFY_DELAY", "0.5")))
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass
        def _ok(self, body):
            data = json.dumps(body).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
        def do_GET(self):
            self._ok({"system": {"comfyui_version": "fake-1"}, "devices": []} if self.path == "/system_stats"
                     else {"queue_running": [], "queue_pending": []})
        def do_POST(self):
            self._ok({})
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
''')


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        k32 = ctypes.WinDLL("kernel32")
        h = k32.OpenProcess(0x1000, False, pid)
        if not h:
            return False
        code = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:  # a zombie child of the test process counts as gone
        return os.waitpid(pid, os.WNOHANG) == (0, 0)
    except ChildProcessError:
        return True


def wait_for(pred, timeout=30):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.2)
    return False


@pytest.fixture()
def fake(tmp_path, monkeypatch):
    folder = tmp_path / "ComfyUI"
    folder.mkdir()
    (folder / "main.py").write_text(FAKE_MAIN, encoding="utf-8")
    port = free_port()
    child_file = tmp_path / "child.pid"
    monkeypatch.setenv("CINEFORGE_COMFYUI_DIR", str(folder))
    monkeypatch.setenv("CINEFORGE_COMFYUI_PYTHON", sys.executable)
    monkeypatch.setenv("CINEFORGE_COMFYUI_AUTOSTART", "1")
    monkeypatch.setenv("FAKE_COMFY_CHILD", str(child_file))
    monkeypatch.setattr(rt, "address", lambda: ("127.0.0.1", port, f"http://127.0.0.1:{port}"))
    rt._reset_for_tests()
    yield {"folder": folder, "port": port, "child_file": child_file, "url": f"http://127.0.0.1:{port}"}
    rt.stop("test teardown")
    rt._reset_for_tests()


def test_starts_managed_comfyui_and_stops_its_whole_tree(fake):
    st = rt.start()
    assert st["state"] == rt.STARTING                       # start() returns at once; the app is not blocked
    assert rt.ensure_ready(timeout=60)
    st = rt.status()
    assert st["state"] == rt.ONLINE and st["managed"] is True and st["pid"]
    assert st["version"] == "fake-1"
    pid = st["pid"]
    assert wait_for(lambda: fake["child_file"].exists())
    child = int(fake["child_file"].read_text())
    assert alive(pid) and alive(child)
    out = rt.stop()
    assert out["stopped"] is True
    assert wait_for(lambda: not alive(pid) and not alive(child), 30), "managed ComfyUI or its child survived"
    assert rt.status()["state"] == rt.OFFLINE
    assert rt.probe(fake["url"]) is None


def test_external_comfyui_is_reused_and_never_stopped(fake):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            data = json.dumps({"system": {"comfyui_version": "external"}, "devices": []}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", fake["port"]), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        st = rt.start()
        assert st["state"] == rt.ONLINE and st["managed"] is False
        assert not rt._PROC                                     # nothing was launched
        assert rt.stop()["stopped"] is False
        rt.shutdown()                                           # backend closing
        assert rt.probe(fake["url"])["system"]["comfyui_version"] == "external"
    finally:
        server.shutdown()
        server.server_close()


def test_start_failure_gives_a_clear_reason_with_the_log(fake, monkeypatch):
    monkeypatch.setenv("FAKE_COMFY_MODE", "crash")
    rt.start()
    assert rt.ensure_ready(timeout=60) is False
    st = rt.status(check=False)
    assert st["state"] == rt.FAILED
    assert "exit code 1" in st["error"]
    assert "No module named 'torch'" in (st["log_tail"] or "")


def test_start_up_timeout_kills_the_half_started_process(fake, monkeypatch):
    monkeypatch.setenv("FAKE_COMFY_MODE", "hang")
    rt.start(timeout=4)
    assert wait_for(lambda: fake["child_file"].exists())
    child = int(fake["child_file"].read_text())
    assert wait_for(lambda: rt.status(check=False)["state"] == rt.FAILED, 60)
    assert "did not become ready within 4 s" in rt.status(check=False)["error"]
    assert wait_for(lambda: not alive(child), 30)
    assert not rt._PROC


def test_port_taken_by_another_program_is_reported(fake):
    blocker = socket.socket()                                   # a program that listens but is not ComfyUI
    blocker.bind(("127.0.0.1", fake["port"]))
    blocker.listen(8)
    try:
        rt.start()
        assert wait_for(lambda: rt.status(check=False)["state"] == rt.FAILED, 30)
        assert "in use by a program that is not ComfyUI" in rt.status(check=False)["error"]
    finally:
        blocker.close()


def test_autostart_never_blocks_and_restart_works(fake, monkeypatch):
    monkeypatch.setenv("FAKE_COMFY_DELAY", "3")
    t = time.monotonic()
    rt.autostart()
    assert time.monotonic() - t < 0.5                            # all checks run in the background
    assert rt.status(check=False)["state"] == rt.STARTING
    assert rt.ensure_ready(timeout=60)
    first = rt.status()["pid"]
    rt.shutdown()
    assert wait_for(lambda: not alive(first), 30)
    rt.autostart()                                              # Cinesaturn started again
    assert rt.ensure_ready(timeout=60)
    second = rt.status()["pid"]
    assert second != first and rt.status()["managed"]


def test_unexpected_exit_is_reported(fake):
    rt.start()
    assert rt.ensure_ready(timeout=60)
    rt._PROC["proc"].kill()
    rt._PROC["proc"].wait(10)
    assert wait_for(lambda: rt.status()["state"] == rt.FAILED, 15)
    assert "stopped unexpectedly" in rt.status(check=False)["error"]


def test_autostart_off_or_not_set_up(monkeypatch, tmp_path):
    rt._reset_for_tests()
    monkeypatch.setenv("CINEFORGE_COMFYUI_AUTOSTART", "0")
    monkeypatch.setattr(rt, "address", lambda: ("127.0.0.1", free_port(), "http://127.0.0.1:1"))
    rt.autostart()
    assert wait_for(lambda: rt.status(check=False)["state"] != rt.STARTING, 15)
    assert rt.status(check=False)["state"] == rt.OFFLINE and not rt._PROC
    monkeypatch.setenv("CINEFORGE_COMFYUI_AUTOSTART", "1")
    monkeypatch.delenv("CINEFORGE_COMFYUI_DIR", raising=False)
    monkeypatch.setattr(cfg, "FROZEN", True)                    # packaged app with no folder configured
    rt.autostart()
    assert wait_for(lambda: rt.status(check=False)["state"] != rt.STARTING, 15)
    st = rt.status(check=False)
    assert st["state"] == rt.OFFLINE and "choose its folder" in st["detail"] and not rt._PROC
    assert rt.ensure_ready(timeout=1) is False


def test_settings_are_validated(monkeypatch, tmp_path):
    with pytest.raises(ValueError):
        rt.save_settings({"comfyui_dir": "relative/ComfyUI"})
    with pytest.raises(ValueError):
        rt.save_settings({"comfyui_dir": str(tmp_path)})         # no main.py
    with pytest.raises(ValueError):
        rt.save_settings({"startup_timeout_seconds": 5})
    with pytest.raises(ValueError):
        rt.save_settings({"conda_env": "bad name;rm"})
    (tmp_path / "main.py").write_text("", encoding="utf-8")
    monkeypatch.delenv("CINEFORGE_COMFYUI_DIR", raising=False)
    s = rt.save_settings({"comfyui_dir": str(tmp_path), "startup_timeout_seconds": 300, "auto_start": False})
    assert s["comfyui_dir"] == str(tmp_path) and s["startup_timeout_seconds"] == 300 and s["auto_start"] is False
    rt.save_settings({"comfyui_dir": None, "auto_start": True})


def test_python_is_found_in_the_named_conda_environment_not_base(monkeypatch, tmp_path):
    root = tmp_path / "miniconda3"
    exe = root / "envs" / "cineforge-ai" / ("python.exe" if os.name == "nt" else "bin/python")
    exe.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    base = root / ("python.exe" if os.name == "nt" else "bin/python")
    base.parent.mkdir(parents=True, exist_ok=True)
    base.write_text("", encoding="utf-8")
    monkeypatch.setenv("CONDA_EXE", str(root / ("Scripts" if os.name == "nt" else "bin") / "conda"))
    monkeypatch.delenv("CINEFORGE_COMFYUI_PYTHON", raising=False)
    folder = tmp_path / "ComfyUI"
    folder.mkdir()
    py, how = rt.resolve_python({**rt.DEFAULTS}, folder)
    assert py == exe and "cineforge-ai" in how
    emb = tmp_path / "python_embeded" / ("python.exe" if os.name == "nt" else "bin/python")
    emb.parent.mkdir(parents=True)
    emb.write_text("", encoding="utf-8")
    py, how = rt.resolve_python({**rt.DEFAULTS}, folder)        # a portable ComfyUI's own Python comes first
    assert py == emb


def test_child_environment_activates_the_conda_env(tmp_path, monkeypatch):
    prefix = tmp_path / "envs" / "cineforge-ai"
    (prefix / "conda-meta").mkdir(parents=True)
    (prefix / "Library" / "bin").mkdir(parents=True)
    (prefix / "bin").mkdir(parents=True, exist_ok=True)
    exe = prefix / ("python.exe" if os.name == "nt" else "bin/python")
    monkeypatch.setenv("PYTHONPATH", "/somewhere")
    env = rt._child_env(exe)
    assert env["CONDA_PREFIX"] == str(prefix)
    assert env["PATH"].split(os.pathsep)[0].startswith(str(prefix))
    assert "PYTHONPATH" not in env and env["PYTHONUNBUFFERED"] == "1"


def test_comfyui_api(client, monkeypatch, tmp_path):
    rt._reset_for_tests()
    st = client.get("/api/ai/comfyui").json()
    assert st["state"] in ("offline", "online") and "auto_start" in st and "python_source" in st
    r = client.put("/api/ai/comfyui/settings", json={"comfyui_dir": "relative"})
    assert r.status_code == 422
    assert client.post("/api/ai/comfyui/stop").json()["stopped"] is False   # nothing started by Cinesaturn


def test_image_provider_reports_starting_and_failed(monkeypatch):
    from app.ai.providers.comfyui import ComfyUIProvider
    rt._reset_for_tests()
    p = ComfyUIProvider("comfyui", f"http://127.0.0.1:{free_port()}", 5)
    rt._set(state=rt.STARTING, detail="Starting ComfyUI...", managed=True)
    assert p.health()["status"] == "starting"
    rt._set(state=rt.FAILED, error="ComfyUI exited during start-up (exit code 1).", managed=False)
    h = p.health()
    assert h["status"] == "failed" and "exit code 1" in h["detail"]
    rt._reset_for_tests()
