# 35: The skill's frontmatter names its licence, and release 0.1.8

**What to build:** `plugin/skills/session-recall/SKILL.md` carries `license: MIT` as a top-level frontmatter key, next to `name` and `description`, so catalog scanners that read the skill file find the licence. The existing `metadata:` block (`version`, `author`, `tags`) stays as it is.

The ticket also cuts release 0.1.8: the version goes to `0.1.8` in `plugin/.claude-plugin/plugin.json` and in the `metadata:` block of `SKILL.md`, and `CHANGELOG.md` gets one `## [0.1.8] - <date of the commit>` block above `0.1.7` for the changes of tickets 34 and 35:

- Changed: setup has four steps and no longer touches the `hooks` key of `~/.claude/settings.json`; the README installation section says to send the two `/plugin` commands as separate prompts; the skill file names its licence (`license: MIT`).
- Added: an "Uninstall" section in the README (`/session-recall index off`, `/plugin uninstall`, `/plugin marketplace remove`, delete the data folder, reset `cleanupPeriodDays`).
- Removed: the `npx skills add` install, which could not run the plugin's scripts or register its hooks.
- Fixed: `NOTICE` no longer names a file path that does not exist.

**Blocked by:** 34 (Setup has four steps, and the README documents install and uninstall)

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] The frontmatter of `plugin/skills/session-recall/SKILL.md` has `license: MIT`, and `tests/test_plugin_skeleton.py` asserts it next to the `name` and `description` checks, so a later edit cannot drop it.
  > 2026-12-28 02:12+0100 `license: MIT` in SKILL.md line 4; `tests/test_plugin_skeleton.py:27` asserts it; test file passes.
- [x] `skillspector scan plugin/skills/session-recall --no-llm` still gives risk score 0, and `skillevaluator validate ... --no-llm --no-tier3` still gives quality grade A (AGENTS.md, Development, steps 7 and 8).
  > 2026-12-28 02:12+0100 skillspector --no-llm score 0; skillevaluator --no-llm --no-tier3 grade A.
- [x] The version is `0.1.8` in `plugin.json` and `SKILL.md` and in no other file besides `CHANGELOG.md`.
  > 2026-12-28 02:12+0100 rg finds 0.1.8 only in plugin.json, SKILL.md and CHANGELOG.md; no stray 0.1.7 outside CHANGELOG.
- [x] `CHANGELOG.md` has the 0.1.8 block described above, written to the changelog template.
  > 2026-12-28 02:12+0100 CHANGELOG.md has the `## [0.1.8] - 2026-12-28` block above 0.1.7, with the four categories and link line.

> Acceptance criteria gate: passed 2026-12-28 02:12+0100
> Agentic self-review gate: passed 2026-12-28 02:12+0100
> Visual design gate: no-ui 2026-12-28 02:12+0100
