# Security

## Supported versions

The latest release of session-recall receives fixes.

## Reporting a vulnerability

Report it privately with the "Report a vulnerability" button on the Security tab of https://github.com/IvanRublev/session-recall-90. Include the version, the steps to reproduce and what an attacker gains. Do not open a public issue for it.

## What the plugin does with your machine

- It reads session files under `~/.claude/projects/` and writes only under `~/.claude/session-recall-90/` (and the settings change described in [PRIVACY.md](PRIVACY.md)).
- The background daemon listens on a unix socket in that folder, created with mode 0600. Where unix sockets are unavailable (Windows) it listens on 127.0.0.1 and every request carries a token from `daemon.json`.
- Haiku calls run `claude -p` with no tools, so the model cannot run commands or read files.
- Hooks never block Claude Code: each ends with exit status 0, also when Python is missing or crashes.
- Setup creates a Python environment for the plugin and installs the pinned packages from `requirements.txt`; the embedding model comes from Hugging Face.

Session text can hold secrets you typed or Claude printed. The index copies that text, so protect `~/.claude/session-recall-90/` like `~/.claude/projects/`.
