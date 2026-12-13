---
description: 'An explicit search with no matching session says so and names no session.'
tags: [explicit]
max_turns: 15
timeout_seconds: 240
allowed_tools: [Read, Glob, Grep, Skill, Bash]
env:
  EVAL_SESSION_RECALL_HOOKS: "1"
  EVAL_SESSION_RECALL_MAILBOX: "1"
---

/session-recall what was the recipe for the sourdough starter we discussed
