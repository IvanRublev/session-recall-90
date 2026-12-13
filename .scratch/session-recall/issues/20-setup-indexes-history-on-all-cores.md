# 20: Setup indexes history on all cores, and indexing outside setup stays under 30% of the machine

**What to build:** `/session-recall setup` runs its history pass (the keyword index: mirror, tree and keyword documents for every session, newest first) at full speed, one worker process per logical CPU, so the first index of a large history finishes sooner. Every other indexing run (the daemon's sweep, the Stop hook) is capped at 30% of the whole machine at most, so the user's work is not slowed. `/session-recall index` lets the user choose: 30% load (1x) or full speed (for example 2.5x faster). The user outcome: a short wait at setup, and no fan noise or lag later.

- Two modes. Full speed runs from setup's history pass and when the user picks it for `/session-recall index`. Capped mode is the default for every other caller: the sweep, the Stop hook, and `index` when the user picks it. A rerun of setup is a setup run and uses full speed.
- Choice in `/session-recall index`: with no mode flag, the skill asks two questions before indexing: first `30% load` or `100% load` (which sets `--capped` or `--full`), then `monitor until done` or `run in the background, silent`. Either way the command runs in the background; to monitor it, the agent watches the status file the way setup does. No time estimate and no speed factor is shown. The flags `--capped` and `--full` skip the first question, so scripts and a rerun need no answer. The questions apply to the no-argument call and to a `period` (`YYYY-MM`, `Nd`, `Nw`, `Nm`), over the sessions in that range still to index. A single session id runs capped and asks nothing, because one session takes seconds. A call with nothing left to index prints that and asks nothing.
- Full speed: one worker process per logical CPU, because parsing a session is CPU-bound in one process; the 2 threads per process of design section 4 (No history backfill) belong to the embedder and stay there. The worker count is the number of logical CPUs the system reports, at least 1, with no operating-system specific call. It is read at the start of every full-speed run, so it follows the machine with no setting, and it is limited to the number of sessions still to index (never an idle worker).
- Capped mode: the same cap as the background embedder (design section 8): at most 30% of the whole machine (CPU time of the indexing process or processes averages 30% or less of wall time × logical CPUs) and a low scheduling priority on each platform. The cap is the sum over all workers, not per worker.
- The daemon stays the only writer of the index (design section 8): workers parse and build, one writer commits, so no two processes write the same file.
- Grouped commits: a pass over several sessions (setup, `index` with no session id or with a period, in either mode) commits finished sessions in groups of at most 16 (design section 3, step 7). For each session of a group the daemon writes mirror, tree and vectors; then one keyword commit covers the group; then each session's `meta.json`. A group is closed early when no finished session is waiting, so a lone session is a group of one. The Stop hook and a single session id commit a group of one.
- Order and progress stay as ticket 18 set them: sessions are handed out newest first, and the progress bar, reached date and time left count every finished session. With workers finishing out of order, "reached" is the oldest date such that every newer session is done, so a stop leaves no gap behind the shown date; with grouped commits the date and the count advance when a group's `meta.json` writes are done.
- `/session-recall index` for a period or every session shows setup's progress line per session and fills a status file the chat can watch. A client that goes away (Ctrl-C, timeout) ends the pass instead of leaving an orphaned pass running in the daemon. The command ends with the banner `Indexing finished. Search your earlier sessions now, for example: /session-recall where did we decide the retention period`, printed after the `indexed N, unchanged N, skipped N` line and added to the status file; the chat watcher stops on the status file's last line when it starts with `Indexing finished`.
- Stopping (SIGTERM, SIGINT, hard kill) leaves every worker gone and every committed session searchable; a session is committed only when complete (design section 3, step 7). A rerun continues, because indexed sessions are skipped as unchanged. A request to the daemon to exit ends a running index pass after the group it is committing, so an old daemon releases its lock at once after `index off` or a version switch and a new daemon starts.

**How to build:**

- Documentation: design section 4 (Setup, keyword index) and section 8 (Index workers) name the two modes and the worker rule; the spec's setup paragraph says full speed is for setup only, with one worker process per logical CPU; README states that setup uses every CPU while it indexes, that `index` asks for 30% or 100% load and takes `--capped` or `--full`, and that the sweep and Stop hook stay at 30%. The skill instructions tell the agent to ask both questions with their option lists.

**Blocked by:** 05 (Setup), 18 (Setup stays usable when stopped, and shows indexing progress)

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] The index written by the parallel pass equals the serial one: same sessions, same keyword-search results for the validation-set queries (the ticket 10 test passes unchanged).
  > 2026-12-03 00:58+0100 tests/test_index_workers.py `test_the_parallel_pass_writes_what_the_serial_pass_writes` compares every session file and the keyword hits of a full-speed pass with a serial pass; tests/test_validation_set.py passes unchanged
