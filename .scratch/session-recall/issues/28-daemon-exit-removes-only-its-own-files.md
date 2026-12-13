# 28: Daemon exit removes only the files it created

**What to build:** A daemon that exits deletes its socket (or `daemon.json` in TCP mode) and `daemon.pid` only when they are still the files it created, so it never removes a file that a later daemon or another tool put at the same path: a path that now holds a different object stays untouched, and a missing path is skipped without an error. The pid file is deleted only when its text still equals the daemon's own process id. Removing a stale socket just before binding stays as it is: the lock on `daemon.lock` guarantees nobody serves it. The user outcome: a live daemon keeps its socket and pid file when an older daemon exits.

**How to build:**

- Documentation: the Daemon paragraph of the design (section 8, Runtime and storage, where a leftover socket file or `daemon.json` from a crash is said not to count as running) and of the spec (the Daemon bullet) say that at exit the daemon deletes its socket (or `daemon.json`) and `daemon.pid` only when they are still its own, and name `daemon.pid`, which no doc mentions today.

**Blocked by:** None

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] With the socket replaced by a regular file and the pid file holding `999999`, a daemon stopped with SIGTERM leaves both files with their content.
  > 2026-12-05 10:46+0100 daemon.py exit loop and main unlink only on matching identity/pid text; test_daemon_leaves_a_socket_and_pid_file_that_are_not_its_own passes
- [x] A `daemon.json` replaced by another file survives the exit of a TCP-mode daemon.
  > 2026-12-05 10:46+0100 serving.py records identity after write_private's os.replace; test_daemon_leaves_a_daemon_json_that_is_not_its_own passes in TCP mode
- [x] A daemon stopped with its own files in place removes its socket and its pid file.
  > 2026-12-05 10:46+0100 test_daemon_removes_its_own_socket_and_pid_file passes
- [x] The first two tests fail against the daemon before this change (checked once, by running them before the edit).
  > 2026-12-05 10:46+0100 the two foreign-file tests failed (files removed) when run before the edit
- [x] A socket file left by a killed daemon still does not block the restart.
  > 2026-12-05 10:46+0100 test_leftover_socket_file_from_a_killed_daemon_does_not_block_the_restart passes; stale-socket unlink before bind unchanged
- [x] The daemon and serving test files pass with stdin closed.
  > 2026-12-05 10:46+0100 python3.12 tests/run_tests.py test_daemon.py and test_serving.py pass with stdin closed
- [x] Documentation: the design and the spec say that at exit the daemon deletes its socket (or `daemon.json`) and `daemon.pid` only when they are still its own.
  > 2026-12-05 10:46+0100 design section 8 and spec Daemon bullet carry 'still its own' sentence
- [x] Documentation: the design and the spec name the `daemon.pid` file.
  > 2026-12-05 10:46+0100 the same sentence names daemon.pid in both docs

> Acceptance criteria gate: passed 2026-12-05 10:46+0100
> Agentic self-review gate: passed 2026-12-05 10:46+0100
> Visual design gate: no-ui 2026-12-05 10:46+0100
