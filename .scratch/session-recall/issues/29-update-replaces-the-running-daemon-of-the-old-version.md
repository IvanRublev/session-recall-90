# 29: A plugin update replaces the running daemon of the old version

**What to build:** After a plugin update, the first call that needs the daemon (a hook or `/session-recall status`) replaces the running daemon of the old version with one of the new version and gets an answer, however slowly or badly the old daemon shuts down. The user outcome: `/session-recall` right after an update works, instead of printing `session-recall: the daemon did not start; see plugin.log in the data folder.` while a live daemon holds `daemon.lock`.

**How to build:**

Observed on 2026-12-05 (0.1.2 to 0.1.3, as on 2026-12-04 for 0.1.1 to 0.1.2): the client found a daemon of another version, sent it `exit`, started a new daemon and waited `START_WAIT` seconds. The old daemon shut down more slowly than the new daemon's wait for `daemon.lock` (`LOCK_WAIT`, shorter than `START_WAIT`), so the new daemon gave up without starting and nothing retried it until the next hook. The old daemon's shutdown included an embedder child that ended with `OSError: the embedder child ended` and a `Fatal Python error` at interpreter shutdown in `plugin.log`. A flag file for the daemon to poll was considered and rejected: a plugin update runs no install step, so the first call from the new version is the only trigger, and a wedged old daemon would ignore a flag as it ignores `exit`.

Behaviour of `ensure` in `ipc.py`, when the running daemon answers `version` with another version:

- It acts only when the running version is lower than its own. Versions compare as number tuples, so `0.1.10` is higher than `0.1.9`. A running daemon of a higher version is left alone: no `exit`, no signal, no spawn, and `ensure` returns False so the caller goes on without recall.
- It remembers the `pid` from the `version` reply and sends `exit` carrying its own version.
- It waits for that process to end, up to 2 seconds. When the process is still alive after that, it sends it SIGTERM and waits up to 2 seconds, then SIGKILL and waits up to 2 seconds. Each wait is short enough that the kill steps fit in the 15-second bound below together with the 5-second probe of ticket 30; a suspended process ignores SIGTERM until it is resumed, so the SIGKILL step ends it. On Windows it uses the platform's terminate call.
- It also ends a lower-version daemon that does not answer `version` (its socket file is gone or it is wedged), because that copy still holds `daemon.lock` and blocks the new one. The daemon records its process id and version in `daemon.lock` once it holds the lock, in one write, so a reader never sees a process id without its version; the client reads them there. A lock file with no version (a daemon started before this change) counts as a lower version. It signals that process only when its version is lower than the client's own or missing and its command line still shows it is a session-recall daemon of this data folder, so a reused process id is never signalled.
- It signals only a process whose recorded or answered version is lower than its own, or whose lock file records no version, with one exception: the same-version daemon that does not answer `version` within 5 seconds, which ticket 30 ends with these kill and wait steps. `daemon.pid` and the process list are not used to pick a process.
- It starts the new daemon after the old process is gone, so the new daemon takes `daemon.lock` at once. The lock wait in the daemon start stays as the backstop for two callers racing.
- A daemon of a higher version is never signalled, and neither is one of the same version, except the stuck one of ticket 30. A call with no answering daemon starts one as today.
- The caller's total wait stays bounded: `ensure(wait=True)` still returns False after its deadline (`START_WAIT`, 15 seconds, counted from the call's start, probe and kill waits included, as ticket 30 states), and `ensure(wait=False)` still returns without waiting for the old process to end or the new daemon to answer, with the kill and start running in the background as the start does today (its only wait is the `version` probe; ticket 30 moves hooks off this call); the probe of ticket 30 never runs in a hook's own process, because hooks hand it to a detached helper.

