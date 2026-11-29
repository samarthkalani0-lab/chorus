"""Stage + events tests. Stdlib only: no audio, models or network needed."""
import http.client, json, os, sys, tempfile, time
os.environ["VOICE_TEAM_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from voice_team import events, stage

ROOT = tempfile.mkdtemp()
with open(os.path.join(ROOT, "app.py"), "w") as f:
    f.write("a = 1\ndef main():\n    return a\n")

def get(path, host):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5)
    c.request("GET", path, headers={"Host": host})
    r = c.getresponse(); return r.status, r.read()

def test_agent_from_hook():
    assert events.agent_from_hook({"agent_type": "chorus:tester"}) == "tester"
    assert events.agent_from_hook({}) == "lead"

def test_line_of():
    assert events.line_of(os.path.join(ROOT, "app.py"), "def main") == 2
    assert events.line_of(os.path.join(ROOT, "app.py"), "nope") is None

def test_serves_project_files_on_localhost():
    s, body = get(f"/file?path={ROOT}/app.py", f"127.0.0.1:{PORT}")
    assert s == 200 and json.loads(body)["lines"][1] == "def main():"

def test_refuses_files_outside_project():
    s, _ = get("/file?path=/etc/passwd", f"127.0.0.1:{PORT}")
    assert s == 403

def test_refuses_foreign_host_dns_rebinding():
    s, _ = get(f"/file?path={ROOT}/app.py", f"evil.example:{PORT}")
    assert s == 403

if __name__ == "__main__":
    import socket
    sk = socket.socket(); sk.bind(("127.0.0.1", 0)); PORT = sk.getsockname()[1]; sk.close()
    stage.add_root(ROOT)
    stage.start(PORT)
    time.sleep(0.3)
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); n += 1; print("ok", name)
    print(n, "stage tests passed")
