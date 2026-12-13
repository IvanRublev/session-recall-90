import json
import os
import shutil
import signal
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import test_mirror_index as base
from daemon_fixtures import VERSION, DaemonCase, wait_for


class AddressTest(DaemonCase):
    def test_socket_is_mode_0600_in_the_data_folder_and_serves_explicit_index_and_search(self):
        self.write("s1", [base.user("u1", "alpha prompt", base.at(0)), base.user("u2", "beta prompt", base.at(1))])
        self.assertIn("indexed", self.index("s1"))
        reply = self.ask()
        self.assertEqual(reply["version"], VERSION)
        self.assertEqual(oct((self.env.data / "daemon.sock").stat().st_mode & 0o777), "0o600")
        self.assertEqual(str(reply["pid"]), (self.env.data / "daemon.pid").read_text())
        found = self.env.run_skill("alpha")
        self.assertIn("[s1]", found.stdout)

    def test_long_data_path_puts_the_socket_in_a_private_folder_of_mode_0700(self):
        private = Path(tempfile.mkdtemp(prefix="sr-", dir="/tmp"))
        self.addCleanup(
            lambda: (
                [p.unlink() for p in private.glob("*/*")] or [p.rmdir() for p in private.glob("*")] or private.rmdir()
            )
        )
        self.env.data = self.env.data / ("long" * 30)
        self.env.mark_set_up(tantivy=True)
        extra = {"TMPDIR": str(private), "XDG_RUNTIME_DIR": None}
        self.start(**extra)
        sockets = list(private.glob("session-recall-*/daemon-*.sock"))
        self.assertEqual(len(sockets), 1)
        self.assertEqual(oct(sockets[0].parent.stat().st_mode & 0o777), "0o700")
        self.assertFalse((self.env.data / "daemon.sock").exists())

    @unittest.skipUnless(sys.platform.startswith("linux"), "XDG_RUNTIME_DIR applies on Linux only")
    def test_long_data_path_uses_xdg_runtime_dir_on_linux(self):
        runtime = Path(tempfile.mkdtemp(prefix="sr-", dir="/tmp"))
        self.addCleanup(
            lambda: (
                [p.unlink() for p in runtime.glob("*/*")] or [p.rmdir() for p in runtime.glob("*")] or runtime.rmdir()
            )
        )
        self.env.data = self.env.data / ("long" * 30)
        self.env.mark_set_up(tantivy=True)
        self.start(XDG_RUNTIME_DIR=str(runtime))
        self.assertEqual(len(list(runtime.glob("session-recall/daemon-*.sock"))), 1)

    def test_private_folder_with_group_or_other_bits_is_refused(self):
        private = Path(tempfile.mkdtemp(prefix="sr-", dir="/tmp"))
        self.addCleanup(lambda: [p.rmdir() for p in private.glob("*")] or private.rmdir())
        folder = private / ("session-recall-%d" % os.getuid())
        folder.mkdir(mode=0o755)
        folder.chmod(0o755)
        self.env.data = self.env.data / ("long" * 30)
        self.env.mark_set_up(tantivy=True)
        self.hook(TMPDIR=str(private), XDG_RUNTIME_DIR=None)
        time.sleep(2)
        self.assertEqual(list(folder.glob("*")), [])
        self.assertIsNone(self.ask(TMPDIR=str(private), XDG_RUNTIME_DIR=None))
        self.assertEqual(oct(folder.stat().st_mode & 0o777), "0o755")


class TcpTest(DaemonCase):
    def talk(self, request):
        info = json.loads((self.env.data / "daemon.json").read_text())
        with socket.create_connection(("127.0.0.1", info["port"]), 5) as conn:
            conn.sendall((json.dumps(request) + "\n").encode())
            return info, conn.makefile("rb").readline()

    def test_port_and_token_in_daemon_json_and_requests_need_the_token(self):
        self.start(SESSION_RECALL_TEST_TCP="1")
        info, reply = self.talk({"op": "version", "token": None})
        self.assertEqual(len(bytes.fromhex(info["token"])), 32)
        self.assertEqual(reply, b"")
        self.assertEqual(self.talk({"op": "version"})[1], b"")
        self.assertEqual(self.talk({"op": "version", "token": "0" * 64})[1], b"")
        self.assertEqual(json.loads(self.talk({"op": "version", "token": info["token"]})[1])["version"], VERSION)
        self.assertEqual(oct((self.env.data / "daemon.json").stat().st_mode & 0o777), "0o600")
        self.assertFalse((self.env.data / "daemon.sock").exists())

    def test_leftover_daemon_json_does_not_block_the_restart(self):
        reply = self.start(SESSION_RECALL_TEST_TCP="1")
        self.kill_tcp(reply)
        self.assertTrue((self.env.data / "daemon.json").exists())
        self.assertNotEqual(self.start(SESSION_RECALL_TEST_TCP="1")["pid"], reply["pid"])

    def kill_tcp(self, reply):
        os.kill(reply["pid"], signal.SIGKILL)
        wait_for(lambda: self.ask(SESSION_RECALL_TEST_TCP="1") is None)


class MailboxTest(DaemonCase):
    def test_the_eval_variable_serves_requests_through_files_and_no_socket_is_needed(self):
        self.start(EVAL_SESSION_RECALL_MAILBOX="1")
        box = self.env.home / "session-recall-mailbox"
        self.assertTrue((box / "ready").exists())
        (self.env.data / "daemon.sock").unlink()  # the socket path is gone: only the files can reach the daemon
        self.assertIsNone(self.ask())
        reply = self.ask(EVAL_SESSION_RECALL_MAILBOX="1")
        self.assertEqual(reply["version"], VERSION)
        self.assertEqual(list(box.glob("*.re[pq]")), [])

    def test_progress_lines_arrive_before_the_final_reply(self):
        from unittest import mock

        from session_recall.runtime import ipc
        from session_recall.runtime.daemon.serving import ServingMixin

        class Fake(ServingMixin):
            stop = threading.Event()
            files = {}
            token = None

            def handle(self, request, send):
                send({"progress": 1})
                send({"progress": 2})
                return {"output": request["op"]}

        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(home), True)
        with mock.patch.dict(os.environ, {"HOME": str(home), "EVAL_SESSION_RECALL_MAILBOX": "1"}):
            box = ipc.mailbox()
            box.mkdir()
            (box / "ready").write_text("1")
            fake = Fake()
            fake.box = box
            self.addCleanup(fake.stop.set)
            threading.Thread(target=fake.mail_loop, daemon=True).start()
            replies = list(ipc.stream("echo", 5))
        self.assertEqual(replies, [{"progress": 1, "more": True}, {"progress": 2, "more": True}, {"output": "echo"}])

    def test_without_a_daemon_the_mailbox_client_fails_at_once(self):
        self.assertIsNone(self.ask(EVAL_SESSION_RECALL_MAILBOX="1"))


if __name__ == "__main__":
    unittest.main()
