# 19: User turns interactive recall and indexing off and on with `/session-recall interactive off|on` and `/session-recall index off|on`

**What to build:** `/session-recall interactive off` stops interactive recall for every project and session: typed prompts start no search, and no hint reaches Claude at a tool call, at the end of an answer or with the next prompt. `/session-recall interactive on` brings it back, and `/session-recall interactive status` prints the state. Explicit search, indexing, vectors and summaries keep running. The user stops getting hints from other projects when they are a distraction, without uninstalling the plugin, and the state survives restarts until the user changes it. The README documents the command.

- The interactive state is the marker `interactive.off` in the data folder. Present means off, absent means on, and it is the only state; no config key holds it. With the marker present, the UserPromptSubmit recall trigger, the PreToolUse hook and the sync Stop hook do nothing and start no Python. The async Stop hook, which sends new text for indexing and embedding, and the SessionStart hook run as before.
- The daemon checks the marker before it starts an interactive search and again before it writes a pending file, so a search in flight when the user turns interactive off writes no result.
- `/session-recall interactive off` creates the marker, deletes the pending result and the `.running` marker of every conversation, and prints `session-recall: interactive recall is off. /session-recall <query> still searches earlier sessions. Turn it on with /session-recall interactive on.` `on` removes the marker and prints `session-recall: interactive recall is on.` `interactive status`, and `interactive` with no argument, print the current state in the same words, `session-recall: interactive recall is on.` or `session-recall: interactive recall is off.`, and change nothing. Any other argument prints `Usage: /session-recall interactive [on|off|status]` and exits non-zero. The command needs no daemon, like `stats`.
- Before setup has finished the command prints the not-set-up notice, like every other command.
- `/session-recall status` gains the lines `indexing: on` and `interactive recall: on` or `interactive recall: off`.
- The index switch is a second marker `index.off` in the data folder, independent of `interactive.off`. Present means off, absent means on, and it is the only state. `interactive off` leaves the daemon and its embedder running and the hooks restart a stopped daemon, which is why indexing needs its own switch.
- `/session-recall index off` creates the marker, makes a running daemon exit at once, and prints `session-recall: indexing is off and the daemon is stopped. Searches and indexing wait for /session-recall index on.` With no daemon running it creates the marker and starts none. `index on` removes the marker and prints `session-recall: indexing is on.` Both need no daemon. Any other argument prints `Usage: /session-recall index [on|off|status]` and exits non-zero. Before setup the command prints the not-set-up notice and creates no marker.
- `index status` is a shortcut for `status`: it prints the same counts and lines, including `indexing: on`, and no line of its own.
- While `index.off` exists, every hook event except SessionStart exits at once without starting Python. SessionStart prints only the interactive recall hint and starts no daemon. The skill's search, `index` and `status` print `session-recall: indexing is off: run /session-recall index on.`, exit 0 and start no daemon.
- The subagent rule is unchanged: explicit recall in a subagent works whatever the marker says.

**How to build:**

- Documentation: README, in "Interactive and explicit modes" (one sentence: how to switch interactive off and on) and in Usage (a `/session-recall interactive off` example with its output, and `/session-recall interactive status`; a "Pause and resume background indexing" example with `index off` and `index on`; the `indexing:` line in the `status` example); the skill lists both commands; design section 4 (Triggers) and the "Index switch" bullet, and the spec skill paragraph, hook paragraph and user stories (story 82 for the index switch) name the markers.

**Blocked by:** 12 (Interactive recall trigger), 13 (Interactive delivery)

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] With the marker present, a typed prompt of 5 or more words starts no search: no `.running` file, no pending file and no recall call in `usage.jsonl`.
  > 2026-12-02 18:46+0100 test_a_typed_prompt_starts_no_search_and_no_python: no .running, no pending, no recall record, no Python start with the marker.
- [x] With the marker present and a pending file put in place by hand, the PreToolUse hook and the sync Stop hook print nothing, leave the pending file where it is and start no Python (the python-start log stays empty).
  > 2026-12-02 18:46+0100 test_the_tool_call_and_sync_stop_hooks_print_nothing_start_no_python_and_leave_the_pending_file passes; hook.sh exits before Python.
- [x] With the marker present, the async Stop hook still indexes the session's new messages.
  > 2026-12-02 18:46+0100 test_the_async_stop_hook_still_indexes_the_new_messages passes with the marker present.
- [x] `/session-recall interactive off` called with a search in flight leaves no pending file and no `.running` file once the search ends, and the next typed prompt starts no search.
  > 2026-12-02 18:46+0100 InFlightTest: off while a search runs leaves no pending/.running file, and recall returns ok False afterwards (no new search).
