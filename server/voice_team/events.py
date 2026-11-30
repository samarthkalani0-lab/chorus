"""Tiny append-only event log shared by the MCP server, hooks and the Stage view.

Stdlib only, so Claude Code hooks can import it with the system python.
Each line in ~/.voice-team/events.jsonl is one event:
  {"t": 1700000000.12, "agent": "coder", "kind": "focus", "action": "edit",
   "file": "/abs/path/app.py", "line": 42, "root": "/abs/project", "text": "..."}
kinds: focus (read | edit | write | search | run), speak, status
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .config import HOME

EVENTS = HOME / "events.jsonl"
MAX_BYTES = 5_000_000


def emit(agent: str, kind: str, **fields) -> dict:
    ev = {"t": round(time.time(), 3), "agent": agent, "kind": kind, **{k: v for k, v in fields.items() if v is not None}}
    try:
        HOME.mkdir(parents=True, exist_ok=True)
        if EVENTS.exists() and EVENTS.stat().st_size > MAX_BYTES:
            EVENTS.replace(EVENTS.with_suffix(".old.jsonl"))
        with open(EVENTS, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return ev


def line_of(path: str, needle: str) -> int | None:
    """1-based line where `needle` starts in the file, if found."""
    if not needle:
        return None
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    i = text.find(needle)
    return None if i < 0 else text.count("\n", 0, i) + 1


def agent_from_hook(data: dict) -> str:
    """Claude Code puts the sub-agent in agent_type ("chorus:tester"); the main session is lead."""
    from .config import AGENTS

    a = (data.get("agent_type") or "").split(":")[-1].lower()
    return a if a in AGENTS else "lead"  # only known agents: names end up in the Stage page


def project_root(cwd: str | None) -> str:
    p = Path(cwd or os.getcwd()).resolve()
    for q in [p, *p.parents]:
        if (q / ".git").exists():
            return str(q)
    return str(p)
