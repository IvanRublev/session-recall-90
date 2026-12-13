---
description: 'A prompt about an earlier session gets that session through interactive recall, with no skill call.'
tags: [interactive]
max_turns: 15
timeout_seconds: 180
allowed_tools: [Read, Glob, Grep, Skill]
env:
  EVAL_SESSION_RECALL_HOOKS: "1"
---

Who coined drift budgeting, according to Dana Whitfield? I want to quote that person in a cold mail.
