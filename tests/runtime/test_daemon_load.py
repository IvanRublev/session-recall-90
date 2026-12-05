"""Ticket 30: skill commands get a reply under index load, and a daemon that stays silent for 5 seconds is replaced."""

import os
import re
import signal
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

import test_mirror_index as base
from daemon_fixtures import VERSION, wait_for
from harness import REPO
from session_recall.runtime import ending, ipc
from vector_fixtures import FAKE, VectorCase

FAKE_DAEMON = str(REPO / "tests" / "_support" / "fake_daemon.py")
SLOW = dict(FAKE, SESSION_RECALL_TEST_EMBED_DELAY="600")  # the embedder child takes long per batch
SESSIONS = 5
CALLERS = 20
TIMED = "import time; t = time.time(); from session_recall.runtime import ipc; ipc.call(%r); print(time.time() - t)"


class LoadCase(VectorCase):
    def setUp(self):
        super().setUp()
        self.env.fake_claude.fail("hang")  # a Haiku summary takes as long as the test
        for i in range(SESSIONS):
            sid = "s%d" % i
            self.write(sid, self.talk(["question number %d about the retention period" % i], sid=sid))
        self.start(**SLOW)
        for i in range(SESSIONS):
            self.stop("s%d" % i, **SLOW)
        wait_for(lambda: self.queued() >= SESSIONS)

    def queued(self):
        found = re.search(r"index queue: (\d+) sessions waiting", self.found("status"))
        return int(found.group(1)) if found else 0

    def ensure(self):
        out = self.run_py("from session_recall.runtime import ipc; print(ipc.ensure(True))")
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip() == "True"

    def suspend(self):
        reply = self.ask()
        os.kill(reply["pid"], signal.SIGSTOP)
        self.addCleanup(lambda: os.kill(reply["pid"], signal.SIGKILL) if ending._alive(reply["pid"]) else None)
        return reply["pid"]

    def replaced(self, pid):
        wait_for(lambda: not ending._alive(pid))
        return wait_for(lambda: self.ask())


class LoadTest(LoadCase):
    def test_every_skill_command_replies_within_5_seconds_while_sessions_wait_in_the_queue(self):
        elapsed, errors = [], []

        def call(op):
            out = self.run_py(TIMED % op)
            (elapsed if out.returncode == 0 else errors).append(
                float(out.stdout) if out.returncode == 0 else out.stderr
            )

        ops = ["status", "status", "search"]  # `status` is also what `index status` asks
        threads = [threading.Thread(target=call, args=(ops[i % 3],)) for i in range(CALLERS)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(elapsed), CALLERS)
        self.assertLess(max(elapsed), 5, elapsed)
        self.assertGreaterEqual(self.queued(), SESSIONS)  # the queue stayed full while the commands ran


class StuckTest(LoadCase):
    def test_ensure_replaces_a_suspended_daemon_within_the_start_wait(self):
        pid = self.suspend()
        started = time.time()
        self.assertTrue(self.ensure())
        self.assertLess(time.time() - started, ipc.START_WAIT + 3)  # the run_py start-up on top of START_WAIT
        reply = self.replaced(pid)
        self.assertEqual(reply["version"], VERSION)
        self.assertNotEqual(reply["pid"], pid)

    def test_each_hook_returns_within_a_second_and_a_helper_replaces_the_suspended_daemon(self):
        pid = self.suspend()
        prompt = {"session_id": "s0", "prompt": "what did we decide about the retention period"}
        for event, payload, nth in (
            ("UserPromptSubmit", prompt, 0),
            ("Stop", {"session_id": "s0"}, 0),
            ("SessionStart", {}, 0),
        ):
            started = time.time()
            out = self.env.run_hook(event, payload, nth=nth, **FAKE)
            self.assertLess(time.time() - started, 1, event)
            self.assertEqual(out.returncode, 0, event)
        reply = self.replaced(pid)
        self.assertEqual(reply["version"], VERSION)
        self.assertNotEqual(reply["pid"], pid)
        self.assertEqual(
            len(self.daemons()), 1, self.daemons()
        )  # the three helpers end one stuck daemon, not the new one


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
            [str(self.env.venv_python), "-c", "import sys; sys.path.insert(0, %r)\n%s" % (str(REPO / "src"), code)],
            capture_output=True,
            text=True,
            env=self.env.env(),
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip()


class AnswersTest(FakeDaemonCase):
    def test_a_daemon_that_answers_in_3_seconds_is_not_restarted(self):
        proc = self.fake("slowreply")
        self.assertEqual(self.run_py("from session_recall.runtime import ipc; print(ipc.ensure(True))"), "True")
        self.assertIsNone(proc.poll())

    def test_a_request_that_streams_longer_than_the_probe_completes_without_a_restart(self):
        proc = self.fake("stream")
        parts = self.run_py(
            "from session_recall.runtime import ipc\n"
            "print(ipc.ensure(True))\n"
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
        self.enter(mock.patch.object(ipc, "START_WAIT", 0.5))
        self.start = self.enter(mock.patch.object(ipc, "_start"))
        self.kill = self.enter(mock.patch.object(ending.os, "kill"))
        self.end = self.enter(mock.patch.object(ending, "end"))

    def enter(self, patch):
        self.addCleanup(patch.stop)
        return patch.start()

    def test_no_socket_file(self):
        self.assertFalse(ipc.ensure(wait=True))
        self.start.assert_called_once_with()
        self.kill.assert_not_called()
        self.end.assert_not_called()

    def test_connection_refused(self):
        import socket

        leftover = socket.socket(socket.AF_UNIX)
        leftover.bind(str(ipc.socket_path()))
        leftover.close()  # the file stays, nobody listens
        self.assertFalse(ipc.ensure(wait=True))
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
                mock.patch.object(ipc, "ensure", return_value=ensured),
                mock.patch.object(ipc, "call", return_value=reply),
            ):
                ipc.ensure_then(request.replace("'", '"'))
            return os.path.exists(marker)

    def test_no_daemon_removes_it(self):
        self.assertFalse(self.helper(False))

    def test_a_refused_request_removes_it(self):
        self.assertFalse(self.helper(True, {"ok": False}))

    def test_a_taken_request_leaves_it_to_the_daemon(self):
        self.assertTrue(self.helper(True, {"ok": True}))


if __name__ == "__main__":
    unittest.main()
