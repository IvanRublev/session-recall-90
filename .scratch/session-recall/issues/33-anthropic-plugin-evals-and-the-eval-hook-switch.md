# 33: Anthropic plugin evals run against the plugin, with hooks and indexing on in eval runs

**What to build:** A `claude plugin eval` suite in `evals/` that runs cases against a seeded temp home, and the eval switches the plugin needs so that interactive recall and the explicit skill can run inside an eval. The user outcome: the maintainer runs one command and sees how the plugin behaves in a real `claude -p` session with earlier sessions to find, with and without the plugin.

**How to build:**

Why switches are needed, findings:

- `claude plugin eval` (Claude Code 2.1.269 or newer) runs every case as a headless `claude -p` child, so `CLAUDE_CODE_ENTRYPOINT` is `sdk-cli`. `scripts/hook.sh` exits at once for `sdk-*` (ticket 18), so no hook ran in an eval and interactive recall could not fire.
- The plugin's own Haiku calls are `claude -p` calls too, and a hook that ran in them would start a search from inside a search. So the `sdk-*` exit stays, and only a variable that the eval case sets lifts it.
- A case's `env:` accepts keys named `EVAL_*` only, and the harness passes them to the child session and its hooks.
- Each eval run has a temporary home, so the stored Claude login and the proxy variables of `~/.claude/settings.json` are not visible to it. A run needs `CLAUDE_CODE_OAUTH_TOKEN` in the environment (`claude setup-token` makes one). Claude Code does not pass that variable to hooks, so the daemon a run's SessionStart hook starts gets the token as `EVAL_SESSION_RECALL_TOKEN`.
- A case's `scaffold_script` runs only with `--scaffold`, with `HOME` set to the run's temp home and a limit of 120 seconds. The venv builds in 32 to 43 seconds, the 547 MB model does not fit, so the suite is keyword only.
- The eval's generated Bash sandbox for the agent: it denies reading the symlink targets of a venv (an interpreter under Homebrew, asdf, pyenv, uv), refuses unix sockets and loopback TCP, and writes only to the run's `home/` and `tmp/` (on Linux everything under `/tmp`, `/var/tmp` and `/dev/shm` is read-only, the run's own folders included). `CLAUDE_CODE_MANAGED_SETTINGS_PATH` does not change that file.
- A typed `/session-recall` prompt is expanded inline and is not a `Skill` tool call.

The eval variables, behaviour (names and checks in `src/session_recall/core/headless.py`; `hook.sh` tests the hooks variable itself in shell):

- `EVAL_SESSION_RECALL_HOOKS` (`HOOKS_VARIABLE`, `hooks_allowed()`): set to any non-empty value, it makes a headless run behave like an interactive one for two decisions: `scripts/hook.sh` does not exit for `sdk-*`, and `index/mirror.py` `is_headless` returns false, so the indexer keeps the session. Unset, both behave as before.
- `EVAL_SESSION_RECALL_MAILBOX` (`MAILBOX_VARIABLE`, `mailbox_requested()`, read by `runtime/ipc.py` `mailbox()`): the daemon also reads requests from `~/session-recall-mailbox/`; a client writes `<id>.req`, the daemon appends reply lines to `<id>.rep`, the client polls every 100 ms, and `ready` marks a reading daemon. The explicit and search-mode cases set it in `env:`, because the eval Bash sandbox can reach no socket.
- `EVAL_SESSION_RECALL_TOKEN` (`TOKEN_VARIABLE`): `env()` in `src/session_recall/core/haiku/cli.py` hands it to each Haiku `claude -p` as `CLAUDE_CODE_OAUTH_TOKEN` and drops the `EVAL_` name. The agent's Bash does not see it.
- The Haiku runner removes `EVAL_SESSION_RECALL_HOOKS` and `EVAL_SESSION_RECALL_TOKEN` from the environment of every `claude -p` it starts (`env()`), next to `CLAUDECODE` and `CLAUDE_CODE_SESSION_ID`. The runner's calls stay headless and their hooks exit at once, also when the daemon itself inherited the variable. The runner passes `--no-session-persistence`, so those calls leave no transcript to index.
- Fake `claude` of the tests (`tests/_support/fake_claude.py`) records the hooks and token variables next to the two session variables, so a test sees them absent.

Search mode, behaviour (`src/session_recall/hook.py`):

- `typed()` starts no interactive search for a prompt that starts with `/session-recall` (also `/session-recall-90:session-recall`), nor while search mode is on. Before this, a `/session-recall <query>` prompt also started an interactive search, the sync Stop hook delivered its result, and the agent answered a second time.
- The hooks cannot ask the model for its state, so `search_mode_on()` reads the last 256 KB of the `transcript_path` file and takes the last `session-recall: search mode is on|off` line in the model's own text (assistant records only, so the skill text in a user record does not count).

The suite, behaviour:

- `evals/prepare.sh` builds the venv once per machine and OS (`evals/.cache/venv`, or `/evals-cache/venv` in the container) with the pinned `requirements.txt` (binary wheels only), with `--copies` so the interpreter is a real file in the temp home, and writes `venv/.ready` at its end. `EVAL_PYTHON` names an interpreter outside the home folder. `evals/.gitignore` ignores `.cache/` and `results/`.
- `evals/seed.sh`, sourced by each case's `scaffold.sh`, seeds the run's temp home: the 15 synthetic sessions of `tests/_fixtures/examples/` copied to `$HOME/.claude/projects/<project folder>/` with rewritten timestamps (the newest session ends a day before the run and the whole span shrinks to a tenth, because recall ranks by recency and the fixed dates put the answer session fifth of the 3 interactive candidates), a copy of the venv in `$HOME/.claude/session-recall-90/venv` (about 5 s), the finish record `setup.json`, and a keyword index made by `session_recall.cli index`. It then ends the daemon the index step started, so the run's SessionStart hook starts one with the run's login and proxies. No embedding model, no `setup.py`, no hooks written to settings. The files in `tests/_fixtures` are unchanged.
- Cases, one folder each, with `prompt.md`, `case.yaml` (`schema_version: "1.1"`, `name`, `context.scaffold_script`) and `graders/*.md`:
  - `interactive-recall`: a question about an earlier session; no skill call, the session is delivered, an `llm` grader checks the answer. `EVAL_SESSION_RECALL_HOOKS`.
  - `interactive-ignores-code`: a code question; no skill call, no delivery text, a function in the reply. `EVAL_SESSION_RECALL_HOOKS`.
  - `explicit-relevant`: `/session-recall who coined drift budgeting, according to Dana Whitfield?` returns the outreach session (the `relevant-session` grader matches `Ravi Anand|Tilda Marsh` in the last message, because the agent does not print session ids) and no unrelated one. `EVAL_SESSION_RECALL_HOOKS`, `EVAL_SESSION_RECALL_MAILBOX`.
  - `explicit-irrelevant`: a sourdough question names no session. `EVAL_SESSION_RECALL_HOOKS`, `EVAL_SESSION_RECALL_MAILBOX`.
  - `search-mode-followup` and `search-mode-stop`: `claude plugin eval` sends one prompt per run, so each resumes a recorded history (`context.history_file`, named after its session id so the hook finds it as `transcript_path`; it holds the `/session-recall` command, the loaded SKILL.md text, a real skill call and an answer ending in `search mode is on`) and sends one more message: a plain follow-up (the skill runs, no interactive recall text in the trace) or `stop` (the reply says `search mode is off`, no skill call). `EVAL_SESSION_RECALL_HOOKS`, `EVAL_SESSION_RECALL_MAILBOX`.
  - Both explicit cases have a `search-ran` grader that fails when the trace holds "venv is missing", "not set up yet" or a `bwrap:` error, so a case cannot pass without the search; their `skill-fired` graders require a Bash call whose command contains `scripts/skill.sh`.
- `run-evals.sh` in the repository root, listed in `.gitignore` because it holds a private KeePassXC path and key slot: reads `CLAUDE_CODE_OAUTH_TOKEN` from KeePassXC (hardware key touch) unless the variable is already set, exports it also as `EVAL_SESSION_RECALL_TOKEN`, exports the proxy variables from `settings.json`, adds `--scaffold --trust-plugin`, `--allow-tools Bash` and `--no-publish` (unless `--publish` is given), runs `claude plugin eval .`, and then runs `evals/prune-kept.sh` to delete the venv copy from kept run folders. `--docker-linux` runs the same in the container.
- Linux container: `evals/Dockerfile` builds `session-recall-evals` from `python:3.12-slim` with the native Claude CLI, `bubblewrap`, `socat` and git. The run mounts the repository at `/repo`, a volume `session-recall-evals-cache` for the Linux venv and a volume `session-recall-evals-tmp` at `/evals-tmp` (`TMPDIR`, outside the three read-only folders). It needs `seccomp=unconfined`, `systempaths=unconfined` (lifts Docker's `/proc` masking that stops `bwrap --proc /proc`) and `SYS_ADMIN`. `NO_PROXY` and `no_proxy` both name `host.docker.internal`; the proxies stay Docker's own. A Linux host needs `TMPDIR` outside the three folders as well (not tested there).
- `AGENTS.md` section "Running the evals" lists these steps for agents.

Documentation, behaviour: design section "Headless runs" (hooks, mailbox and token variables) and the corpus rule in the skipped-session bullet name the variables and the hooks variable's removal from Haiku calls; the spec's headless gate names `EVAL_SESSION_RECALL_HOOKS`.

Running the tests on the dev machine: `TZ=Europe/Berlin python3 tests/run_tests.py`. Under load (8 processes on a busy machine) `test_vector_sweep.py` and `test_daemon_load.py` each failed once and passed alone; they are timing tests.

**Blocked by:** Ticket 32.

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] With `CLAUDE_CODE_ENTRYPOINT=sdk-cli` and `EVAL_SESSION_RECALL_HOOKS=1`, the session-start hook prints the interactive hint; without the variable every hook stays silent.
  > 2026-12-13 test_plugin_skeleton.py: `test_the_eval_variable_lets_the_hooks_run_in_sdk_runs` and `test_every_hook_is_silent_in_sdk_runs_before_and_after_setup` pass.
- [x] A headless session is indexed when the variable is set and skipped when it is not.
  > 2026-12-13 test_indexer.py: `test_headless_session_is_indexed_when_the_eval_variable_is_set` and `test_headless_subagent_and_single_prompt_sessions_are_skipped` pass.
- [x] Absence check: no Haiku `claude -p` call carries `EVAL_SESSION_RECALL_HOOKS` or `EVAL_SESSION_RECALL_TOKEN`, also when the daemon runs with them.
  > 2026-12-13 test_summaries.py: `test_every_call_has_the_exact_flags_stdin_input_and_no_session_or_eval_hook_variables` passes with the fake `claude` recording an empty environment.
- [x] `rg -n 'EVAL_SESSION_RECALL_HOOKS' src scripts` finds exactly `core/headless.py` (the name) and `scripts/hook.sh` (the shell check); `core/haiku/cli.py` imports `HOOKS_VARIABLE` and `index/mirror.py` calls `headless.hooks_allowed()`.
  > 2026-12-13 verified against the worktree: hits are `core/headless.py:5` and `scripts/hook.sh:8`; `mirror.py:108` and `cli.py:8` use the helpers.
- [x] The seed script gives a temp home with all 15 sessions indexed by keyword, a copied venv and no model.
  > Verified by running `seed.sh` in a fresh temp `HOME` earlier in this ticket: "indexed 15, unchanged 0, skipped 0"; a kept eval home held `keyword`, `sessions`, `venv` and no `models` folder. Not re-run after the copied venv and timestamp rewrite.
- [x] A real `claude plugin eval` run authenticates, scaffolds and runs a case in both arms.
  > 2026-12-13 `bash run-evals.sh --case interactive-recall --runs 1`: scaffold ran, both arms ran, $0.07. Result folders are in `evals/results/`.
- [x] The explicit cases run the skill in the eval sandbox: the eval variables for mailbox and token reach the daemon and the search returns ranked sessions with a Haiku answer.
  > 2026-12-13 recorded runs: macOS `explicit-irrelevant` 1.00; container `explicit-relevant` and `explicit-irrelevant` both 1.00 (51 s). Tests: `MailboxTest` in test_serving.py (passes), token test in test_summaries.py (passes).
- [x] A `/session-recall` prompt and a prompt in search mode start no interactive search.
  > 2026-12-13 test_interactive.py passes, including `test_a_prompt_while_search_mode_is_on_starts_no_interactive_search_and_one_after_it_ended_does`; recorded macOS runs of `search-mode-followup` and `search-mode-stop`: both 1.00.
- [x] Documentation: design (`Headless runs`, `Skipped`) and spec (`Headless gate`) name `EVAL_SESSION_RECALL_HOOKS`.
  > 2026-12-13 `rg -n 'EVAL_SESSION_RECALL_HOOKS' docs` hits design lines 19 and 321 and spec line 279.
- [x] `ruff check src tests scripts` and `habit-hooks --all` pass.
  > 2026-12-13 both pass on the worktree.
- [x] The affected test files pass under `TZ=Europe/Berlin`.
  > 2026-12-13 test_plugin_skeleton.py, test_indexer.py, test_summaries.py, test_serving.py, test_interactive.py, test_explicit_search.py pass.

> Acceptance criteria gate: not passed (two items open)
> Visual design gate: no-ui 2026-12-13
