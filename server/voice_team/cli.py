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
        "architect": "Architect. I decide how the pieces fit before anyone builds them.",
        "frontend": "Frontend. Screens, components and styling are mine.",
        "backend": "Backend. I build the server logic and the jobs behind it.",
        "database": "Database. Schemas, queries and migrations, done safely.",
        "api": "A P I. I design the endpoints and keep the contract clean.",
        "devops": "DevOps. Builds, pipelines and deploy config.",
        "debugger": "Debugger. Give me a crash and I'll find the root cause.",
        "performance": "Performance. I measure first, then make it faster.",
        "accessibility": "Accessibility. I make sure everyone can use what we ship.",
        "refactorer": "Refactorer. Same behaviour, cleaner code.",
        "dependencies": "Dependencies. I keep packages current and safe.",
        "localizer": "Localizer. I get the app ready for every language.",
        "release": "Release. Versions, changelog and a clean ship.",
    },
    "hinglish": {
        "lead": "मैं lead हूँ। Team को मैं चलाऊँगी, और आपको update देती रहूँगी।",
        "planner": "Planner बोल रहा हूँ। काम को छोटे steps में तोड़ता हूँ।",
        "coder": "मैं coder हूँ। Code लिखता और fix करता हूँ।",
        "reviewer": "Reviewer हूँ। हर diff merge से पहले मैं पढ़ती हूँ।",
        "tester": "Tester यहाँ! Tests चलाता हूँ, और बताता हूँ क्या टूटा।",
        "security": "Security. Secrets, injection और risky dependencies मैं पकड़ता हूँ।",
        "docs": "Docs वाली हूँ। Readme और comments update रखती हूँ।",
        "architect": "Architect हूँ। Build से पहले design मैं तय करता हूँ।",
        "frontend": "Frontend वाली हूँ। Screens और components मेरे ज़िम्मे।",
        "backend": "Backend. Server logic और APIs के पीछे का काम मेरा है।",
        "database": "Database. Schema, queries और migrations, safely।",
        "api": "API designer हूँ। Endpoints clean और consistent रखती हूँ।",
        "devops": "DevOps. Build, pipeline और deploy config मैं संभालता हूँ।",
        "debugger": "Debugger. Crash दो, root cause मैं ढूँढूँगा।",
        "performance": "Performance. पहले measure, फिर fast।",
        "accessibility": "Accessibility. हर user app use कर सके, ये मैं देखती हूँ।",
        "refactorer": "Refactorer. Behaviour same, code साफ़।",
        "dependencies": "Dependencies. Packages updated और safe रखती हूँ।",
        "localizer": "Localizer. App को हर भाषा के लिए ready करती हूँ।",
        "release": "Release. Version, changelog और clean ship।",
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
    cfg = config.load()
    # Download the voice and speech models now, so the first time you talk to the team is instant.
    print("   getting voice + speech models ready (first time only, about 2-3 minutes)...", flush=True)
    try:
        from . import tts as tts_mod

        tts_mod.make(cfg).synth("lead", "Ready.")
        print(ok(True), "voices ready")
    except Exception as e:
        print(ok(False), "voices:", e)
    try:
        from . import stt as stt_mod

        stt_mod.make(cfg)
        print(ok(True), "speech recognition ready")
    except Exception as e:
        print(ok(False), "speech recognition:", e)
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
    from . import ears

    print("Chorus is listening. Say an agent's name first. Ctrl+C to quit.")
    ears.run(config.load(), log=lambda m: print(m, flush=True))

if __name__ == "__main__":
    main()
