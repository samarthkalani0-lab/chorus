import os, sys, tempfile
os.environ.setdefault("VOICE_TEAM_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from voice_team.config import DEFAULTS, AGENTS
from voice_team.text import parse_command, speakable, has_devanagari

def test_stop_by_name():
    for s, who in [("Tester, stop", ["tester"]), ("coder ruko", ["coder"]), ("टेस्टर रुको", ["tester"]),
                   ("security, bas karo", ["security"]), ("coder and tester stop", ["coder", "tester"])]:
        c = parse_command(s); assert c["intent"] == "stop" and c["to"] == who, (s, c)

def test_stop_all():
    for s in ["stop", "sab log ruko", "everyone stop", "बस करो"]:
        c = parse_command(s); assert c["intent"] == "stop" and c["to"] == ["all"], (s, c)

def test_routing():
    assert parse_command("Planner, plan the login page")["to"] == ["planner"]
    assert parse_command("run the test suite and fix it")["to"] == ["lead"]       # 'test' as a verb
    assert parse_command("can you review this")["to"] == ["lead"]
    assert parse_command("reviewer, kya lag raha hai")["to"] == ["reviewer"]
    assert parse_command("please stop the server and redeploy it to staging now ok")["intent"] == "message"

def test_resume():
    c = parse_command("tester continue"); assert c["intent"] == "resume" and c["to"] == ["tester"]

def test_speakable():
    s = speakable("Fixed `parse()` in src/lib/parser.js:42.\n```js\nconst a = 1;\n```\nSee https://x.io/a")
    assert "src/" not in s and "const" not in s and "parser dot js line 42" in s and "http" not in s, s
    long = speakable(" ".join(["word"] * 100), 20)
    assert len(long.split()) < 30 and "on screen" in long

def test_unique_voices():
    k = DEFAULTS["kokoro"]["voices"]
    for lang in ("en", "hi"):
        vs = [k[lang][a]["voice"] for a in AGENTS]; assert len(set(vs)) == 7, (lang, vs)
    for eng in ("openai", "sarvam", "say"):
        vs = [DEFAULTS[eng]["voices"][a] for a in AGENTS]; assert len(set(vs)) == 7, eng

def test_devanagari():
    assert has_devanagari("Tests पास") and not has_devanagari("tests pass")

if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); n += 1; print("ok", name)
    print(n, "tests passed")
