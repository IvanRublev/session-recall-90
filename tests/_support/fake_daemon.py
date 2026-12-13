"""A stand-in for a daemon of another version: python fake_daemon.py session_recall.runtime.daemon DATA MODE VERSION [RECORDED].

The first argument makes its command line look like a daemon of DATA to `ps`. It takes `daemon.lock`, records its pid
and RECORDED (default VERSION; `-` records no version) in it, prints `ready` and then serves `version` and `exit`.

MODE `slow`: `exit` ends it 12 s later (longer than the daemon's lock wait) and it ignores SIGTERM.
MODE `stuck`: it answers `exit` and keeps running; SIGTERM ends it.
MODE `nosocket`: it holds the lock and opens no socket; SIGTERM ends it.
MODE `slowreply`: it answers `version` 3 s late, within the 5 s probe.
MODE `stream`: it answers `search` with a part each second for 6 s, longer than the 5 s probe, then the last reply.
"""

import fcntl
import json
import os
import signal
import socket
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugin" / "src"))
from session_recall.runtime import ipc  # noqa: E402

_, _, data, mode, version = sys.argv[:5]
recorded = sys.argv[5] if len(sys.argv) > 5 else version

lock = os.fdopen(os.open(os.path.join(data, "daemon.lock"), os.O_RDWR | os.O_CREAT, 0o644), "r+")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
record = {"pid": os.getpid()}
if recorded != "-":
    record["version"] = recorded
lock.write(json.dumps(record).ljust(128))
lock.flush()

if mode == "slow":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
if mode == "nosocket":
    print("ready", flush=True)
    time.sleep(600)

path = ipc.socket_path()
if path.exists():
    path.unlink()
listener = socket.socket(socket.AF_UNIX)
listener.bind(str(path))
listener.listen(8)
print("ready", flush=True)
while True:
    conn, _ = listener.accept()
    with conn:
        op = json.loads(conn.makefile("rb").readline())["op"]
        if op == "version" and mode == "slowreply":
            time.sleep(3)
        if op == "search" and mode == "stream":
            for part in range(6):
                time.sleep(1)
                conn.sendall((json.dumps({"progress": "part %d" % part, "more": True}) + "\n").encode())
        reply = {"version": version, "pid": os.getpid()} if op == "version" else {"ok": True}
        conn.sendall((json.dumps(reply) + "\n").encode())
    if op == "exit" and mode == "slow":
        threading.Timer(12, os._exit, [0]).start()
