"""voice-team CLI   (chorus ears: always-on mic, talk while agents work)

  voice-team doctor                 check mic, speakers, models, API keys
  voice-team preview [--lang hinglish] [--out team.wav]
                                    every agent introduces itself in its own voice
  voice-team say <agent> <text>     speak one line (standalone, no Claude needed)
  voice-team stop [agent]           halt an agent (or all) from another terminal
  voice-team resume [agent]
  voice-team listen                 record once and print the transcript + parsed command
  voice-team stage [project_dir]    open the Stage view (live agent cursors + voices) on its own
  voice-team setup <client>         print the config to add Chorus to another app:
                                    cursor | vscode | codex | gemini | windsurf | claude-desktop | zed
"""
from __future__ import annotations

import json
import os
import sys
import time

from . import config
from .config import AGENTS, CONTROL_DIR, INBOX_DIR

INTROS = {
    "en": {
        "lead": "Lead here. I'll run the team and keep you posted.",
        "planner": "Planner. I break the work into small steps.",
        "coder": "Coder. I write and change the code.",
        "reviewer": "Reviewer. I read every diff before it lands.",
        "tester": "Tester. I run the tests and tell you what broke.",
        "security": "Security. I look for secrets, injections and risky dependencies.",
        "docs": "Docs. I keep the readme and comments up to date.",
    },
    "hinglish": {
        "lead": "मैं lead हूँ। Team को मैं चलाऊँगी, और आपको update देती रहूँगी।",
        "planner": "Planner बोल रहा हूँ। काम को छोटे steps में तोड़ता हूँ।",
        "coder": "मैं coder हूँ। Code लिखता और fix करता हूँ।",
        "reviewer": "Reviewer हूँ। हर diff merge से पहले मैं पढ़ती हूँ।",
        "tester": "Tester यहाँ! Tests चलाता हूँ, और बताता हूँ क्या टूटा।",
        "security": "Security. Secrets, injection और risky dependencies मैं पकड़ता हूँ।",
        "docs": "Docs वाली हूँ। Readme और comments update रखती हूँ।",
    },
}


def _preview(args):
    import numpy as np
    import soundfile as sf

    from . import tts as tts_mod
    from .audio import earcon

    lang = "en"
    out = None
    if "--lang" in args:
        lang = args[args.index("--lang") + 1]
    if "--out" in args:
        out = args[args.index("--out") + 1]
    cfg = config.load()
    cfg["language"] = lang
    engine = tts_mod.make(cfg)
    parts, sr = [], 24000
    for a in AGENTS:
        line = INTROS["hinglish" if lang in ("hinglish", "hi") else "en"][a]
        audio, sr = engine.synth(a, line)
        parts += [earcon(a, sr), audio, np.zeros(int(sr * 0.35), dtype=np.float32)]
        print(f"{a:9s} {line}")
    full = np.concatenate(parts)
    if out:
        sf.write(out, full, sr)
        print("wrote", out)
    else:
        import sounddevice as sd

        sd.play(full, sr)
        sd.wait()


def _doctor():
    ok = lambda b: "ok " if b else "-- "
    print(ok(sys.version_info >= (3, 10)), "python", sys.version.split()[0])
    try:
        import sounddevice as sd

        print(ok(True), "audio devices: in =", sd.query_devices(kind="input")["name"],
              "| out =", sd.query_devices(kind="output")["name"])
    except Exception as e:
        print(ok(False), "audio:", e, "(macOS: brew install portaudio; allow mic for your terminal)")
    m = config.MODELS_DIR
    print(ok((m / "kokoro-v1.0.int8.onnx").exists()), "kokoro model in", m, "(downloads on first speak)")
    print(ok((m / "whisper").exists()), "whisper model (downloads on first listen)")
    for k in ("OPENAI_API_KEY", "ELEVENLABS_API_KEY", "SARVAM_API_KEY"):
        print(ok(bool(os.environ.get(k))), k, "(optional)")
    try:
        import pynput  # noqa: F401

        print(ok(True), "pynput (push-to-talk)")
    except Exception:
        print(ok(False), "pynput not installed (only needed for input_mode=ptt)")
    print("config:", config.CONFIG_PATH)


