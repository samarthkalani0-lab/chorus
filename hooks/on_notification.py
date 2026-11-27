#!/usr/bin/env python3
"""Notification hook: when Claude Code is waiting on you (permission prompt, idle), the lead says so out
loud, so you can keep your eyes off the screen. Queued through ~/.voice-team/inbox (spoken by the MCP server)."""
import json
import os
import sys
import time
from pathlib import Path

home = Path(os.environ.get("VOICE_TEAM_HOME", Path.home() / ".voice-team"))
try:
    data = json.load(sys.stdin)
except Exception:
    data = {}
msg = (data.get("message") or "").lower()
if "permission" in msg:
    text = "I need your go-ahead on screen before I can continue."
elif "waiting" in msg or "idle" in msg:
    text = "I'm waiting for you."
else:
    sys.exit(0)
(home / "inbox").mkdir(parents=True, exist_ok=True)
(home / "inbox" / f"{time.time():.3f}.json").write_text(json.dumps({"agent": "lead", "text": text}))
