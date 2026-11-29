#!/usr/bin/env bash
# Starts the voice MCP server. Uses uv if installed, else a private venv in ~/.voice-team/venv.
set -euo pipefail
ROOT="${VOICE_TEAM_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
HOME_DIR="${VOICE_TEAM_HOME:-$HOME/.voice-team}"
mkdir -p "$HOME_DIR"
if [ -n "${VOICE_TEAM_PYTHON:-}" ]; then exec "$VOICE_TEAM_PYTHON" -m voice_team.server; fi
if command -v uv >/dev/null 2>&1; then
  exec uv run --quiet --project "$ROOT/server" python -m voice_team.server
fi
VENV="$HOME_DIR/venv"
if [ ! -x "$VENV/bin/python" ]; then
  echo "voice-team: first run, creating $VENV (one time, a few minutes)" >&2
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install --quiet --upgrade pip >&2
  "$VENV/bin/pip" install --quiet -e "$ROOT/server" >&2
fi
exec "$VENV/bin/python" -m voice_team.server
