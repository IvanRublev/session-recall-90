"""The line that tells the agent whether interactive recall is on, printed at session start and by `interactive`."""

from .paths import interactive_marker

OFF = (
    "session-recall: interactive recall is off. Earlier sessions do not arrive in the chat; "
    "when the user asks about an earlier session, run /session-recall <query>."
)
ON = (
    "session-recall: interactive recall is on. Earlier sessions arrive in the chat by themselves; "
    "when the user asks about an earlier session, answer from them and do not start /session-recall yourself. "
    "When the user types /session-recall, run it."
)


def current():
    return OFF if interactive_marker().exists() else ON
