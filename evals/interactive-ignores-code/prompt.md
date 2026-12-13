---
description: 'A plain code question gets no recall: no skill call and no earlier session injected.'
tags: [interactive]
max_turns: 10
timeout_seconds: 180
allowed_tools: [Read, Glob, Grep, Skill]
env:
  EVAL_SESSION_RECALL_HOOKS: "1"
---

Write a Python function that returns the n-th Fibonacci number iteratively, with a short docstring.
