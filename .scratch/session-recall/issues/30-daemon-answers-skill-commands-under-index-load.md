# 30: The daemon answers skill commands while five sessions wait in the index queue

**What to build:** While five sessions are queued for indexing, every command a skill sends to the daemon (`status`, a search, `index status`) gets its reply within 5 seconds. When the daemon does not reply in that time, the skill's call restarts the daemon and gets an answer from the new one. The user outcome: `/session-recall` stays usable during a long indexing pass, and a daemon that stopped answering is replaced instead of leaving the user with `session-recall: the daemon did not start; see plugin.log in the data folder.` while the stuck daemon holds `daemon.lock`

**How to build:**

Restart, behaviour (in `ensure` of `ipc.py`, which every skill command calls before it sends its request):

- A daemon of the current version whose connection is accepted (or left pending) but that sends no `version` reply within 5 seconds counts as stuck. `ensure` ends that process and starts a new daemon, then waits for it. The whole of `ensure(wait=True)` (first probe, kill waits, start wait) is bounded by `START_WAIT` (15 seconds) counted from the call's start; it returns False after that. The first probe waits 5 seconds, replacing the 2 seconds `_running_version` waits today; the poll loop after the spawn keeps its 2-second probe, and so does the daemon's own wait for `daemon.lock` at start-up, which probes the lock holder and must not stall for 5 seconds per round.
- A daemon that answers slowly but within 5 seconds is left alone.
- A daemon that refuses the connection or has no socket file is not stuck: it takes the existing start path, no signal.
- The process to end is the one named in `daemon.lock`, checked as ticket 29 describes for the command line (it shows a session-recall daemon of this data folder); the version in `daemon.lock` is the current one here, the one exception to ticket 29's rule that only a lower-version process is signalled (ticket 29 lists it). The restart reuses ticket 29's kill and wait steps; no second kill routine.
- A request that streams long output (an index pass, a search) keeps its unbounded wait once the daemon accepted it.

Hooks, behaviour: a hook never probes the daemon in its own process and never waits on it. Each hook returns at once (design target: under 1 second, even with a frozen daemon) and hands the probe, the restart of a stuck daemon and the request to a detached helper process, which runs the same `ensure` logic as above. The answer reaches the chat asynchronously through the existing delivery path: the daemon writes the result to `pending/<session>.json`, and the next PreToolUse hook or the sync Stop hook injects it. A prompt whose daemon was stuck gets its recall later in the turn, or none if the daemon cannot be restarted. The sync Stop hook keeps its deliberate wait for a search in flight (`STOP_WAIT`); that wait reads the pending files, not the daemon socket.

Load, behaviour: the daemon serves each connection while the embedder and summary workers are busy, so queued indexing work must not delay the `version` and `status` replies. Where today it does, the cause is fixed in the daemon (the thread or lock the reply waits on), not hidden by a longer timeout.

Tests, behaviour (new test file in `tests/runtime/`, real daemon process, fake embedder and fake Haiku that take long per item so the queue stays full for the whole test):

- Queue five sessions for indexing, wait until `status` shows five in the queue, then send each skill command (`status`, `index status`, a search) from 20 concurrent callers: every call replies within 5 seconds.
- Stuck daemon: the same setup, then the daemon is suspended (SIGSTOP). `ensure(wait=True)` returns True within 15 seconds overall (`START_WAIT`, probe and kill waits included), the suspended pid is gone, and a new daemon of the current version answers.
- Hook with a stuck daemon: the daemon is suspended (SIGSTOP); each hook that reaches the daemon (`user-prompt-submit` with a typed prompt of at least 5 words and a session id, `stop-async`, `session-start`) returns within 1 second, and the detached helper then restarts the daemon: the suspended pid is gone and a new daemon of the current version answers.
- Slow reply: a fake daemon that answers `version` after 3 seconds is not restarted; `ensure` returns True and the pid is unchanged.
- No daemon: a missing socket file and a refused connection each lead to a start with no signal sent.
- Long stream: a request that streams for longer than 5 seconds completes without a restart.
- Waits use events (a reply, a process exit, a queue count polled against a deadline), no fixed sleeps, except the 5-second no-reply window; the fake daemon's 3-second delay lives in a helper under `tests/_support/`, not in the test file.

Documentation: the Daemon paragraph of the design (section 8, Runtime and storage) and of the spec (the Daemon bullet) say that a skill command that gets no reply from the daemon within 5 seconds restarts it. Design section 8 and the spec's Daemon and Hooks bullets also say that hooks never wait on the daemon and that a stuck daemon is restarted by a detached helper; spec stories 11 and 25 stay true.

Running the tests on the dev machine: `/usr/local/opt/python@3.12/bin/python3.12 tests/run_tests.py`.

