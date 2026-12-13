# 30: The daemon answers skill commands while five sessions wait in the index queue

**What to build:** While five sessions are queued for indexing, every command a skill sends to the daemon (`status`, a search, `index status`) gets its reply within 5 seconds. When the daemon does not reply in that time, the skill's call restarts the daemon and gets an answer from the new one. The user outcome: `/session-recall` stays usable during a long indexing pass, and a daemon that stopped answering is replaced instead of leaving the user with `session-recall: the daemon did not start; see plugin.log in the data folder.` while the stuck daemon holds `daemon.lock`

- A daemon of the current version whose connection is accepted (or left pending) but that sends no `version` reply within 5 seconds counts as stuck. The skill's call ends that process and starts a new daemon, then waits for it. The whole of a waiting call (first probe, kill waits, start wait) is bounded by 15 seconds counted from the call's start; it returns False after that. The first probe waits 5 seconds; the poll after the spawn and the daemon's own wait for `daemon.lock` at start-up keep their 2-second probe, so they do not stall for 5 seconds per round.
- A daemon that answers slowly but within 5 seconds is left alone. A daemon that refuses the connection or has no socket file is not stuck: it takes the existing start path, no signal.
- The process to end is the one named in `daemon.lock`, checked as ticket 29 describes (its command line shows a session-recall daemon of this data folder). The version in `daemon.lock` is the current one here, the one exception to ticket 29's rule that only a lower-version process is signalled. The restart reuses ticket 29's kill and wait steps; there is no second kill routine.
- A request that streams long output (an index pass, a search) keeps its unbounded wait once the daemon accepted it.
- A hook never probes the daemon in its own process and never waits on it. Each hook returns at once (design target: under 1 second, even with a frozen daemon) and hands the probe, the restart of a stuck daemon and the request to a detached helper process. The answer reaches the chat asynchronously through the existing delivery path: the daemon writes the result to `pending/<session>.json`, and the next PreToolUse hook or the sync Stop hook injects it. A prompt whose daemon was stuck gets its recall later in the turn, or none if the daemon cannot be restarted. The sync Stop hook keeps its deliberate wait for a search in flight; that wait reads the pending files, not the daemon socket.
- The daemon serves each connection while the embedder and summary workers are busy, so queued indexing work does not delay the `version` and `status` replies. Where it does, the cause is fixed in the daemon, not hidden by a longer timeout.
- The Stop time of a session is recorded when the daemon receives the Stop request, before the indexing. The Stop hook returns at once, so a prompt typed during the indexing starts a turn after the recorded Stop, and the summary call waits for that turn to end.

**How to build:**

- Documentation: the Daemon paragraph of the design (section 8, Runtime and storage) and of the spec (the Daemon bullet) say that a skill command that gets no reply from the daemon within 5 seconds restarts it. Design section 8 and the spec's Daemon and Hooks bullets also say that hooks never wait on the daemon and that a stuck daemon is restarted by a detached helper; spec stories 11 and 25 stay true.

**Blocked by:** Ticket 29, which changes the same function and whose kill and wait steps the restart here reuses.

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] With five sessions in the index queue, 20 concurrent skill commands (`status`, `index status`, search) all reply, each within 5 seconds.
  > 2026-12-13 00:13+0100 tests/runtime/test_daemon_load.py LoadTest: 20 concurrent `status`/`search` callers, max reply time asserted under 5 s; passes under Python 3.12.
- [x] `status` during the load shows the five queued sessions, so the queue was full while the commands ran.
  > 2026-12-13 00:13+0100 LoadTest waits until `status` shows 5 queued sessions before the calls and asserts the queue is still >= 5 after them.
- [x] With the daemon suspended, a waiting call returns True within 15 seconds overall (probe and kill waits included), the old pid no longer exists and `version` answers with the current version from a new pid.
  > 2026-12-13 00:13+0100 StuckTest.test_ensure_replaces_a_suspended_daemon_within_the_start_wait: SIGSTOP'd pid gone, new pid answers current version, ensure within START_WAIT.
- [x] A daemon that answers `version` after 3 seconds is not restarted: same pid after the daemon call.
  > 2026-12-13 00:13+0100 AnswersTest.test_a_daemon_that_answers_in_3_seconds_is_not_restarted (fake_daemon `slowreply`): ensure True, process still alive.
- [x] A missing socket file or refused connection leads to a start with no signal sent.
  > 2026-12-13 00:13+0100 NoDaemonTest: missing socket and refused connection each call `_start` once and send no kill/end.
- [x] A running index pass or search is not cut at 5 seconds: a request that streams for longer than 5 seconds completes.
  > 2026-12-13 00:13+0100 AnswersTest streaming test (fake_daemon `stream`, 6 s of parts) completes with 7 replies, no restart.
- [x] With the daemon suspended, each of `user-prompt-submit` (typed prompt), `stop-async` and `session-start` returns within 1 second, and the detached helper then ends the suspended pid and starts a daemon of the current version that answers `version`.
  > 2026-12-13 00:13+0100 StuckTest.test_each_hook_returns_within_a_second...: the three hooks return in under 1 s and a helper replaces the suspended pid.
- [x] Absence check: no hook path probes the daemon in its own process; launching the detached helper is the only call.
  > 2026-12-13 00:13+0100 `rg -n 'ensure\(|_running_version' plugin/src/session_recall/hook.py` finds nothing; hook.py only calls `ipc.in_background`.
- [x] The sync Stop hook still waits for a search in flight.
  > 2026-12-13 00:13+0100 STOP_WAIT unchanged; the prompt hook now writes the `.running` marker so the wait sees the search in flight; test_hook_delivery_stop.py passes.
- [x] The stuck-daemon test fails against the daemon call before this change (checked once, by running it before the edit).
  > 2026-12-13 00:13+0100 Ran test_daemon_load.py against the old ipc.py and hook.py: 3 failures (stuck ensure False, hook 2.1 s, slow reply restarted).
- [x] Absence check: the new tests wait on events, with no fixed sleep except the 5-second no-reply window.
  > 2026-12-13 00:13+0100 `rg -n 'time\.sleep' tests/runtime/test_daemon_load.py` finds nothing; waits use wait_for and process exits.
- [x] Absence check: the daemon call has one kill routine, the one ticket 29 adds.
  > 2026-12-13 00:13+0100 `rg -n 'kill|SIGKILL' plugin/src/session_recall/runtime/ipc.py` finds nothing; the restart calls `ending.end` from ticket 29.
- [x] Documentation: the design and the spec say that a skill command with no daemon reply within 5 seconds restarts the daemon.
  > 2026-12-13 00:13+0100 Design section 8 Daemon paragraph and spec Daemon and Hooks bullets carry the 5-second restart and the hook helper sentences.
- [x] The new test file passes with stdin closed.
  > 2026-12-13 00:13+0100 `python3.12 tests/run_tests.py test_daemon_load.py </dev/null` prints OK.
- [x] A prompt typed during a Stop hook's indexing starts no summary call until the next Stop ends its turn.
  > 2026-12-13 01:27+0100 tests/index/test_summaries.py WaitTest.test_a_new_prompt_after_the_stop_starts_no_call_until_the_next_stop_ends_its_turn passes; the full suite passes with `python3 tests/run_tests.py -j 3`.

> Acceptance criteria gate: passed 2026-12-13 00:23+0100
> Agentic self-review gate: passed 2026-12-13 00:23+0100
> Visual design gate: no-ui 2026-12-13 00:23+0100