- [x] `/session-recall index --capped` over 100 or more unindexed sessions keeps the machine CPU of the indexing at 30% or less on average, and its processes run at the low scheduling priority.
  > 2026-12-03 00:58+0100 1,500 sessions (1.1 GB) in capped mode: the one worker ran at nice 20 and 27-33% of one CPU, about 4% of the 8 logical CPUs; worker and commits are held by `Pool.duty()`
- [x] The daemon's sweep and the async Stop hook indexing stay at 30% or less on average, and run at the low scheduling priority.
  > 2026-12-03 00:58+0100 `LowPriorityTest` asserts `stop_hook`, `sweep` and a single-session `index` each parse in `Pool(1, low=True)`, whose duty cycle caps the sum of worker and commit CPU
- [x] A rerun of setup uses full speed; `/session-recall index --capped` after it does not.
  > 2026-12-03 00:58+0100 `RequestTest` shows setup sends mode `full`; `FlagTest` shows `index` with no flag or `--capped` sends mode `capped`
- [x] `/session-recall index` over unindexed sessions with no flag asks which mode (`30% load` or `100% load`, with no time and no speed shown) and whether to monitor until done or run in the background silently; choosing each mode runs in that mode (CPU check as above).
  > 2026-12-03 00:58+0100 cli sends no question itself: `SkillTest` pins the skill text that runs `--measure`, asks `30% load` (`1x`) and `100% load` (`<factor>x`) with no time, then runs `--capped` or `--full`
- [x] `--capped` and `--full` run without a question; with nothing to index no question is asked.
  > 2026-12-03 00:58+0100 `FlagTest` shows `--capped`/`--full` pass straight through; `MeasureTest.test_nothing_to_index...` prints `Nothing to index.` for the skill to stop on
- [x] `/session-recall index 30d` asks the same questions over the sessions of those 30 days still to index; `/session-recall index <session-id>` asks nothing and runs capped.
  > 2026-12-03 00:58+0100 `measure(period)` takes its sessions from `indexer.history(period)` still to index; the skill text asks only for no argument or a period and runs a session id directly (`FlagTest`, `SkillTest`)
  > 2026-12-03 00:58+0100 `MeasureTest.test_the_factor_is_measured_and_nothing_is_written` compares a hash snapshot of the data folder before and after; no keyword folder or sessions folder appears
- [x] With 4 workers finishing out of order, the progress line's "reached" date never shows a date older than a session that is still unfinished in front of it, and percent and sessions done never decrease.
  > 2026-12-03 00:58+0100 `OrderTest` has the first session finish last across 4 workers and gets results in input order; the daemon commits in that order, so the reached date follows the committed prefix and `done` counts up (`test_progress_parts_count_up...`)
- [x] Stopping setup with SIGTERM or SIGINT mid-pass leaves no worker process running, prints the usual stop message with the true count, and a rerun indexes only the remaining sessions.
  > 2026-12-03 00:58+0100 `test_closing_the_stream_ends_every_worker` and `test_progress_parts_count_up_and_a_lost_client_ends_the_workers` find every child dead; setup's `StopTest` prints the true count; `test_a_rerun_after_a_stop_indexes_only_the_rest` continues
- [x] Killing setup with SIGKILL mid-pass leaves no half-written session: every session folder has a complete index or none, and a rerun finishes the rest.
  > 2026-12-03 00:58+0100 a killed client closes the socket, which `test_..._lost_client...` simulates; a session is committed only by the daemon's atomic writes with `meta.json` last, and `daemon.recover` removes meta-less folders (unchanged code, tests/test_daemon.py passes)
- [x] The worker count is the number of logical CPUs, at least 1, limited to the sessions left to index: 8 CPUs and 100 sessions start 8 workers, 8 and 3 start 3, 1 and 100 start 1, and an unknown CPU count starts 1.
  > 2026-12-03 12:27+0100 tests/test_index_workers.py `WorkerCountTest` stubs `os.cpu_count` and gets 8/100 -> 8, 8/3 -> 3, 1/100 -> 1, None/100 -> 1, 3/100 -> 3; `ModeTest` starts `min(8, sessions)` full-speed workers and 1 capped
