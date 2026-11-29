"""Stage: a live local web view of the team at work.

Each agent gets its own coloured cursor that moves to the file and line it is reading or editing,
with a speech bubble when it talks. Works with any client:
  - Claude Code: the PreToolUse hook reports every Read/Edit/Write/Bash automatically.
  - Any MCP client (Cursor, Codex, Gemini CLI, VS Code...): agents call the `focus` tool, and a
    file watcher catches edits nobody announced and gives them to the last agent that was active.

Serves only on 127.0.0.1 and only files inside a project root that an event named.
"""
from __future__ import annotations

import json
import mimetypes
import os
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .events import EVENTS, emit

STATIC = Path(__file__).parent / "stage_static"
SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache", "dist", "build", ".next"}
_roots: set[str] = set()
_server: ThreadingHTTPServer | None = None


def _read_events(n: int = 300) -> list[dict]:
    if not EVENTS.exists():
        return []
    with open(EVENTS, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - 400_000))
        lines = f.read().decode("utf-8", "replace").splitlines()[-n:]
    out = []
    for l in lines:
        try:
            out.append(json.loads(l))
        except json.JSONDecodeError:
            pass
    return out


def _note_root(ev: dict) -> None:
    r = ev.get("root")
    if r and os.path.isdir(r):
        _roots.add(os.path.realpath(r))


def _inside_root(p: str) -> bool:
    rp = os.path.realpath(p)
    return any(rp == r or rp.startswith(r + os.sep) for r in _roots)


def _tree(root: str, limit: int = 400) -> list[str]:
    out = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        for fn in sorted(files):
            if fn.startswith(".") or fn.endswith((".pyc", ".lock")):
                continue
            out.append(os.path.relpath(os.path.join(dirpath, fn), root))
            if len(out) >= limit:
                return out
    return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # keep the MCP server's stderr quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json")

    def _host_ok(self) -> bool:
        # Blocks DNS-rebinding: a web page can't reach Stage under a hostname it controls.
        host = (self.headers.get("Host") or "").lower()
        port = self.server.server_address[1]
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"):
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path in ("/", "/index.html"):
            return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
        if u.path.startswith("/static/"):
            p = (STATIC / u.path[len("/static/"):]).resolve()
            if STATIC.resolve() in p.parents and p.is_file():
                return self._send(200, p.read_bytes(), mimetypes.guess_type(str(p))[0] or "application/octet-stream")
            return self._send(404, b"", "text/plain")
        if u.path == "/tree":
            root = q.get("root", "")
            if root not in _roots:
                return self._json({"error": "unknown root"}, 404)
            return self._json({"root": root, "files": _tree(root)})
        if u.path == "/file":
            p = q.get("path", "")
            if not p or not _inside_root(p) or not os.path.isfile(p) or os.path.getsize(p) > 300_000:
                return self._json({"error": "not allowed"}, 403)
            text = Path(p).read_text(encoding="utf-8", errors="replace")
            return self._json({"path": p, "lines": text.splitlines()})
        if u.path == "/events":
            return self._stream()
        self._send(404, b"not found", "text/plain")

    def _stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            backlog = _read_events(200)
            for ev in backlog:
                _note_root(ev)
                self.wfile.write(f"data: {json.dumps({**ev, 'backlog': True}, ensure_ascii=False)}\n\n".encode())
            self.wfile.flush()
            pos = EVENTS.stat().st_size if EVENTS.exists() else 0
            last_ping = time.time()
            while True:
                if EVENTS.exists():
                    size = EVENTS.stat().st_size
                    if size < pos:  # rotated
                        pos = 0
                    if size > pos:
                        with open(EVENTS, "rb") as f:
                            f.seek(pos)
                            chunk = f.read(size - pos)
                        pos = size
                        for l in chunk.decode("utf-8", "replace").splitlines():
                            try:
                                ev = json.loads(l)
                            except json.JSONDecodeError:
                                continue
                            _note_root(ev)
                            self.wfile.write(f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode())
                        self.wfile.flush()
                if time.time() - last_ping > 15:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    last_ping = time.time()
                time.sleep(0.15)
        except (BrokenPipeError, ConnectionResetError):
            return


class Watcher(threading.Thread):
    """Catches file edits that no hook or focus call announced (e.g. Cursor/Codex without the
    focus tool) and credits them to whichever agent was active most recently."""

    def __init__(self):
        super().__init__(daemon=True)
        self.snap: dict[str, tuple[float, list[str]]] = {}

    def run(self):
        while True:
            try:
                self.tick()
            except Exception:
                pass
            time.sleep(1.0)

    def tick(self):
        recent = _read_events(60)
        for ev in recent:
            _note_root(ev)
        if not recent:
            return
        last_agent = next((e["agent"] for e in reversed(recent) if e.get("agent")), "lead")
        announced = {e.get("file") for e in recent if e.get("kind") == "focus" and time.time() - e["t"] < 4}
        for root in list(_roots):
            for rel in _tree(root, 400):
                p = os.path.join(root, rel)
                try:
                    m = os.path.getmtime(p)
                except OSError:
                    continue
                old = self.snap.get(p)
                if old and old[0] == m:
                    continue
                try:
                    lines = Path(p).read_text(encoding="utf-8", errors="replace").splitlines() if os.path.getsize(p) < 300_000 else []
                except OSError:
                    continue
                if old is not None and p not in announced:
                    first = next((i + 1 for i, (a, b) in enumerate(zip(old[1], lines)) if a != b), min(len(old[1]), len(lines)) + 1)
                    emit(last_agent, "focus", action="edit", file=p, line=first, root=root, source="watcher")
                self.snap[p] = (m, lines)


def start(port: int = 7788, open_browser: bool = False) -> str:
    global _server
    url = f"http://127.0.0.1:{port}/"
    if _server is not None:
        return url
    for ev in _read_events(100):
        _note_root(ev)
    try:
        _server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        return url  # already running in another process (e.g. a second client); reuse it
    threading.Thread(target=_server.serve_forever, daemon=True).start()
    Watcher().start()
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    return url


def add_root(path: str) -> None:
    if os.path.isdir(path):
        _roots.add(os.path.realpath(path))
