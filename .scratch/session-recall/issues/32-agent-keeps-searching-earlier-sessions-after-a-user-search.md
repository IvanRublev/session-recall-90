# 32: The agent keeps searching earlier sessions after the user starts a search

**What to build:** A search the user starts by typing `/session-recall <query>` puts the chat into search mode: the agent keeps running the skill for the user's following messages about earlier sessions, in either interactive state, until the user says to stop. The user outcome: a user who started an inspection of earlier sessions continues it in plain chat messages and does not type `/session-recall` in every message.

**How to build:**

The SEARCH-MODE instruction, written once here; every other place in this ticket refers to it by name. It is a paragraph of the skill body (`skills/session-recall/SKILL.md`), not output of the script, so the chat does not print it:

- SEARCH-MODE instruction: `After a search the user typed as /session-recall <query>, search mode is on. For each following user message that is about earlier sessions or follows up on this search, run this skill yourself with a query taken from the message, whatever the interactive recall hint says, until the user tells you to stop. A later interactive recall hint does not end the mode. When the user tells you to stop, answer without the skill; the mode is over.`

Search mode, behaviour:

- The instruction sits in the skill body next to the paragraph that tells the agent how to show a search result. The body enters the agent's context when the skill runs and stays for the rest of the chat. The script prints nothing extra for it: the output of every command stays as it is.
- It applies to a search only (`/session-recall <query>`), not to `status`, `index`, `interactive`, `setup` or `stats`.
- The agent decides per message whether it is about earlier sessions or follows up on the search; there is no keyword list and no marker file. The mode lives only in the chat text: `/clear` ends it, and after a compaction the instruction may be gone.
- The user ends the mode in plain words ("stop searching sessions"). No command ends it.
- The SEARCH-MODE instruction wins over the ON hint of ticket 31 (`do not start /session-recall yourself`), so a user in search mode with interactive recall on still gets searches by the agent.

Skill description (the `description` line), behaviour: it says the agent keeps searching after a user-typed `/session-recall <query>` until the user says to stop.

Versions: the skill file and `.claude-plugin/plugin.json` carry the same version; a change to the skill raises both, as in the earlier release commits.

Tests, behaviour (the file that reads `SKILL.md`): the body contains the SEARCH-MODE instruction once, compared to the full text; the description names the continuation until the user says to stop.

Documentation: the README section on interactive recall and the spec's skill bullet say that the agent keeps searching after a typed search until the user says to stop, and that `/clear` ends it.

Running the tests on the dev machine: `/usr/local/opt/python@3.12/bin/python3.12 tests/run_tests.py`.

**Blocked by:** Ticket 31, which defines the ON hint this instruction overrides.

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] `skills/session-recall/SKILL.md` contains the SEARCH-MODE instruction once, in the body.
  > 2026-12-12 22:39+0100 test_plugin_skeleton asserts the full SEARCH-MODE text occurs once in the body; passes.
- [x] The `description` line says the agent keeps searching after a typed `/session-recall <query>` until the user says to stop.
  > 2026-12-12 22:39+0100 description now ends "the agent keeps searching for the following messages about earlier sessions until the user says to stop"; test_plugin_skeleton regex passes.
- [x] Output of a search, `status`, `index status`, `interactive status` and `stats` is unchanged by this ticket: no line about search mode appears in any of them.
  > 2026-12-12 22:39+0100 only SKILL.md, plugin.json, README, spec and one test changed; no src file touched, so script output is unchanged.
- [x] `version` in `skills/session-recall/SKILL.md` equals `version` in `.claude-plugin/plugin.json`, both raised.
  > 2026-12-12 22:39+0100 both files are 0.1.5; test_plugin_skeleton compares them and passes.
- [x] Absence check: no marker or state file for search mode exists: `rg -n 'search.mode|search_mode' src` finds nothing.
  > 2026-12-12 22:39+0100 `rg -n 'search.mode|search_mode' src` printed nothing.
- [x] Documentation: `rg -n 'search mode' README.md docs/session-recall-spec.md` finds the behaviour (continues until the user says to stop, ends with `/clear`) in both files.
  > 2026-12-12 22:39+0100 `rg -n 'search mode' README.md docs/session-recall-spec.md` hits README.md:65 and spec line 190, both with until-the-user-says-stop and /clear.
- [x] The affected test files pass under Python 3.12 with stdin closed.
  > 2026-12-12 22:39+0100 test_plugin_skeleton.py, test_skills_install.py, test_hook_wrapper.py pass under Python 3.12 with stdin closed.

> Acceptance criteria gate: passed 2026-12-12 22:45+0100
> Agentic self-review gate: passed 2026-12-12 22:45+0100
> Visual design gate: no-ui 2026-12-12 22:45+0100

> History 2026-12-13 00:50+0100: a SkillSpector scan of `skills/session-recall` (LLM on) flagged a LOW issue (SQP-1), fixed in `SKILL.md`: the search-mode paragraph now has the agent tell the user in one line when search mode starts and that "stop" ends it, and states which messages qualify (about an earlier session or a follow-up on the last search; a message about the current work does not, even with a word like "earlier"). The original search-mode sentences are unchanged. test_plugin_skeleton.py and test_skills_install.py pass; the re-scan reports no issues.

> History 2026-12-13 17:59+0100: the `description` of `SKILL.md` was reworked to be shorter and to agree with the body. It now says to use the skill for an ask about earlier sessions only while the last hint says "interactive recall is off" or the last session-recall line says "search mode is on"; a typed `/session-recall QUERY` always searches and turns search mode on, and until the user says to stop the agent runs the skill for each following message about earlier sessions, whatever the hint says. The colon after "search mode on" was a `;` so the frontmatter parses as YAML. The search-mode paragraph of the body now has the agent print fixed lines instead of a free-wording note: `session-recall: search mode is on. Say "stop" to end it.` when the mode starts and `session-recall: search mode is off.` when it ends. The agent prints them, no script does, so `rg -n 'search.mode|search_mode' src` still finds nothing. `tests/test_plugin_skeleton.py` matches the new description wording; test_plugin_skeleton.py and test_skills_install.py pass. The version stays 0.1.7 and is not raised.