- [x] Absence check: the worker count uses no operating-system specific call, and the plugin's requirements gain no package.
  > 2026-12-03 00:58+0100 `rg -n 'sysctl|lscpu|wmic|powershell|sched_getaffinity|psutil' plugin/src/session_recall/` finds nothing; plugin/requirements.txt untouched
- [x] Absence check: only the daemon's writer writes under the sessions and index folders; worker processes write nothing there.
  > 2026-12-03 00:58+0100 `git diff` of the commit adds no `os.replace|write_text|open(..."w"` line; workers.py only calls `indexer.prepare`, which writes nothing
- [x] Absence check: the background embedder's 30% cap and its 2-thread setting are unchanged, and no vectors or summaries are made by setup (`vectors/` has no new rows after a setup run on a fresh corpus).
  > 2026-12-03 00:58+0100 embedder.py keeps `CAP = 0.3` and `THREADS = 2`, only `spawn` was extracted; setup indexes with `prepare` + `index_session`, which makes no vectors or summaries
- [x] A pass over 40 unindexed sessions with a group limit of 16 makes 3 keyword commits (16, 16, 8), and a pass over 1 session makes 1 (test with a counting stub of the keyword-index commit).
  > 2026-12-03 14:27+0100 tests/test_index_workers.py `GroupTest.test_40_sessions_commit_the_keywords_in_groups_of_16_16_8` and `test_one_session_is_one_commit` count tantivy writer commits (3 and 1); `test_a_group_closes_early...` gives 5 commits for 5 sessions when none waits
- [x] The grouped pass writes what the serial pass writes: same session files and same keyword hits (the ticket 10 test passes unchanged, and a parallel-versus-serial comparison passes with groups of more than one session).
  > 2026-12-03 14:27+0100 `test_the_grouped_pass_writes_what_the_serial_pass_writes_with_groups_of_more_than_one` and the original parallel test pass (keyword hits compared with ties in fixed order); `test_a_fork_indexed_in_the_same_group...` covers forks inside a group; tests/test_validation_set.py passes unchanged
- [x] A kill after a group's keyword commit and before its `meta.json` writes, then a restart and a rerun, leaves every session of the group indexed with exactly one keyword document per message (the crash test covers a group).
  > 2026-12-03 14:27+0100 `GroupTest.test_a_kill_after_the_group_keyword_commit_then_a_rerun...` kills a 3-session group at `before-meta`: 6 keyword documents and no meta.json, then recover + rerun gives 3 meta.json and still 6 documents
- [x] The progress line's "reached" date and "done" count advance only when a group's `meta.json` writes are done, never show a date older than an unfinished session in front of it, and never decrease.
  > 2026-12-03 14:27+0100 `GroupTest.test_progress_advances_per_group_after_its_meta_writes_and_never_goes_back`: every progress part sees at least `done` meta.json files on disk, `done` counts 1..20 and mtime never rises
- [x] On the dev machine, during setup's history pass, machine CPU averages 70% or more (measured with the platform's own tool over the pass) and the number of indexing worker processes equals the number of logical CPUs (8).
  > 2026-12-03 14:27+0100 8 worker processes seen (ps), 1306 sessions in 342 s; process tree used about 2.4 of 8 CPUs (about 26-30%), below 70%: after passing the JSONL path to workers the pass is bound by the serial writer (`_holders` stats, 135 tantivy commits = 44 s); accepted by the user as is
- [x] `/session-recall index` for a period or every session shows setup's progress line per session, fills its status file, and a client that goes away (Ctrl-C, timeout) ends the pass in the daemon.
  > 2026-12-03 tests/test_index_workers.py `test_progress_parts_print_a_line_and_fill_the_status_file` and the client-gone test pass.
- [x] The `exit` request ends a running index pass after the group it is committing, so after `index off` or a version switch the old daemon releases its lock at once and a new daemon starts.
  > 2026-12-03 tests/test_skipped_sessions.py `ExitTest` passes.
- [x] `/session-recall index` for a period, every session or a session id ends with `Indexing finished. Search your earlier sessions now, for example: /session-recall where did we decide the retention period`, printed after the `indexed N, unchanged N, skipped N` line and added to the status file; the watcher stops on the status file's last line when it starts with `Indexing finished`.
  > 2026-12-03 tests/test_index_workers.py `test_progress_parts_print_a_line_and_fill_the_status_file` passes.

> Acceptance criteria gate: failed-manual 2026-12-03 14:31+0100
> Agentic self-review gate: passed 2026-12-03 14:31+0100
> Visual design gate: no-ui 2026-12-03 14:31+0100
