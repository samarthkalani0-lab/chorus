#!/usr/bin/env python3
"""UserPromptSubmit hook (stdlib only).

Works with typed prompts AND dictated ones (Claude Code voice input, Wispr Flow, macOS dictation):
1. You started a new turn, so whoever is talking goes quiet (barge-in).
2. "tester, stop" / "coder ruko" / "sab log bas karo" halts those agents right away, before
   Claude even reads the prompt, and tells Claude what happened.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from voice_team.config import AGENTS, CONTROL_DIR  # noqa: E402
from voice_team.text import parse_command  # noqa: E402

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
prompt = data.get("prompt", "")
CONTROL_DIR.mkdir(parents=True, exist_ok=True)
(CONTROL_DIR / "stop_audio").write_text(str(time.time()))

# /chorus:start turns on voice mode for this Claude session (the Stop hook keeps the Lead listening).
if "chorus:start" in prompt or "voice-team:start" in prompt:
    if "--type" in prompt:
        (CONTROL_DIR / "voice_session").unlink(missing_ok=True)
    else:
        (CONTROL_DIR / "voice_session").write_text(str(data.get("session_id", "")))
        (CONTROL_DIR / "idle_waits").unlink(missing_ok=True)

cmd = parse_command(prompt)
note = ""
if cmd["intent"] == "stop":
    targets = AGENTS[1:] if "all" in cmd["to"] or "lead" in cmd["to"] else cmd["to"]
    for a in targets:
        (CONTROL_DIR / f"halt_{a}").write_text(f"user said: {prompt.strip()[:80]}")
    note = (f"[voice-team] The user just halted: {', '.join(targets)}. Those agents will get STOP at their "
            "next check_in. Acknowledge out loud in one short line (speak as lead) and wait for the next instruction.")
elif cmd["intent"] == "resume":
    for a in (AGENTS if "all" in cmd["to"] or "lead" in cmd["to"] else cmd["to"]):
        (CONTROL_DIR / f"halt_{a}").unlink(missing_ok=True)
    note = f"[voice-team] The user resumed: {', '.join(cmd['to'])}."
elif cmd["to"] != ["lead"]:
    note = f"[voice-team] The user is addressing: {', '.join(cmd['to'])}. Route this to that agent."

if note:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": note}}))
