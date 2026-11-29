# voice-team (rough draft v0.1)

A Claude Code plugin: a team of seven coding agents you **talk to**, and that **talk back, each in its own voice**.
Runs locally in your terminal. Coding first, not a personal assistant.

| Agent | Job | English voice (Kokoro) | Hinglish voice (Kokoro) |
|---|---|---|---|
| Lead (main session) | runs the team, routes your requests, speaks summaries | af_heart | hf_alpha |
| Planner | breaks work into steps, read-only | bm_george | hm_omega |
| Coder | writes and fixes code | am_michael | hm_psi |
| Reviewer | reviews the diff, read-only | bf_emma | hf_beta |
| Tester | runs and writes tests | am_puck | hm_psi + am_puck blend |
| Security | secrets, injection, auth, deps, read-only | am_onyx | hm_omega + am_onyx blend |
| Docs | README, comments, changelog | af_nova | hf_beta + af_nova blend |

**On "Kokoro only has one voice":** it doesn't. Kokoro v1.0 ships 54 voices in one 28 MB file (American, British,
Hindi, Japanese…). Only 4 are Hindi, so in Hinglish mode three agents use a blend of a Hindi and an English voice
plus a different speed. Each agent also plays a short two-note "earcon" before speaking, so you know who is about
to talk. Hear them: `samples/team-voices-english.mp3`, `samples/team-voices-hinglish.mp3`.

## What it does

- **Hands-free loop**: `/voice-team` makes the main session the Lead. It listens (talk, then pause), routes to the
  right agent, and speaks back a one or two sentence summary. Code and paths are never read aloud.
- **Spoken handoffs**: "Planner, break this down." → "Planner here, reading the auth code." → "Planner done, four steps."
- **Interrupt by name**: say "tester, stop" / "coder ruko" / "sab log bas karo". Speech cuts out at once, and the agent
  gets STOP at its next `check_in` (agents check in before every edit or test run). "tester, continue" resumes.
  From another terminal: `bin/voice-team stop tester`.
- **Works with dictation too**: `/voice-team --type` if you'd rather hold a key and dictate with Wispr Flow or
  Claude Code's own voice input. A hook still catches "tester, stop" in what you dictate, and cuts the current speaker
  the moment you send anything.
- **Hinglish**: `/voice-team --hinglish` or `/voice-lang hinglish`. Agents speak like an Indian dev standup
  ("Tests पास हो गए, दो warnings हैं"). Whisper is prompted with code-mixed examples so it keeps your mix.
- **Says when it's blocked**: when Claude Code waits for a permission, Lead says "I need your go-ahead on screen."
- **Engines**: Kokoro (local, default) · macOS `say` (zero download fallback) · OpenAI · ElevenLabs · Sarvam (best
  for Hindi). STT: faster-whisper (local, default) or Sarvam.

## Install (Mac)

Needs Python 3.10+. [uv](https://docs.astral.sh/uv/) is optional but makes the first start faster.

```bash
cd ~/Downloads/voice-team
bin/voice-team doctor                 # first run creates ~/.voice-team/venv
bin/voice-team preview                # downloads Kokoro (~120 MB) once, then every agent introduces itself
bin/voice-team preview --lang hinglish

# try it in Claude Code without installing:
claude --plugin-dir ~/Downloads/voice-team
# or install it properly:
#   /plugin marketplace add ~/Downloads/voice-team
#   /plugin install voice-team@voice-team-local
```

In Claude Code: `/voice-team`, `/voice-team --hinglish add a login page`, `/voice-stop tester`, `/voice-preview`, `/voice-lang en`.

macOS will ask for microphone access for your terminal app the first time it listens. The Whisper model
(`small`, ~460 MB) downloads on first listen. For Hindi-heavy speech set `"stt": {"model": "medium"}`.

## Settings: `~/.voice-team/config.json`

```json
{
  "engine": "kokoro",
  "language": "hinglish",
  "earcons": true,
  "barge_in": false,
  "cursor": true,
  "stt": { "model": "small", "input_mode": "vad", "silence_seconds": 1.2 }
}
```

- Cloud voices: `"engine": "sarvam"` + `SARVAM_API_KEY` (7 bulbul speakers mapped), `"openai"` + `OPENAI_API_KEY`,
  `"elevenlabs"` + `ELEVENLABS_API_KEY` and voice IDs under `elevenlabs.voices`.
- Change any agent's voice: `"kokoro": {"voices": {"en": {"tester": {"voice": "am_fenrir", "speed": 1.1}}}}`.
  Blend two voices with `"a:b:0.6"`.
- `barge_in: true` stops an agent when the mic hears you talk over it. Use headphones, or the agent interrupts itself.
- `input_mode: "ptt"` = hold right Option to talk (`pip install pynput`, and allow Accessibility + Input Monitoring).
- `cursor: true` (default) prefixes each `speak()` tool result with a per-agent marker (e.g. "🟦 lead said: …"); nothing is written to stdout. Markers: lead 🟦, planner 🟩, coder 🟨, reviewer 🟪, tester 🟥, security ⬜, docs 🟧. Set to `false` to disable.

## How it's built

```
.claude-plugin/plugin.json      plugin manifest (+ marketplace.json for local install)
(plugin.json also starts the voice MCP server via bin/run-server.sh)
agents/*.md                     planner, coder, reviewer, tester, security, docs (+ voice rules)
commands/voice-team.md          turns the main session into Lead and runs the voice loop
commands/voice-{stop,preview,lang}.md
hooks/on_prompt.py              UserPromptSubmit: cut speech, catch "X, stop" in typed/dictated prompts
hooks/on_notification.py        Notification: Lead says when Claude needs permission
server/voice_team/server.py     MCP tools: speak, listen, converse, stop, resume, check_in, team_status, set_language
server/voice_team/tts.py        Kokoro / say / OpenAI / ElevenLabs / Sarvam
server/voice_team/stt.py        faster-whisper / Sarvam
server/voice_team/audio.py      one speaker queue (agents never talk over each other), earcons, VAD recorder, PTT, barge-in
server/voice_team/text.py       spoken-summary cleaner, "who is addressed / is it a stop" parser (EN + Hinglish)
tests/test_text.py              python3 tests/test_text.py
```

Halts and "stop now" signals are plain files in `~/.voice-team/control/`, so hooks, the CLI and the server share them
without any extra service.

## Status

Tested in a Linux cloud box (no speakers or mic): all 8 MCP tools over stdio, Kokoro synthesis for all 7 agents in
English and Hinglish (Whisper read both previews back correctly), the hooks, and the command parser (7 tests).
Not yet tested on a real Mac: live mic recording, playback, barge-in, push-to-talk, the cloud engines, and a full
`/voice-team` session with real sub-agents.
