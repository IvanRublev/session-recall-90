# 31: The agent knows the interactive recall state and searches earlier sessions on its own when it is off

**What to build:** The agent learns whether interactive recall is on or off when a session starts and again each time the user switches it. When the user asks in the chat about an earlier session (what was discussed, decided, tried or changed) and interactive recall is off, the agent starts `/session-recall` by itself with the question as the query. When it is on, the agent does not, because the matching sessions already arrive in the chat. The user outcome: a user with interactive recall off gets past-session answers without typing the slash command, and a user with it on gets no duplicate search.

- OFF hint: `session-recall: interactive recall is off. Earlier sessions do not arrive in the chat; when the user asks about an earlier session, run /session-recall <query>.`
- ON hint: `session-recall: interactive recall is on. Earlier sessions arrive in the chat by themselves; when the user asks about an earlier session, answer from them and do not start /session-recall yourself. When the user types /session-recall, run it.`
- Where each hint prints: at session start the hook prints the OFF or the ON hint, one line, by the state; `/session-recall interactive off` prints the OFF hint, then `Turn it on with /session-recall interactive on.`; `/session-recall interactive on` prints the ON hint; `/session-recall interactive status` (or `interactive` alone) prints the hint of the current state. The `off` output no longer carries its old sentence `/session-recall <query> still searches earlier sessions.`.
- The session-start line prints in every state after setup has finished: with indexing off, and before any daemon runs. Before setup finishes only the setup notice prints, and no hint. The hint itself starts no daemon, and with indexing off no daemon starts at all. It prints once per session start, including after `resume` and `clear`.
- A switch in one session does not reach the agents of other open sessions; their start line stays until their next switch or restart.
- The skill description names the user intent that calls the skill: questions about what was discussed, decided, tried or changed in an earlier session or conversation, with two or three quoted phrasings (for example "did we already…", "last week we…", "find the session where…"). It says the agent starts the skill by itself only while the last hint it saw is the OFF hint, and that after the ON hint earlier sessions arrive in the chat by themselves. It keeps the slash command: a query the user types as `/session-recall <query>` searches in both states. It says that the skill indexes the transcripts under `~/.claude/projects/`, keeps the index in `~/.claude/session-recall-90` and sends session summaries and typed prompts to Claude Haiku.
- The skill body has no state check step: the agent works from the last hint it saw.

**How to build:**

- Documentation: the README section on interactive recall (its `off` and `on` sample outputs too), the design's Interactive switch bullet (section 8) and the spec's skill bullet and hook list (the SessionStart bullet, and the indexing-off rule) say that the agent gets the state at session start and at each switch, and searches by itself only while interactive recall is off.

**Blocked by:** None

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] Session start with `interactive.off` present prints the OFF hint as a line of its own; the hint line is compared, not the whole output (the paused-Haiku notice may follow as its own line).
  > 2026-12-12 22:23+0100 tests/test_hook_wrapper.py SessionStartHintTest asserts OFF_HINT line; passes
- [x] Session start without the marker prints the ON hint as a line of its own; the hint line is compared, not the whole output (the paused-Haiku notice may follow as its own line).
  > 2026-12-12 22:23+0100 same test class asserts ON_HINT line; passes
- [x] Before setup has finished, session start prints the setup notice and no hint.
  > 2026-12-12 22:23+0100 test_before_setup_only_the_notice_prints passes (output == [NOTICE])
- [x] The hint prints with `index.off` present, and no daemon process starts from it.
  > 2026-12-12 22:23+0100 hook.sh lets session-start through index.off, hook.py returns before ensure(); test_with_indexing_off_the_hint_prints_and_no_daemon_starts passes (daemons() == [])
- [x] `interactive off` prints the OFF hint followed by `Turn it on with /session-recall interactive on.`; `interactive on` prints the ON hint; `interactive status` prints the hint of the current state.
  > 2026-12-12 22:23+0100 cli.interactive prints hints.OFF/ON/current(); tests/recall/test_interactive_switch.py CommandTest compares full text, passes
  > 2026-12-12 22:23+0100 both texts live only in plugin/src/session_recall/core/hints.py; hook.py and cli.py import it
