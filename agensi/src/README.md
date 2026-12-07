# Chorus: 20-Agent Voice Coding Team

Twenty coding agents you talk to by voice. Each one answers in its own voice, hands off to the next out loud,
stops when you call it by name ("tester, stop"), and shows its own live cursor on the files it's working on.
English and Hinglish.

**Core seven, on every task:** Lead, Planner, Coder, Reviewer, Tester, Security, Docs.

**Thirteen specialists, called in when the work needs them:** Architect, Frontend, Backend, Database, API,
DevOps, Debugger, Performance, Accessibility, Refactorer, Dependencies, Localizer, Release.

## Requires the free Chorus voice server

The voices, the microphone and the live cursors come from Chorus, a free, open-source (MIT) MCP server that
runs on your own machine. Install it once before using this pack (see `shared/chorus-setup.md`). It needs
Python 3.10+ on macOS or Linux; voices and speech recognition run locally, no API key needed.

## How to use

Load the **chorus-lead** skill and tell it what to build. Lead runs the team: it loads the other role skills
from this pack as it needs them, gives each one its own sub-agent where your app supports that, and plays the
roles itself in turn where it doesn't.

Works in Claude Code, Cursor, Codex CLI, Gemini CLI, VS Code, Windsurf, Zed and other MCP apps.
