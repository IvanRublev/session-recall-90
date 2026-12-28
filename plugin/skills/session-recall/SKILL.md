---
name: session-recall
description: Use for /session-recall-90:session-recall QUERY to search earlier Claude Code sessions. Also for past-session questions, only while the hint says "interactive recall is off" or "search mode is on".
license: MIT
metadata:
  version: 0.1.8
  author: Ivan Rublev <ivan@ivanrublev.com>
  tags: [session-search, recall, claude-code]
---

# Session recall

## Purpose

Find what was discussed, decided, tried or changed in earlier Claude Code sessions. The skill indexes the transcripts of those sessions. A typed `/session-recall-90:session-recall QUERY` always searches. Past-session questions run the skill only while the last session-recall hint says "interactive recall is off" or the last session-recall line says "search mode is on"; while the hint says "interactive recall is on", earlier sessions arrive in the chat by themselves.

## Prerequisites

- The `claude` CLI on the `PATH`, logged in with the user's Claude subscription: a search sends session summaries and typed prompts to Claude Haiku through it.
- Python 3.9 or newer.
- Setup (`setup`) has run once; it downloads the embedding model (547 MB).

## Instructions

Run this command with the Bash tool exactly as written, with its `timeout` parameter set to 600000 (a search can wait on Haiku for minutes and shows its progress as it goes). The arguments go in through the quoted heredoc, so a question with `?`, `#`, quotes or parentheses reaches the script as typed:

```
bash "${CLAUDE_PLUGIN_ROOT}/scripts/skill.sh" - <<'SESSION_RECALL_ARGS'
$ARGUMENTS
SESSION_RECALL_ARGS
```

For a search, the full match block stays in the collapsed tool output (Ctrl+O expands it). Reply in chat with one line per session, `<prompt date time> · <project> · <one-line description> (jsonl L<c>-<d>)`, then the answer to the question, ending with `(Ctrl+O for full matches)`. Show the output of any other command verbatim. `interactive off`, `interactive on` and `interactive status` (or `interactive` alone) switch interactive recall off and on and print its state. `index off`, `index on` and `index status` stop the daemon and keep it stopped, resume it, and print the state.

After a search the user typed as /session-recall-90:session-recall <query>, search mode is on. For each following user message that is about earlier sessions or follows up on this search, run this skill yourself with a query taken from the message, whatever the interactive recall hint says, until the user tells you to stop. A later interactive recall hint does not end the mode. When the user tells you to stop, answer without the skill; the mode is over. When search mode starts, print the line `session-recall: search mode is on. Say "stop" to end it.` When it ends, print the line `session-recall: search mode is off.` A message qualifies only when it asks what was discussed, decided, tried or changed in an earlier session or conversation, or follows up on the last search result. A message about the current work, such as "fix the failing test" or "rename this function", does not qualify, even when it contains a word like "earlier" or "before".

For `setup`, run the same command, with `setup` in place of `-` and no heredoc, in the background (Bash `run_in_background`) with its full output going to a log file and the environment variable `SESSION_RECALL_SETUP_STATUS` naming a short status file, for example `SESSION_RECALL_SETUP_STATUS="${TMPDIR:-/tmp}/session-recall-setup.status" bash "${CLAUDE_PLUGIN_ROOT}/scripts/skill.sh" setup > "${TMPDIR:-/tmp}/session-recall-setup.log" 2>&1`. Right after it, start a Monitor on the status file with the command `prev=; while :; do s=$(cksum < <file>); [ "$s" != "$prev" ] && echo "progress update"; prev=$s; sleep 10; done` and `timeout_ms` 1800000 (30 minutes). Print nothing of your own while setup runs. A Monitor event carries no content (`progress update`): it only marks that the status file changed since the last event, at most one every 10 seconds. The status file holds one line per step or message and, last, the latest progress bar line (a line with `━` or `╸` in it, after the step it belongs to, such as `2/4 ━━╸─── 10% · …`), with an empty line between every two lines. On each event read the status file (the Read tool) and print, unchanged and with no comment: every line that is not an empty line or a bar line and that you have not printed yet, in order, then the last line when it is a bar line different from the last bar line you printed. Put one empty line between every two lines you print. Stop the Monitor after you print a line starting with `Setup finished` or `Setup stopped`. When the user asks for details, read the log file.

For `index` with no argument or with a period (`YYYY-MM`, `Nd`, `Nw`, `Nm`), ask the user two questions, one at a time, for each one the flag the user already gave in the arguments answers it and you skip it. First the load, with two options: `30% load` (the machine stays free for other work) and `100% load` (all CPU cores). It sets `--capped` or `--full`. Then whether to monitor: `monitor until done` or `run in the background, silent`. Run the index command, with the flag and the period, in the background (Bash `run_in_background`) with its full output going to a log file and the environment variable `SESSION_RECALL_INDEX_STATUS` naming a short status file, for example `SESSION_RECALL_INDEX_STATUS="${TMPDIR:-/tmp}/session-recall-index.status" bash "${CLAUDE_PLUGIN_ROOT}/scripts/skill.sh" index --full 30d > "${TMPDIR:-/tmp}/session-recall-index.log" 2>&1`. For `run in the background, silent`, print one line saying indexing runs in the background and that `/session-recall-90:session-recall status` shows the count, and stop. For `monitor until done`, follow the same Monitor steps as for `setup` (a Monitor on the status file, print each new line unchanged), and stop the Monitor after you print the line that starts with `Indexing finished`, or after the background command ends. With a session id, run the command at once and ask nothing.

## Examples

- `/session-recall-90:session-recall what did we decide about slow tests showing up as ERROR?` searches and prints one line per matching session, then the answer.
- `/session-recall-90:session-recall index 30d` indexes the sessions of the last 30 days.
- `/session-recall-90:session-recall status` prints the index count, queue and whether interactive recall is on.
- With search mode on, "did we already fix the login bug?" runs a search; "fix the failing test" does not.

## Limitations

- Only Claude Code sessions are searched.
- A session is searchable once indexed; `status` shows the queue of sessions still waiting.
- A search needs a working `claude` login for its Haiku calls.

## Troubleshooting

- A search returns only keyword candidates, or the Haiku calls end with "Not logged in": log in with `claude`, then search again.
- A recent session is missing: run `status`; sessions still in the queue are not searchable yet.
