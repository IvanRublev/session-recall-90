# 13: Interactive delivery

**What to build:** The pending result from ticket 12 reaches Claude in the same turn: at its next tool call, or when it finishes a text-only answer through Stop `additionalContext`. Only if both miss does it come with the next prompt (design section 5, step 9).

**Blocked by:** 12 (Interactive recall trigger)

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] PreToolUse checks for the pending file without starting Python when there is none. It claims the file atomically by moving it into `delivered/<session_id>-<n>.json`, injects it as `additionalContext` and leaves it there for the daemon. `<n>` is unique per claim, so a claim never replaces a delivered file the daemon has not logged yet. Two PreToolUse hooks running at once deliver it exactly once.
  > 2026-12-02 07:44+0100 plugin/scripts/hook.sh gates on `test -f pending/<sid>.json` before any Python; hook.py `claim` renames into `delivered/<sid>-<ns>.<pid>.json` (unique per claim, rename atomic); tests PreToolUseTest incl. six concurrent hooks deliver once.
- [x] A PreToolUse input that carries `agent_id` (a subagent's tool call) never claims the pending file, so interactive results reach only the main conversation. No SubagentStop hook is registered, so a finishing subagent leaves the pending file in place.
  > 2026-12-02 07:44+0100 hook.py skips claim when payload has `agent_id`; hooks.json registers no SubagentStop (test_no_subagent_stop_hook_is_registered, test_a_subagent_tool_call_leaves_the_result_pending).
- [x] The sync Stop hook checks `pending/<session_id>.running` and the pending file and exits 0 at once when neither exists or when `stop_hook_active` is true. Otherwise it polls until the result appears, `.running` disappears with no result (then it exits 0 at once), or 15 s pass (hook `timeout` 20). Only when the result holds a `yes` node does it claim it the same way and return one line naming the delivered file as `{"hookSpecificOutput": {"hookEventName": "Stop", "additionalContext": ...}}`, so Claude answers again in the same turn. A `maybe`-only result is not delivered by the Stop hook and stays pending for the next tool call or prompt. After a daemon killed mid-search is restarted, its leftover `.running` is gone (ticket 04) and the Stop hook exits 0 at once.
  > 2026-12-02 07:44+0100 hook.sh exits 0 when neither file exists or `stop_hook_active` true; `wait_for_result` polls (STOP_WAIT=15), ends when `.running` gone; only `yes` results claimed and returned as Stop additionalContext; StopHookTest and EndToEndTest.
- [x] If neither hook took the result, the next UserPromptSubmit, also on a subagent hand-back, claims it the same way and injects it before checking its gates, labelled `for your previous question: "<question>"` in the header. A result more than one typed prompt old is dropped; a subagent hand-back does not count as a prompt.
  > 2026-12-02 07:44+0100 hook.py user-prompt-submit claims before gates and relabels header `for your previous question:`; daemon.recall drops a leftover pending file when a new search starts; PromptTest.
- [x] The delivery JSON of PreToolUse, Stop and UserPromptSubmit carries `"suppressOutput": true`, so a delivery does not print the result block in the terminal. The Stop hook injects one line naming the delivered file, and Claude reads the result from that file.
  > 2026-12-02 16:40+0100 an interactive tmux run (Claude Code 2.1.311) showed PreToolUse and UserPromptSubmit text never reaching the terminal and Stop text always showing under `Stop hook feedback:`, so Stop carries one line and the flag stays; no automated test covers the flag field.
- [x] A file claimed by the Stop hook stays readable for 600 s before the daemon counts and deletes it, so Claude can open the file the Stop hook named.
  > 2026-12-02 17:35+0100 tests/test_usage.py covers the 600 s settle time for `stop` deliveries.

> Acceptance criteria gate: passed 2026-12-02 07:45+0100
> Agentic self-review gate: passed 2026-12-02 07:45+0100
> Visual design gate: no-ui 2026-12-02 07:45+0100
