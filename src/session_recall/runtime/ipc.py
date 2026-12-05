"""How to reach the daemon: its address, the wire format and the client side of starting it.

One request is one JSON line. A reply is one JSON line, or for a search several: those with `more` true come first
(`output` to print, `progress` to show), the last one answers.
"""

import hashlib
import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ..core.paths import data_dir
from . import ending

SOCKET_LIMIT = 104 if sys.platform == "darwin" else 108
SRC = Path(__file__).resolve().parents[2]
START_WAIT = 15
PROBE_WAIT = 5  # seconds a daemon may take to answer `version` before it counts as stuck


def version():
    """The plugin version; `SESSION_RECALL_TEST_VERSION` lets a test run a daemon of another version."""
    return (
        os.environ.get("SESSION_RECALL_TEST_VERSION")
        or json.loads((SRC.parent / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    )


def use_tcp():
    """Windows has no unix sockets; `SESSION_RECALL_TEST_TCP=1` makes the other systems take that path."""
    return sys.platform == "win32" or os.environ.get("SESSION_RECALL_TEST_TCP") == "1"


def _private_dir():
    """The short-path socket folder when it is the user's own and mode 0700, else None."""
    xdg = os.environ.get("XDG_RUNTIME_DIR")
    if sys.platform.startswith("linux") and xdg:
        folder = Path(xdg) / "session-recall"
    else:
        folder = Path(tempfile.gettempdir()) / ("session-recall-%d" % os.getuid())
    try:
        try:
            os.mkdir(str(folder), 0o700)
            os.chmod(str(folder), 0o700)
        except FileExistsError:
            pass
        info = os.lstat(str(folder))
    except OSError:
        return None
    if stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700:
        return folder
    return None


def socket_path():
    """Path of the unix socket, or None when the data folder path is too long and no safe folder exists."""
    path = data_dir() / "daemon.sock"
    if len(os.fsencode(str(path))) < SOCKET_LIMIT:
        return path
    folder = _private_dir()
    if folder is None:
        return None
    return folder / ("daemon-%s.sock" % hashlib.sha1(os.fsencode(str(data_dir()))).hexdigest()[:12])


def _connect(timeout):
    try:
        if use_tcp():
            info = json.loads((data_dir() / "daemon.json").read_text(encoding="utf-8"))
            conn = socket.create_connection(("127.0.0.1", info["port"]), timeout)
            return conn, info["token"]
        path = socket_path()
        if path is None:
            raise ConnectionError("no safe folder for the socket")
        conn = socket.socket(socket.AF_UNIX)
        conn.settimeout(timeout)
        conn.connect(str(path))
        return conn, None
    except (ValueError, KeyError) as e:
        raise ConnectionError("unusable daemon.json: %s" % e) from e


def stream(op, timeout=5, **args):
    """Sends one request and yields each reply dict as it arrives, the last one without `more`.
    Raises OSError when no daemon answers."""
    conn, token = _connect(timeout)
    with conn:
        conn.sendall((json.dumps(dict(args, op=op, token=token)) + "\n").encode("utf-8"))
        replies = conn.makefile("rb")
        while True:
            line = replies.readline()
            if not line:
                raise ConnectionError("the daemon dropped the connection")
            reply = json.loads(line)
            yield reply
            if not reply.get("more"):
                return


def call(op, timeout=5, **args):
    """Sends one request and returns the last reply dict. Raises OSError when no daemon answers."""
    reply = None
    for reply in stream(op, timeout, **args):  # noqa: B007 (keeps the last reply)
        pass
    return reply


def _running(timeout=PROBE_WAIT):
    """The daemon's `version` reply (its `version` and `pid`), or None when none answers. Raises `socket.timeout` when
    a daemon takes the connection and stays silent for `timeout` seconds."""
    try:
        return call("version", timeout=timeout)
    except socket.timeout:
        raise
    except (OSError, ValueError):
        return None


def _running_version():
    """The running daemon's version for a poll that must not stall: a silent daemon counts as none, after 2 seconds."""
    try:
        return (_running(2) or {}).get("version")
    except socket.timeout:
        return None


def numbers(text):
    """A version as a tuple of numbers, so 0.1.10 is higher than 0.1.9; None when it is not dotted numbers."""
    try:
        return tuple(int(part) for part in text.split("."))
    except (AttributeError, ValueError):
        return None


def higher(a, b):
    """True when version `a` is higher than version `b`; False when either is not dotted numbers."""
    x, y = numbers(a), numbers(b)
    return x is not None and y is not None and x > y


def _spawn(*args):
    data_dir().mkdir(parents=True, exist_ok=True)
    flags = {"creationflags": 0x00000008 | 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
    with open(str(data_dir() / "plugin.log"), "ab") as log:
        subprocess.Popen(
            [sys.executable, "-E", "-s", *args],
            cwd=str(SRC),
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
            call("exit", timeout=2, version=mine)
        except (OSError, ValueError):
            pass
        if found.get("pid") is not None:
            return found["pid"]
    holder = ending.holder()
    if holder and (holder[1] is None or higher(mine, holder[1]) or holder == stuck) and ending.is_daemon(holder[0]):
        return holder[0]


def in_background(op=None, timeout=5, marker=None, **args):
    """Hands `ensure(True)` and then the request `op` to a detached helper and returns at once: a hook never waits on
    the daemon. The daemon writes the answer to `pending/`, from where a later hook injects it. `marker` is a file the
    hook wrote to say the request is in flight; the helper removes it when the daemon does not take the request."""
    request = json.dumps(dict(args, op=op, timeout=timeout, marker=marker))
    try:
        _spawn("-c", "import sys; from session_recall.runtime import ipc; ipc.ensure_then(sys.argv[1])", request)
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
        taken = ensure(True) and (not op or bool(call(op, **args).get("ok", True)))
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
    mine = version()
    before = ending.holder()
    try:
        found, silent = _running(), False
    except socket.timeout:
        found, silent = None, True
    if found is not None and (found.get("version") == mine or not higher(mine, found.get("version"))):
        return found.get("version") == mine
    old = _old_daemon(mine, found, before if silent else None)
    if old is not None:
        if not wait:
            _spawn("-c", "from session_recall.runtime import ipc; ipc.ensure(True)")
            return False
        ending.end(old, deadline)
    _start()
    if not wait:
        return False
    while time.time() < deadline:
        if _running_version() == mine:
            return True
        time.sleep(0.1)
    return False
