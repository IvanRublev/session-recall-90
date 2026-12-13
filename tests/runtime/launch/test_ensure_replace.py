import json
import os
import subprocess
import threading
import time
import unittest
from unittest import mock

from daemon_fixtures import SRC, VERSION, DaemonCase, wait_for
from harness import REPO
from session_recall.runtime.launch import ending
from session_recall.runtime import launch

FAKE = str(REPO / "tests" / "_support" / "fake_daemon.py")


class ReplaceCase(DaemonCase):
    def ensure(self, wait=True, **env):
        out = self.run_py(
            "from session_recall.runtime import launch; from session_recall.runtime.launch import ending; print(launch.ensure(%r))"
            % wait,
            **env,
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip() == "True"

    def fake(self, mode, version="0.0.1", recorded=None):
        """Starts a fake daemon and returns its process once it holds `daemon.lock`."""
        self.env.data.mkdir(parents=True, exist_ok=True)
        argv = [self.env.venv_python, FAKE, "session_recall.runtime.daemon", str(self.env.data), mode, version]
        proc = subprocess.Popen(
            [str(a) for a in argv + ([recorded] if recorded else [])], stdout=subprocess.PIPE, env=self.env.env()
        )
        self.addCleanup(proc.kill)
        threading.Thread(target=proc.wait, daemon=True).start()  # reaps it, so a killed process is gone for ensure
        self.assertEqual(proc.stdout.readline().strip(), b"ready")
        return proc

    def real(self, version):
        """Starts a real daemon that reports `version`; returns its `version` reply."""
        env = {"SESSION_RECALL_TEST_VERSION": version}
        subprocess.Popen(
            [str(self.env.venv_python), "-E", "-s", "-m", "session_recall.runtime.daemon", str(self.env.data)],
            cwd=SRC,
            env=self.env.env(**env),
        )
        return wait_for(lambda: self.ask(**env))

    def gone(self, proc):
        wait_for(lambda: proc.poll() is not None)


class OldDaemonTest(ReplaceCase):
    def test_old_daemon_that_ends_slower_than_the_lock_wait_is_replaced(self):
        old = self.fake("slow")
        self.assertTrue(self.ensure())
        self.assertEqual(self.ask()["version"], VERSION)
        self.gone(old)

    def test_old_daemon_that_ignores_exit_is_terminated_and_replaced(self):
        old = self.fake("stuck")
        self.assertTrue(self.ensure())
        self.assertEqual(self.ask()["version"], VERSION)
        self.gone(old)

    def test_lower_version_holding_the_lock_without_a_socket_is_ended_and_replaced(self):
        old = self.fake("nosocket")
        self.assertTrue(self.ensure())
        self.assertEqual(self.ask()["version"], VERSION)
        self.gone(old)

    def test_lock_holder_that_recorded_no_version_is_ended_and_replaced(self):
        old = self.fake("nosocket", recorded="-")
        self.assertTrue(self.ensure())
        self.assertEqual(self.ask()["version"], VERSION)
        self.gone(old)

    def test_without_wait_ensure_returns_at_once_and_the_helper_replaces_the_old_daemon(self):
        old = self.fake("stuck")
        started = time.time()
        self.assertFalse(self.ensure(wait=False))
        self.assertLess(
            time.time() - started, ending.END_WAIT + 3
        )  # the run_py start-up, not the 2 s wait for the old one
        wait_for(lambda: (self.ask() or {}).get("version") == VERSION)
        self.gone(old)


class LeftAloneTest(ReplaceCase):
    def test_daemon_of_the_current_version_is_kept(self):
        reply = self.start()
        self.assertTrue(self.ensure())
        self.assertEqual(self.ask()["pid"], reply["pid"])

    def test_daemon_of_a_higher_version_is_kept_and_no_second_daemon_starts(self):
        reply = self.real("99.0.0")
        self.assertFalse(self.ensure())
        self.assertFalse(self.ensure(wait=False))
        time.sleep(1.5)
        self.assertEqual(self.ask(SESSION_RECALL_TEST_VERSION="99.0.0")["pid"], reply["pid"])
        self.assertEqual(len(self.daemons()), 1, self.daemons())

    def test_versions_compare_as_numbers(self):
        reply = self.real("0.1.10")
        self.assertFalse(self.ensure(SESSION_RECALL_TEST_VERSION="0.1.9"))
        self.assertEqual(self.ask(SESSION_RECALL_TEST_VERSION="0.1.10")["pid"], reply["pid"])

    def test_two_versions_calling_in_turns_leave_the_higher_daemon_running(self):
        reply = self.real("0.1.10")
        for _ in range(2):
            self.assertFalse(self.ensure(SESSION_RECALL_TEST_VERSION="0.1.9"))
            self.assertTrue(self.ensure(SESSION_RECALL_TEST_VERSION="0.1.10"))
        self.assertEqual(self.ask(SESSION_RECALL_TEST_VERSION="0.1.10")["pid"], reply["pid"])
        self.assertEqual(len(self.daemons()), 1, self.daemons())

    def exit(self, **args):
        out = self.run_py(
            "from session_recall.runtime import ipc; from session_recall.runtime.launch import ending; print(ipc.call('exit', **%r))"
            % args,
            SESSION_RECALL_TEST_VERSION="0.1.5",
        )
        self.assertEqual(out.returncode, 0, out.stderr)

    def test_exit_stops_the_daemon_only_for_a_higher_version(self):
        reply = self.real("0.1.5")
        for args in ({}, {"version": "0.1.4"}, {"version": "0.1.5"}, {"version": "0.1"}):
            self.exit(**args)
        time.sleep(1)
        self.assertEqual(self.ask(SESSION_RECALL_TEST_VERSION="0.1.5")["pid"], reply["pid"])
        self.exit(version="0.1.6")
        wait_for(lambda: self.ask(SESSION_RECALL_TEST_VERSION="0.1.5") is None)

    def test_a_lock_naming_a_higher_version_or_an_unrelated_process_is_not_signalled(self):
        with (
            mock.patch.object(launch, "_running", return_value=None),
            mock.patch.object(launch, "_start"),
            mock.patch.object(ending.os, "kill") as kill,
            mock.patch.object(ending, "end") as end,
        ):
            for holder in ((os.getpid(), "99.0.0"), (os.getpid(), "0.0.1"), (os.getpid(), None)):
                with mock.patch.object(ending, "holder", return_value=holder):
                    self.assertFalse(launch.ensure(wait=False))
            kill.assert_not_called()
            end.assert_not_called()


class SignalTest(unittest.TestCase):
    def test_on_windows_the_signal_step_terminates_through_the_platform_call(self):
        with (
            mock.patch.object(ending.sys, "platform", "win32"),
            mock.patch.object(ending, "_alive", return_value=True),
            mock.patch.object(ending, "_terminate") as terminate,
            mock.patch.object(ending.os, "kill") as kill,
            mock.patch.object(ending, "END_WAIT", 0.05),
        ):
            ending.end(1234, time.time() + 5)
        self.assertEqual(terminate.call_args_list, [mock.call(1234), mock.call(1234)])
        kill.assert_not_called()

    def test_ensure_returns_false_at_its_deadline_when_no_daemon_can_start(self):
        with (
            mock.patch.object(launch, "_running", return_value=None),
            mock.patch.object(ending, "holder", return_value=None),
            mock.patch.object(launch, "_start"),
            mock.patch.object(launch, "START_WAIT", 0.5),
        ):
            started = time.time()
            self.assertFalse(launch.ensure(wait=True))
        self.assertLess(time.time() - started, 3)


class LockRecordTest(ReplaceCase):
    def test_lock_holds_pid_and_version_from_one_write(self):
        seen = []
        stop = threading.Event()

        def read():
            path = self.env.data / "daemon.lock"
            while not stop.is_set():
                try:
                    seen.append(path.read_text())
                except OSError:
                    pass

        reader = threading.Thread(target=read)
        reader.start()
        try:
            reply = self.start()
        finally:
            stop.set()
            reader.join()
        record = json.loads((self.env.data / "daemon.lock").read_text())
        self.assertEqual(record, {"pid": reply["pid"], "version": VERSION})
        for text in seen:
            if text.strip():
                self.assertEqual(sorted(json.loads(text)), ["pid", "version"], text)


if __name__ == "__main__":
    unittest.main()
