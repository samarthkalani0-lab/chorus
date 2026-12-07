"""MCP server: the team's mouth and ears.

Tools
  speak(agent, text)        say a short line in that agent's voice (queued, agents take turns)
  listen()                  record the user, transcribe, and say who they addressed / if it was a stop
  converse(agent, text)     speak, wait, then listen: one turn of the hands-free loop
  stop(agent) / resume()    interrupt an agent by name ("tester, stop") or everyone
  check_in(agent)           sub-agents call this between steps; returns STOP if the user halted them
  team_status()             who is halted, who spoke last and what they said
  set_language(language)    en | hinglish | hi (switches the voice table)
  focus(agent, file, ...)   move an agent's cursor on the Stage view (any MCP client)
  open_stage()              start the Stage view and return its URL
"""
from __future__ import annotations

import json
import threading
import time

from mcp.server.fastmcp import FastMCP

import os

from . import audio, config, events, stage, stt as stt_mod, tts as tts_mod
from .config import AGENTS
from .text import parse_command, speakable
from .tts import log

mcp = FastMCP("chorus")
CFG = config.load()

_state = {"tts": None, "stt": None, "speaker": None}
_lock = threading.Lock()


def speaker() -> audio.Speaker:
    with _lock:
        if _state["speaker"] is None:
            _state["tts"] = tts_mod.make(CFG)
            _state["speaker"] = audio.Speaker(_state["tts"], CFG)
        return _state["speaker"]


def stt():
    with _lock:
        if _state["stt"] is None:
            _state["stt"] = stt_mod.make(CFG)
        return _state["stt"]


def _agent(name: str) -> str:
    name = (name or "lead").lower().strip()
    return name if name in AGENTS else "lead"


@mcp.tool()
def speak(agent: str, text: str, wait: bool = False) -> str:
    """Say a SHORT line out loud in this agent's own voice. Use for status, handoffs and summaries,
    never for code. agent: lead | planner | coder | reviewer | tester | security | docs | architect | frontend |
    backend | database | api | devops | debugger | performance | accessibility | refactorer |
    dependencies | localizer | release.
    Keep it to one or two sentences; long text is trimmed and the rest stays on screen."""
    a = _agent(agent)
    if a != "lead" and audio.halted(a):
        return f"{a} is halted by the user; not speaking. Stop work and report to lead."
    line = speakable(text, CFG["max_spoken_words"])
    speaker().say(a, line, wait=wait)
    if CFG.get("cursor"):
        return f"{audio.CURSOR_MARKERS.get(a, '▶')} {a} said: {line}"
    return f"{a} said: {line}"


@mcp.tool()
def listen(max_seconds: float = 0) -> str:
    """Record the user (talk, then pause to finish) and transcribe. Returns JSON with
    heard (text), to (agents addressed, or ['all']), intent (message | stop | resume).
    Stops are applied immediately: the named agents are halted before this returns."""
    sp = speaker()
    while sp.speaking or not sp.q.empty():  # don't record our own voice
        threading.Event().wait(0.1)
    try:
        engine = stt()
    except Exception as e:
        return json.dumps({"heard": "", "error": f"speech recognition failed to load: {e}"})
    if engine is None:
        return json.dumps({"heard": "", "error": "stt disabled; type or dictate (Wispr Flow) instead"})
    try:
        flag = config.CONTROL_DIR / "lead_listening"
        flag.write_text("1")
        try:
            pcm = audio.record(CFG, max_seconds or None)
        finally:
            flag.unlink(missing_ok=True)
    except Exception as e:
        return json.dumps({"heard": "", "error": str(e)})
    heard = engine.transcribe(pcm)
    if not heard:
        return json.dumps({"heard": "", "intent": "silence"})
    cmd = parse_command(heard)
    _apply(cmd)
    _ack(cmd)
    return json.dumps({"heard": heard, "to": cmd["to"], "intent": cmd["intent"], "acknowledged": True},
                      ensure_ascii=False)


BYE = ("goodbye", "good bye", "bye chorus", "that's all", "that is all", "we're done", "we are done",
       "stop listening", "go to sleep", "bas itna hi", "bas itna", "alvida", "chalo bye")
SESSION = config.CONTROL_DIR / "voice_session"


