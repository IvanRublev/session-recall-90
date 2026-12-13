"""Ticket 30: skill commands get a reply under index load, and a daemon that stays silent for 5 seconds is replaced."""

import os
import re
import signal
import threading
import time
import unittest

from daemon_fixtures import VERSION, wait_for
from session_recall.runtime.launch import ending
from session_recall.runtime import launch
from vector_fixtures import FAKE, VectorCase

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
        out = self.run_py("from session_recall.runtime import launch; print(launch.ensure(True))")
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
        self.assertLess(time.time() - started, launch.START_WAIT + 3)  # the run_py start-up on top of START_WAIT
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


if __name__ == "__main__":
    unittest.main()
