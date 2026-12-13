"""The hook wrapper script: it runs the venv python, stays silent on every failure and finds the plugin root."""

import json
import os
import shutil
import stat
import subprocess
import time
import unittest
from pathlib import Path

from harness import NOTICE, OFF_HINT, ON_HINT, REPO
from plugin_case import HarnessCase, all_hooks
from test_daemon import DaemonCase


class WrapperTest(HarnessCase):
    def setUp(self):
        super().setUp()
        self.env.mark_set_up()

    def test_runs_venv_python_with_e_s_and_passes_stdin_and_stdout(self):
        rec = self.env.data / "rec"
        self.stub_python(f'printf "%s\\n" "$@" > {rec}.args; cat > {rec}.in; echo out\n')
        self.pending()
        for event, nth in all_hooks(self.env):
            payload = {"k": event, "session_id": "cur"}
            out = self.env.run_hook(event, payload, nth=nth)
            self.assertEqual((out.returncode, out.stdout), (0, "out\n"))
            self.assertEqual(Path(f"{rec}.args").read_text().split("\n")[:2], ["-E", "-s"])
            self.assertEqual(json.loads(Path(f"{rec}.in").read_text()), payload)

    def pending(self):
        """A pending result, so the PreToolUse and sync Stop hooks start Python."""
        (self.env.data / "pending").mkdir()
        (self.env.data / "pending" / "cur.json").write_text("{}")

    def test_deleted_venv_gives_silent_exit_0(self):
        shutil.rmtree(self.env.data / "venv")
        for event, nth in all_hooks(self.env):
            self.assert_silent(self.env.run_hook(event, nth=nth))

    def test_crashing_python_gives_exit_0_and_log_not_stderr(self):
        self.stub_python("echo boom >&2; exit 3\n")
        for event, nth in all_hooks(self.env):
            self.assert_silent(self.env.run_hook(event, nth=nth))
        self.assertIn("boom", (self.env.data / "plugin.log").read_text())

    def test_real_venv_python_runs_the_hook_script_with_stdin(self):
        root = Path(self.env.data.parent) / "root"
        shutil.copytree(REPO / "plugin" / "scripts", root / "scripts")
        (root / "src" / "session_recall").mkdir(parents=True)
        marker = self.env.data / "marker"
        (root / "src" / "session_recall" / "hook.py").write_text(
            "import sys\nopen(%r, 'w').write(sys.argv[1] + sys.stdin.read())\n" % str(marker)
        )
        self.pending()
        self.assert_silent(self.env.run_hook("Stop", {"session_id": "cur"}, nth=1, CLAUDE_PLUGIN_ROOT=str(root)))
        self.assertEqual(marker.read_text(), 'stop-sync{"session_id": "cur"}')
        self.assertEqual(json.loads((self.env.data / "setup.json").read_text())["finished"][:4], "2026")

    def test_unwritable_stdout_still_exits_0(self):
        self.stub_python("echo out\n")
        read_end, write_end = os.pipe()
        os.close(read_end)
        command = self.env.hook_commands()["SessionStart"][0][0]
        done = subprocess.run(
            ["/bin/sh", "-c", command],
            stdin=subprocess.DEVNULL,
            stdout=write_end,
            stderr=subprocess.PIPE,
            env=self.env.env(),
        )
        os.close(write_end)
        self.assertEqual((done.returncode, done.stderr), (0, b""))

    def test_missing_wrapper_gives_exit_0_and_no_stderr(self):
        self.assert_silent(self.env.run_hook("Stop", CLAUDE_PLUGIN_ROOT="/nonexistent/x/9.9.9"))


class SessionStartHintTest(DaemonCase):
    """SessionStart prints the interactive recall hint as a line of its own, also with indexing off (ticket 31)."""

    def hint_lines(self):
        return self.env.run_hook("SessionStart", {}).stdout.splitlines()

    def test_the_marker_gives_the_off_hint_and_no_marker_the_on_hint(self):
        self.assertIn(ON_HINT, self.hint_lines())
        (self.env.data / "interactive.off").touch()
        self.assertIn(OFF_HINT, self.hint_lines())

    def test_with_indexing_off_the_hint_prints_and_no_daemon_starts(self):
        (self.env.data / "index.off").touch()
        self.assertIn(ON_HINT, self.hint_lines())
        (self.env.data / "interactive.off").touch()
        self.assertIn(OFF_HINT, self.hint_lines())
        time.sleep(1)  # a daemon would need a moment to show up in the process list
        self.assertEqual(self.daemons(), [])

    def test_before_setup_only_the_notice_prints(self):
        (self.env.data / "setup.json").unlink()
        self.assertEqual(self.hint_lines(), [NOTICE])


class BashAndRootTest(HarnessCase):
    def fake_bash(self, name_dir):
        stub = Path(name_dir) / "bash"
        stub.write_text("#!/bin/sh\necho stub-bash\n")
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)

    def test_bash_on_path_is_tried_first_and_missing_bash_falls_through(self):
        tools = Path(self.env.data.parent) / "tools"
        tools.mkdir()
        self.fake_bash(tools)
        out = self.env.run_hook("SessionStart", PATH=f"{tools}:/usr/bin:/bin")
        self.assertEqual(out.stdout.strip(), "stub-bash")
        out = self.env.run_hook("SessionStart", PATH="/nonexistent")
        self.assertIn(NOTICE, out.stdout)

    def test_removed_root_uses_highest_sibling_version(self):
        cache = Path(self.env.data.parent) / "cache"
        for name in ["1.2.3", "1.10.0", "0.9.9", "latest"]:
            (cache / name / "scripts").mkdir(parents=True)
            (cache / name / "scripts" / "hook.sh").write_text(f"echo ran-{name}\n")
        out = self.env.run_hook("SessionStart", CLAUDE_PLUGIN_ROOT=str(cache / "9.9.9"))
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "ran-1.10.0"))


if __name__ == "__main__":
    unittest.main()
