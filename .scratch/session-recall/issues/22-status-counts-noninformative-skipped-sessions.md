# 22: Status shows how many sessions indexing skipped as noninformative

**What to build:** `/session-recall status` prints the number of skipped sessions in parentheses after the indexed count, for example `sessions indexed: 896 (6,638 noninformative skipped), with vectors: 0, summarized: 0`. A noninformative session is one the indexer skips on purpose: a headless run, or a session with fewer than 2 typed prompts. Today they leave nothing on disk, so the user sees 896 indexed after a setup whose progress said 7,534 of 9,465 and cannot tell where the other sessions went. The user outcome: the gap between the sessions a pass went through and the sessions in the index is explained by a number.

- Record at index time: when indexing skips a session as a headless run or for having fewer than 2 typed prompts, the daemon stores the session id in a small file under the data directory. The daemon records at its two indexing points, the group commit of an index pass (setup, `index` capped and full) and the single-session indexing of the sweep, the Stop hook and `index <session-id>`. `status` reads the file and prints the count of recorded sessions. Summarizing a session is not an indexing path and records nothing.
- Only the two deliberate skips count (a headless run, fewer than 2 typed prompts), not a JSONL deleted during the pass. The lost-file case is not noninformative and is not recorded.
- A session that has a `meta.json` is never recorded: an indexed session whose JSONL later parses as skipped keeps its index and its place in the indexed count.
- The record follows the session: when a later pass indexes a session that was recorded as skipped (it now has 2 typed prompts), its record is removed; when the JSONL of a recorded session is gone, the sweep removes the record under the writing lock it already holds. A session is never counted as both indexed and skipped.
- A write to the file is atomic and happens under the writing lock after the `meta.json` writes of the group it belongs to, so a stop or a kill leaves either the old file or the new one, and the skips of a killed group are not recorded.
- Output form: the parentheses follow the indexed count and carry the number with a thousands separator; with 0 recorded skips the parentheses are omitted, so a fresh install prints `sessions indexed: 0, with vectors: 0, summarized: 0` as today. The rest of the status output is unchanged.
- The record keeps, per session, the JSONL's modification time, its size and the status line. An `index` pass or a setup rerun that finds the JSONL with the same modification time and size reuses the recorded status without parsing it again (the stamp comes from the same file stat as the parse, so a JSONL that grows after the parse is parsed again). A record of an older form is read without a stamp, parsed once more and stored with a stamp. Without this, every pass parsed every skipped session again: 5,998 of 9,471 sessions on the dev machine.
- Sessions processed before this ticket have no record. An `index` or `setup` pass that reaches them records them; the sweep reaches only sessions newer than setup, so it does not fill the backlog.

**How to build:**

- Documentation: design section 2 (the Skipped line), design section 4 (`status` description in the Targeted indexing paragraph), the spec's status story, and the sample status output in README.

**Blocked by:** None

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] After indexing a fixture set with 3 indexable sessions, 2 headless runs and 4 sessions with one typed prompt, `status` prints `sessions indexed: 3 (6 noninformative skipped), with vectors: 0, summarized: 0` as its first line.
  > 2026-12-03 15:36+0100 CountTest.test_status_shows_the_skipped_count_in_parentheses_after_the_indexed_count passes with 3 ok, 2 headless, 4 one-prompt sessions.
- [x] A fresh data directory prints `sessions indexed: 0, with vectors: 0, summarized: 0` with no parentheses.
  > 2026-12-03 15:36+0100 CountTest.test_a_fresh_data_directory_prints_no_parentheses passes.
- [x] The count is the same whether the sessions were skipped by setup, by `index --capped`, by `index --full`, by the sweep or by the Stop hook (one test per path).
  > 2026-12-03 15:36+0100 CountTest.test_the_count_is_the_same_for_setup_capped_full_sweep_stop_hook_and_single_session_index runs one subTest per path.
