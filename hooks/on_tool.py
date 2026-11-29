#!/usr/bin/env python3
"""PreToolUse hook (stdlib only): tells the Stage view where each agent's cursor is.

Read/Grep/Glob move the agent's cursor to a file, Edit/Write put it on the changed line,
Bash shows it at the terminal. Never blocks the tool: always exits 0 with no output.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
try:
    from voice_team.events import agent_from_hook, emit, line_of, project_root  # noqa: E402
except Exception:
    sys.exit(0)

try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(0)

tool = d.get("tool_name", "")
ti = d.get("tool_input") or {}
agent = agent_from_hook(d)
root = project_root(d.get("cwd"))
f = ti.get("file_path") or ti.get("notebook_path")

if tool == "Read" and f:
    emit(agent, "focus", action="read", file=f, line=int(ti.get("offset") or 1), root=root)
elif tool == "Edit" and f:
    emit(agent, "focus", action="edit", file=f, line=line_of(f, ti.get("old_string", "")) or 1, root=root,
         text=(ti.get("new_string") or "")[:1500])
elif tool == "MultiEdit" and f:
    first = (ti.get("edits") or [{}])[0]
    emit(agent, "focus", action="edit", file=f, line=line_of(f, first.get("old_string", "")) or 1, root=root)
elif tool in ("Write", "NotebookEdit") and f:
    emit(agent, "focus", action="write", file=f, line=1, root=root, text=(ti.get("content") or "")[:1500])
elif tool in ("Grep", "Glob"):
    emit(agent, "focus", action="search", file=ti.get("path"), text=ti.get("pattern"), root=root)
elif tool == "Bash":
    emit(agent, "focus", action="run", text=(ti.get("command") or "")[:200], root=root)
sys.exit(0)