- [x] The `description` line names the intent (a past session's discussion, decision, attempt or change) with at least one quoted phrasing.
  > 2026-12-12 22:23+0100 SKILL.md description names discussed/decided/tried/changed with quoted "did we already…"; tests/test_plugin_skeleton.py asserts it
- [x] The `description` line says the agent starts the skill by itself only after the OFF hint, and that after the ON hint earlier sessions arrive in the chat.
  > 2026-12-12 22:23+0100 description says start only while the last hint says interactive recall is off, and that after the on hint sessions arrive by themselves
- [x] A user-typed `/session-recall <query>` still searches with interactive recall on and off.
  > 2026-12-12 22:23+0100 description keeps the slash command in both states; skill body and skill.sh search path unchanged (test_interactive_switch explicit search test passes)
- [ ] Manual check, once, in a fresh session with interactive recall off: asking "did we already decide the retention period?" makes the agent run the skill with no slash command typed.
- [ ] Manual check, once, in a fresh session that opened with the ON hint: the same question makes the agent answer from the injected sessions and run no search.
- [ ] Manual check, once: after `/session-recall interactive off` in a session that opened with the ON hint, the same question makes the agent run the skill.
- [x] `version` in `plugin/skills/session-recall/SKILL.md` equals `version` in `plugin/.claude-plugin/plugin.json`, both raised.
  > 2026-12-12 22:23+0100 both 0.1.4; test_plugin_skeleton asserts equality
- [x] Absence check: the skill description no longer ends at the slash command alone.
  > 2026-12-12 22:23+0100 rg finds nothing
- [x] Absence check: the skill body names `interactive status` only in the sentence that lists the commands, in no step that makes the agent run it before a search.
  > 2026-12-12 22:23+0100 one match, the command-list sentence; asserted in test_plugin_skeleton
- [x] Absence check: the old `off` sentence is gone from the plugin's output.
  > 2026-12-12 22:23+0100 rg over src finds nothing
- [x] Documentation: the README section on interactive recall (its sample outputs match the table), the design's Interactive switch bullet and the spec's skill bullet and hook list say that the agent gets the state at session start and at each switch, and searches by itself only while interactive recall is off.
  > 2026-12-12 22:23+0100 README section, design Interactive switch and Index switch bullets, spec SessionStart/hook-wrapper/skill bullets updated
- [x] The affected test files pass with stdin closed.
  > 2026-12-12 22:23+0100 run_tests.py (3.12, stdin </dev/null): hook_wrapper, plugin_skeleton, interactive_switch, index_switch, daemon, hook_delivery(_stop), cli_index, summaries_failures, setup_e2e_stop all OK
- [x] The skill description says the skill indexes the transcripts under `~/.claude/projects/`, keeps the index in `~/.claude/session-recall-90` and sends session summaries and typed prompts to Claude Haiku; a SkillSpector scan of the skill reports no issues.
  > 2026-12-13 00:50+0100 test_plugin_skeleton.py and test_skills_install.py pass; the LLM re-scan reports no issues.
- [x] The skill passes SkillEvaluator tier 1 (schema and quality): the description writes `/session-recall QUERY` with no XML tags, the metadata carries `author` and `tags`, and the body starts with the heading `# Session recall`. After setup the SessionStart hook prints the ON hint line.
  > 2026-12-13 01:27+0100 tier 1 passes 9 of 9 checks, quality 87.2 (B); tests/install/test_setup_e2e.py expects the ON hint line.

> Acceptance criteria gate: failed-manual 2026-12-12 22:24+0100
> Agentic self-review gate: passed 2026-12-12 22:24+0100
> Visual design gate: no-ui 2026-12-12 22:24+0100