@mcp.tool()
def wait_for_voice(max_minutes: float = 5) -> str:
    """Voice mode idle state: wait (up to max_minutes) until the user starts talking, then record
    until they pause and transcribe. Call this whenever you have nothing left to do, instead of
    ending your turn, so the user can always just talk to you. Returns JSON like listen():
    heard, to, intent (message | stop | resume | silence | end). intent end = the user said
    goodbye: say bye in one line and finish; voice mode is off until /chorus:start again."""
    sp = speaker()
    while sp.speaking or not sp.q.empty():
        threading.Event().wait(0.1)
    try:
        engine = stt()
    except Exception as e:
        SESSION.unlink(missing_ok=True)
        return json.dumps({"heard": "", "intent": "end", "error": f"speech recognition failed to load: {e}"})
    if engine is None:
        SESSION.unlink(missing_ok=True)
        return json.dumps({"heard": "", "intent": "end", "error": "stt disabled"})
    flag = config.CONTROL_DIR / "lead_listening"
    deadline = time.time() + max(0.5, max_minutes) * 60
    heard = ""
    try:
        flag.write_text("1")
        while time.time() < deadline and not heard:
            pcm = audio.record(CFG, None, wait_seconds=min(60, max(1, deadline - time.time())))
            if pcm.size:
                heard = (engine.transcribe(pcm) or "").strip()
                if len(heard) < 3:
                    heard = ""
    except Exception as e:
        SESSION.unlink(missing_ok=True)
        return json.dumps({"heard": "", "intent": "end", "error": str(e)})
    finally:
        flag.unlink(missing_ok=True)
    if not heard:
        n = int(_read(config.CONTROL_DIR / "idle_waits") or 0) + 1
        (config.CONTROL_DIR / "idle_waits").write_text(str(n))
        if n >= 12:  # an hour of quiet: stop holding the session open
            SESSION.unlink(missing_ok=True)
            return json.dumps({"heard": "", "intent": "end", "note": "no one spoke for an hour; voice mode paused"})
        return json.dumps({"heard": "", "intent": "silence", "note": "still waiting; call wait_for_voice again"})
    (config.CONTROL_DIR / "idle_waits").unlink(missing_ok=True)
    try:
        events.emit("lead", "heard", text=heard)
    except Exception:
        pass
    low = heard.lower()
    if any(b in low for b in BYE):
        SESSION.unlink(missing_ok=True)
        return json.dumps({"heard": heard, "intent": "end"}, ensure_ascii=False)
    cmd = parse_command(heard)
    _apply(cmd)
    _ack(cmd)
    return json.dumps({"heard": heard, "to": cmd["to"], "intent": cmd["intent"], "acknowledged": True},
                      ensure_ascii=False)


def _read(p):
    try:
        return p.read_text().strip()
    except OSError:
        return ""


ACKS = {
    "en": ["Got it.", "On it.", "Okay, working on it.", "Sure, give me a moment.", "Heard you."],
    "hinglish": ["Haan, samajh gaya.", "Theek hai, kaam shuru.", "Got it, abhi karte hain.", "Okay, ek second."],
}
_ack_i = [0]


def _ack(cmd: dict, who: str = "lead") -> None:
    """Say a tiny line right after hearing the user, so silence never feels like lag."""
    if not CFG.get("ack", True):
        return
    if cmd.get("intent") == "stop":
        line = "Okay, stopping." if CFG.get("language") == "en" else "Theek hai, ruk gaye."
    else:
        pool = ACKS["en" if CFG.get("language") == "en" else "hinglish"]
        line = pool[_ack_i[0] % len(pool)]
        _ack_i[0] += 1
    try:
        speaker().say(who, line, wait=False)
    except Exception:
        pass


def _apply(cmd: dict) -> None:
    if cmd["intent"] == "stop":
        for a in cmd["to"]:
            if a == "lead":
                speaker().stop()
            else:
                audio.set_halt(a, True, f"user said: {cmd['text']}")
                speaker().stop(None if a == "all" else a)
    elif cmd["intent"] == "resume":
        for a in cmd["to"]:
            audio.set_halt("all" if a in ("all", "lead") else a, False)


@mcp.tool()
def converse(agent: str, text: str, listen_after: bool = True) -> str:
    """One turn of the hands-free loop: speak `text` as `agent`, wait for it to finish, then listen
    for the user's reply (same JSON as listen)."""
    speak(agent, text, wait=True)
    return listen() if listen_after else "spoken"


@mcp.tool()
def stop(agent: str = "all", reason: str = "") -> str:
    """Interrupt an agent by name (or 'all'): cuts its speech now and halts it at its next check_in."""
    a = agent.lower().strip()
    a = a if a in AGENTS or a == "all" else "all"
    if a != "lead":
        audio.set_halt(a, True, reason or "stopped by user")
    speaker().stop(None if a in ("all", "lead") else a)
    return f"halted {a}"


