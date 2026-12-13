# 18: Setup stays usable when stopped, and shows indexing progress

**What to build:** `/session-recall setup` makes the plugin usable as soon as everything except the history index is ready, then indexes history newest first. Stopping setup during indexing keeps every session indexed so far searchable, and a rerun continues from there. While indexing, setup shows a progress bar with the percentage of sessions done, the date (year, month, day) of the history reached so far and the estimated time left, as numbers that keep updating.

- Setup steps run in this order: Python and venv, embedding model, retention, hooks, start the daemon, write the finish record, then index history. The finish record is the gate that every hook and skill command read. It means "ready to search what is indexed", not "history fully indexed". A failure in any step before the record leaves the gate closed.
- The finish record keeps its meaning for tickets 06 and 07: a typed prompt counts as after setup when its timestamp is later than the record. Indexing a session during the history pass does not change that. A rerun keeps the first record time.
- Stopping by the user (the Stop Task button in Claude Code, Ctrl-C in a terminal) ends setup with a message: how many of how many sessions are indexed, the date reached, and that `/session-recall setup` or `/session-recall index` continues. A hard kill prints nothing and leaves the same state, because a session is committed only when complete (design section 3, step 7).
- Progress: one line per update, in the style of pip's progress bar: a bar of 30 cells, the percent, sessions done of total, the date of the session reached, and the estimated time left, with ` · ` between the percent, sessions, date and time left (the bar and the percent stay joined by one space). Example: `━━━━━━━━━━━━━╸───────────────── 45% · 2,205/4,900 sessions · reached 2026-10-13 · completes in about 5m 50s`. The bar fills with `━`, ends with `╸` at the leading edge, and the rest is `─`. The estimate is the elapsed time divided by the fraction done, shown as time left only (`about 40s`, `about 5m 50s`, `about 1h 5m`). Sessions are processed newest first, so the date only moves back. On a terminal the line is redrawn in place. When output is not a terminal, setup prints a new line at every 5%, the same step the model download uses, and at 100%. The first estimate appears at 5%; session sizes vary, so it is approximate.
- The step names start with a verb: `Step 1/5: build Python 3.9 venv`, `Step 2/5: download embedding model`, `Step 3/5: raise retention`, `Step 4/5: add hooks`, `Step 5/5: index sessions by keyword`.
- The model download shows the same bar style, with MB done of total and the time left, and no speed: `━━━╸────────────────────────── 10% · 20/512 MB · completes in about 8m 59s`, one line at every 5%.
- Step 1 shows a bar for the dependency install in the same style: `━━━╸────────────────────────── 10% · numpy package · completes in about 1m 34s`. Each package pip meets counts once; the packages share 90% of the bar (41 are expected), the time left shows from 5%, and the bar shows 100% only when pip exits 0.
- Hint: once, before the first progress line, setup prints two lines: `Now the plugin indexes the previous <n> sessions, newest first.` and `Stop whenever the reach is good enough, because search would work on what is indexed so far. Run /session-recall index later to index the rest.` The count is the number of sessions found, with a thousands separator.
- Closing banner: when the history pass completes, setup ends with `Setup finished. Search your earlier sessions now, for example: /session-recall where did we decide the retention period`.
- Progress in the chat: the agent runs setup as a background command that writes its output to a file and shows each message setup has for the user in the chat once, unchanged and with no comment, at most one update per 10 seconds, until a `Setup finished` or `Setup stopped` line. Setup also keeps a short status file for this: the step lines, the two hint lines, the closing banner or the `Setup stopped` message, and last only the latest progress bar line, which replaces the one before it. Every progress line in it starts with its step (`2/5 ━━╸─── 10% · 55/548 MB · completes in about 8m 59s`), and one empty line separates every two lines, in the file and in the chat. The full log keeps the whole output, and the agent reads it when the user asks for details.
- A background-task notification is not a typed prompt, whatever its length, and starts no recall search.
- The daemon's 5-minute sweep and the Stop hook can index sessions while the history pass runs, because the gate is open. Each session is indexed once; the pass counts a session the sweep already indexed as unchanged.

**How to build:**

- Documentation: design section 8 (Setup) and the spec no longer say the notice stays until setup has finished, and the README says that stopping setup keeps what was indexed so far. This supersedes the criteria of ticket 05 on the finish record being the last step and on the progress line every 100 sessions.

**Blocked by:** 05 (Setup), 06 (Vectors on the go), 07 (Haiku runner and summaries)

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] With the history pass held at its first session, the finish record exists, `/session-recall status` answers with the index counts instead of the not-set-up notice, SessionStart prints no notice and the hooks are active.
  > 2026-12-02 15:05+0100 tests/test_setup_e2e.py test_the_finish_record_exists_while_the_history_pass_runs: setup.json exists mid-pass, status answers `sessions indexed:`, SessionStart prints nothing.
