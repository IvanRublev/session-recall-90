# 33: Anthropic plugin evals run against the plugin, with hooks and indexing on in eval runs

**What to build:** A `claude plugin eval` suite in `plugin/evals/` that runs cases against a seeded temp home, and the eval switches the plugin needs so that interactive recall and the explicit skill can run inside an eval. The user outcome: the maintainer runs one command and sees how the plugin behaves in a real `claude -p` session with earlier sessions to find, with and without the plugin.

- `EVAL_SESSION_RECALL_HOOKS`: set to any non-empty value, it makes a headless run (`CLAUDE_CODE_ENTRYPOINT` starting with `sdk-`) behave like an interactive one for two decisions: the hooks do not exit at once, and the indexer keeps the session. Unset, both behave as before. The plugin's own Haiku calls are headless `claude -p` calls and a hook that ran in them would start a search from inside a search, so the `sdk-*` exit stays and only this variable, set by an eval case, lifts it.
- `EVAL_SESSION_RECALL_MAILBOX`: the daemon also reads requests from `~/session-recall-mailbox/`; a client writes `<id>.req`, the daemon appends reply lines to `<id>.rep`, the client polls every 100 ms, and `ready` marks a reading daemon. The explicit and search-mode cases set it, because the eval's Bash sandbox can reach no socket.
- `EVAL_SESSION_RECALL_TOKEN`: the daemon hands it to each Haiku `claude -p` as `CLAUDE_CODE_OAUTH_TOKEN`, because Claude Code does not pass that variable to hooks and an eval run has a temporary home without the stored login. The agent's Bash does not see it.
- The Haiku runner removes `EVAL_SESSION_RECALL_HOOKS` and `EVAL_SESSION_RECALL_TOKEN` from the environment of every `claude -p` it starts, next to `CLAUDECODE` and `CLAUDE_CODE_SESSION_ID`, so its calls stay headless, also when the daemon itself inherited the variable. Those calls leave no transcript to index.
- A prompt that starts with `/session-recall` (also `/session-recall-90:session-recall`) starts no interactive search, nor does any prompt while search mode is on. Before, a `/session-recall <query>` prompt also started an interactive search, the sync Stop hook delivered its result, and the agent answered a second time. The hooks cannot ask the model for its state, so search mode is read from the last 256 KB of the session transcript: the last `session-recall: search mode is on|off` line in the model's own text counts (assistant records only, so the skill text in a user record does not).
- `plugin/evals/prepare.sh` builds the venv once per machine and OS from the pinned requirements (binary wheels only), with a real interpreter file so it works in the temp home, and marks it ready at its end. `EVAL_PYTHON` names an interpreter outside the home folder.
- `plugin/evals/seed.sh`, used by each case's scaffold, seeds the run's temp home: the 15 synthetic sessions of `tests/_fixtures/examples/` under `$HOME/.claude/projects/` with rewritten timestamps (the newest session ends a day before the run and the whole span shrinks to a tenth, because recall ranks by recency), a copy of the venv, the setup finish record and a keyword index. It ends the daemon the index step started, so the run's SessionStart hook starts one with the run's login and proxies. There is no embedding model and no hooks written to settings, so the suite is keyword only. The fixture files are unchanged.
- Cases, one folder each with a prompt, a case file and graders: `interactive-recall` (a question about an earlier session; no skill call, the session is delivered, the answer is checked), `interactive-ignores-code` (a code question; no skill call, no delivery text), `explicit-relevant` (`/session-recall who coined drift budgeting, according to Dana Whitfield?` returns the outreach session and no unrelated one), `explicit-irrelevant` (a sourdough question names no session), `search-mode-followup` and `search-mode-stop` (each resumes a recorded history that ends in `search mode is on` and sends one more message: a plain follow-up runs the skill with no interactive recall text; `stop` gets `search mode is off` and no skill call). Both explicit cases fail when the trace shows a missing venv, a not-set-up notice or a sandbox error, and require a Bash call of the skill script.
- `run-evals.sh` in the repository root (gitignored, because it holds a private KeePassXC path and key slot) takes the OAuth token from KeePassXC unless it is already set, passes it also as `EVAL_SESSION_RECALL_TOKEN`, exports the proxy variables from the user settings, runs `claude plugin eval ./plugin` with scaffolding, trusted plugin, Bash allowed and no publishing (unless `--publish` is given), and then deletes the venv copy from kept run folders. `--docker-linux` runs the same in a container.
- The Linux container (`plugin/evals/Dockerfile`, image `session-recall-evals`) has the Claude CLI, `bubblewrap`, `socat` and Python; the run mounts the repository, a volume for the Linux venv and a volume for the run folders, and needs the sandbox permissions `AGENTS.md` lists.
- `AGENTS.md` section "Running the evals" lists these steps for agents.

