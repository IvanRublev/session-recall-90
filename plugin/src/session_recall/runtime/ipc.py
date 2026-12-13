"""How to reach the daemon: its address and the wire format.

One request is one JSON line. A reply is one JSON line, or for a search several: those with `more` true come first
(`output` to print, `progress` to show), the last one answers.
"""

import hashlib
import json
import os
import socket
import stat
import sys
import tempfile
import time
import uuid
from pathlib import Path

from ..core import headless
from ..core.paths import data_dir

SOCKET_LIMIT = 104 if sys.platform == "darwin" else 108
SRC = Path(__file__).resolve().parents[2]


def version():
    """The plugin version; `SESSION_RECALL_TEST_VERSION` lets a test run a daemon of another version."""
    return (
        os.environ.get("SESSION_RECALL_TEST_VERSION")
        or json.loads((SRC.parent / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    )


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


MAIL_POLL = 0.1


def mailbox():
    """The folder of the file transport, or None. Only an eval sets it: the eval Bash sandbox can write its run's home
    folder (outside `.claude`) but cannot connect to a socket, and the scaffold and the run share that home."""
    return Path.home() / "session-recall-mailbox" if headless.mailbox_requested() else None


def _mail_stream(box, timeout, request):
    """The file transport of `stream`: the request is a `<id>.req` file, the daemon appends reply lines to `<id>.rep`."""
    if not (box / "ready").exists():
        raise ConnectionRefusedError("no daemon reads the mailbox")
    name = uuid.uuid4().hex
    tmp, req, rep = box / (name + ".tmp"), box / (name + ".req"), box / (name + ".rep")
    tmp.write_text(json.dumps(request), encoding="utf-8")
    os.replace(str(tmp), str(req))
    offset, heard = 0, time.monotonic()
    try:
        while True:
            try:
                with open(str(rep), "rb") as handle:
                    handle.seek(offset)
                    data = handle.read()
            except FileNotFoundError:
                data = b""
            cut = data.rfind(b"\n") + 1
            offset += cut
            for line in data[:cut].splitlines():
                heard = time.monotonic()
                reply = json.loads(line)
                yield reply
                if not reply.get("more"):
                    return
            if timeout is not None and time.monotonic() - heard > timeout:
                raise socket.timeout("the daemon sent no reply through the mailbox")
            time.sleep(MAIL_POLL)
    finally:
        for path in (req, rep):
            path.unlink(missing_ok=True)


def stream(op, timeout=5, **args):
    """Sends one request and yields each reply dict as it arrives, the last one without `more`.
    Raises OSError when no daemon answers."""
    box = mailbox()
    if box is not None:
        yield from _mail_stream(box, timeout, dict(args, op=op, token=None))
        return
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
