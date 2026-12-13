"""The plugin hooks (session-start, user-prompt-submit, pre-tool-use, stop-async, stop-sync). Called by scripts/hook.sh, which hooks/hooks.json runs."""

import json
import os
import re
import sys
import time

from .core import haiku, hints
from .runtime import launch
from .core.paths import data_dir, index_marker

MIN_WORDS = 5
TRANSCRIPT_TAIL = 262144  # bytes read from the end of the transcript to find the search mode line
STOP_WAIT = 15  # seconds the sync Stop hook waits for a search in flight (hook timeout 20)
# The terminal prints Stop `additionalContext` whatever `suppressOutput` says, so Stop injects this line and the result stays in its file.
STOP_NOTE = "session-recall: historical context from past sessions is in %s. Read it only if useful."


def search_mode_on(payload):
    """True while the last `session-recall: search mode is on/off` line the model printed (skill text, SKILL.md) says on.
    The model holds the mode, so the hook reads it from the tail of the transcript, in the model's own text only."""
    try:
        with open(payload["transcript_path"], "rb") as f:
            f.seek(0, os.SEEK_END)
            start = max(0, f.tell() - TRANSCRIPT_TAIL)
            f.seek(start)
            lines = f.read().decode("utf-8", "replace").splitlines()[1 if start else 0 :]  # a cut first line is dropped
    except (KeyError, TypeError, OSError):
        return False
    mode = False
    for line in lines:
        try:
            record = json.loads(line)
            content = record["message"]["content"]
        except (ValueError, KeyError, TypeError):
            continue
        if record.get("type") != "assistant" or not isinstance(content, list):
            continue
        for block in content:
            for state in re.findall(r"^session-recall: search mode is (on|off)\b", str(block.get("text")), re.M):
                mode = state == "on"
    return mode


def typed(payload):
    """True for a prompt the user typed in the main conversation that is long enough to search (design section 5, step 1)."""
    prompt = payload.get("prompt")
    # a /session-recall command and a prompt in search mode are left out: the skill searches
    return (
        payload.get("hook_event_name", "UserPromptSubmit") == "UserPromptSubmit"
        and isinstance(prompt, str)
        and len(prompt.split()) >= MIN_WORDS
        and not prompt.startswith(("<agent-message", "<task-notification", "/session-recall"))
        and not search_mode_on(payload)
    )


def _pending(sid, suffix=".json"):
    return data_dir() / "pending" / (sid + suffix)


def claim(sid, delivery):
    """Takes the conversation's pending result by an atomic rename into `delivered/<sid>-<n>.<pid>.<delivery>.json`
    (`delivery`: tool, stop or prompt), which stays there for the daemon's ledger; `<n>` is unique per claim. None when
    there is none, or when another hook took it first. The result carries the file's path under `path`."""
    delivered = data_dir() / "delivered"
    delivered.mkdir(parents=True, exist_ok=True)
    target = delivered / ("%s-%d.%d.%s.json" % (sid, time.time_ns(), os.getpid(), delivery))
    try:
        os.rename(str(_pending(sid)), str(target))
        return dict(json.loads(target.read_text(encoding="utf-8")), path=str(target))
    except (OSError, ValueError):
        return None


def wait_for_result(sid, limit=STOP_WAIT):
    """The pending result once it appears; None when the search ends without one or `limit` seconds pass."""
    deadline = time.monotonic() + limit
    while True:
        running = _pending(
            sid, ".running"
        ).exists()  # read before the result: the daemon writes it, then ends `.running`
        try:
            return json.loads(_pending(sid).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        if not running or time.monotonic() >= deadline:
            return None
        time.sleep(0.1)


def deliver(event, text):
    print(
        json.dumps({"suppressOutput": True, "hookSpecificOutput": {"hookEventName": event, "additionalContext": text}})
    )


def _pre_tool_use(sid, payload):
    if isinstance(sid, str) and "agent_id" not in payload:  # a subagent's tool call never takes the result
        result = claim(sid, "tool")
        if result:
            deliver("PreToolUse", result["text"])


def _stop_sync(sid, payload):
    if isinstance(sid, str) and not payload.get("stop_hook_active"):
        pending = wait_for_result(sid)
        if pending and pending.get("yes"):  # a maybe-only result waits for the next tool call or prompt
            result = claim(sid, "stop")
            if result:
                deliver("Stop", STOP_NOTE % result["path"])


def _user_prompt_submit(sid, payload):
    """True when the prompt was handed to the background helper, which makes it the hook's last act."""
    result = claim(sid, "prompt")  # a result the tool-call and Stop hooks missed, before the gates
    if result:
        deliver("UserPromptSubmit", result["text"].replace(', for "', ', for your previous question: "', 1))
    if not typed(payload):
        return False
    marker = _pending(
        sid, ".running"
    )  # the sync Stop hook waits for a search in flight before the daemon has the prompt
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("")
    launch.in_background(
        "recall", marker=str(marker), sid=sid, prompt=payload["prompt"], prompt_id=payload.get("prompt_id")
    )
    return True


def _stop_async(sid):
    """True when the helper was started, which makes it the hook's last act."""
    launch.in_background("stop", timeout=25, sid=sid)  # the daemon indexes the new messages and queues their embedding
    return True


def main(argv):
    try:
        payload = json.loads(sys.stdin.read())
    except ValueError:
        payload = {}
    event = argv[0] if argv else None
    if event == "session-start":
        print(hints.current())
        notice = haiku.notice()
        if notice:
            print("session-recall: " + notice)
        if index_marker().exists():
            return
    sid = payload.get("session_id") if isinstance(payload, dict) else None
    if event == "pre-tool-use":
        return _pre_tool_use(sid, payload)
    if event == "stop-sync":
        return _stop_sync(sid, payload)
    if isinstance(sid, str):
        if event == "user-prompt-submit" and _user_prompt_submit(sid, payload):
            return
        if event == "stop-async" and _stop_async(sid):
            return
    launch.in_background()  # a daemon that is down, stuck or of another version is started; nothing is injected this turn


if __name__ == "__main__":
    main(sys.argv[1:])
