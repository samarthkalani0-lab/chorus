#!/usr/bin/env python3
"""Stop hook (stdlib only): keeps the Lead listening between tasks in voice mode.

When the Lead finishes a task and would go idle (deaf until you type), this hook tells it to
call wait_for_voice instead, so you can just start talking again. Only for the Claude session
that ran /chorus:start, and only until you say goodbye (or an hour of silence).
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
try:
    from voice_team.config import CONTROL_DIR  # noqa: E402
except Exception:
    sys.exit(0)

try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(0)

flag = CONTROL_DIR / "voice_session"
try:
    sid = flag.read_text().strip()
except OSError:
    sys.exit(0)
if not sid or sid != d.get("session_id"):
    sys.exit(0)

print(json.dumps({
    "decision": "block",
    "reason": ("Chorus voice mode is on, so don't go idle. Call the chorus wait_for_voice tool now and handle "
               "whatever the user says, exactly like a new instruction. If it returns intent silence, call it "
               "again. If it returns intent end, say bye in one short line as lead and stop. Don't say "
               "anything before calling it."),
}))
