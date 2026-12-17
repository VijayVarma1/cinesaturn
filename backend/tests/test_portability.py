"""Portability X1: the platform abstractions reproduce 1.0.0 behaviour (Windows) and report other platforms honestly."""
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from app.portability import gpu, paths, process, system_tts

BACKEND = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------------ paths

def test_platform_names():
    assert paths.platform_name("nt", "win32") == "windows"
    assert paths.platform_name("posix", "linux") == "linux"
    assert paths.platform_name("posix", "darwin") == "macos"
    assert paths.platform_name("posix", "freebsd14") == "other"


def test_windows_pointer_is_under_localappdata(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path / "AppData" / "Local")}
    assert paths.app_data_dir(env) == tmp_path / "AppData" / "Local" / "CineForgeStudio"
    assert paths.storage_pointer_file(env) == tmp_path / "AppData" / "Local" / "CineForgeStudio" / "location.json"


@pytest.mark.parametrize("platform", ["linux", "macos"])
def test_simulated_posix_keeps_the_1_0_0_fallback(tmp_path, platform):
    # 1.0.0 used ~/.local/share on every platform without LOCALAPPDATA; X1 must not move it (macOS-native is X4).
    home = tmp_path / "home" / "example"
    assert paths.storage_pointer_file({}, home) == home / ".local" / "share" / "CineForgeStudio" / "location.json"
    assert paths.storage_pointer_file({"LOCALAPPDATA": ""}, home) == home / ".local" / "share" / "CineForgeStudio" / "location.json"


def test_legacy_folder_name_is_kept():
    assert paths.APP_FOLDER == "CineForgeStudio"
    assert paths.POINTER_NAME == "location.json"


def test_launcher_uses_the_same_locations(tmp_path, monkeypatch):
    sys.path.insert(0, str(BACKEND))
    import cineforge_desktop as desk
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lad"))
    assert desk.pointer_file() == tmp_path / "lad" / "CineForgeStudio" / "location.json"
    assert desk.APP_FOLDER == paths.APP_FOLDER
    root = tmp_path / "root"
    layout = desk.layout(root)
    assert layout["config"] == paths.config_dir(root)
    assert layout["temp"] == paths.cache_dir(root)
    assert layout["runtime"] == paths.runtime_dir(root)


# ------------------------------------------------------------------ process

def test_background_flags_match_1_0_0():
    if os.name == "nt":
        expected = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP | 0x00000004
        assert process.background_flags(new_group=True, suspended=True) == expected
        assert process.NO_WINDOW == subprocess.CREATE_NO_WINDOW
    else:
        assert process.background_flags(new_group=True, suspended=True) == 0
        assert process.NO_WINDOW == 0


