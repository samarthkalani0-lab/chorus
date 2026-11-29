"""Always-on mic ("ears"): talk to the team while they work, no Enter needed.

"Coder, ruko" halts the coder; "Coder, add a streak counter" reaches the coder at its next check_in;
a line with no name goes to every agent. Pauses while an agent speaks or while the Lead itself is
listening (converse/listen), so nothing is heard twice. Never prints to stdout (that is the MCP channel).
"""
from __future__ import annotations

import sys
import time

from .config import AGENTS, CONTROL_DIR


def _log(msg: str) -> None:
    print(f"[ears {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def busy() -> bool:
    return (CONTROL_DIR / "speaking").exists() or (CONTROL_DIR / "lead_listening").exists()


def handle(heard: str, cmd: dict | None = None) -> str:
    from .text import parse_command

    cmd = cmd or parse_command(heard)
    names = [a for a in cmd["to"] if a not in ("lead", "all")]
    targets = names or list(AGENTS[1:])
    if cmd["intent"] == "stop":
        for a in targets:
            (CONTROL_DIR / f"halt_{a}").write_text("stopped by voice: " + heard)
        result = f"stop -> {', '.join(targets)}"
    else:
        for a in targets:
            (CONTROL_DIR / f"halt_{a}").unlink(missing_ok=True)
            (CONTROL_DIR / f"msg_{a}").write_text(heard)
        result = f"to {', '.join(targets)}"
    (CONTROL_DIR / "stop_audio").write_text(str(time.time()))
    try:
        from . import events
        events.emit("lead", "heard", text=heard)
    except Exception:
        pass
    return result


def run(cfg: dict, log=_log, on_heard=None) -> None:
    from . import audio, stt

    CONTROL_DIR.mkdir(parents=True, exist_ok=True)
    ear = stt.make(cfg)
    speaking = CONTROL_DIR / "speaking"
    log("listening all the time. Say an agent's name first.")
    while True:
        try:
            # Keep listening even while an agent talks, so you can interrupt. While a voice is playing
            # we only act on stop commands ("coder, ruko"), so the agents' own words can't trigger anything else.
            while (CONTROL_DIR / "lead_listening").exists():
                time.sleep(0.2)
            talking = speaking.exists()
            clip = audio.record(cfg)
            talking = talking or speaking.exists()
            if (CONTROL_DIR / "lead_listening").exists():
                continue
            heard = (ear.transcribe(clip) or "").strip()
            if len(heard) < 3:
                continue
            from .text import parse_command
            cmd = parse_command(heard)
            if talking and cmd["intent"] != "stop":
                continue
            log(f"{handle(heard, cmd)}: {heard}")
            if on_heard:
                on_heard(cmd)
        except KeyboardInterrupt:
            return
        except Exception as e:
            log(f"error: {e}")
            time.sleep(2)