@mcp.tool()
def resume(agent: str = "all") -> str:
    """Clear a halt so the agent (or everyone) can work and speak again."""
    a = agent.lower().strip()
    audio.set_halt(a if a in AGENTS else "all", False)
    return f"resumed {a}"


@mcp.tool()
def check_in(agent: str) -> str:
    """Sub-agents: call this between steps (before each edit, test run or long command).
    Returns 'continue', or 'STOP: <reason>' meaning the user halted you: stop immediately,
    don't make more changes, and return a one-line summary of where you got to."""
    a = _agent(agent)
    msg = config.CONTROL_DIR / f"msg_{a}"
    if msg.exists() and not audio.halted(a):
        said = msg.read_text()
        msg.unlink(missing_ok=True)
        return ("USER SAID TO YOU (by voice, just now): " + said + "\nSay one short line acknowledging it with "
                "speak, then follow it before you continue.")
    if audio.halted(a):
        p = config.CONTROL_DIR / f"halt_{a}"
        return "STOP: " + (p.read_text() if p.exists() else "user stopped everyone")
    return "continue"


@mcp.tool()
def team_status() -> str:
    """Who is halted, who is speaking, and the last thing each agent said."""
    sp = speaker()
    return json.dumps({"language": CFG["language"], "engine": CFG["engine"], "speaking": sp.speaking,
                       "halted": [a for a in AGENTS if audio.halted(a)], "last_said": sp.last_said},
                      ensure_ascii=False, indent=1)


@mcp.tool()
def set_language(language: str) -> str:
    """Switch spoken language: en, hinglish, or hi. Saved for next time."""
    lang = language.lower().strip()
    if lang not in ("en", "hinglish", "hi"):
        return "use en, hinglish or hi"
    CFG["language"] = lang
    config.save_user("language", lang)
    if _state["tts"] is not None and hasattr(_state["tts"], "lang"):
        _state["tts"].lang = lang
    if _state["stt"] is not None and hasattr(_state["stt"], "lang"):
        _state["stt"].lang = lang
    return f"language set to {lang}"


@mcp.tool()
def focus(agent: str, file: str = "", action: str = "read", line: int = 1, note: str = "") -> str:
    """Show where an agent is working on the Stage view (its coloured cursor moves there).
    Call before reading, editing or running something. action: read | edit | write | search | run.
    file: absolute path or path relative to the project. note: command or search text (optional).
    Claude Code reports this automatically through a hook; other clients should call it."""
    a = _agent(agent)
    if action not in ("read", "edit", "write", "search", "run"):
        action = "read"
    root = events.project_root(os.getcwd())
    path = file if (not file or os.path.isabs(file)) else os.path.join(root, file)
    stage.add_root(root)
    events.emit(a, "focus", action=action, file=path or None, line=max(1, int(line or 1)), root=root, text=note or None)
    return f"{a} cursor -> {action} {os.path.basename(path) if path else note}"


@mcp.tool()
def open_stage() -> str:
    """Start the Stage view (live agent cursors + voices) and open it in the browser. Returns the URL."""
    st = CFG.get("stage", {})
    stage.add_root(events.project_root(os.getcwd()))
    return "Stage: " + stage.start(st.get("port", 7788), open_browser=st.get("open_browser", True))


def main():
    threading.Thread(target=lambda: _safe(_warm), daemon=True).start()  # warm TTS + STT in background
    if CFG.get("ears", True):  # always-on mic: talk to agents while they work
        from . import ears
        (config.CONTROL_DIR / "lead_listening").unlink(missing_ok=True)
        def heard(cmd):
            names = [a for a in cmd.get("to", []) if a not in ("lead", "all")]
            _ack(cmd, names[0] if len(names) == 1 else "lead")
            if cmd.get("intent") == "stop":
                speaker().stop()
        threading.Thread(target=lambda: _safe(lambda: ears.run(CFG, on_heard=heard)), daemon=True).start()
    st = CFG.get("stage", {})
    if st.get("enabled"):
        stage.add_root(events.project_root(os.getcwd()))
        _safe(lambda: stage.start(st.get("port", 7788), open_browser=st.get("open_browser", True)))
    mcp.run()


def _warm():
    sp = speaker()
    try:
        sp.tts.synth("lead", "Ready.")  # first synth is slow (model load + JIT); do it now, silently
    except Exception as e:
        log(f"tts warm-up: {e}")
    stt()


def _safe(fn):
    try:
        fn()
    except Exception as e:
        log(f"warm-up failed: {e}")


if __name__ == "__main__":
    main()
