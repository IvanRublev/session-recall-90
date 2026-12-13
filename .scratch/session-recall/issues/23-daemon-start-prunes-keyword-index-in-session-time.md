# 23: Daemon start prunes the keyword index in time that grows with sessions, not messages

**What to build:** Daemon start finds the stale sessions of the keyword index without reading every message document. Today the start runs an all-documents search and fetches every document to collect the session ids the index holds, so the cost follows the number of messages. The daemon accepts no request until its start-up recovery returns, and it exits when idle, so every cold start pays that scan even when nothing is stale. After this ticket the start reads one small list of session ids and the cost follows the number of sessions. The user outcome: the first search after a long idle no longer waits on fetching every message document of a five-year archive.

- Record the session ids the keyword index holds in a small file in the data directory, `keyword-sids.json` (a JSON list of session id strings; the design names it), kept in step with the index by every write that adds sessions to it or deletes them. A write that would not change the list (every id already listed, a deleted id not listed) does not rewrite the file, so a Stop hook on a known session costs no file write.
- Write order keeps the file a superset of the index after any crash: a session id is added to the file before the commit that makes its documents visible, and removed after the commit that deletes its documents. A superset costs one deletion that matches nothing; a subset would hide a stale session forever, so the file never lacks a session the index holds.
- A write to the file is atomic (a stop or a kill leaves the old file or the new one) and happens under the daemon's writing lock that every index write already holds. The start-up prune runs before the daemon listens, so it has no concurrent writer.
- Crash tests kill the pass at two points: after the file write and before the commit of an addition, and after the commit of a deletion and before the file write that removes the id.
- The file is never created from a partial list: a writer that finds the file absent or unreadable while the index holds documents leaves it absent, and the start-up prune rebuilds it by the scan. A writer creates the file only when the index has no documents yet (a new install or an empty index). Without this, the first Stop hook after the upgrade would write a file that lacks the old sessions, and the sessions missing from it could never be pruned.
- The start-up prune takes the held ids from the file. When the file is absent, unreadable or not a list of strings it falls back to the full scan once, writes the file from the result, and carries on, so a lost or corrupt file heals itself. A keyword index that does not exist yet returns at once.
- When no held id is outside the wanted ids, the prune opens no writer and commits nothing. The wanted ids may include sessions not indexed yet; that is not stale.
- Sessions indexed before this ticket have no entry: the first prune after the upgrade finds no file, scans once, and writes it. The upgrade needs no setup rerun.
- The full scan stays only as the repair path, with a one-line shortcut note naming the limit (cost grows with documents) and when it matters (a missing file on a large index).

**How to build:**

- Documentation: design section 3 (Keyword index) and section 8 (Storage) already name the file and the write order; add `keyword-sids.json` to the data-folder listing in section 8.

**Blocked by:** None

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] After a daemon start on an index of 1,000 sessions with no stale session, the prune has not run the all-documents search and has not fetched any document (asserted by making the search and the document fetch fail).
  > 2026-12-04 13:58+0100 KeepOnlyTest.test_a_start_with_no_stale_session_scans_no_document: 1,000 sessions, `_scan` patched to raise, passes
- [x] A session removed from the wanted ids has its documents deleted at the next prune, and the file no longer lists it.
  > 2026-12-04 13:58+0100 KeepOnlyTest.test_a_removed_session_loses_its_documents_and_its_entry passes
- [x] A session that is wanted but not yet indexed does not trigger a writer or a commit.
  > 2026-12-04 13:58+0100 KeepOnlyTest.test_a_wanted_session_not_indexed_yet_opens_no_writer_and_commits_nothing: `Index.writer` patched to raise, passes
- [x] With the file deleted, the prune still deletes the stale sessions (one full scan), rewrites the file, and a second call does no scan.
  > 2026-12-04 13:58+0100 KeepOnlyTest.test_a_missing_file_costs_one_scan_and_is_rebuilt: scan count 1 after two calls
- [x] With the file holding garbage, the result equals the result of the missing-file case.
  > 2026-12-04 13:58+0100 KeepOnlyTest.test_a_garbage_file_gives_the_result_of_a_missing_file: three garbage forms equal the missing case
- [x] A pass killed after the file write and before the commit of an addition leaves a file that lists a session the index lacks; the next prune completes without error and the index is unchanged.
  > 2026-12-04 13:58+0100 CrashTest.test_a_kill_after_the_file_write_and_before_the_commit_leaves_an_extra_id: subprocess exit 9, file lists s2, next keep_only clean
- [x] A pass killed after the commit of a deletion and before the file write leaves the file listing the deleted session; the next prune completes without error and drops it from the file.
  > 2026-12-04 13:58+0100 CrashTest (keep_only and delete_session variants) at `commit-before-sids`: file keeps deleted id, next keep_only drops it
- [x] After indexing a new session the file lists it; after deleting a session the file does not.
  > 2026-12-04 13:58+0100 ListTest.test_the_file_lists_a_replaced_session_and_drops_a_deleted_one passes
- [x] With the file absent and an index that holds documents, indexing a new session leaves the file absent; the next prune scans once and writes a file that lists the old sessions and the new one.
  > 2026-12-04 13:58+0100 ListTest.test_a_missing_file_stays_missing_while_the_index_holds_documents: keep_only then lists old and new
- [x] Indexing a session already listed, and deleting a session not listed, do not write the file (asserted by counting writes).
  > 2026-12-04 13:58+0100 ListTest.test_a_write_that_changes_nothing_does_not_write_the_file: `_write_sids` not called
- [x] Every session id found by the full scan of an index built by the old code ends up in the file after the first prune (upgrade path).
  > 2026-12-04 13:58+0100 KeepOnlyTest.test_an_index_built_before_the_file_existed_lists_every_session_after_one_start passes
- [x] Search, indexing and `status` results on a fixture set are unchanged by the file.
  > 2026-12-04 13:59+0100 Search, indexing and status fixtures (test_keyword_search.py, test_mirror_index.py, test_daemon.py) run with the file now written on every index write and pass unchanged; full `tests/run_tests.py` green (test_summaries.py timing test flaked once under load, green on two reruns)
- [x] Absence check: the all-documents search runs only in the repair path, not on the normal start-up prune.
  > 2026-12-04 13:58+0100 `rg -n all_query keyword.py` finds it only in `_scan`; KeepOnlyTest.test_the_normal_path_has_no_all_documents_query passes
  > 2026-12-04 13:58+0100 `rg '1M messages' keyword.py` finds nothing; same test asserts it

> Acceptance criteria gate: passed 2026-12-04 13:59+0100
> Agentic self-review gate: passed 2026-12-04 13:59+0100
> Visual design gate: no-ui 2026-12-04 13:59+0100
