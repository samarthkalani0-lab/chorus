---
description: Open Stage, a live view where every agent has its own coloured cursor on the files it reads and edits.
argument-hint: "[on|off]"
---
If "$ARGUMENTS" is "off": tell the user to set "stage": {"enabled": false} in ~/.voice-team/config.json and close the tab. Otherwise call the voice `open_stage` tool, then say one line as lead: "Stage is open. Watch our cursors." and print the URL it returned. Mention they can make it start automatically with "stage": {"enabled": true} in ~/.voice-team/config.json.