**How to build:**

- Documentation: design section "Headless runs" (hooks, mailbox and token variables) and the corpus rule in the skipped-session bullet name the variables and the hooks variable's removal from Haiku calls; the spec's headless gate names `EVAL_SESSION_RECALL_HOOKS`.

**Blocked by:** Ticket 32.

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] With `CLAUDE_CODE_ENTRYPOINT=sdk-cli` and `EVAL_SESSION_RECALL_HOOKS=1`, the session-start hook prints the interactive hint; without the variable every hook stays silent.
  > 2026-12-13 test_plugin_skeleton.py: `test_the_eval_variable_lets_the_hooks_run_in_sdk_runs` and `test_every_hook_is_silent_in_sdk_runs_before_and_after_setup` pass.
- [x] A headless session is indexed when the variable is set and skipped when it is not.
  > 2026-12-13 test_indexer.py: `test_headless_session_is_indexed_when_the_eval_variable_is_set` and `test_headless_subagent_and_single_prompt_sessions_are_skipped` pass.
- [x] Absence check: no Haiku `claude -p` call carries `EVAL_SESSION_RECALL_HOOKS` or `EVAL_SESSION_RECALL_TOKEN`, also when the daemon runs with them.
  > 2026-12-13 test_summaries.py: `test_every_call_has_the_exact_flags_stdin_input_and_no_session_or_eval_hook_variables` passes with the fake `claude` recording an empty environment.
  > 2026-12-13 verified against the worktree: hits are `core/headless.py:5` and `plugin/scripts/hook.sh:8`; `mirror.py:108` and `cli.py:8` use the helpers.
- [x] The seed script gives a temp home with all 15 sessions indexed by keyword, a copied venv and no model.
  > Verified by running `seed.sh` in a fresh temp `HOME` earlier in this ticket: "indexed 15, unchanged 0, skipped 0"; a kept eval home held `keyword`, `sessions`, `venv` and no `models` folder. Not re-run after the copied venv and timestamp rewrite.
- [x] A real `claude plugin eval` run authenticates, scaffolds and runs a case in both arms.
  > 2026-12-13 `bash run-evals.sh --case interactive-recall --runs 1`: scaffold ran, both arms ran, $0.07. Result folders are in `plugin/evals/results/`.
- [x] The explicit cases run the skill in the eval sandbox: the eval variables for mailbox and token reach the daemon and the search returns ranked sessions with a Haiku answer.
  > 2026-12-13 recorded runs: macOS `explicit-irrelevant` 1.00; container `explicit-relevant` and `explicit-irrelevant` both 1.00 (51 s). Tests: `MailboxTest` in test_serving.py (passes), token test in test_summaries.py (passes).
- [x] A `/session-recall` prompt and a prompt in search mode start no interactive search.
  > 2026-12-13 test_interactive.py passes, including `test_a_prompt_while_search_mode_is_on_starts_no_interactive_search_and_one_after_it_ended_does`; recorded macOS runs of `search-mode-followup` and `search-mode-stop`: both 1.00.
- [x] Documentation: design (`Headless runs`, `Skipped`) and spec (`Headless gate`) name `EVAL_SESSION_RECALL_HOOKS`.
  > 2026-12-13 `rg -n 'EVAL_SESSION_RECALL_HOOKS' docs` hits design lines 19 and 321 and spec line 279.
- [x] The lint and structure checks of AGENTS.md pass.
  > 2026-12-13 both pass on the worktree.
- [x] The affected test files pass under `TZ=Europe/Berlin`.
  > 2026-12-13 test_plugin_skeleton.py, test_indexer.py, test_summaries.py, test_serving.py, test_interactive.py, test_explicit_search.py pass.

> Acceptance criteria gate: not passed (two items open)
> Visual design gate: no-ui 2026-12-13
