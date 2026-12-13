"""Ticket 30: `ensure` leaves a daemon that answers slowly or streams alone, starts one when none runs, and the helper
of `in_background` removes the hook's marker when the daemon does not take the request."""

import os
import subprocess
import tempfile
import unittest
from unittest import mock

import test_mirror_index as base
from daemon_fixtures import VERSION
from harness import REPO
from session_recall.runtime.launch import ending
from session_recall.runtime import ipc, launch

FAKE_DAEMON = str(REPO / "tests" / "_support" / "fake_daemon.py")


class FakeDaemonCase(base.IndexCase):
    def fake(self, mode):
        self.env.data.mkdir(parents=True, exist_ok=True)
        argv = [self.env.venv_python, FAKE_DAEMON, "session_recall.runtime.daemon", str(self.env.data), mode, VERSION]
        proc = subprocess.Popen([str(a) for a in argv], stdout=subprocess.PIPE, env=self.env.env())
        self.addCleanup(proc.kill)
        self.assertEqual(proc.stdout.readline().strip(), b"ready")
        return proc

    def run_py(self, code):
        out = subprocess.run(
            [
                str(self.env.venv_python),
                "-c",
                "import sys; sys.path.insert(0, %r)\n%s" % (str(REPO / "plugin" / "src"), code),
            ],
            capture_output=True,
            text=True,
            env=self.env.env(),
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip()


class AnswersTest(FakeDaemonCase):
    def test_a_daemon_that_answers_in_3_seconds_is_not_restarted(self):
        proc = self.fake("slowreply")
        self.assertEqual(self.run_py("from session_recall.runtime import launch; print(launch.ensure(True))"), "True")
        self.assertIsNone(proc.poll())

    def test_a_request_that_streams_longer_than_the_probe_completes_without_a_restart(self):
        proc = self.fake("stream")
        parts = self.run_py(
            "from session_recall.runtime import ipc, launch\n"
            "print(launch.ensure(True))\n"
            "print(len(list(ipc.stream('search', timeout=None))))"
        )
        self.assertEqual(parts.split(), ["True", "7"])  # six parts and the last reply
        self.assertIsNone(proc.poll())


class NoDaemonTest(unittest.TestCase):
    """A missing socket file and a refused connection start a daemon and signal nothing."""

    def setUp(self):
        self.data = tempfile.TemporaryDirectory()
        self.addCleanup(self.data.cleanup)
        self.enter(mock.patch.dict(os.environ, {"SESSION_RECALL_DATA": self.data.name}))
        self.enter(mock.patch.object(launch, "START_WAIT", 0.5))
        self.start = self.enter(mock.patch.object(launch, "_start"))
        self.kill = self.enter(mock.patch.object(ending.os, "kill"))
        self.end = self.enter(mock.patch.object(ending, "end"))

    def enter(self, patch):
        self.addCleanup(patch.stop)
        return patch.start()

    def test_no_socket_file(self):
        self.assertFalse(launch.ensure(wait=True))
        self.start.assert_called_once_with()
        self.kill.assert_not_called()
        self.end.assert_not_called()

    def test_connection_refused(self):
        import socket

        leftover = socket.socket(socket.AF_UNIX)
        leftover.bind(str(ipc.socket_path()))
        leftover.close()  # the file stays, nobody listens
        self.assertFalse(launch.ensure(wait=True))
        self.start.assert_called_once_with()
        self.kill.assert_not_called()
        self.end.assert_not_called()


class MarkerTest(unittest.TestCase):
    """The helper removes the hook's in-flight marker when the daemon does not take the request."""

    def helper(self, ensured, reply=None):
        with tempfile.TemporaryDirectory() as folder:
            marker = os.path.join(folder, "s.running")
            open(marker, "w").close()
            request = '{"op": "recall", "timeout": 5, "marker": %r}' % marker
            with (
                mock.patch.object(launch, "ensure", return_value=ensured),
                mock.patch.object(ipc, "call", return_value=reply),
            ):
                launch.ensure_then(request.replace("'", '"'))
            return os.path.exists(marker)

    def test_no_daemon_removes_it(self):
        self.assertFalse(self.helper(False))

    def test_a_refused_request_removes_it(self):
        self.assertFalse(self.helper(True, {"ok": False}))

    def test_a_taken_request_leaves_it_to_the_daemon(self):
        self.assertTrue(self.helper(True, {"ok": True}))


if __name__ == "__main__":
    unittest.main()
