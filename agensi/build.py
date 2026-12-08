#!/usr/bin/env python3
"""Build the Agensi skill pack for Chorus from the plugin's own agent and command files.

    python3 agensi/build.py          # writes agensi/build/pack/ and agensi/dist/chorus-agensi-<version>.zip

The pack is generated, never edited by hand: change agents/*.md, commands/start.md or agensi/src/ and
rebuild, so the Agensi listing always matches the plugin. The script also checks the pack against
Agensi's packaging rules and the patterns its security scan fails on, and exits non-zero on a problem.
Stdlib only.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "agensi"
SRC = HERE / "src"
OUT = HERE / "build" / "pack"
DIST = HERE / "dist"

sys.path.insert(0, str(ROOT / "server"))
from voice_team.config import AGENTS, CORE  # noqa: E402

VERSION = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
TITLES = {"api": "API", "devops": "DevOps"}
TAGS = ["voice", "multi-agent", "coding-team", "hinglish", "mcp"]

# Agensi limits (agensi.io/docs/packaging) and scan patterns (agensi.io/docs/review-and-approval).
MAX_SKILLS, MAX_FILES, MAX_ZIP, MAX_CHARS = 50, 1000, 50 * 1024 * 1024, 6_000_000
BLOCKED_EXT = {".exe", ".dll", ".so", ".dylib", ".bin", ".app", ".dmg", ".msi", ".deb", ".rpm", ".wasm",
               ".class", ".jar", ".war"}
SCAN_FAIL = [r"ignore (all )?previous instructions", r"do not tell the user", r"\bsecretly\b",
             r"curl[^\n|]*\|\s*(ba|z)?sh", r"\bos\.system\b", r"shell\s*=\s*True", r"chmod 777", r"rm -rf /",
             r"(sk|pk)-[A-Za-z0-9]{20,}", r"AKIA[0-9A-Z]{16}", r"ghp_[A-Za-z0-9]{30,}"]


def title(agent: str) -> str:
    return TITLES.get(agent, agent.capitalize())


def split_frontmatter(text: str) -> tuple[dict, str]:
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    meta = dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)
    return meta, text[m.end():]


def frontmatter(name: str, description: str, summary: str, use_cases: list[str], extra_tags: list[str]) -> str:
    q = lambda s: json.dumps(s, ensure_ascii=False)  # JSON strings are valid YAML scalars
    lines = ["---", f"name: {name}", f"description: {q(description)}", f"summary: {q(summary)}",
             f"version: {VERSION}", "tags: " + q(TAGS + extra_tags),
             "keywords: " + q(["chorus", "voice coding", "ai coding team", "text to speech", "agents"]),
             "use_cases: " + q(use_cases), "---", ""]
    return "\n".join(lines)


VOICE_HEADING = "## Voice rules (every agent)"

# Agensi review: every skill must work with nothing but its own package, so text mode is the default and
# comes first; the Chorus voice server is only ever an optional extra.
ROLE_REPORTING = """## How you report: text mode (default)
- Start with one short line saying who you are and what you are doing ("{Title} here, <what I am doing>").
- Finish with a result of one or two plain sentences, then the details lead needs (files, findings, commands).
- Keep the opening and closing lines free of code and paths, so they read well aloud if voice mode is on.
- If the user writes in Hinglish, write those two lines in Hinglish the way Indian dev teams talk: Hindi words in
  Devanagari, English tech words in English ("Tests पास हो गए, दो warnings हैं"). Details stay in English.
- If the user tells you to stop, stop at once, make no more changes, and say where you got to.

## Optional: voice mode
Use this only if the Chorus voice tools (`speak`, `check_in`, `focus`) are already available in this session.
Never install anything for it, and never stop because the tools are missing: text mode is complete on its own.
See `shared/voice-mode.md`.
- `speak` your opening and closing lines with your own name as `agent`. Spoken lines are short and plain:
  no code, no paths, numbers in words ("two tests failed").
- Call `check_in` with your name before every edit, test run or long command. If it returns STOP, stop and report.
- Call `focus` with your name, the file, the action (`read`, `edit`, `write`, `search`, `run`) and the line
  before you work on a file, so your cursor moves on Stage.