- [x] A setup killed with SIGKILL after N sessions are indexed leaves `status` reporting N sessions, an explicit search for an exact identifier from one of them finds it, and no session folder without `meta.json` remains after the daemon's startup cleanup.
  > 2026-12-02 15:05+0100 test_a_setup_killed_halfway_keeps_what_is_indexed_searchable_and_the_gate_open: SIGKILL after first progress line; status counts >=20, `ident0` found, no folder without meta.json after daemon restart.
- [x] A setup stopped with SIGTERM, and one stopped with SIGINT, print the sessions indexed of the total, the date reached and the rerun commands, exit non-zero, and do not print `Setup finished`.
  > 2026-12-02 15:05+0100 test_a_setup_stopped_by_sigterm / _sigint: message `Setup stopped: N of 400 sessions indexed, reached DATE. Run /session-recall setup or /session-recall index to continue.`, non-zero exit, no `Setup finished`.
- [x] A rerun after a stop indexes only the sessions left, prints the earlier steps as already in place, leaves the finish record time unchanged, and ends with `Setup finished` when the pass completes.
  > 2026-12-02 15:05+0100 test_a_rerun_after_a_stop_indexes_only_the_sessions_left_and_keeps_the_finish_record: done>=20, done+left=400, `already in place`, setup.json unchanged, `Setup finished`.
- [x] A failure before the gate (wrong model checksum, no Python 3.9, a settings file setup cannot update) leaves no finish record, so `status` still prints the not-set-up notice and the hooks stay no-ops.
  > 2026-12-02 15:05+0100 test_a_wrong_model_checksum_... and test_a_settings_file_setup_cannot_update_...: no setup.json, status prints the notice; NoPythonTest covers missing Python 3.9.
- [x] A typed prompt written after the finish record time during the history pass counts as after setup, so its session gets vectors and summaries as in tickets 06 and 07, while a history session last written before that time stays keyword-only.
  > 2026-12-02 15:05+0100 tests/test_vector_daemon.py test_the_history_pass_gives_vectors_only_to_a_session_with_a_prompt_after_the_finish_record passes.
- [x] A session indexed through `/session-recall index` before the history pass reaches it is reported by setup as already indexed, and no session is indexed twice when the sweep runs during the pass.
  > 2026-12-02 15:05+0100 tests/test_vector_daemon.py test_a_session_the_stop_hook_indexed_during_the_history_pass_counts_as_unchanged_there; FullRunTest.test_a_rerun_skips_every_step_already_done reports 12 already indexed; the sweep skips unindexed history older than the record (daemon.py sweep) and index_session is unchanged-aware.
- [x] Over a fixture of at least 200 sessions with spread modification times, output that is not a terminal has a progress line at every 5% and at 100% and no other progress lines. Each line matches `<bar> <percent>% · <done>/<total> sessions · reached YYYY-MM-DD · completes in about <time>`: a 30-cell bar of `━`, one `╸` and `─`, one space between the bar and the percent, ` · ` between the other sections; the dates never increase from line to line.
  > 2026-12-02 16:08+0100 tests/test_setup_progress.py test_a_line_at_every_5_percent_and_at_100_in_the_bar_format_with_dates_that_never_increase: 200 sessions, LINE regex with one space after the bar and ` · ` between sections, 5..100 step 5, 30-cell bar, one `╸`, dates never increase; passes.
- [x] The time left on each line equals the elapsed time divided by the fraction done, minus the elapsed time, within 1 second, with the clock faked in the test; at 100% the line shows no time left.
  > 2026-12-02 15:05+0100 test_the_time_left_is_the_elapsed_time_over_the_fraction_done_minus_the_elapsed_time (faked clock, delta 1s); 100% line shows `about 0s`.
- [x] On a terminal (a pseudo-terminal in the test) the progress is one line redrawn in place with a carriage return, not a new line per update.
  > 2026-12-02 15:05+0100 test_on_a_terminal_the_progress_is_one_line_redrawn_with_a_carriage_return (pty, 60 sessions): >=60 CRs, a single line.
- [x] The `setup` instructions in `SKILL.md` tell the agent to run setup in the background with its output going to a file, to watch the short status file and show each new line once, unchanged and with no comment, at most one update per 10 seconds, with one empty line between lines, and to stop watching after a `Setup finished` or `Setup stopped` line; a test reads the instruction text for each of these.
  > 2026-12-02 16:48+0100 tests/test_setup_progress.py InstructionsTest reads SKILL.md for the background run, output file, the exact awk Monitor command, 1800000/30 minutes, Read with an offset, unchanged/no comment and the stop on `Setup finished`/`Setup stopped`; passes.
