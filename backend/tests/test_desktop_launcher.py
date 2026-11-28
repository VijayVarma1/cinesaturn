"""Phase 9: the packaged backend's launcher, run as a real subprocess (as the desktop shell runs it)."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

BACKEND = Path(__file__).resolve().parents[1]
LAUNCHER = BACKEND / "cineforge_desktop.py"


def _env(home: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("CINEFORGE_")}   # the launcher sets its own
    env.update(CINEFORGE_HOME=str(home), LOCALAPPDATA=str(home.parent / "localappdata"), PYTHONDONTWRITEBYTECODE="1")
    return env


def _start(home: Path, *extra):
    return subprocess.Popen([sys.executable, str(LAUNCHER), "serve", "--watch-stdin", *extra], cwd=BACKEND,
                            env=_env(home), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1)


def _wait_line(proc, prefixes=("CINEFORGE_READY", "CINEFORGE_FAILED"), timeout=90):
    deadline = time.time() + timeout
    seen = []
    while time.time() < deadline:
        line = proc.stdout.readline()
        if not line and proc.poll() is not None:
            break
        seen.append(line)
        for p in prefixes:
            if line.startswith(p):
                return p, json.loads(line[len(p):])
    raise AssertionError("launcher gave no READY/FAILED line:\n" + "".join(seen[-30:]))


@pytest.fixture
def running(tmp_path):
    home = tmp_path / "Studio Data"          # a path with a space, like real Windows folders
    proc = _start(home)
    tag, info = _wait_line(proc)
    assert tag == "CINEFORGE_READY", info
    yield home, proc, info
    if proc.poll() is None:
        proc.kill()
        proc.wait(10)


def test_serves_on_loopback_creates_layout_and_stops_cleanly(running):
    home, proc, info = running
    assert info["url"].startswith("http://127.0.0.1:") and 38100 <= info["port"] < 38150
    for d in ("database", "data", "backups", "config", "temp", "runtime"):
        assert (home / d).is_dir()
    assert (home / "database" / "cineforge.db").exists() and (home / "config" / "ai_providers.json").exists()
    assert json.loads((home / "runtime" / "runtime.json").read_text())["pid"] == proc.pid
    r = httpx.get(info["url"] + "/api/health", timeout=10)
    assert r.status_code == 200 and r.json()["database"] == "connected"
    assert httpx.get(info["url"] + "/api/health", headers={"host": "attacker.example"}, timeout=10).status_code == 400
    paths = httpx.get(info["url"] + "/api/system/paths", timeout=10).json()
    assert paths["root"] == str(home)
    proc.stdin.write("shutdown\n")
    proc.stdin.flush()
    assert proc.wait(30) == 0
    assert not (home / "runtime" / "runtime.json").exists()          # clean shutdown removes the runtime file


def test_a_second_instance_on_the_same_data_is_refused(running):
    home, _proc, info = running
    second = _start(home)
    tag, detail = _wait_line(second)
    assert tag == "CINEFORGE_FAILED" and detail["code"] == "already_running" and detail["port"] == info["port"]
    assert second.wait(30) == 3


def test_closing_the_pipe_also_stops_the_backend(running):
    _home, proc, _info = running
    proc.stdin.close()                       # the desktop shell crashed or exited without a message
    assert proc.wait(30) == 0


def test_relocate_copies_verifies_and_keeps_the_old_folder(tmp_path):
    old = tmp_path / "old root"
    proc = _start(old)
    assert _wait_line(proc)[0] == "CINEFORGE_READY"
    proc.stdin.write("shutdown\n")
    proc.stdin.flush()
    proc.wait(30)
    (old / "data" / "project_1").mkdir(parents=True)
    (old / "data" / "project_1" / "frame.png").write_bytes(b"\x89PNG fake")
    new = tmp_path / "new root"
    env = _env(old)
    env.pop("CINEFORGE_HOME")                # use the saved location, as an installed app does
    env["LOCALAPPDATA"] = str(tmp_path / "localappdata")
    r = subprocess.run([sys.executable, str(LAUNCHER), "--home", str(old), "relocate", "--to", str(new)],
                       cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (new / "data" / "project_1" / "frame.png").read_bytes() == b"\x89PNG fake"
    assert (new / "database" / "cineforge.db").exists()
    assert (old / "data" / "project_1" / "frame.png").exists()      # never deleted
    pointer = json.loads((tmp_path / "localappdata" / "CineForgeStudio" / "location.json").read_text())
    assert pointer["root"] == str(new.resolve())
    r = subprocess.run([sys.executable, str(LAUNCHER), "paths"], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert json.loads(r.stdout)["root"] == str(new.resolve())       # the saved location is now used


def test_relocate_refuses_a_non_empty_target(tmp_path):
    (tmp_path / "taken").mkdir()
    (tmp_path / "taken" / "x.txt").write_text("keep me")
    r = subprocess.run([sys.executable, str(LAUNCHER), "--home", str(tmp_path / "root"), "relocate", "--to",
                        str(tmp_path / "taken")], cwd=BACKEND, env=_env(tmp_path / "root"), capture_output=True, text=True)
    assert r.returncode == 2 and "not empty" in r.stdout
    assert (tmp_path / "taken" / "x.txt").read_text() == "keep me"


def test_unedited_settings_are_refreshed_and_edited_ones_kept(tmp_path):
    import hashlib
    import importlib.util
    spec = importlib.util.spec_from_file_location("cineforge_desktop", LAUNCHER)
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    defaults, user = tmp_path / "defaults", tmp_path / "user"
    defaults.mkdir()
    user.mkdir()
    old_default, new_default = b'{"v": "old"}\n', b'{"v": "new"}\n'
    (defaults / "ai_providers.json").write_bytes(new_default)
    (defaults / "render.json").write_bytes(b'{"x": 1}\n')
    (defaults / "previous_defaults.json").write_text(json.dumps(
        {"ai_providers.json": [hashlib.sha256(old_default).hexdigest()]}))
    (user / "ai_providers.json").write_bytes(old_default)                 # shipped earlier, never edited
    assert launcher.refresh_defaults(defaults, user) == ["ai_providers.json"]
    assert (user / "ai_providers.json").read_bytes() == new_default
    kept = list(user.glob("ai_providers.before-*.json"))
    assert len(kept) == 1 and kept[0].read_bytes() == old_default         # old file kept
    assert (user / "render.json").exists()                                # missing default copied
    assert not (user / "previous_defaults.json").exists()                 # the hash list is not a setting
    (user / "ai_providers.json").write_bytes(b'{"v": "my edit"}\n')       # the user edits it
    assert launcher.refresh_defaults(defaults, user) == []
    assert (user / "ai_providers.json").read_bytes() == b'{"v": "my edit"}\n'


CHILD_PROBE = r'''
import subprocess, sys
sys.path.insert(0, sys.argv[1])
import cineforge_desktop
control = cineforge_desktop.detach_stdin()
# a program started now must get the null device, not the control pipe (on Windows it would block on the pipe)
child = subprocess.run([sys.executable, "-c", "import sys; print(repr(sys.stdin.read()))"],
                       capture_output=True, text=True, timeout=30)
print("child:" + child.stdout.strip())
print("control:" + control.readline().strip())
'''


def test_programs_started_by_the_service_do_not_inherit_the_control_pipe():
    out = subprocess.run([sys.executable, "-c", CHILD_PROBE, str(BACKEND)], input="shutdown\n",
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert "child:''" in out.stdout                 # the child read the null device
    assert "control:shutdown" in out.stdout         # the watcher still receives the shell's command