Behaviour of the daemon's `exit` operation: it stops the daemon only when the request carries a version higher than the daemon's own. A request without a version, as the 0.1.2 client sends it, or with a lower or equal version is answered without stopping the daemon. This keeps a newer daemon alive when sessions still running an older plugin version call `ensure`, which otherwise made the two versions replace each other's daemon in turns (seen in `plugin.log` on 2026-12-05, hooks of 0.1.2 and 0.1.3 failing in the same minutes). Those older sessions go without recall until they update.

Tests, behaviour (in the file that tests `ensure`):

- An old-version daemon that answers `version` and `exit` but takes longer than the lock wait to end: `ensure(wait=True)` returns True and a daemon of the current version answers.
- An old-version daemon that ignores `exit` (answers `version`, never ends): `ensure(wait=True)` returns True after it is terminated, and the old process is gone.
- A lower-version daemon that holds `daemon.lock` but has no socket file: `ensure(wait=True)` ends it and returns True with a daemon of the current version answering.
- A lock-holding daemon that recorded no version (started before this change) and has no socket file: `ensure(wait=True)` ends it and returns True with a daemon of the current version answering.
- On Windows (platform faked in a unit test) the signal step calls the platform's terminate function, not `os.kill` with SIGTERM or SIGKILL.
- A lock file naming a higher-version daemon with no socket, or a process id now used by an unrelated process: nothing is signalled.
- A daemon of the current version that answers `version`: `ensure` returns True and no process is signalled.
- A daemon of a higher version (including `0.1.10` against `0.1.9`): `ensure` returns False, the daemon keeps running with the same pid, and no new daemon is spawned.
- Two versions calling `ensure` in turns against one data folder: the higher version's daemon stays running and is not restarted after the first call.
- The `exit` operation: a request with no version, a lower version or the same version leaves the daemon running; a higher version stops it.

Documentation: the Daemon paragraph of the design (section 8, Runtime and storage) and of the spec (the Daemon bullet) say that a call that finds a daemon of a lower version ends that daemon, by force when it does not exit, and then starts one of its own version, that a daemon of a higher version is left running, and that `exit` stops a daemon only when it carries a higher version.

Running the tests on the dev machine: `/usr/local/opt/python@3.12/bin/python3.12 tests/run_tests.py`.

**Blocked by:** None

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] With an old-version daemon that needs longer than the lock wait to end, `ensure(wait=True)` returns True and `version` answers with the current version.
  > 2026-12-12 22:16+0100 tests/runtime/test_ensure_replace.py OldDaemonTest.test_old_daemon_that_ends_slower_than_the_lock_wait_is_replaced passes (fake ends 12 s after exit, > LOCK_WAIT)
- [x] With an old-version daemon that ignores `exit`, `ensure(wait=True)` returns True and the old pid no longer exists.
  > 2026-12-12 22:16+0100 OldDaemonTest.test_old_daemon_that_ignores_exit_is_terminated_and_replaced passes; asserts the old process is gone
- [x] With a daemon of a higher version running, `ensure` returns False, the pid is unchanged and no second daemon process for the data folder exists.
  > 2026-12-12 22:16+0100 LeftAloneTest.test_daemon_of_a_higher_version_is_kept_and_no_second_daemon_starts passes (False, same pid, one daemon)
- [x] A daemon given `exit` with no version, a lower version or the same version keeps running; given a higher version it stops.
  > 2026-12-12 22:16+0100 LeftAloneTest.test_exit_stops_the_daemon_only_for_a_higher_version passes; Daemon.handle checks ipc.higher
- [x] Versions compare as numbers: a `0.1.10` daemon is not replaced by a `0.1.9` client.
  > 2026-12-12 22:16+0100 LeftAloneTest.test_versions_compare_as_numbers passes (0.1.10 daemon, 0.1.9 client); ipc.numbers/higher use int tuples
- [x] With a daemon of the current version running and answering `version`, `ensure` returns True and the daemon's pid is unchanged.
  > 2026-12-12 22:16+0100 LeftAloneTest.test_daemon_of_the_current_version_is_kept passes