- [x] A session whose JSONL is deleted during the pass is not counted as skipped; `status` shows no increase for it.
  > 2026-12-03 15:36+0100 LifecycleTest.test_a_session_whose_jsonl_vanishes_during_the_pass_is_not_recorded and ..._an_indexable_session_deleted_while_it_is_indexed_is_not_recorded pass; `record_skips` ignores exceptions.
- [x] A recorded session that gains a second typed prompt and is indexed by the next pass leaves the record: the skipped count falls by 1, the indexed count rises by 1, and the sum of the two is unchanged.
  > 2026-12-03 15:36+0100 LifecycleTest.test_a_recorded_session_that_gains_a_second_prompt_... passes: 1 skipped + 1 indexed becomes 2 indexed, record empty.
- [x] After the JSONL of a recorded session is deleted and the sweep runs, its record is gone: the skipped count falls by 1.
  > 2026-12-03 15:36+0100 LifecycleTest.test_the_sweep_removes_the_record_of_a_session_whose_jsonl_is_gone passes (`Daemon.sweep` prunes `skipped.json` against the JSONL stems).
- [x] Running the same pass twice leaves the count unchanged (no session recorded twice).
  > 2026-12-03 15:36+0100 CountTest.test_running_the_same_pass_twice_records_no_session_twice passes (set semantics, 6 sorted unique ids).
- [x] A pass killed inside its second group (group size of 2, killed before the meta writes) leaves a readable skip file holding the skips of the first group only.
  > 2026-12-03 15:36+0100 KillTest.test_a_pass_killed_in_its_second_group_... passes: `GROUP`=2, crash seam `before-meta`, file holds the first group's 2 skips only.
- [x] An indexed session whose JSONL is rewritten to fewer than 2 typed prompts and re-indexed stays counted as indexed and is not recorded as skipped.
  > 2026-12-03 15:36+0100 LifecycleTest.test_an_indexed_session_rewritten_to_one_prompt_stays_indexed_and_is_not_recorded passes (`record_skips` checks `meta.json`).
- [x] A skipped session processed before the record existed (no entry) is recorded by `index` over its period; the sweep alone does not record a session older than setup.
  > 2026-12-03 15:36+0100 LifecycleTest.test_a_session_skipped_before_the_record_existed_is_recorded_by_index_and_not_by_the_sweep passes.
- [x] With 1,200 recorded skips `status` prints `1,200 noninformative skipped`.
  > 2026-12-03 15:36+0100 CountTest.test_1200_recorded_skips_print_with_a_thousands_separator passes (`format(n, ',')`).
- [x] Absence check: a session skipped for a deleted JSONL has no entry in the skip file.
  > 2026-12-03 15:36+0100 The vanished-JSONL test asserts `ghost` is absent from the text of `skipped.json`.
- [x] Absence check: no session id appears both in the skip file and as a `meta.json` under `sessions/`.
  > 2026-12-03 15:36+0100 LifecycleTest.test_no_session_is_both_recorded_and_indexed passes: intersection empty, 4 indexed + 5 recorded = 9 sessions.
- [x] The existing status tests of the daemon and of setup pass with their expectations updated only for the parentheses.
  > 2026-12-03 15:36+0100 tests/test_vector_daemon.py and tests/test_setup_e2e.py pass with no edits: their fixtures have no skips, so no parentheses appear.
- [x] Documentation: the design, the spec and the README show the `noninformative skipped` status line, and the design's section 2 Skipped line names the count in `status`.
  > 2026-12-03 15:36+0100 `rg -c 'noninformative skipped'` finds the line in design (2 hits), spec (1) and README (1); design section 2 Skipped line names the count in `status`.
- [x] A skipped session whose JSONL keeps its modification time and size is not parsed again by a later `index` pass or setup rerun; one whose JSONL grew is parsed again; a record of the older form is parsed once more and stored with a stamp.
  > 2026-12-03 ReparseTest in tests/test_skipped_sessions.py passes.


> Acceptance criteria gate: passed 2026-12-03 15:40+0100
> Agentic self-review gate: passed 2026-12-03 15:40+0100
> Visual design gate: no-ui 2026-12-03 15:40+0100