def _setup(client: str):
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    run = str(root / "bin" / "run-server.sh")
    agents_md = root / "AGENTS.md"
    snippets = {
        "cursor": ("~/.cursor/mcp.json (or .cursor/mcp.json in a project)",
                   json.dumps({"mcpServers": {"chorus": {"command": run}}}, indent=2)),
        "vscode": (".vscode/mcp.json (GitHub Copilot agent mode)",
                   json.dumps({"servers": {"chorus": {"type": "stdio", "command": run}}}, indent=2)),
        "windsurf": ("~/.codeium/windsurf/mcp_config.json",
                     json.dumps({"mcpServers": {"chorus": {"command": run}}}, indent=2)),
        "claude-desktop": ("~/Library/Application Support/Claude/claude_desktop_config.json",
                           json.dumps({"mcpServers": {"chorus": {"command": run}}}, indent=2)),
        "gemini": ("~/.gemini/settings.json",
                   json.dumps({"mcpServers": {"chorus": {"command": run}}}, indent=2)),
        "zed": ("Zed settings.json",
                json.dumps({"context_servers": {"chorus": {"command": {"path": run, "args": []}}}}, indent=2)),
        "codex": ("~/.codex/config.toml", f'[mcp_servers.chorus]\ncommand = "{run}"\nargs = []'),
    }
    if client not in snippets:
        print("usage: voice-team setup <" + "|".join(snippets) + ">")
        return
    where, body = snippets[client]
    print(f"# 1. Add this to {where}\n{body}\n")
    print(f"# 2. Give the app the team rules: copy {agents_md} into your project as AGENTS.md")
    print("#    (Cursor: .cursor/rules/chorus.mdc, Gemini CLI: GEMINI.md, Copilot: .github/copilot-instructions.md)")
    print('# 3. Optional live cursors: set "stage": {"enabled": true} in ~/.voice-team/config.json,')
    print("#    or run `bin/voice-team stage` in your project.")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    cmd = args.pop(0) if args else "help"
    config.load()
    if cmd == "doctor":
        _doctor()
    elif cmd == "preview":
        _preview(args)
    elif cmd == "stop":
        target = args[0] if args else "all"
        for a in (AGENTS[1:] if target == "all" else [target]):
            (CONTROL_DIR / f"halt_{a}").write_text("stopped from terminal")
        (CONTROL_DIR / "stop_audio").write_text(str(time.time()))
        print("halted", target)
    elif cmd == "resume":
        target = args[0] if args else "all"
        for a in (AGENTS if target == "all" else [target]):
            (CONTROL_DIR / f"halt_{a}").unlink(missing_ok=True)
        print("resumed", target)
    elif cmd == "say":
        agent, text = args[0], " ".join(args[1:])
        if os.environ.get("VOICE_TEAM_VIA_SERVER"):  # let a running server speak it
            (INBOX_DIR / f"{time.time():.3f}.json").write_text(json.dumps({"agent": agent, "text": text}))
            return
        import sounddevice as sd

        from . import tts as tts_mod

        audio, sr = tts_mod.make(config.load()).synth(agent, text)
        sd.play(audio, sr)
        sd.wait()
    elif cmd == "stage":
        from . import events, stage

        root = os.path.abspath(args[0]) if args else events.project_root(os.getcwd())
        stage.add_root(root)
        cfg = config.load()
        url = stage.start(cfg.get("stage", {}).get("port", 7788), open_browser=True)
        events.emit("lead", "focus", action="read", root=root)
        print(f"Chorus Stage on {url} for {root}  (Ctrl+C to stop)")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
    elif cmd == "setup":
        _setup(args[0] if args else "")
    elif cmd == "ears":
        _ears()
    elif cmd == "listen":
        from . import audio, stt
        from .text import parse_command

        cfg = config.load()
        print("speak now…")
        heard = stt.make(cfg).transcribe(audio.record(cfg))
        print(json.dumps({"heard": heard, **parse_command(heard)}, ensure_ascii=False, indent=1))
    else:
        print(__doc__)


def _ears():
    """Always-on mic: talk to the team while they work, no Enter needed.
    "Coder, ruko" halts the coder; "Coder, add a streak counter" reaches the coder at its next check-in;
    a line with no name goes to every working agent. Pauses while an agent is speaking."""
    from . import audio, stt
    from .text import parse_command

    cfg = config.load()
    ear = stt.make(cfg)
    speaking = CONTROL_DIR / "speaking"
    print("Chorus is listening. Say an agent's name first. Ctrl+C to quit.")
    while True:
        try:
            while speaking.exists():
                time.sleep(0.2)
            clip = audio.record(cfg)
            if speaking.exists():
                continue
            heard = (ear.transcribe(clip) or "").strip()
        except KeyboardInterrupt:
            print("\nbye")
            return
        if len(heard) < 3:
            continue
        cmd = parse_command(heard)
        names = [a for a in cmd["to"] if a != "lead"]
        everyone = not names or "all" in cmd["to"]
        targets = AGENTS[1:] if everyone else names
        if cmd["intent"] == "stop":
            for a in targets:
                (CONTROL_DIR / f"halt_{a}").write_text("stopped by voice: " + heard)
            (CONTROL_DIR / "stop_audio").write_text(str(time.time()))
            print(f"[{time.strftime('%H:%M:%S')}] stop -> {', '.join(targets)}: {heard}")
        else:
            for a in targets:
                (CONTROL_DIR / f"halt_{a}").unlink(missing_ok=True)
                (CONTROL_DIR / f"msg_{a}").write_text(heard)
            (CONTROL_DIR / "stop_audio").write_text(str(time.time()))
            print(f"[{time.strftime('%H:%M:%S')}] to {', '.join(targets)}: {heard}")


if __name__ == "__main__":
    main()
