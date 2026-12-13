"""Making a daemon of this plugin version run: the check of the one that answers, ending an old or stuck one, starting
a new one, and the detached helper a hook uses so it never waits on the daemon."""

import json
import socket
import subprocess
import sys
import time
from pathlib import Path

from ...core.paths import data_dir
from . import ending
from .. import ipc

START_WAIT = 15
PROBE_WAIT = 5  # seconds a daemon may take to answer `version` before it counts as stuck


def _running(timeout=PROBE_WAIT):
    """The daemon's `version` reply (its `version` and `pid`), or None when none answers. Raises `socket.timeout` when
    a daemon takes the connection and stays silent for `timeout` seconds."""
    try:
        return ipc.call("version", timeout=timeout)
    except socket.timeout:
        raise
    except (OSError, ValueError):
        return None


def running_version():
    """The running daemon's version for a poll that must not stall: a silent daemon counts as none, after 2 seconds."""
    try:
        return (_running(2) or {}).get("version")
    except socket.timeout:
        return None


def _spawn(*args):
    data_dir().mkdir(parents=True, exist_ok=True)
    flags = {"creationflags": 0x00000008 | 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
    with open(str(data_dir() / "plugin.log"), "ab") as log:
        subprocess.Popen(
            [sys.executable, "-E", "-s", *args],
            cwd=str(ipc.SRC),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            **flags,
        )


def _start():
    # argv carries the data folder, so `ps` tells the daemons of different data folders apart
    _spawn("-m", "session_recall.runtime.daemon", str(data_dir()))


def _old_daemon(mine, found, stuck=None):
    """The pid of the daemon to end, or None. `found` is the `version` reply of a lower-version daemon, None when it is
    silent; a silent one is found by the process id and version in `daemon.lock`. An answering one is told to exit first.
    `stuck` is the `daemon.lock` record read before a silent probe of a daemon: a holder of the current version that
    still matches it is ended too, while a daemon another caller started meanwhile has a different record."""
    if found is not None:
        try:
            ipc.call("exit", timeout=2, version=mine)
        except (OSError, ValueError):
            pass
        if found.get("pid") is not None:
            return found["pid"]
    holder = ending.holder()
    if holder and (holder[1] is None or ipc.higher(mine, holder[1]) or holder == stuck) and ending.is_daemon(holder[0]):
        return holder[0]


def in_background(op=None, timeout=5, marker=None, **args):
    """Hands `ensure(True)` and then the request `op` to a detached helper and returns at once: a hook never waits on
    the daemon. The daemon writes the answer to `pending/`, from where a later hook injects it. `marker` is a file the
    hook wrote to say the request is in flight; the helper removes it when the daemon does not take the request."""
    request = json.dumps(dict(args, op=op, timeout=timeout, marker=marker))
    try:
        _spawn("-c", "import sys; from session_recall.runtime import launch; launch.ensure_then(sys.argv[1])", request)
    except OSError:
        if marker:
            Path(marker).unlink(missing_ok=True)
        raise


def ensure_then(request):
    """The helper of `in_background`: makes a daemon run, then sends it the request (a JSON object)."""
    args = json.loads(request)
    op, marker = args.pop("op"), args.pop("marker")
    taken = False
    try:
        taken = ensure(True) and (not op or bool(ipc.call(op, **args).get("ok", True)))
    finally:
        if marker and not taken:
            Path(marker).unlink(missing_ok=True)


def ensure(wait):
    """Makes a daemon of this plugin version run. Returns True when one answers.

    A daemon of a lower version, or a lower-version one that holds `daemon.lock` without answering, is told to exit
    and ended by force when it does not; a daemon of the current version that takes the connection and sends no reply
    within `PROBE_WAIT` seconds is ended by force too; a daemon of a higher version is left alone and the answer is
    False. The whole call, with `wait`, ends `START_WAIT` seconds after it began. Without
    `wait` the new daemon starts in the background and the answer is False; the daemon takes `daemon.lock`, so
    concurrent callers end up with one daemon.
    """
    deadline = time.time() + START_WAIT
    mine = ipc.version()
    before = ending.holder()
    try:
        found, silent = _running(), False
    except socket.timeout:
        found, silent = None, True
    if found is not None and (found.get("version") == mine or not ipc.higher(mine, found.get("version"))):
        return found.get("version") == mine
    old = _old_daemon(mine, found, before if silent else None)
    if old is not None:
        if not wait:
            _spawn("-c", "from session_recall.runtime import launch; launch.ensure(True)")
            return False
        ending.end(old, deadline)
    _start()
    if not wait:
        return False
    while time.time() < deadline:
        if running_version() == mine:
            return True
        time.sleep(0.1)
    return False