- [x] `/session-recall interactive on` removes the marker, and the next typed prompt starts a search and delivers its result at the next tool call.
  > 2026-12-02 18:46+0100 test_the_marker_survives_a_daemon_restart_and_on_brings_the_search_back: after `on` the prompt searches and PreToolUse delivers the result.
- [x] `/session-recall interactive status` and `/session-recall interactive` print `interactive recall is off` or `interactive recall is on` to match the marker and leave the marker as it was, and `/session-recall status` has the matching `interactive recall:` line.
  > 2026-12-02 18:46+0100 test_status_and_no_argument_print_the_state_and_change_nothing and test_the_status_command_has_the_interactive_line pass.
- [x] `/session-recall <query>` returns the same results with the marker present as without, and the same holds for a subagent run.
  > 2026-12-02 18:46+0100 test_explicit_search_returns_the_same_with_the_marker_as_without passes; the daemon's search op never reads the marker, so a subagent run is unaffected.
- [x] The marker survives a daemon restart and a new Claude Code session.
  > 2026-12-02 18:46+0100 test_the_marker_survives_a_daemon_restart_and_on_brings_the_search_back: marker is a file in the data folder, still there after the daemon restart.
- [x] `/session-recall interactive maybe` prints the usage line, exits non-zero and leaves the marker as it was.
  > 2026-12-02 18:46+0100 test_any_other_argument_prints_the_usage_exits_non_zero_and_leaves_the_marker passes.
- [x] Before setup, `/session-recall interactive off` prints the not-set-up notice and creates no marker.
  > 2026-12-02 18:46+0100 test_before_setup_off_prints_the_notice_and_creates_no_marker passes.
- [x] README: Usage shows the interactive on/off commands, and "Interactive and explicit modes" says how to switch interactive recall off.
  > 2026-12-02 18:46+0100 README line 65 and Usage example `/session-recall interactive off` found by rg 'interactive (on|off)' README.md.
- [x] Absence check: the interactive state lives only in the marker file; no config key holds it.
  > 2026-12-02 18:46+0100 `rg interactive plugin/src/session_recall/core/config.py` shows only the two pre-existing keys; only paths.interactive_marker and hook.sh read the marker.
- [x] `/session-recall index off` creates `index.off`, stops a running daemon and prints the off notice; with no daemon running it creates the marker, starts none and prints the same notice.
  > 2026-12-14 test_off_creates_the_marker_stops_the_running_daemon_and_prints_the_notice and test_off_with_no_daemon_running_creates_the_marker_and_starts_none pass (tests/runtime/test_index_switch.py).
- [x] `/session-recall index on` removes the marker, prints `session-recall: indexing is on.`, and the next hook starts the daemon again.
  > 2026-12-14 test_on_removes_the_marker and test_on_lets_the_hooks_start_the_daemon_again pass.
- [x] `/session-recall status` has the `indexing: on` line, `/session-recall index status` prints exactly the same output, and neither changes the marker.
  > 2026-12-14 test_status_prints_that_indexing_is_on_and_index_status_is_the_same_command passes: `indexing: on` in the output, `index status` output equal to `status`, marker absent.
- [x] `/session-recall index off extra` prints `Usage: /session-recall index [on|off|status]`, exits non-zero and changes nothing; before setup `index off` prints the not-set-up notice and creates no marker.
  > 2026-12-14 test_a_switch_word_with_an_extra_argument_prints_the_usage_and_changes_nothing and test_before_setup_off_prints_the_notice_and_creates_no_marker pass.
- [x] With `index.off` present, a search, `index`, `index 30d`, `status` and `index status` print `session-recall: indexing is off: run /session-recall index on.`, exit 0 and start no daemon.
  > 2026-12-14 RefuseTest.test_a_search_an_index_run_and_status_refuse_and_start_no_daemon passes for all five commands; the daemon list stays empty.
- [x] With `index.off` present, the UserPromptSubmit, PreToolUse and both Stop hooks print nothing, start no Python and no daemon.
  > 2026-12-14 OffTest.test_every_hook_event_starts_no_python_and_no_daemon passes (python-start log absent, no daemon). It does not exercise SessionStart; `hook.sh` line 16 exempts it, and it prints only the interactive recall hint.
- [x] README: Usage shows the `index on` and `index off` commands, and the `status` example has the `indexing:` line; `SKILL.md` lists `index off|on|status`; design "Index switch" bullet and spec story 82 describe the marker.
  > 2026-12-14 README lines 292-299 and 317, SKILL.md line 32, design line 95 and spec line 143 found by rg.

> Acceptance criteria gate: passed 2026-12-02 23:10+0100
> Agentic self-review gate: passed 2026-12-02 23:10+0100
> Visual design gate: no-ui 2026-12-02 23:10+0100
