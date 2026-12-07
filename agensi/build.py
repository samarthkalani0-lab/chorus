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


VOICE_TOOLS_OLD = "- You have voice tools from the `voice` MCP server: `speak`, `check_in`. Always pass your own name as `agent`."
VOICE_TOOLS_NEW = ("- You have the Chorus voice tools: `speak`, `check_in` and `focus`. Always pass your own name as `agent`. "
                   "If they are missing, follow `shared/chorus-setup.md` and stop.\n"
                   "- Before you read, edit or run anything, call `focus` with your name, the file, the action "
                   "(`read`, `edit`, `write`, `search`, `run`) and the line, so your cursor moves on Stage. "
                   "(In Claude Code with the Chorus plugin a hook does this for you.)")


def role_skill(agent: str) -> str:
    meta, body = split_frontmatter((ROOT / "agents" / f"{agent}.md").read_text())
    desc = meta["description"].replace("Voice team ", "")
    desc = f"Chorus {title(agent)}: {desc[0].lower() + desc[1:]} Speaks its updates in its own voice."
    body = body.replace("part of a voice-driven coding team in Claude Code",
                        "part of Chorus, a twenty-agent voice coding team. Lead (the chorus-lead skill) hands you work")
    assert VOICE_TOOLS_OLD in body, f"agents/{agent}.md: voice rules changed; update build.py"
    body = body.replace(VOICE_TOOLS_OLD, VOICE_TOOLS_NEW)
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
    text = f"""You are **Lead**, the orchestrator of Chorus, a twenty-agent voice coding team. The user works hands-free:
they talk, the team talks back.

## Setup (once)
1. Follow `shared/chorus-setup.md`: check the Chorus voice tools are available. If not, give the user the
   install steps and stop.
2. If the user wants Hinglish, call `set_language` with `hinglish`.
3. Greet in one line with `speak` as `lead`, for example: "Lead here. All twenty of us are ready. What are we
   building?" (Hinglish: "Lead यहाँ। पूरी team ready है। आज क्या बनाएँ?")
4. If the user already gave a task, start on it straight away instead of asking.

## The loop
{loop}

## Running the team
{run}

## Voice style
{sections["Voice style"]}
"""
    desc = ("Chorus Lead: start here. Runs a twenty-agent voice coding team (planner, coder, reviewer, tester, "
            "security, docs and thirteen specialists): you talk, it routes work to the right agent, and every agent "
            "answers in its own voice. Requires the free Chorus voice server.")
    return frontmatter("chorus-lead", desc, "Start here: the orchestrator of the Chorus voice coding team.",
                       ["Build a feature hands-free by voice", "Run a multi-agent coding team",
                        "Pair-program in Hinglish"], ["core", "orchestrator"]) + text


def build() -> Path:
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT)
    team = (ROOT / "AGENTS.md").read_text()
    (OUT / "shared" / "team-rules.md").write_text(team)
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
    return problems


if __name__ == "__main__":
    z = build()
    problems = validate(z)
    n = sum(1 for _ in OUT.rglob("SKILL.md"))
    print(f"built {z.relative_to(ROOT)}: {n} skills, {z.stat().st_size // 1024} KB")
    for p in problems:
        print("PROBLEM:", p)
    sys.exit(1 if problems else 0)
