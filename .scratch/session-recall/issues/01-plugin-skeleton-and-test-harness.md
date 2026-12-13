# 01: Plugin skeleton and test harness

**What to build:** The repo becomes an installable Claude Code plugin with a stub `/session-recall` skill and its hooks wired in: SessionStart, UserPromptSubmit, PreToolUse, and Stop with an async and a sync entry. Every hook never blocks Claude, and it stays silent in headless runs and, except SessionStart, before setup has run. A black-box test harness runs the entry points against an isolated fixture corpus, so every later ticket can test through the one seam.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] The plugin manifest names the skill and the hooks, and an offline test finds the skill and every hook registered: SessionStart, UserPromptSubmit, PreToolUse and Stop (async and sync entries); no SubagentStart or SubagentStop hook is registered. Before setup, SessionStart adds the notice `session-recall: not set up yet. Run /session-recall setup (downloads a 547 MB model from Hugging Face and indexes your past sessions by keyword).` and the stub skill prints the same line.
  > 2026-12-02 03:45+0100 tests/test_plugin_skeleton.py ManifestTest + SetupGateTest parse plugin.json and plugin/hooks/hooks.json (4 events, Stop async+sync, no Subagent hooks); notice tested for SessionStart and plugin/scripts/skill.sh.
- [x] Every hook produces no output and exits 0 in a headless run (the entrypoint starts with `sdk-`), and every hook except SessionStart does the same before setup has finished.
  > 2026-12-02 03:45+0100 HeadlessTest runs every hook with `sdk-cli` before and after setup; SetupGateTest.test_before_setup_other_hooks_are_silent covers the pre-setup gate.
- [x] Every hook always exits 0, also when the plugin's Python is missing, crashes or its output cannot be written. The plugin's Python runs isolated from the user's environment and site packages. Diagnostics go to the plugin log, not to stderr. With the venv deleted after setup has finished, every hook exits 0 with no output.
  > 2026-12-02 03:45+0100 WrapperTest: `-E -s` asserted via a stub venv python; deleted venv, crashing python (log in plugin.log) and a closed stdout pipe all exit 0 silently.
- [x] The hook command finds `bash` on `PATH` or in the usual install locations and exits 0 if there is none. When the plugin folder of the running version has been removed by an update and two sibling folders named `<major>.<minor>.<patch>` are present, it runs the highest version.
  > 2026-12-02 03:45+0100 BashAndRootTest: `bash` on PATH tried first, fallback to /bin/bash with PATH stripped, removed root uses highest sibling (1.10.0 over 1.2.3, `latest` ignored). Not tested: no bash at all.
- [x] The test harness runs a hook or skill command with hook JSON on stdin and checks stdout and the exit code, inside an isolated environment: a fixture projects folder in place of `~/.claude/projects`, a temp data folder in place of `~/.claude/session-recall-90/`, and a temp user settings file. `SESSION_RECALL_DATA=<dir>` replaces `~/.claude/session-recall-90/` everywhere in the plugin; real users never set it.
  > 2026-12-02 03:45+0100 tests/harness.py Env: CLAUDE_CONFIG_DIR projects + settings.json, SESSION_RECALL_DATA temp folder, run_hook/run_skill with stdin JSON; plugin/scripts/common.sh and paths.py read SESSION_RECALL_DATA, default-folder test included.
- [x] Both installs keep their data in `~/.claude/session-recall-90/`. Setup counts as finished once the data folder holds the finish record that setup writes (ticket 05). The harness can prepare a temp data folder that counts as set up: a venv built from the plugin's requirements file and the finish record, so tests of the tickets before 05 run past the setup gate without the model download.
  > 2026-12-02 03:45+0100 plugin/scripts/common.sh set_up() checks data/setup.json; Env.mark_set_up() builds a venv and writes it; install_requirements=True ran pip on plugin/requirements.txt (fastembed 0.7.4, tantivy 0.25.1) and imported both on Python 3.9.6.
- [x] The harness puts a fake `claude` first on `PATH` that returns canned Haiku JSON per task (summaries and the search messages), records its arguments and stdin, and can simulate a usage-limit error carrying a reset time.
  > 2026-12-02 03:45+0100 tests/fake_claude.py + FakeClaudeTest: first on PATH, records args/stdin, canned structured_output for json and stream-json (one result per stdin line), usage-limit error with epoch reset time.
- [x] With `SESSION_RECALL_TEST_NO_BIRTHTIME=1` in the environment, the plugin reports a JSONL's birth time as unavailable, as on a filesystem without it.
  > 2026-12-02 03:45+0100 plugin/src/session_recall/core/birthtime.py is the only reader of SESSION_RECALL_TEST_NO_BIRTHTIME; DataFolderAndBirthtimeTest asserts None with it set.
- [x] A question containing `?`, `#`, quotes or parentheses reaches the search as plain text, so the agent runs the skill command once, as written. `setup` keeps its own form and runs in the background.
  > 2026-12-02 20:00+0100 test_explicit_search.ProcessTest.test_a_dash_reads_the_question_from_stdin_so_shell_characters_in_it_stay_text passes.

> Acceptance criteria gate: passed 2026-12-02 03:46+0100
> Agentic self-review gate: passed 2026-12-02 03:46+0100
> Visual design gate: no-ui 2026-12-02 03:46+0100
