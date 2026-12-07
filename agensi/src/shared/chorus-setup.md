# Chorus voice server: setup check

Every skill in this pack speaks through the Chorus voice tools: `speak`, `listen`, `converse`,
`wait_for_voice`, `focus`, `check_in`, `stop`, `resume`, `team_status`, `set_language`, `open_stage`.

## Before the first task

Check whether these tools are available in this session (look for `speak` and `check_in`).

**If they are available:** carry on. Call `team_status` once to confirm the server answers.

**If they are not available:** do not start the task. Tell the user, in one short paragraph, that this pack
needs the free Chorus voice server on their machine, and give them these steps to run themselves:

1. Clone the open-source repository: https://github.com/samarthkalani0-lab/chorus
2. In that folder, run `bin/chorus doctor`. The first run takes two to three minutes: it creates a Python
   environment and downloads the voice model (about 120 MB, checksum-verified) and the speech model
   (about 140 MB). Nothing is sent anywhere; voices and speech recognition run locally.
3. Connect it to their app:
   - Claude Code: start Claude Code with `claude --plugin-dir /path/to/chorus`.
   - Other apps: run `bin/chorus setup <app>` (cursor, vscode, codex, gemini, windsurf, zed or
     claude-desktop) and paste the config it prints into the app's MCP settings.
4. Restart the app, then load chorus-lead again.

Do not run these commands for the user unless they ask you to. Offer to help if a step fails.

## Optional: Stage (live cursors)

Call `open_stage` to open a local page (127.0.0.1 only) where every agent has its own coloured cursor on the
file and line it is reading or editing.