def _alive(pid: int) -> bool:
    """Does a process with this id exist? Never sends anything to it.

    POSIX: ``os.kill(pid, 0)`` is the standard existence check (signal 0 is not delivered). It must NOT be used on
    Windows, where ``os.kill`` with 0 (``signal.CTRL_C_EVENT``) sends a real Ctrl+C to the console process group -
    which interrupted the whole pytest run. Windows asks the kernel instead: open the process for a limited query and
    read its exit code (``STILL_ACTIVE`` while it runs).
    """
    if os.name == "nt":
        return _alive_windows(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:                        # it exists but belongs to someone else
        return True
    return True


def _alive_windows(pid: int) -> bool:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    process_query_limited_information, still_active = 0x1000, 259
    error_access_denied = 5
    handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
    if not handle:
        # access denied means the process exists but we may not query it; anything else (87: no such process) means
        # it is gone
        return ctypes.get_last_error() == error_access_denied
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True                            # it exists; its state could not be read
        return code.value == still_active
    finally:
        kernel32.CloseHandle(handle)


def test_alive_check_tells_running_from_finished_processes():
    assert _alive(os.getpid())
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait(timeout=30)
    deadline = time.monotonic() + 10               # a finished child disappears once it has been reaped
    while _alive(p.pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not _alive(p.pid)


def test_alive_check_never_sends_a_signal_on_windows(monkeypatch):
    """On Windows os.kill(pid, 0) is Ctrl+C for the whole console: the check must not call it."""
    def forbidden(*_a, **_k):
        raise AssertionError("os.kill must not be used to test for a process on Windows")
    if os.name != "nt":
        pytest.skip("Windows behaviour; the POSIX check uses signal 0 by design")
    monkeypatch.setattr(os, "kill", forbidden)
    assert _alive(os.getpid())


def test_supervisor_stops_the_child_and_its_tree(tmp_path):
    marker = tmp_path / "grandchild.pid"
    script = tmp_path / "parent.py"
    script.write_text(textwrap.dedent(f"""
        import subprocess, sys, time
        g = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        open({str(marker)!r}, "w").write(str(g.pid))
        time.sleep(120)
    """), encoding="utf-8")
    sup = process.ProcessSupervisor()
    child = sup.start([sys.executable, str(script)], label="test child")
    try:
        deadline = time.monotonic() + 20
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert marker.exists(), "grandchild did not start"
        grandchild = int(marker.read_text())
        assert sup.owns(child.pid) and child.running()
        code = sup.stop(child, timeout=10)
        assert code is not None and not child.running()
        assert not sup.owns(child.pid)
        if os.name != "nt":                      # on Windows the job object ends the tree (checked in live acceptance)
            deadline = time.monotonic() + 10
            while _alive(grandchild) and time.monotonic() < deadline:
                time.sleep(0.1)
            assert not _alive(grandchild), "grandchild survived the tree stop"
    finally:
        sup.stop_all(timeout=5)


def test_supervisor_only_stops_what_it_started():
    sup = process.ProcessSupervisor()
    assert sup.owned() == [] and not sup.owns(os.getpid())
    sup.stop_all()                                # nothing owned: nothing happens
    assert _alive(os.getpid())


# ------------------------------------------------------------------ GPU

SMI = "NVIDIA GeForce RTX 3060, 812, 12288, 3, 41\nbroken line\n"


def test_parse_nvidia_smi():
    assert gpu.parse_nvidia_smi(SMI) == [{"name": "NVIDIA GeForce RTX 3060", "memory_used_mib": 812,
                                          "memory_total_mib": 12288, "utilization_percent": 3, "temperature_c": 41}]
    assert gpu.parse_nvidia_smi("A, x, 1024, [N/A], 50")[0]["memory_used_mib"] is None


def test_no_nvidia_smi_means_no_reading(monkeypatch):
    monkeypatch.setattr(gpu.shutil, "which", lambda name: None)
    from app.ai.runtime import gpu_status
    assert gpu_status() is None and gpu.nvidia_devices() is None


def test_capability_reports_unsupported_platforms_honestly():
    card = gpu.parse_nvidia_smi(SMI)
    ok = gpu.capability(card, "windows")
    assert ok["supported"] and ok["backend"] == "nvidia-smi" and ok["devices"] == card
    mac = gpu.capability([], "macos")
    assert not mac["supported"] and mac["backend"] is None and "macOS" in mac["reason"]
    linux = gpu.capability([], "linux")
    assert not linux["supported"] and "nvidia-smi" in linux["reason"]


# ------------------------------------------------------------------ system speech

def test_system_tts_per_platform():
    assert system_tts.provider_id("windows") == "windows_sapi"
    for p in ("linux", "macos", "other"):
        d = system_tts.describe(p)
        assert d["provider"] is None and not d["supported"] and "Piper" in d["reason"]


def test_sapi_provider_refuses_where_unsupported(monkeypatch):
    from app.ai.base import ProviderUnavailableError
    from app.ai.providers import tts
    monkeypatch.setattr(tts.system_tts, "supported", lambda platform=None: False)
    with pytest.raises(ProviderUnavailableError):
        tts.WindowsSapiProvider("windows_sapi", "process://localhost", 5)._powershell("Write-Output 1")


def test_piper_stays_independent_of_system_speech():
    from app.ai.providers import PiperProvider  # noqa: F401 - importable on every platform
    assert "piper" not in system_tts._ENGINES.values()
