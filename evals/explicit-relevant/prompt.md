---
description: 'An explicit search returns the relevant session and none of the unrelated ones.'
tags: [explicit]
max_turns: 15
timeout_seconds: 240
allowed_tools: [Read, Glob, Grep, Skill, Bash]
env:
  EVAL_SESSION_RECALL_HOOKS: "1"
  EVAL_SESSION_RECALL_MAILBOX: "1"
---

/session-recall who coined drift budgeting, according to Dana Whitfield?
