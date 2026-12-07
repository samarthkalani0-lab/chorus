# Chorus

**Your coding team, out loud.** Twenty AI coding agents you talk to by voice: a core seven plus thirteen specialists. Each one answers in its own
voice, hands off to the next out loud, stops when you call it by name, and has its own live cursor so you
can watch where it's working.

![Chorus building an expense splitter: live cursors on Stage, the terminal, and the agents' spoken lines](samples/chorus-demo.gif)

*A real run, sped up 3×: one sentence in, the team plans, codes, tests, reviews, secures and documents an
expense splitter, with 16 passing tests.*

| Agent | Job | English voice | Hinglish voice |
|---|---|---|---|
| Lead (main session) | runs the team, routes your requests, speaks summaries | af_heart | hf_alpha |
| Planner | breaks work into steps, read-only | bm_george | hm_omega |
| Coder | writes and fixes code | am_michael | hm_psi |
| Reviewer | reviews the diff, read-only | bf_emma | hf_beta |
| Tester | runs and writes tests | am_puck | hm_psi + am_puck blend |
| Security | secrets, injection, auth, dependencies, read-only | am_onyx | hm_omega + am_onyx blend |
| Docs | README, comments, changelog | af_nova | hf_beta + af_nova blend |
| Architect | designs new systems before anyone builds, read-only | bm_lewis | hm_omega + bm_lewis blend |
| Frontend | UI components, styling, client state | af_bella | hf_alpha + af_bella blend |
| Backend | server logic, services, jobs | am_adam | hm_psi + am_adam blend |
| Database | schemas, migrations, queries | bm_daniel | hm_omega + bm_daniel blend |
| API | endpoint design and contracts | af_sarah | hf_beta + af_sarah blend |
| DevOps | CI, Docker, deploy config | am_eric | hm_psi + am_eric blend |
| Debugger | reproduces crashes and finds the root cause | am_fenrir | hm_omega + am_fenrir blend |
| Performance | measures, then speeds things up | af_jessica | hf_alpha + af_jessica blend |
| Accessibility | keyboard, screen reader and contrast checks | af_river | hf_beta + af_river blend |
| Refactorer | cleanup with no behaviour change | am_liam | hm_psi + am_liam blend |
| Dependencies | upgrades, audits, lockfiles | bf_lily | hf_alpha + bf_lily blend |
| Localizer | translations, i18n, Hinglish copy | bf_isabella | hf_beta + bf_isabella blend |
| Release | version, changelog, release notes | af_kore | hf_alpha + af_kore blend |

Lead keeps the core seven on every task and calls a specialist in only when the work needs one, with at most
three agents working at once.

Voices come from [Kokoro](https://github.com/thewh1teagle/kokoro-onnx), which ships 54 voices and runs
locally. Hear them: [English](samples/team-voices-english.mp3) · [Hinglish](samples/team-voices-hinglish.mp3).

## What it does

- **Hands-free loop.** `/chorus:start` makes your session the Lead. Talk, pause, and Lead sends the work to
  the right agent. Each agent says when it starts and gives a one-line summary when it's done. Code and file
  paths are never read aloud.
- **Interrupt by name.** "Tester, stop", "coder ruko" or "sab log bas karo" cuts the voice at once, and the
  agent stops before its next step. "Tester, continue" brings it back. From another terminal:
  `bin/chorus stop tester`.
- **Stage: live cursors.** A local page where every agent has its own coloured cursor on the file and line it
  is reading or editing, with a feed of what each one says. See [Stage](#stage-live-cursors).
- **Hinglish.** `/chorus:start --hinglish`. Agents talk like an Indian dev standup ("Tests पास हो गए, दो
  warnings हैं"), and Whisper is primed to keep your Hindi-English mix.
- **Dictation works too.** `/chorus:start --type` if you'd rather dictate with Wispr Flow or Claude Code's
  own voice input. "Tester, stop" still works in what you dictate.
- **Speaks up when blocked.** When the app needs your permission, Lead says so out loud.
- **Voice engines.** Kokoro (local, default), macOS `say` (no download), or OpenAI, ElevenLabs and Sarvam
  (best for Hindi) with your own API key. Speech-to-text: faster-whisper (local) or Sarvam.

## Install

Needs Python 3.10+ on macOS or Linux. [uv](https://docs.astral.sh/uv/) is optional but makes setup faster.

```bash
git clone https://github.com/samarthkalani0-lab/chorus.git chorus && cd chorus
bin/chorus doctor                  # first run sets up ~/.voice-team/venv and downloads the models
bin/chorus preview                 # plays all twenty voices
```

> **First run takes 2 to 3 minutes.** `doctor` downloads the voice model (Kokoro, ~120 MB, checksum-verified)
> and the speech model (Whisper, ~140 MB) once. After that, Chorus starts and replies instantly.

### Claude Code

```bash
claude --plugin-dir /path/to/chorus          # try it without installing
# or install it:
#   /plugin marketplace add /path/to/chorus
#   /plugin install chorus@chorus-local
```

Commands: `/chorus:start`, `/chorus:start --hinglish add a login page`, `/chorus:stop tester`,
`/chorus:stage`, `/chorus:preview`, `/chorus:lang en`.

### Cursor, VS Code, Codex, Gemini CLI, Windsurf, Zed, Claude Desktop

Chorus's voice server is a standard MCP server, so any app that supports MCP can use it:

```bash
bin/chorus setup cursor      # or: vscode | codex | gemini | windsurf | zed | claude-desktop
```

It prints the exact config to paste. Then copy [`AGENTS.md`](AGENTS.md) into your project: it's the team
rules any app can follow. If the app has no sub-agents, one assistant plays all twenty roles.

macOS asks for microphone access the first time Chorus listens. The Whisper model (`small`, ~460 MB)
downloads on first listen; for Hindi-heavy speech set `"stt": {"model": "medium"}`.

## Stage: live cursors

Turn it on with `"stage": {"enabled": true}` in `~/.voice-team/config.json`, or type `/chorus:stage`. It opens
http://127.0.0.1:7788 with:

- one coloured cursor per agent that moves to the file and line it's reading or editing,
- edited lines lit up in that agent's colour,
- a terminal strip showing who is running what,
- a Voices feed of every spoken line, and a team bar showing who is doing what.

In Claude Code a hook reports every read, edit and command automatically. Other apps report through the
`focus` tool, and a file watcher catches anything else. Run it on its own with `bin/chorus stage` in any
project. Stage only listens on 127.0.0.1, only serves files inside your project, and rejects requests from
other hostnames.

## Settings: `~/.voice-team/config.json`

```json
{
  "engine": "kokoro",
  "language": "hinglish",
  "earcons": true,
  "barge_in": false,
  "stage": { "enabled": true, "port": 7788, "open_browser": true },
  "stt": { "model": "small", "input_mode": "vad", "silence_seconds": 1.2 }
}
```

- Cloud voices: `"engine": "sarvam"` + `SARVAM_API_KEY` (seven bulbul speakers shared across the twenty agents; earcons tell them apart), `"openai"` +
  `OPENAI_API_KEY`, or `"elevenlabs"` + `ELEVENLABS_API_KEY` with voice IDs under `elevenlabs.voices`.
- Change any agent's voice: `"kokoro": {"voices": {"en": {"tester": {"voice": "am_fenrir", "speed": 1.1}}}}`.
  Blend two voices with `"a:b:0.6"`.
- `barge_in: true` stops an agent when the mic hears you talk over it. Use headphones.
- `input_mode: "ptt"` = hold right Option to talk (`pip install pynput`, then allow Accessibility and Input
  Monitoring).
- `cursor: true` (default) prefixes each `speak()` result with the agent's marker, e.g. "🟦 lead said: …".
- `VOICE_TEAM_RECORD_DIR=/some/folder` saves every spoken line as a WAV plus a timestamped `lines.jsonl`
  (handy for demo videos).

## How it's built

```
.claude-plugin/plugin.json      plugin manifest; also starts the voice MCP server (bin/run-server.sh)
agents/*.md                     planner, coder, reviewer, tester, security, docs
commands/start.md               turns the main session into Lead and runs the voice loop
commands/{stop,stage,preview,lang}.md
hooks/on_prompt.py              catches "X, stop" in typed or dictated prompts, cuts current speech
hooks/on_tool.py                reports each read/edit/command to Stage (live cursors)
hooks/on_notification.py        Lead says when the app needs your permission
AGENTS.md                       team rules for Cursor, Codex, Gemini CLI and other MCP apps
server/voice_team/server.py     MCP tools: speak, listen, converse, stop, resume, check_in, focus,
                                open_stage, team_status, set_language
server/voice_team/stage.py      Stage web server (stdlib only) + file watcher
server/voice_team/tts.py        Kokoro / say / OpenAI / ElevenLabs / Sarvam
server/voice_team/stt.py        faster-whisper / Sarvam
server/voice_team/audio.py      one speaker queue (no talking over each other), earcons, mic, barge-in
server/voice_team/text.py       spoken-summary cleaner, "who is addressed / is it a stop" parser
tests/                          python3 tests/test_text.py && python3 tests/test_stage.py
```

## Status

Early but working. Tested end to end in Claude Code: two real runs where the team built and tested small
Python apps, with all seven voices and live cursors on Stage. Not yet tested by many people on real
microphones; the MCP setups for apps other than Claude Code are written from each app's docs and haven't all
been tried. Issues and pull requests welcome.

## License

[MIT](LICENSE). Kokoro voices are Apache 2.0; faster-whisper is MIT.