- [x] A fixture status file of a full setup run, watched the way the instructions say, delivers a change at most every 10 seconds and loses no line; it holds, in order, the five `Step n/5` headers, the model plan, the download lines every 5% up to 100%, the indexing hint, the bar lines every 5% up to 100%, and the closing banner.
  > 2026-12-02 16:48+0100 tests/test_setup_e2e.py test_a_monitor_attached_late_delivers_one_progress_update_per_log_line...: runs the SKILL.md Monitor command on a log attached after its first lines; events == one `progress update` per log line; log order Steps, plan, 5% downloads to 100%, hint, bars to 100%, banner; passes.
- [x] The closing banner is the last line of a completed setup, names `/session-recall` with a concrete example query, and is absent after a stop or a failure.
  > 2026-12-02 16:08+0100 same e2e test: events[-1] is the banner naming `/session-recall where did we decide the retention period`; the stop tests (SIGTERM, SIGINT) and the failure tests assert no `Setup finished`.
- [x] A `<task-notification>` prompt of 5 words or more starts no search, in `UserPromptSubmit` and in the Stop hook, while a typed prompt of the same length still does.
  > 2026-12-02 16:08+0100 tests/test_interactive.py TriggerTest.test_a_task_notification_of_5_words_starts_no_search_...: hook.typed rejects `<task-notification`; UserPromptSubmit and both Stop hooks start no search, a typed prompt of the same length does; passes.
- [x] Setup prints the two hint lines exactly once, before the first progress line, with the session count of a 4,900-session fixture shown as `4,900`; the lines appear again on none of the progress updates.
  > 2026-12-02 15:05+0100 test_the_hint_comes_once_before_the_first_progress_line_with_a_thousands_separator: 4,900 fixture, lines[:2] are the hint, count 1.
- [x] After a stop that follows the hint, `/session-recall index` indexes only the sessions left, as the hint says.
  > 2026-12-02 15:05+0100 test_the_index_command_after_a_stop_indexes_only_the_sessions_left passes (done>=20, sum 400).
- [x] Absence check: setup output has no line `Keyword index: <n> sessions, newest first`.
  > 2026-12-02 15:05+0100 InstructionsTest.test_the_replaced_lines_are_gone_from_the_code_and_the_tests; rg over src tests finds 0.
- [x] Absence check: setup output has no `sessions done, reached` progress line.
  > 2026-12-02 15:05+0100 same test; rg `sessions done, reached` over src tests finds 0.
- [x] Absence check: the finish record is written before the history pass, and no later step of setup writes or moves it.
  > 2026-12-02 15:05+0100 InstructionsTest.test_the_finish_record_is_written_once_before_the_history_pass: main calls start_daemon, finish() once, then index_history.
- [x] Absence check: ticket 05, the design and the spec describe the new gate and the progress bar, and none says the finish record is the last step of setup.
  > 2026-12-02 15:05+0100 design section 8 step 5, spec Setup bullets and stories 48 and 54 describe the new gate and bar; 05-setup.md sentence marked superseded.
- [x] The README says that stopping setup keeps what was indexed so far and that rerunning setup continues.
  > 2026-12-02 15:05+0100 README says stopping setup keeps what was indexed and a rerun continues.
- [x] The status file holds the `Step n/5: <name>` lines, the two hint lines, the closing banner or `Setup stopped` message and last only the latest progress bar line, which a step line replaces; every progress line starts with its step (`2/5 ━━╸─── 10% · 55/548 MB · completes in about 8m 59s`), and one empty line separates every two lines. A bar line replaced by another of the same length still shows as a change.
  > 2026-12-02 19:20+0100 StatusTest, InstructionsTest and the e2e Monitor test in tests/test_setup_e2e.py pass.
- [x] The step names are `Step 1/5: build Python 3.9 venv`, `Step 2/5: download embedding model`, `Step 3/5: raise retention`, `Step 4/5: add hooks` and `Step 5/5: index sessions by keyword`, the same in the log and the status file.
  > 2026-12-02 19:05+0100 the step headers match in log and status file.
- [x] The model download prints `━━━╸────────────────────────── 10% · 20/512 MB · completes in about 8m 59s`: bar, percent, MB done of total and time left, one line at every 5%, with no speed.
  > 2026-12-02 17:55+0100 the model download line uses the keyword-index bar style.
- [x] The dependency install in step 1 shows a bar, `━━━╸────────────────────────── 10% · numpy package · completes in about 1m 34s`, with one update per package pip meets, each package counted once; the packages share 90% of the bar (41 expected), the time left shows from 5%, and 100% shows only when pip exits 0, so the last package never shows 99% with 0s left while pip still runs.
  > 2026-12-02 19:40+0100 tests/test_deps.py passes: the bar stays below 100% while pip runs and shows 100% on exit 0.

> Acceptance criteria gate: passed 2026-12-02 16:49+0100
> Agentic self-review gate: passed 2026-12-02 16:49+0100
> Visual design gate: no-ui 2026-12-02 16:49+0100
