"""Team roster, voice assignments and user settings.

User overrides live in ~/.voice-team/config.json (created on first run).
Every agent gets a different voice in every engine, so you can tell who is talking
with your eyes closed.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

HOME = Path(os.environ.get("VOICE_TEAM_HOME", Path.home() / ".voice-team"))
CONTROL_DIR = HOME / "control"
INBOX_DIR = HOME / "inbox"
MODELS_DIR = HOME / "models"
CONFIG_PATH = HOME / "config.json"

AGENTS = ["lead", "planner", "coder", "reviewer", "tester", "security", "docs"]

# Names people actually say, including Hindi / Hinglish forms and common mishearings.
ALIASES = {
    "lead": ["lead", "leader", "boss", "captain", "team", "everyone", "sab", "सब", "लीड", "टीम"],
    "planner": ["planner", "plan", "planer", "प्लानर"],
    "coder": ["coder", "coda", "kodar", "developer", "dev", "कोडर"],
    "reviewer": ["reviewer", "review", "रिव्यूअर"],
    "tester": ["tester", "testa", "fester", "taster", "test", "टेस्टर"],
    "security": ["security", "secure", "sec", "सिक्योरिटी"],
    "docs": ["docs", "doc", "documentation", "writer", "डॉक्स"],
}

# Kokoro v1.0 ships 54 voices (verified). English mode: seven clearly different voices.
# Hindi/Hinglish mode: Kokoro has 4 Hindi voices (hf_alpha, hf_beta, hm_omega, hm_psi);
# the other three agents get a Hindi voice blended with an English one ("a:b:weight")
# plus a different speed, so all seven still sound distinct.
DEFAULTS = {
    "engine": "kokoro",          # kokoro | openai | elevenlabs | sarvam | say
    "language": "en",            # en | hinglish | hi
    "stt": {
        "engine": "whisper",     # whisper (local faster-whisper) | sarvam | none
        "model": "auto",         # auto (base.en for English, small for Hindi) | tiny | base | small | medium | large-v3
        "silence_seconds": 0.6,
        "max_seconds": 30,
        "energy_threshold": 0.012,
        "input_mode": "vad",     # vad (talk, pause to finish) | ptt (hold key, needs pynput)
        "ptt_key": "alt_r",
    },
    "earcons": True,             # short per-agent tone before an agent speaks
    "barge_in": False,           # stop speech when mic hears you (use headphones)
    "cursor": True,              # prefix speak() results with a per-agent emoji marker
    "max_spoken_words": 45,
    # Stage: live view where each agent has its own cursor on the files it reads and edits.
    "stage": {"enabled": False, "port": 7788, "open_browser": True},
    "kokoro": {
        "model": "kokoro-v1.0.int8.onnx",
        "voices_file": "voices-v1.0.bin",
        "voices": {
            "en": {
                "lead":     {"voice": "af_heart",   "speed": 1.0},
                "planner":  {"voice": "bm_george",  "speed": 1.0},
                "coder":    {"voice": "am_michael", "speed": 1.05},
                "reviewer": {"voice": "bf_emma",    "speed": 1.0},
                "tester":   {"voice": "am_puck",    "speed": 1.1},
                "security": {"voice": "am_onyx",    "speed": 0.95},
                "docs":     {"voice": "af_nova",    "speed": 1.0},
            },
            "hi": {
                "lead":     {"voice": "hf_alpha", "speed": 1.0},
                "planner":  {"voice": "hm_omega", "speed": 1.0},
                "coder":    {"voice": "hm_psi",   "speed": 1.05},
                "reviewer": {"voice": "hf_beta",  "speed": 1.0},
                "tester":   {"voice": "hm_psi:am_puck:0.6",   "speed": 1.15},
                "security": {"voice": "hm_omega:am_onyx:0.6", "speed": 0.9},
                "docs":     {"voice": "hf_beta:af_nova:0.6",  "speed": 1.05},
            },
        },
    },
    "openai": {"model": "gpt-4o-mini-tts", "voices": {
        "lead": "coral", "planner": "sage", "coder": "echo", "reviewer": "shimmer",
        "tester": "fable", "security": "onyx", "docs": "nova"}},
    "elevenlabs": {"model": "eleven_multilingual_v2", "voices": {
        # Fill in voice IDs from your ElevenLabs voice library.
        "lead": "", "planner": "", "coder": "", "reviewer": "", "tester": "", "security": "", "docs": ""}},
    "sarvam": {"model": "bulbul:v2", "language_code": "hi-IN", "voices": {
        "lead": "anushka", "planner": "abhilash", "coder": "karun", "reviewer": "manisha",
        "tester": "hitesh", "security": "arya", "docs": "vidya"}},
    "say": {"voices": {  # macOS built-in fallback, zero download
        "lead": "Samantha", "planner": "Daniel", "coder": "Rishi", "reviewer": "Karen",
        "tester": "Fred", "security": "Ralph", "docs": "Moira"}},
}

# Earcon pitch (Hz) per agent: a 120 ms two-note blip, so you know who is about to talk.
EARCONS = {"lead": (660, 880), "planner": (523, 659), "coder": (440, 554), "reviewer": (587, 740),
           "tester": (784, 988), "security": (330, 262), "docs": (698, 880)}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    for d in (HOME, CONTROL_DIR, INBOX_DIR, MODELS_DIR):
        d.mkdir(parents=True, exist_ok=True)
    user = {}
    if CONFIG_PATH.exists():
        try:
            user = json.loads(CONFIG_PATH.read_text())
        except json.JSONDecodeError:
            pass
    else:
        CONFIG_PATH.write_text(json.dumps({"engine": "kokoro", "language": "en"}, indent=2) + "\n")
    cfg = _merge(DEFAULTS, user)
    # Env overrides are handy for quick switches: VOICE_TEAM_ENGINE=say, VOICE_TEAM_LANGUAGE=hinglish
    cfg["engine"] = os.environ.get("VOICE_TEAM_ENGINE", cfg["engine"])
    cfg["language"] = os.environ.get("VOICE_TEAM_LANGUAGE", cfg["language"])
    return cfg


def save_user(key: str, value) -> None:
    user = json.loads(CONFIG_PATH.read_text()) if CONFIG_PATH.exists() else {}
    user[key] = value
    CONFIG_PATH.write_text(json.dumps(user, indent=2) + "\n")
