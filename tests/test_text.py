import os, sys, tempfile
os.environ.setdefault("VOICE_TEAM_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from voice_team.config import DEFAULTS, AGENTS, CORE, EARCONS
from voice_team.audio import CURSOR_MARKERS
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
    assert len(AGENTS) == 20 and len(set(AGENTS)) == 20
    k = DEFAULTS["kokoro"]["voices"]
    for lang in ("en", "hi"):
        vs = [k[lang][a]["voice"] for a in AGENTS]; assert len(set(vs)) == 20, (lang, vs)
    for eng in ("openai", "sarvam", "say", "elevenlabs"):
        assert set(DEFAULTS[eng]["voices"]) == set(AGENTS), eng   # every agent has a voice entry
    for eng in ("openai", "sarvam", "say"):
        vs = [DEFAULTS[eng]["voices"][a] for a in CORE]; assert len(set(vs)) == 7, eng  # core seven never share
    assert set(EARCONS) == set(AGENTS) and len(set(EARCONS.values())) == 20
    assert set(CURSOR_MARKERS) == set(AGENTS) and len(set(CURSOR_MARKERS.values())) == 20

def test_specialist_names():
    for s, who in [("dev ops, stop", ["devops"]), ("devops ruko", ["devops"]), ("debugger, look at the crash", ["debugger"]),
                   ("front end, fix the button", ["frontend"]), ("api designer, draft the routes", ["api"]),
                   ("release manager, cut a release", ["release"]), ("coder aur database ruko", ["coder", "database"]),
                   ("डेटाबेस रुको", ["database"]), ("a11y check the form", ["accessibility"]),
                   ("localizer, translate the strings", ["localizer"])]:
        assert parse_command(s)["to"] == who, (s, parse_command(s))
    for s in ["run the debug build", "restart the server please", "can you speed this up", "we can release it tomorrow"]:
        assert parse_command(s)["to"] == ["lead"], (s, parse_command(s))

def test_agent_files():
    root = os.path.join(os.path.dirname(__file__), "..")
    for a in AGENTS[1:]:
        text = open(os.path.join(root, "agents", a + ".md")).read()
        assert text.startswith("---\nname: " + a + "\n"), a

def test_devanagari():
    assert has_devanagari("Tests पास") and not has_devanagari("tests pass")

if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); n += 1; print("ok", name)
    print(n, "tests passed")
