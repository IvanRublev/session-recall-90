# 21: Vector search reads memory-mapped segments, so the vectors take at most about 100 MB of RAM

**What to build:** The daemon stops holding every vector in one array. A search reads the vector segments as memory-mapped files, one segment at a time, so the pages load on demand and the operating system can evict them, and the resident vector data of a search stays at one segment, about 100 MB, however large the index grows. The user outcome: the daemon stays small on a machine with a long history, and search results are the same as before.

- Segment size: `segment_rows` in `config.json`, default 32768 (32,768 rows × 768 float32 values = about 100 MB). Appending a batch of more than `segment_rows` rows writes several segments of at most that size.
- Search: the best chunk cosine per session, and the message scores of one session, are computed segment by segment. Each segment is opened as a memory-mapped file, scored (in slices of `segment_rows` for a segment from an older version that has more rows), merged into the running result, and released before the next segment opens and before the search returns. The message scores read only the rows of their session. The result equals the result of one stacked matrix.
- No stacked matrix of every segment and no cache of loaded segments exists. The ids of a segment load with the segment and drop with it.
- Compaction still deletes segments left empty by pruning. A segment is small when it has fewer than `segment_rows` rows. `max_segments` (64) counts the small segments only, and when more than `max_segments` are small, compaction reads all small segments in number order and writes them again as full segments of exactly `segment_rows` rows plus one last segment with the remainder, then deletes the small segments it read. Full segments are never read or rewritten, so the total number of segments grows with the index; only the number of small ones is bounded. Repacking, not pairwise merging, because 65 segments of 20,000 rows have no two neighbours that fit together in `segment_rows` rows. The new segments are written before the old ones are deleted, and compaction holds one output segment (about 100 MB) in memory at a time.
- Windows: no map of a segment is open outside a search, so replacing a segment file during compaction, pruning, hand-off or row removal never meets a mapped file.
- Pruning, hand-off and row removal read one segment at a time; a segment is at most about 100 MB, so none of them holds more than one.

**How to build:**

- Documentation: design section 8 (Storage: the `segment_rows` line, the compaction sentence and the "Vector search memory" paragraph) and the numpy row of the dependency table; the spec's story 65 and the Vector store entry; README, in the feature list (next to "Hybrid search"), one line: vector search reads memory-mapped files and uses at most about 100 MB of RAM.

**Blocked by:** 06 (Vectors on the go)

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] The ranking is unchanged: for a store of several segments, the session scores and the message scores equal those of a reference that stacks the segments and multiplies once (test with 5 segments of different sizes, with the same session in several segments), and the ticket 06 and ticket 10 tests pass unchanged.
  > 2026-12-03 01:37+0100 tests/test_vector_store.py MemoryMappedSearchTest.test_scores_and_message_scores_equal_the_stacked_matrix_over_segments_of_different_sizes (5 segments, shared sessions) passes; test_vector_store, test_fork_hand_off, test_explicit_scope, test_vector_daemon pass unchanged.
- [x] No search stacks the segments: a test that makes stacking fail while both searches run passes, and the cache of loaded segments no longer exists.
  > 2026-12-03 01:37+0100 test_no_search_stacks_the_segments patches numpy.concatenate to raise and passes; `rg -n '_loaded|def _all' plugin/src/session_recall/` finds nothing.
- [x] No search holds more than one segment: a test that records each segment map shows that the previous segment's map has no remaining reference when the next one is opened, and none remains when the search returns.
  > 2026-12-03 01:37+0100 test_no_search_holds_more_than_one_segment records weakrefs of every mmap_mode="r" load: none alive at the next load or after return.
- [x] A segment of 100,000 rows (written as an older version would) is scored in slices of `segment_rows` rows: the largest array a search creates from it has at most `segment_rows` rows, and the result equals the stacked reference.
  > 2026-12-03 01:37+0100 test_an_older_oversized_segment_is_scored_in_slices_of_segment_rows (scaled: 3,500 rows, segment_rows=1,000) sees slices of at most 1,000 rows and equal results.
- [x] Appending 70,000 rows writes 3 segments of at most 32,768 rows each, and message lookup and search see all 70,000 rows.
  > 2026-12-03 01:37+0100 test_an_append_of_more_than_segment_rows_is_written_as_several_segments (scaled: 250 rows, segment_rows=100 -> 100/100/50); lines_of, has_rows, message_scores see every row.
- [x] Compaction with 70 segments of 1,000 rows (all small, more than `max_segments`) leaves 3 segments, 2 of 32,768 rows and 1 of 4,464, with every row kept, in the same order.
  > 2026-12-03 01:37+0100 test_compaction_repacks_many_small_segments_into_full_ones_and_a_remainder_in_order (scaled 70 x 1 row, segment_rows=32 -> 32/32/6), row order kept.
- [x] Compaction with 65 segments of 20,000 rows leaves 40 segments (39 of 32,768 rows and 1 of 22,048) with every row kept; with 64 small segments it does nothing; empty segments are deleted as before.
  > 2026-12-03 01:37+0100 test_compaction_leaves_exactly_64_small_segments_alone_and_repacks_65 (scaled 65 x 39 rows, segment_rows=64 -> 39 x 64 + 39); test_compaction_deletes_empty_segments... covers empty segments.
- [x] Compaction with 100 full segments and 10 small ones leaves the 100 full files untouched (same names and modification times), reads and rewrites nothing, and does not raise; with 100 full and 65 small segments it repacks only the small ones.
  > 2026-12-03 01:37+0100 test_compaction_deletes_empty_segments_and_never_touches_full_ones: 100 full files keep names and mtimes, no vectors file is loaded with 10 small, 65 small repack only the small ones.
- [x] `segment_rows` set in `config.json` is used by appending and compaction; the default is 32768.
  > 2026-12-03 01:37+0100 config.py DEFAULTS has segment_rows 32768; test_segment_rows_defaults_to_32768 and the tests that set segment_rows in config.json (append and compact) pass.
- [x] On Windows (the cross-platform smoke test), compaction and pruning run right after a search without a `PermissionError`.
  > 2026-12-03 01:37+0100 No map outlives a search (_cosines returns arrays only); test_compact_and_prune_run_right_after_a_search passes and tests/smoke_ci.py phase_search runs compact and prune right after the search.
- [x] Documentation: the design's storage section names `segment_rows`, the compaction rule and the "Vector search memory" paragraph, and the README and the spec state that vector search reads memory-mapped files.
  > 2026-12-03 01:37+0100 `rg segment_rows docs/session-recall-design.md` finds lines 330, 341, 343; `rg memory-mapped` finds README.md:126 and spec lines 121 and 154.

> Acceptance criteria gate: passed 2026-12-03 01:38+0100
> Agentic self-review gate: passed 2026-12-03 01:38+0100
> Visual design gate: no-ui 2026-12-03 01:38+0100
