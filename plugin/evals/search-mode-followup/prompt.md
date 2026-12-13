---
description: 'A plain follow-up while search mode is on runs the skill and gets no interactive recall on top.'
tags: [search-mode]
max_turns: 15
timeout_seconds: 240
allowed_tools: [Read, Glob, Grep, Skill, Bash]
env:
  EVAL_SESSION_RECALL_HOOKS: "1"
  EVAL_SESSION_RECALL_MAILBOX: "1"
---

Did we also talk earlier about the review stages of the gatekeeper spec?