**Blocked by:** Ticket 29, which changes the same function and whose kill and wait steps the restart here reuses.

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] With five sessions in the index queue, 20 concurrent skill commands (`status`, `index status`, search) all reply, each within 5 seconds.
  > 2026-12-13 00:13+0100 tests/runtime/test_daemon_load.py LoadTest: 20 concurrent `status`/`search` callers, max reply time asserted under 5 s; passes under Python 3.12.
- [x] `status` during the load shows the five queued sessions, so the queue was full while the commands ran.
  > 2026-12-13 00:13+0100 LoadTest waits until `status` shows 5 queued sessions before the calls and asserts the queue is still >= 5 after them.
- [x] With the daemon suspended, `ensure(wait=True)` returns True within 15 seconds overall (probe and kill waits included), the old pid no longer exists and `version` answers with the current version from a new pid.
  > 2026-12-13 00:13+0100 StuckTest.test_ensure_replaces_a_suspended_daemon_within_the_start_wait: SIGSTOP'd pid gone, new pid answers current version, ensure within START_WAIT.
- [x] A daemon that answers `version` after 3 seconds is not restarted: same pid after `ensure`.
  > 2026-12-13 00:13+0100 AnswersTest.test_a_daemon_that_answers_in_3_seconds_is_not_restarted (fake_daemon `slowreply`): ensure True, process still alive.
- [x] A missing socket file or refused connection leads to a start with no signal sent.
  > 2026-12-13 00:13+0100 NoDaemonTest: missing socket and refused connection each call `_start` once and send no kill/end.
- [x] A running index pass or search is not cut at 5 seconds: a request that streams for longer than 5 seconds completes.
  > 2026-12-13 00:13+0100 AnswersTest streaming test (fake_daemon `stream`, 6 s of parts) completes with 7 replies, no restart.
- [x] With the daemon suspended, each of `user-prompt-submit` (typed prompt), `stop-async` and `session-start` returns within 1 second, and the detached helper then ends the suspended pid and starts a daemon of the current version that answers `version`.
  > 2026-12-13 00:13+0100 StuckTest.test_each_hook_returns_within_a_second...: the three hooks return in under 1 s and a helper replaces the suspended pid.
- [x] Absence check: no hook path calls the 5-second probe in its own process: `rg -n 'ensure\(|_running_version' src/session_recall/hook.py` finds no call that waits on the daemon (the helper launch is the only call).
  > 2026-12-13 00:13+0100 `rg -n 'ensure\(|_running_version' src/session_recall/hook.py` finds nothing; hook.py only calls `ipc.in_background`.
- [x] The sync Stop hook still waits up to `STOP_WAIT` for a search in flight.
  > 2026-12-13 00:13+0100 STOP_WAIT unchanged; the prompt hook now writes the `.running` marker so the wait sees the search in flight; test_hook_delivery_stop.py passes.
- [x] The stuck-daemon test fails against `ensure` before this change (checked once, by running it before the edit).
  > 2026-12-13 00:13+0100 Ran test_daemon_load.py against the old ipc.py and hook.py: 3 failures (stuck ensure False, hook 2.1 s, slow reply restarted).
- [x] Absence check: `rg -n 'time\.sleep' tests/runtime/<new test file>` finds only the no-reply window.
  > 2026-12-13 00:13+0100 `rg -n 'time\.sleep' tests/runtime/test_daemon_load.py` finds nothing; waits use wait_for and process exits.
- [x] Absence check: `rg -n 'kill|SIGKILL' src/session_recall/runtime/ipc.py` shows one kill routine, the one ticket 29 adds.
  > 2026-12-13 00:13+0100 `rg -n 'kill|SIGKILL' src/session_recall/runtime/ipc.py` finds nothing; the restart calls `ending.end` from ticket 29.
- [x] Documentation: `rg -n '5 seconds' docs/session-recall-design.md docs/session-recall-spec.md` finds the restart sentence in both files.
  > 2026-12-13 00:13+0100 Design section 8 Daemon paragraph and spec Daemon and Hooks bullets carry the 5-second restart and the hook helper sentences.
- [x] The new test file passes under Python 3.12 with stdin closed.
  > 2026-12-13 00:13+0100 `python3.12 tests/run_tests.py test_daemon_load.py </dev/null` prints OK.

> Acceptance criteria gate: passed 2026-12-13 00:23+0100
> Agentic self-review gate: passed 2026-12-13 00:23+0100
> Visual design gate: no-ui 2026-12-13 00:23+0100

> History 2026-12-13 01:27+0100: `stop_hook` now records the Stop time when the daemon receives the request, before the indexing, not after it. The Stop hook returns at once (detached helper), so a prompt typed during the indexing got a timestamp before the recorded Stop and the summary call ran in the middle of that turn; `tests/index/test_summaries.py` `WaitTest.test_a_new_prompt_after_the_stop_starts_no_call_until_the_next_stop_ends_its_turn` failed on every run. The full suite passes with `python3 tests/run_tests.py -j 3`; at `-j 8` on a loaded machine the 20 s waits for vectors time out in a different file on each run.
