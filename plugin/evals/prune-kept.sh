#!/usr/bin/env bash
# Usage: bash plugin/evals/prune-kept.sh <folder of the run folders> <marker file>
# Deletes the plugin venv (about 290 MB) from every run folder that `claude plugin eval` kept (`--keep-temp`, or a failed run) since the marker file was written. The rest of a kept folder stays for inspection.
set -u
root=$1 marker=$2
for d in "$root"/e-* "$root"/claude-eval-*; do
  [ -d "$d" ] && [ "$d" -nt "$marker" ] || continue
  chmod u+rwx "$d" && chmod u+rwx "$d/sealed" 2>/dev/null  # the harness seals both (mode 000), the outer one first
  venv=$d/sealed/home/.claude/session-recall-90/venv
  [ -d "$venv" ] || continue
  chmod -R u+rwX "$venv" && rm -rf "$venv" && echo "removed the venv of $d"
done
