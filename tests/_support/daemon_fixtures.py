import json
import os
import signal
import subprocess
import time

import test_mirror_index as base
from harness import OFF_HINT, ON_HINT, REPO

SRC = str(REPO / "plugin" / "src")
VERSION = json.loads((REPO / "plugin" / ".claude-plugin" / "plugin.json").read_text())["version"]


def wait_for(condition, seconds=20):
    deadline = time.time() + seconds
    while time.time() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError("condition not met in %d s" % seconds)


class DaemonCase(base.IndexCase):
    def run_py(self, code, **extra):
        return subprocess.run(
            [str(self.env.venv_python), "-c", "import sys; sys.path.insert(0, %r)\n%s" % (SRC, code)],
            capture_output=True,
            text=True,
            env=self.env.env(**extra),
        )

    def ask(self, op="version", **extra):
        """The daemon's reply to `op` (`exit` forced, as `index off` sends it), or None when no daemon answers."""
        args = "force=True" if op == "exit" else ""
        out = self.run_py("from session_recall.runtime import ipc; print(ipc.call(%r, %s))" % (op, args), **extra)
        return eval(out.stdout) if out.returncode == 0 else None

    def hook(self, **extra):
        out = self.env.run_hook("SessionStart", {}, **extra)
        self.assertEqual(out.returncode, 0)
        self.assertIn(out.stdout, (ON_HINT + "\n", OFF_HINT + "\n"))

    def start(self, **extra):
        self.hook(**extra)
        return wait_for(lambda: self.ask(**extra))

    def daemons(self):
        listing = subprocess.run(["ps", "-axo", "command"], capture_output=True, text=True).stdout
        return [
            line
            for line in listing.splitlines()
            if "session_recall.runtime.daemon" in line and str(self.env.data) in line
        ]

    def kill(self, reply):
        os.kill(reply["pid"], signal.SIGKILL)
        wait_for(lambda: self.ask() is None)
