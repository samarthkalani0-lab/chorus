"""Pure-text helpers (no audio deps, easy to unit test).

- speakable(): turn an agent's message into something worth hearing: no code, no
  long paths, no URLs, capped length.
- parse_command(): work out who the user is talking to and whether it is a stop.
- has_devanagari(): pick the Hindi phonemizer for mixed-script Hinglish.
"""
from __future__ import annotations

import re

from .config import AGENTS, ALIASES, VERB_ALIASES

DEVANAGARI = re.compile(r"[ऀ-ॿ]")

STOP_WORDS = [
    "stop", "stop it", "halt", "cancel", "abort", "pause", "hold on", "wait", "enough", "shut up", "quiet",
    "ruko", "ruk jao", "rukk", "bas", "bas karo", "band karo", "chup", "chup karo", "rehne do",
    "रुको", "रुक जाओ", "बस", "बस करो", "बंद करो", "चुप", "रहने दो",
]
RESUME_WORDS = ["continue", "go on", "resume", "carry on", "chalo", "chalu karo", "aage badho", "चलो", "आगे बढ़ो"]


def has_devanagari(text: str) -> bool:
    return bool(DEVANAGARI.search(text))


def _ext_word(m: re.Match) -> str:
    return f"{m.group(1)} dot {m.group(2)}"


def speakable(text: str, max_words: int = 45) -> str:
    t = text or ""
    # Code blocks are never read aloud.
    t = re.sub(r"```.*?```", " (code on screen) ", t, flags=re.S)
    t = re.sub(r"`([^`]{0,30})`", r"\1", t)            # short inline code: keep the word
    t = re.sub(r"`[^`]*`", " (code on screen) ", t)      # long inline code: drop
    t = re.sub(r"https?://\S+", " a link ", t)
    # Paths: keep only the file name. src/lib/parser.js:42 -> parser dot js line 42
    t = re.sub(r"(?:[\w.-]+/)+([\w-]+)\.(\w{1,5})(?::(\d+))?",
               lambda m: f"{m.group(1)} dot {m.group(2)}" + (f" line {m.group(3)}" if m.group(3) else ""), t)
    t = re.sub(r"\b([\w-]+)\.(py|js|ts|tsx|jsx|md|json|toml|yaml|yml|go|rs|java|rb|sh|css|html)\b", _ext_word, t)
    t = re.sub(r"[#*_>|~]+", " ", t)                    # markdown symbols
    t = re.sub(r"\s*[-•]\s+", ". ", t)                  # bullets become sentences
    t = re.sub(r"\s+", " ", t).strip(" .")
    t = re.sub(r"(\. )+", ". ", t)
    words = t.split()
    if len(words) > max_words:
        cut = " ".join(words[:max_words])
        # End on a sentence boundary if one is close.
        last = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "), cut.rfind("। "))
        t = cut[: last + 1] if last > len(cut) * 0.5 else cut + "…"
        t += " Details are on screen."
    return t


def _norm(s: str) -> str:
    s = s.lower()
    s = re.sub(r"[^\wऀ-ॿ\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _contains(hay: str, needle: str) -> bool:
    return re.search(rf"(?<![\wऀ-ॿ]){re.escape(needle)}(?![\wऀ-ॿ])", hay) is not None


def parse_command(text: str) -> dict:
    """Who is addressed and what kind of command it is.

    "Tester, stop"            -> {"to": ["tester"], "intent": "stop"}
    "coder aur tester ruko"   -> {"to": ["coder", "tester"], "intent": "stop"}
    "sab log ruko" / "stop"   -> {"to": ["all"], "intent": "stop"}
    "planner, plan the login" -> {"to": ["planner"], "intent": "message"}
    """
    n = _norm(text)
    words = n.split()
    head = " ".join(words[:6])  # names are normally said up front
    matched = {}
    for agent in AGENTS:
        if agent == "lead":
            continue
        for alias in ALIASES[agent]:
            if _contains(head, alias):
                # "test" / "review" / "debug" ... are also ordinary words; only count them as names
                # when they are the first word ("test, stop") to avoid "run the test" -> tester.
                if alias in VERB_ALIASES and not _contains(" ".join(words[:1]), alias):
                    continue
                matched[agent] = alias
                break
    # Drop a match that is only part of another agent's longer name: "dev ops, stop" is devops,
    # not coder ("dev") as well.
    to = [a for a, al in matched.items()
          if not any(o != a and al != ol and _contains(ol, al) for o, ol in matched.items())]
    lead_called = any(_contains(head, a) for a in ALIASES["lead"])
    # "all" aliases: used to mean everyone (sab, सब, everyone, team, सब लोग)
    all_aliases = ["all", "everyone", "sab", "सब", "sab log", "सब लोग", "team", "टीम"]
    all_called = any(_contains(head, a) for a in all_aliases)
    is_stop = any(_contains(n, w) for w in STOP_WORDS) and len(words) <= 8
    is_resume = any(_contains(n, w) for w in RESUME_WORDS) and len(words) <= 6
    if not to:
        # For stop: "all" if lead/everyone called or short command. For resume: "all" if everyone called.
        # Otherwise lead if lead called, empty otherwise (defaults to lead at return).
        if is_stop:
            to = ["all"] if (all_called or lead_called or len(words) <= 3) else (["lead"] if lead_called else [])
        elif is_resume:
            to = ["all"] if all_called else (["lead"] if lead_called else [])
        else:
            to = ["lead"] if lead_called else []
    intent = "stop" if is_stop else ("resume" if is_resume else "message")
    return {"to": to or ["lead"], "intent": intent, "text": text.strip()}
