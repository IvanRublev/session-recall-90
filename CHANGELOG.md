# Changelog

## [0.1.8] - 2026-12-28

### Changed

- Run setup in four steps; it no longer touches the `hooks` key of `~/.claude/settings.json` (`842de80`)
- Say in the README installation section to send the two `/plugin` commands as separate prompts (`842de80`)
- Name the licence in the skill file with `license: MIT` (`69ec5fd`)

### Added

- Add an "Uninstall" section to the README: `/session-recall index off`, `/plugin uninstall`, `/plugin marketplace remove`, delete the data folder, reset `cleanupPeriodDays` (`842de80`)

### Removed

- Remove the `npx skills add` install, which could not run the plugin's scripts or register its hooks (`842de80`)

### Fixed

- Fix `NOTICE` naming a file path that does not exist (`842de80`)

## [0.1.7] - 2026-12-13

### Changed

- **Breaking:** Rename the plugin to `session-recall-90` and its data folder to `~/.claude/session-recall-90`; install it with `/plugin install session-recall-90@session-recall-90`, update with `/plugin marketplace update session-recall-90`, and run `/session-recall setup` again to build the index in the new folder (`6805fba`)
- Extend the plugin description and add its author link, homepage, license and keywords (`6805fba`)
- Tell Claude at session start and on each switch whether interactive recall is on, so it runs `/session-recall <query>` itself when you ask about an earlier session and interactive recall is off (`a66d755`)
- Replace a running background service of an older plugin version on the first call after an update, however slowly the old one shuts down (`a66d755`)
- Restart a background service that does not answer within 5 seconds, so `/session-recall` commands reply while sessions wait in the index queue (`a66d755`)
- Explain summaries and their token costs in the README and tighten the skill description (`ed19e80`)

### Added

- Add search mode: after you type `/session-recall <query>`, Claude keeps searching earlier sessions for your following questions about them until you say "stop", and prints `session-recall: search mode is on.` and `session-recall: search mode is off.` (`a66d755`, `ed19e80`)
- Skip the interactive search for a typed `/session-recall` command and while search mode is on, so the answer comes once from the skill (`ed19e80`)
- Add `PRIVACY.md` and `SECURITY.md`, linked from the README (`5e89b5f`)
- Add README sections on running in print mode (`claude -p`) and on indexing and its resource use (`ed19e80`)

## [0.1.3] - 2026-12-05

### Changed

- Show the index queue in `/session-recall status`: sessions waiting by stage and the minutes left (`7c558bd`)

### Fixed

- Fix a stopping background service deleting the socket and pid file of a newer one (`7c558bd`)

## [0.1.2] - 2026-12-04

### Changed

- Speed up the background service start-up and the periodic sweep, so they cost less on a large session history (`c24eecb`)

## [0.1.1] - 2026-12-04

### Changed

- Support Python 3.9 or newer: setup picks the freshest Python that installs the dependencies and names the cause when none does (`2709428`)

### Added

- Add the `session-recall` plugin: interactive recall puts an earlier session that answers your prompt into the chat, and `/session-recall <query>` searches on demand (`2709428`, `4ccf1d7`)

[0.1.8]: https://github.com/IvanRublev/session-recall-90/compare/0.1.7...0.1.8
[0.1.7]: https://github.com/IvanRublev/session-recall-90/compare/0.1.3...0.1.7
[0.1.3]: https://github.com/IvanRublev/session-recall-90/compare/0.1.2...0.1.3
[0.1.2]: https://github.com/IvanRublev/session-recall-90/compare/0.1.1...0.1.2
[0.1.1]: https://github.com/IvanRublev/session-recall-90/tree/0.1.1
