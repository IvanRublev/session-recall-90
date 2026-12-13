# 07: Haiku runner and summaries

**What to build:** Haiku writes node and session summaries through the user's subscription login, at minimal token overhead, and never pollutes the corpus or triggers the plugin (design section 3.1). Sessions with a typed prompt after setup are summarized once they rest after a turn; there is no summary backfill of history. Failures pause the work, retry it or mark the session failed, visibly, instead of stopping it silently.

**Blocked by:** 06 (Vectors on the go)

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] Every Haiku call runs a non-persistent, tools-free `claude -p` on the Haiku model at medium effort, in safe mode so it loads no plugin or hook, with the task as system prompt and an answer schema, takes the input on stdin and reads the structured answer from the JSON output. Inherited Claude Code session variables (`CLAUDECODE`, `CLAUDE_CODE_SESSION_ID`) are removed from the child environment. The fake `claude` records the flags and stdin.
  > 2026-12-02 05:58+0100 tests/test_summaries.py RunnerTest asserts the exact flags, stdin JSON and an empty CLAUDECODE/CLAUDE_CODE_SESSION_ID env in the fake claude's record; plugin/src/session_recall/core/haiku/ `run`.
- [x] Failure kinds are handled. A rate or usage limit pauses until the reset time in the error. An expired login or a missing CLI pauses all Haiku work and shows in status and a one-line SessionStart notice. While Haiku work is paused by a rate or usage limit, searches wait for the reset too; an expired login or a missing CLI makes them skip the Haiku stage instead (tickets 08 and 12). A call times out after `haiku_timeout_s` (default 120); a timeout kills the call and retries once, and a timed-out retry marks the session failed in status, as malformed output does. Malformed output or unknown node ids retry once, then mark the session failed in status. The fake `claude` can also simulate an expired login, a call that hangs past the timeout, malformed output and unknown node ids, and a test runs with no `claude` on `PATH`.
  > 2026-12-02 05:58+0100 FailureTest covers usage limit pause to the reset, expired login and missing CLI (status + one-line SessionStart notice), hang killed at haiku_timeout_s then retried once, malformed and unknown/missing node ids retried once then `summary failed`; `haiku.waiting()` is the pause check for tickets 08 and 12.
- [x] A session's closed nodes are summarized once 3 minutes (a config value) have passed since its last turn ended (its last Stop) with no new typed prompt. A node is closed once the next prompt has started; the last node closes with that wait. A turn still running and a new prompt alone start no summary call. Only sessions with a typed prompt after setup are summarized here; an old keyword-only session gets no summary until a recall result points into it (ticket 09).
  > 2026-12-02 05:58+0100 WaitTest: no call before summary_wait_minutes after the last Stop, a new prompt after the Stop starts none until the next Stop, a pre-setup session gets none; daemon.py `summarize_due`/`summarize`.
- [x] One call per session covers its unsummarized closed nodes, split into several calls by node when its input passes `summary_split_tokens` (default 100000); a test lowers the value and sees a session summarized in several calls. It returns a summary per node and a one-paragraph session summary, rewritten with the earlier session summary as input, validated against the answer schema and the tree's node ids. The summaries go into the tree, then the session is marked `summarized`.
  > 2026-12-02 05:58+0100 SplitTest lowers summary_split_tokens and sees three chained calls; RunnerTest/WaitTest check tree.json summaries, session_summary rewrite from the earlier one and meta `summarized`; summaries.py `summarize`, daemon.py `store_summaries`.

> Acceptance criteria gate: passed 2026-12-02 06:01+0100
> Agentic self-review gate: passed 2026-12-02 06:01+0100
> Visual design gate: no-ui 2026-12-02 06:01+0100
