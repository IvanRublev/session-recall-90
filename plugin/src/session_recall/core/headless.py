"""The eval switch: an eval run is a headless `claude -p` session whose case sets this variable (design, Headless runs) so the hooks and the index treat it like an interactive one."""

import os

HOOKS_VARIABLE = "EVAL_SESSION_RECALL_HOOKS"
TOKEN_VARIABLE = "EVAL_SESSION_RECALL_TOKEN"  # an eval run keeps its login out of the daemon's environment: `run-evals.sh` passes it under this name
MAILBOX_VARIABLE = "EVAL_SESSION_RECALL_MAILBOX"


def hooks_allowed():
    return bool(os.environ.get(HOOKS_VARIABLE))


def mailbox_requested():
    """The eval Bash sandbox can connect to no socket, so a case that sets this variable talks to the daemon through files."""
    return bool(os.environ.get(MAILBOX_VARIABLE))
