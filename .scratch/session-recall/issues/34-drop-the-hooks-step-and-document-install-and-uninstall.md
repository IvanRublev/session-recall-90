# 34: Setup has four steps, and the README documents install and uninstall

**What to build:** The plugin install is the only supported install: ongoing indexing needs the hooks, and only the plugin install registers them (`npx skills add` copies the skill folder alone, so neither the hooks nor `scripts/` and `src/` arrive). The plugin files carry no trace of `npx skills add`, and setup writes no hooks into `~/.claude/settings.json`. Setup becomes four steps. The README installation section gives the two `/plugin` commands as two separate prompts and says what to do after them, and a new uninstall section lists what to remove and in which order (the same words in the README, the design and the spec). `NOTICE` names no file path for the ported PageIndex code.

**Blocked by:** 18 (Setup stays usable when stopped). Supersedes 15 (npx skills add distribution).

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] The step lines are `Step 1/4: build Python venv`, `Step 2/4: download embedding model`, `Step 3/4: raise retention` and `Step 4/4: index sessions by keyword`, the same in the log and the status file; no line says `add hooks` or `Hooks:`.
  > 2026-12-28 02:02+0100 setup/__init__.py `_run`, setup.sh and tests print Step 1/4..4/4; test_setup_e2e_monitor asserts the list and no `Hooks:`/`add hooks`.
- [x] `session_recall.install.setup` has no `hooks` function, and nothing in the code, tests, design, spec, README or privacy notice mentions setup writing hooks into the settings.
  > 2026-12-28 02:02+0100 `hooks` removed from settings.py/__init__.py; rg finds no setup-writes-hooks text in code, tests, design, spec, README, PRIVACY.
- [x] Setup under a plugin install leaves the `hooks` key of `settings.json` as it was.
  > 2026-12-28 02:02+0100 setup no longer touches `hooks`; test_setup_retention asserts a settings `hooks` block survives step 3 unchanged.
- [x] `NOTICE` and `plugin/NOTICE` keep the PageIndex copyright lines and have no line naming where the ported code is.
  > 2026-12-28 02:02+0100 both NOTICE files keep the PageIndex copyright lines; the `ported code is in` line is removed.
- [x] README "Installation" tells the user to send `/plugin marketplace add IvanRublev/session-recall-90` and `/plugin install session-recall-90@session-recall-90` as two separate prompts, then `/reload-plugins` and `/session-recall setup`.
  > 2026-12-28 02:02+0100 README Installation shows the two `/plugin` commands in separate blocks, then `/reload-plugins` and `/session-recall setup`.
- [x] README has an "Uninstall" section with this text, the same as design section 8 (Distribution) and the spec (Distribution): To uninstall: run `/session-recall index off` first (it stops the daemon, and removing the plugin removes the command), then `/plugin uninstall session-recall-90@session-recall-90` and `/plugin marketplace remove session-recall-90`, delete `~/.claude/session-recall-90/` (index, venv, 547 MB model, logs), and set `cleanupPeriodDays` in `~/.claude/settings.json` back by hand (setup raised it to at least 9999).
  > 2026-12-28 02:02+0100 README Uninstall section text equals the design and spec text (checked by string compare).
- [x] The design (section 8, Setup and Distribution) and the spec (Setup, Distribution and the setup test list) describe four steps, say once that the plugin install is the only supported install because ongoing indexing needs the hooks, and carry the uninstall steps; `PRIVACY.md` has no sentence about setup adding hooks.
  > 2026-12-28 docs/session-recall-design.md and docs/session-recall-spec.md edited; no `add hooks`, `/5` or settings-hooks text is left in them.
- [ ] No file under `plugin/`, `tests/`, `.github/` or `.scratch/` mentions `npx skills add`, except this ticket. The removals:
  - `plugin/src/session_recall/install/setup/settings.py`: the `hooks()` function and its helpers (`_ours`, `_without_ours`, `_quoted`, `_wanted`, `HOOK_MARKER`, `ROOT`), and the `npx skills add` words in the module docstring; `setup/__init__.py` stops importing and calling `hooks`.
  - `tests/install/test_skills_install.py` (the manifest test, the hooks step tests and the written-hooks tests), `tests/install/setup/test_settings.py` and `tests/_support/hook_entries.py`: deleted.
  - `plugin/.claude-plugin/plugin.json`: the `"skills": "./skills/"` key goes, because Claude Code loads `skills/` by default and only the skills CLI read the key. Checked 2026-12-28 on a copy of `plugin/` without the key: `claude plugin validate` passes, and `claude -p --plugin-dir <copy> --output-format stream-json --verbose` lists `session-recall-90:session-recall` in the `skills` of its init event.
  - `.scratch/session-recall/issues/15-npx-skills-add-distribution.md` and its line in `todo.md`: deleted.

> Acceptance criteria gate: failed-manual 2026-12-28 02:03+0100 (last criterion: the `todo.md` line of ticket 15 is not removed because todo.md is read-only for the run; a human deletes it)
> Agentic self-review gate: passed 2026-12-28 02:03+0100
> Visual design gate: no-ui 2026-12-28 02:03+0100
