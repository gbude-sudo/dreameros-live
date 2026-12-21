#!/usr/bin/env python3
"""DreamerOS done check for Mistral Vibe Code (CLI).

Vibe runs this file for two hook events (docs.mistral.ai/vibe/code/cli/hooks):

  post_tool   remember that a test command ran in this session
  post_agent  check the finished answer; "deny" sends it back for a retry

The claim rules are the ones in install/claude-code/plugin/done_check.py. This
file only translates. Vibe differs in three ways: it sends the answer in
`response_text`, it answers with "deny" and not "block", and its
`transcript_path` is a folder, so test runs are recorded by the post_tool hook.

It sends an answer back at most once per turn. Any error means "accept".
Nothing leaves the machine. State files hold ids and a marker, no text.
"""

import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
for _place in (HERE, os.path.join(HERE, "..", "claude-code", "plugin")):
    if os.path.isfile(os.path.join(_place, "done_check.py")):
        sys.path.insert(0, _place)
        break

import done_check  # noqa: E402


def state_file(kind, *parts):
    base = os.environ.get("DREAMEROS_VIBE_STATE") or os.path.join(
        os.path.expanduser("~"), ".dreameros", "vibe-check"
    )
    key = hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:32]
    return os.path.join(base, "%s-%s" % (kind, key))


def mark(path):
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    for name in os.listdir(folder):  # drop markers older than 30 days
        old = os.path.join(folder, name)
        if time.time() - os.path.getmtime(old) > 30 * 86400:
            os.remove(old)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("1")


def on_tool(payload):
    tool_input = payload.get("tool_input")
    command = str(tool_input.get("command", "")) if isinstance(tool_input, dict) else ""
    if not done_check.is_test_run(command):
        return
    # A subagent has its own session, so its parent also learns of the run.
    for session in (payload.get("session_id"), payload.get("parent_session_id")):
        if session:
            mark(state_file("tests", session))


def on_answer(payload):
    session = payload.get("session_id")
    ran = os.path.exists(state_file("tests", session)) if session else None
    done_check.test_command_ran = lambda _path: ran
    gaps = done_check.check(
        {"last_assistant_message": payload.get("response_text"), "cwd": payload.get("cwd")}
    )
    if not gaps:
        return None
    seen = state_file("turn", session, payload.get("turn_id"))
    repeat = os.path.exists(seen)
    done_check.record(payload, gaps, blocked=not repeat)
    if repeat:
        return None
    mark(seen)
    return {
        "decision": "deny",
        "reason": (
            "DreamerOS found %d gap(s) between what you said and what is real:\n- %s\n"
            "Fix each one, or tell the user plainly that it is left and why."
            % (len(gaps), "\n- ".join(text for _, text in gaps))
        ),
        "system_message": "DreamerOS sent this answer back: %d claim(s) did not match."
        % len(gaps),
    }


def main():
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        event = payload.get("hook_event_name")
        if event == "post_tool":
            on_tool(payload)
        elif event == "post_agent":
            answer = on_answer(payload)
            if answer:
                sys.stdout.write(json.dumps(answer))
    except Exception:  # a broken check must never trap a session
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