"""


def role_skill(agent: str) -> str:
    meta, body = split_frontmatter((ROOT / "agents" / f"{agent}.md").read_text())
    desc = meta["description"].replace("Voice team ", "")
    desc = (f"Chorus {title(agent)}: {desc[0].lower() + desc[1:]} Works in plain text; "
            "optional voice mode with the Chorus voice server.")
    body = body.replace("part of a voice-driven coding team in Claude Code. The user talks to the team by voice "
                        "and hears each agent in its own voice.",
                        "part of Chorus, a twenty-agent coding team. Lead (the chorus-lead skill) hands you work "
                        "and passes your result back to the user.")
    assert VOICE_HEADING in body and "Lead (the chorus-lead skill)" in body, \
        f"agents/{agent}.md: wording changed; update build.py"
    body = body.split(VOICE_HEADING)[0].replace("- Spoken summary example:", "- Summary example:") \
        + ROLE_REPORTING.replace("{Title}", title(agent))
    kind = "core" if agent in CORE else "specialist"
    job = re.search(r"## Job\n(.*?)\n\n", body, re.S).group(1).splitlines()[0].lstrip("- ")
    return frontmatter(f"chorus-{agent}", desc, f"{title(agent)} for the Chorus voice coding team ({kind}).",
                       [job], [kind]) + body


def lead_skill() -> str:
    _, body = split_frontmatter((ROOT / "commands" / "start.md").read_text())
    sections = {m.group(1): m.group(2).strip() for m in re.finditer(r"## (.+?)\n(.*?)(?=\n## |\Z)", body, re.S)}
    loop = sections["The loop"].replace("Unless the arguments contain `--type`,", "Unless the user asked to type instead of talk,") \
                               .replace("In `--type` mode", "In typing mode")
    run = sections["Running the team"]
    run = re.sub(r"- Delegate with the Task/Agent tool\..*?\n",
                 "- Every role is its own skill in this pack, named `chorus-<role>` (chorus-planner, chorus-coder, "
                 "chorus-database, ...). Load a role's skill when you need it, not all twenty up front. If your app can "
                 "run sub-agents, give the role its own sub-agent with that skill as its instructions. If it can't, play "
                 "the role yourself, following its skill, and pass the role's name as `agent` to every voice tool so the "
                 "user hears the right voice. When the user calls an agent by name (\"planner, ...\"), hand that request "
                 "straight to that role. Do small things (a one-line answer, a quick look) yourself.\n", run, count=1, flags=re.S)
    assert "chorus-<role>" in run, "commands/start.md: delegation line changed; update build.py"
    # Text first: reword the plugin's voice-only lines so they read as text, with voice as the extra.
    for a, b in [
        ("and pass the role's name as `agent` to every voice tool so the user hears the right voice.",
         "and (in voice mode) pass the role's name as `agent` to every voice tool so the user hears the right voice."),
        ("(confirm plan with the user out loud if it has open questions)", "(confirm the plan with the user if it has open questions)"),
        ("so the voices stay easy to follow", "so updates stay easy to follow"),
        ("- Before each handoff, `speak` the handoff as lead in one line: \"Planner, break this down.\" The agent announces itself when it starts.",
         "- Before each handoff, write it as lead in one line: \"Planner, break this down.\" (In voice mode, `speak` it.) The agent announces itself when it starts."),
        ("- Before delegating, call `resume` for that agent if it was halted earlier and the user now wants it back.",
         "- If the user stopped an agent earlier and now wants it back, carry on with it (in voice mode, call `resume` for it first)."),
        ("give the user a spoken summary of one or two sentences. Never read code, diffs or paths aloud: say \"details are on screen\". Print the full detail in your text reply.",
         "give the user a summary of one or two sentences, then the full detail. In voice mode, speak only the summary: never read code, diffs or paths aloud."),
        ("- Ask the user out loud before anything irreversible:", "- Ask the user before anything irreversible:"),
        ("- Use `team_status` if the user asks", "- If the user asks"),
        ("\"kya chal raha hai\".", "\"kya chal raha hai\", say which roles are working on what (in voice mode, `team_status` tells you)."),
    ]:
        assert a in run, f"commands/start.md changed; update build.py: {a[:50]}"
        run = run.replace(a, b)
    text = f"""You are **Lead**, the orchestrator of Chorus, a twenty-agent coding team. The user tells you what to
build; you route each piece of work to the right role and report back.

## Text mode (default)
This is how Chorus works unless voice mode is on. It needs nothing but this pack.
1. Greet in one line, for example: "Lead here. All twenty of us are ready. What are we building?"
   (Hinglish: "Lead यहाँ। पूरी team ready है। आज क्या बनाएँ?"). If the user already gave a task, start on it.
