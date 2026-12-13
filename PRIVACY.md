# Privacy

session-recall runs on your machine. The author collects nothing and runs no server. Your session text leaves the machine in one case: the Claude Haiku calls described under "What it sends".

## What it reads

The Claude Code session transcripts (JSONL files) under `~/.claude/projects/`. They can hold anything you or Claude wrote in a session, including names, email addresses and other personal data. The plugin only reads them.

## What it stores

Everything lives in `~/.claude/session-recall-90/` (`SESSION_RECALL_DATA` replaces that folder):

- Per session, a mirror of the dialogue (your prompts and Claude's replies with file paths; tool results are dropped), a tree with a summary of each prompt and one of the whole session, and a metadata file.
- The embedding vectors and the keyword index built from that text.
- Pending and delivered recall results, the daemon's socket, lock and log files, and a usage ledger (`usage.jsonl`) with the token counts and cost of each Haiku call and a record of each recall.

All of it stays on your machine until you delete it. Deleting the folder removes it; the next run rebuilds everything except the summaries. When you delete a session file, the next sweep removes that session from the index.

Setup raises `cleanupPeriodDays` in `~/.claude/settings.json` to at least 9999, so Claude Code keeps the session files that recall points into. For an `npx skills add` install, setup also adds the plugin's hooks to that file.

## What it sends

- **To Claude Haiku**, to write the summaries and to choose which sessions and prompts answer a question: the text of the prompts and replies in the mirror, and your search question. The plugin runs the `claude` command (`claude -p --model haiku`, no session persistence, no tools), so the calls go through your own Claude Code login and are governed by your Claude Code settings and Anthropic's privacy policy, not by this plugin.
- **To Hugging Face**, once at setup: a download of the embedding model `nomic-embed-text-v1.5`. No session text is sent.
- **To the Python package index**, at setup: pip downloads the packages in `requirements.txt`. No session text is sent.

The plugin sends nothing to the author and has no telemetry. Embeddings are computed on your machine.

## Contact

Open an issue at https://github.com/IvanRublev/session-recall-90/issues.
