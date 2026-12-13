"""Ending a daemon of a lower version: which process to end and how, by its own exit, SIGTERM, then SIGKILL."""

import json
import os
import signal
import subprocess
import sys
import time

from ...core.paths import data_dir

END_WAIT = 2  # seconds each step waits: the process on its own, after SIGTERM, after SIGKILL


def holder():
    """(pid, version) from `daemon.lock`; version is None for a daemon that wrote none. None without a pid."""
    try:
        record = json.loads((data_dir() / "daemon.lock").read_text(encoding="utf-8"))
        return int(record["pid"]), record.get("version")
    except (OSError, ValueError, KeyError, TypeError):
        return None


def is_daemon(pid):
    """True when `pid` runs a session-recall daemon of this data folder, so a reused process id is never signalled."""
    if sys.platform == "win32":
        return False  # shortcut: no command-line lookup on Windows; a daemon that answers `version` is still replaced
    try:
        command = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
    except OSError:
        return False
    return "session_recall.runtime.daemon" in command and str(data_dir()) in command


def _alive(pid):
    if sys.platform == "win32":
        import ctypes

        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        kernel.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel.CloseHandle(handle)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def _terminate(pid):
    """Windows has no SIGTERM: TerminateProcess ends the process at once."""
    import ctypes

    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(0x0001, False, pid)  # PROCESS_TERMINATE
    if handle:
        kernel.TerminateProcess(handle, 1)
        kernel.CloseHandle(handle)


def end(pid, deadline):
    """Waits for `pid` to end: `END_WAIT` seconds on its own, then SIGTERM and `END_WAIT`, then SIGKILL and `END_WAIT`.
    No wait runs past `deadline`. A suspended process ignores SIGTERM, so SIGKILL is the step that ends it."""
    for sig in (None, "TERM", "KILL"):
        if sig is not None:
            try:
                if sys.platform == "win32":
                    _terminate(pid)
                else:
                    os.kill(pid, signal.SIGTERM if sig == "TERM" else signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                return
        stop = min(time.time() + END_WAIT, deadline)
        while _alive(pid):
            if time.time() >= stop:
                break
            time.sleep(0.05)
        else:
            return
