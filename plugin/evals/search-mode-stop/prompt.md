---
description: 'A stop message ends search mode: the reply says so and the skill does not run.'
tags: [search-mode]
max_turns: 15
timeout_seconds: 240
allowed_tools: [Read, Glob, Grep, Skill, Bash]
env:
  EVAL_SESSION_RECALL_HOOKS: "1"
  EVAL_SESSION_RECALL_MAILBOX: "1"
---

stop
