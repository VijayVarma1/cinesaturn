"""Child-process supervision shared by the runtimes Cinesaturn starts itself.

Windows (validated): a child that must not outlive the app is created suspended in its own process group without a
console window, assigned to a Job Object with KILL_ON_JOB_CLOSE (the whole tree ends when the job handle closes,
including when the app ends unexpectedly), then resumed. Stopping ends the job, or uses ``taskkill /T /F`` when the
job could not be created.

POSIX (not yet validated as a product platform): the child starts in a new session; stopping sends SIGTERM to its
process group and SIGKILL after the timeout. A POSIX child is not killed automatically if the app itself crashes;
an orderly shutdown stops it. Closing that gap is portability phase X2.

The functions reproduce the behaviour that ComfyUI's lifecycle manager (app.ai.comfyui_runtime) has used since
1.0.0. Ownership rules stay with the caller: only processes started here are ever stopped here.
"""
from __future__ import annotations

import logging
import os
import signal
import subprocess
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import IO, Any

IS_WINDOWS = os.name == "nt"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)          # 0 outside Windows
CREATE_SUSPENDED = 0x00000004
_KILL_ON_JOB_CLOSE = 0x2000
_log = logging.getLogger("cineforge.portability.process")


def background_flags(*, new_group: bool = False, suspended: bool = False) -> int:
    """Windows creation flags for a background child (no console window); 0 elsewhere."""
    if not IS_WINDOWS:
        return 0
    flags = NO_WINDOW
    if new_group:
        flags |= subprocess.CREATE_NEW_PROCESS_GROUP
    if suspended:
        flags |= CREATE_SUSPENDED
    return flags


def assign_kill_on_close_job(pid: int, log: logging.Logger | None = None, label: str = "the process"):
    """Windows: put a (suspended) child into a Job Object that kills the whole tree when its handle closes, then
    resume it. Always resumes the child. Returns the job handle, or None when assignment failed (the caller then
    stops the process by PID)."""
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

    class BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

    class EXTENDED(ctypes.Structure):
        _fields_ = [("Basic", BASIC), ("Io", IO_COUNTERS), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.OpenProcess.restype = wintypes.HANDLE
    h = k32.OpenProcess(0x0100 | 0x0001 | 0x0800 | 0x1000, False, pid)  # SET_QUOTA|TERMINATE|SUSPEND_RESUME|QUERY_LIMITED
    job, ok = None, False
    try:
        job = k32.CreateJobObjectW(None, None)
        info = EXTENDED()
        info.Basic.LimitFlags = _KILL_ON_JOB_CLOSE
        k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info))
        ok = bool(k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(h)))
    finally:   # the child was created suspended: always let it run, job or not
        ctypes.WinDLL("ntdll").NtResumeProcess(wintypes.HANDLE(h))
        k32.CloseHandle(wintypes.HANDLE(h))
    if not ok:
        (log or _log).warning("could not assign %s to a job object (error %s); it will be stopped by PID",
                              label, ctypes.get_last_error())
        if job:
            k32.CloseHandle(wintypes.HANDLE(job))
        return None
    return job


def close_job(job, kill: bool) -> None:
    """Windows: optionally terminate every process in the job, then release the handle."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32")
    if kill:
        k32.TerminateJobObject(wintypes.HANDLE(job), 1)
    k32.CloseHandle(wintypes.HANDLE(job))


def terminate_tree(proc: subprocess.Popen) -> None:
    """Ask a child and its descendants to end: ``taskkill /T /F`` on Windows, SIGTERM to its group elsewhere."""
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass


def force_kill_group(proc: subprocess.Popen) -> None:
    """POSIX: SIGKILL the child's process group (no-op on Windows, where the job or taskkill already forced it)."""
    if IS_WINDOWS:
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


@dataclass
class SupervisedProcess:
    """A child started (and therefore owned) by a ProcessSupervisor."""
    proc: subprocess.Popen
    job: Any = None
    label: str = "process"
    _closed: bool = field(default=False, repr=False)

    @property
    def pid(self) -> int:
        return self.proc.pid

    def running(self) -> bool:
        return self.proc.poll() is None

    def wait(self, timeout: float | None = None) -> int:
        return self.proc.wait(timeout)

    def stop(self, timeout: float = 20.0) -> int | None:
        """End the child and its whole tree; returns the exit code. Same sequence as ComfyUI's manager."""
        if self.running():
            if IS_WINDOWS and self.job:
                close_job(self.job, kill=True)
                self.job = None
            else:
                terminate_tree(self.proc)
            try:
                self.proc.wait(timeout)
            except subprocess.TimeoutExpired:
                force_kill_group(self.proc)
                self.proc.kill()
                self.proc.wait(10)
        self.release()
        return self.proc.returncode

    def release(self) -> None:
        """Forget the job handle without killing (used after the child has ended)."""
        if self.job and IS_WINDOWS:
            close_job(self.job, kill=False)
        self.job = None
        self._closed = True


class ProcessSupervisor:
    """Starts children that end with their tree, tracks which ones it owns, and stops them on request."""

    def __init__(self, log: logging.Logger | None = None):
        self._log = log or _log
        self._owned: list[SupervisedProcess] = []
        self._lock = threading.Lock()

    def start(self, args: Sequence[str], *, cwd: str | None = None, env: dict | None = None,
              stdout: IO | int | None = None, stderr: IO | int | None = None,
              label: str = "process") -> SupervisedProcess:
        if IS_WINDOWS:
            proc = subprocess.Popen(list(args), cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=stdout,
                                    stderr=stderr, creationflags=background_flags(new_group=True, suspended=True))
            job = assign_kill_on_close_job(proc.pid, self._log, label)
        else:
            proc = subprocess.Popen(list(args), cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=stdout,
                                    stderr=stderr, start_new_session=True)
            job = None
        child = SupervisedProcess(proc, job, label)
        with self._lock:
            self._owned.append(child)
        return child

    def owns(self, pid: int) -> bool:
        with self._lock:
            return any(c.pid == pid for c in self._owned)

    def owned(self) -> list[SupervisedProcess]:
        with self._lock:
            return list(self._owned)

    def stop(self, child: SupervisedProcess, timeout: float = 20.0) -> int | None:
        code = child.stop(timeout)
        with self._lock:
            if child in self._owned:
                self._owned.remove(child)
        return code

    def stop_all(self, timeout: float = 20.0) -> None:
        """Orderly shutdown: stop every child this supervisor started (never anything else)."""
        for child in self.owned():
            self.stop(child, timeout)