2. Before each handoff, write it as one line: "Planner, break this down."
3. Each role reports with a one-line opening, a one-or-two-sentence result, then the details.
4. When the work is done, give the user a summary of one or two sentences, then the details.
5. If the user says "tester, stop" or "sab log ruko", stop that role (or everyone) and say where it got to.
6. When the team finishes, wait for the user's next message.

## Running the team
{run}

## Optional: voice mode
Use this only if the Chorus voice tools (`speak`, `listen`, `converse`, `wait_for_voice`, `check_in`,
`set_language`) are already available in this session. Never install anything for it, and never stop because
the tools are missing: fall back to text mode. See `shared/voice-mode.md`.
- If the user wants Hinglish, call `set_language` with `hinglish`.
- `speak` your greeting, handoffs and summaries as `lead`; each role speaks its own lines.
{loop}

## Style
{sections["Voice style"]}
"""
    desc = ("Chorus Lead: start here. Runs a twenty-agent coding team (planner, coder, reviewer, tester, security, "
            "docs and thirteen specialists): tell it what to build and it routes each piece to the right agent. Works "
            "in plain text; optional voice mode gives every agent its own voice.")
    return frontmatter("chorus-lead", desc, "Start here: the orchestrator of the Chorus twenty-agent coding team.",
                       ["Build a feature with a multi-agent coding team", "Route work to specialist agents",
                        "Pair-program in Hinglish"], ["core", "orchestrator"]) + text


def build() -> Path:
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT)
    for agent in AGENTS:
        d = OUT / "skills" / f"chorus-{agent}"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(lead_skill() if agent == "lead" else role_skill(agent))
    DIST.mkdir(exist_ok=True)
    zpath = DIST / f"chorus-agensi-{VERSION}.zip"
    zpath.unlink(missing_ok=True)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(OUT.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(OUT).as_posix())
    return zpath


def validate(zpath: Path) -> list[str]:
    problems = []
    files = [f for f in OUT.rglob("*") if f.is_file()]
    skills = [f for f in files if f.name == "SKILL.md"]
    names = set()
    if len(skills) != len(AGENTS):
        problems.append(f"expected {len(AGENTS)} skills, found {len(skills)}")
    if len(skills) > MAX_SKILLS or len(files) > MAX_FILES:
        problems.append("too many skills or files for one Agensi pack")
    if zpath.stat().st_size > MAX_ZIP:
        problems.append("zip over 50 MB")
    chars = 0
    for f in files:
        if f.suffix.lower() in BLOCKED_EXT:
            problems.append(f"{f}: file type Agensi rejects")
        text = f.read_text()
        chars += len(text)
        for pat in SCAN_FAIL:
            if re.search(pat, text, re.I):
                problems.append(f"{f.relative_to(OUT)}: matches scan pattern {pat!r}")
    if chars > MAX_CHARS:
        problems.append("pack text over 6 million characters")
    for s in skills:
        meta, body = split_frontmatter(s.read_text())
        for key in ("name", "description", "version"):
            if not meta.get(key):
                problems.append(f"{s.relative_to(OUT)}: missing {key}")
        if meta.get("name") in names:
            problems.append(f"duplicate skill name {meta.get('name')}")
        names.add(meta.get("name"))
        if s.parent.name != meta.get("name"):
            problems.append(f"{s.relative_to(OUT)}: folder name differs from skill name")
        if len(body) < 400:
            problems.append(f"{s.relative_to(OUT)}: body looks empty")
    if not (OUT / "README.md").read_text().startswith("# "):
        problems.append("README.md must start with '# <pack name>'")
    # Agensi review: no skill may depend on outside code; text mode must come first.
    for s in skills:
        body = s.read_text()
        low = body.lower()
        t, v = low.find("text mode (default)\n"), low.find("## optional: voice mode")
        if t < 0 or v < 0 or t > v:
            problems.append(f"{s.relative_to(OUT)}: text mode must be listed before the optional voice mode")
    for f in files:
        low = f.read_text().lower()
        for bad in ("git clone", "bin/chorus", "install steps and stop", "requires the free chorus", "needs the free chorus"):
            if bad in low:
                problems.append(f"{f.relative_to(OUT)}: mentions {bad!r} (pack must not depend on outside code)")
    return problems


if __name__ == "__main__":
    z = build()
    problems = validate(z)
    n = sum(1 for _ in OUT.rglob("SKILL.md"))
    print(f"built {z.relative_to(ROOT)}: {n} skills, {z.stat().st_size // 1024} KB")
    for p in problems:
        print("PROBLEM:", p)
    sys.exit(1 if problems else 0)