- [x] The first two tests fail against `ensure` before this change (checked once, by running them before the edit).
  > 2026-12-12 22:16+0100 ran both against the pre-change src: both failed with False after the 15 s deadline; pass after
- [x] A lower-version daemon without a socket file that holds `daemon.lock` is ended and replaced by a daemon of the current version.
  > 2026-12-12 22:16+0100 OldDaemonTest.test_lower_version_holding_the_lock_without_a_socket_is_ended_and_replaced passes
- [x] A lock-holding daemon that recorded no version (started before this change) and has no socket file is ended and replaced by a daemon of the current version.
  > 2026-12-12 22:16+0100 OldDaemonTest.test_lock_holder_that_recorded_no_version_is_ended_and_replaced passes
- [x] On Windows the signal step uses the platform's terminate call, checked by a unit test with the platform faked (or the Windows smoke job).
  > 2026-12-12 22:16+0100 SignalTest.test_on_windows_the_signal_step_terminates_through_the_platform_call passes (_terminate called, os.kill not)
- [x] A lock file naming a higher-version daemon, or a process id that now belongs to an unrelated process, leads to no signal.
  > 2026-12-12 22:16+0100 LeftAloneTest.test_a_lock_naming_a_higher_version_or_an_unrelated_process_is_not_signalled passes
- [x] After a daemon starts, `daemon.lock` holds its process id and version.
  > 2026-12-12 22:16+0100 LockRecordTest.test_lock_holds_pid_and_version_from_one_write passes; startup.acquire_lock writes it
- [x] Alternating `ensure` calls of two versions against one data folder end with the higher version's daemon running and not restarted after the first call.
  > 2026-12-12 22:16+0100 LeftAloneTest.test_two_versions_calling_in_turns_leave_the_higher_daemon_running passes
- [x] Absence check: `rg -n 'daemon\.pid' src/session_recall/runtime/ipc.py` finds nothing; the process to signal comes only from the `version` reply or `daemon.lock`.
  > 2026-12-12 22:16+0100 rg 'daemon\.pid' src/session_recall/runtime/ipc.py finds nothing
- [x] Absence check: no flag or marker file for updates exists: `rg -n 'update' src/session_recall/runtime/ipc.py src/session_recall/runtime/daemon.py` finds no file path.
  > 2026-12-12 22:16+0100 rg 'update' ipc.py daemon.py finds nothing
- [x] `ensure(wait=True)` returns False within its deadline when no daemon of the current version can start.
  > 2026-12-12 22:16+0100 SignalTest.test_ensure_returns_false_at_its_deadline_when_no_daemon_can_start passes
- [x] `ensure(wait=False)` returns without waiting for the old process to end or the new daemon to answer; the kill and start run in the background.
  > 2026-12-12 22:16+0100 OldDaemonTest.test_without_wait_ensure_returns_at_once_and_the_helper_replaces_the_old_daemon passes; ensure spawns a detached `ipc.ensure(True)` helper
- [x] `daemon.lock` carries the process id and version from a single write: a reader never sees a process id without a version.
  > 2026-12-12 22:16+0100 acquire_lock writes a fixed-width record with one seek+write+flush; the lock-record test reads concurrently and never sees a pid without a version
- [x] The affected test files pass under Python 3.12 with stdin closed.
  > 2026-12-12 22:16+0100 test_ensure_replace, test_daemon, test_startup, test_serving pass under python3.12 with stdin closed; other files need the model download (503 here)
- [x] Documentation: `rg -n 'lower version' docs/session-recall-design.md docs/session-recall-spec.md` finds the sentence in both files.
  > 2026-12-12 22:16+0100 rg 'lower version' finds the sentence in design line 256 and spec line 174

> Acceptance criteria gate: passed 2026-12-12 22:18+0100
> Agentic self-review gate: passed 2026-12-12 22:18+0100
> Visual design gate: no-ui 2026-12-12 22:18+0100
