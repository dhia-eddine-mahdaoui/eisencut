"""Updates, with a pretend GitHub and a pretend installation."""
import hashlib, io, json, subprocess, sys, time, zipfile
from pathlib import Path
import pytest
from eisencut import prefs, update


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(prefs, "HOME", tmp_path / "home"); monkeypatch.setattr(update, "from_source", lambda: False)
    update.state.update(step="", error=""); return tmp_path / "home"


class Reply(io.BytesIO):
    headers = {}


def github(monkeypatch, body=b"wheel", version="9.1.0", sha=None, calls=None):
    name = f"eisencut-{version}-cp310-abi3-test.whl"; url = update.FILES + f"v{version}/{name}"; monkeypatch.setattr(update, "_mine", lambda a: a[0] if a else None)
    d = dict(tag_name="v" + version, body="## New\n- things", published_at="2027-01-01T00:00:00Z", assets=[dict(name=name, browser_download_url=url, size=len(body), digest="sha256:" + (sha or hashlib.sha256(body).hexdigest()))])
    def opened(q, timeout=0):
        if calls is not None: calls.append(q.full_url)
        return Reply(json.dumps(d).encode() if q.full_url == update.API else body)
    monkeypatch.setattr(update.urllib.request, "urlopen", opened)


def test_versions_compare_as_numbers():
    assert update.number("v0.10.0") > update.number("0.9.9") and update.number("rubbish") == (0, 0, 0)


def test_finds_fetches_and_remembers(home, monkeypatch):
    calls = []; github(monkeypatch, calls=calls); s = update.check(); assert s["newer"] and s["latest"] == "9.1.0" and not s["ready"]
    update.check(); assert len(calls) == 1          # once a day is enough
    assert update.fetch()["ready"] and update.fetch()["ready"] and len(calls) == 2


def test_off_means_off(home, monkeypatch):
    calls = []; github(monkeypatch, calls=calls); prefs.save(dict(updates="off")); update.check(); assert not calls


def test_wrong_checksum_is_refused(home, monkeypatch):
    github(monkeypatch, sha="0" * 64); update.check(True)
    with pytest.raises(RuntimeError, match="checksum"): update.fetch()
    assert not update.status()["ready"] and not list((home / "update").glob("*.whl"))


def test_other_addresses_are_refused(home, monkeypatch):
    github(monkeypatch); update.check(True); l = update._read("latest.json"); l["file"]["url"] = "https://example.com/eisencut.whl"; update._write("latest.json", l)
    with pytest.raises(RuntimeError): update.fetch()


def installed(tmp_path):
    site = tmp_path / "site"; pkg = site / "eisencut"; (pkg / "ui").mkdir(parents=True); (pkg / "a.py").write_text("old"); (pkg / "ui" / "gone.js").write_text("old"); i = site / "eisencut-0.1.0.dist-info"; i.mkdir()
    (i / "METADATA").write_text("Version: 0.1.0"); (i / "RECORD").write_text("../../Scripts/eisencut.exe,sha256=x,1\neisencut/a.py,,\n"); return site


def wheel(names=(), needs=""):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, t in {"eisencut/a.py": "new", "eisencut/b.py": "new", "eisencut-9.1.0.dist-info/METADATA": f"Version: 9.1.0\n{needs}\n", "eisencut-9.1.0.dist-info/RECORD": "eisencut/a.py,,\n", **dict.fromkeys(names, "x")}.items(): z.writestr(n, t)
    return b.getvalue()


def files(site): return {str(f.relative_to(site)).replace("\\", "/"): f.read_text() for f in site.rglob("*") if f.is_file() and not f.relative_to(site).parts[0].startswith("~")}


@pytest.mark.parametrize("case", ["good", "does not start", "needs fail", "damaged", "foreign files", "file cannot be moved"])
def test_an_update_works_or_changes_nothing(home, monkeypatch, tmp_path, case):
    site = installed(tmp_path); before = files(site); body = b"no zip" if case == "damaged" else wheel(["../evil.py"] if case == "foreign files" else [], "Requires-Dist: mcp>=1.2\nRequires-Dist: faster-whisper; extra == 'lyrics'")
    github(monkeypatch, body); update.check(True); update.fetch(); monkeypatch.setattr(update, "__file__", str(site / "eisencut" / "update.py")); asked = []
    def run(cmd, **k):
        if "-c" in cmd: return subprocess.CompletedProcess(cmd, 1 if case == "does not start" else 0, "" if case == "does not start" else "9.1.0", "")
        asked.append([x for x in cmd if "mcp" in x or "whisper" in x]); return subprocess.CompletedProcess(cmd, case == "needs fail", "", "")
    monkeypatch.setattr(update.subprocess, "run", run); monkeypatch.setattr(update.time, "sleep", lambda s: None)
    if case == "file cannot be moved":
        real = Path.rename
        def rename(a, b):
            if a.name == "b.py" and "-new-" in str(a): raise PermissionError("in use")
            return real(a, b)
        monkeypatch.setattr(Path, "rename", rename)
    r = update.apply(); now = files(site)
    if case == "good":
        assert not r["error"] and now["eisencut/a.py"] == "new" and "eisencut/ui/gone.js" not in now and not list(site.glob("eisencut-0.1.0*")) and asked == [["mcp>=1.2"]]
        assert "../../Scripts/eisencut.exe" in now["eisencut-9.1.0.dist-info/RECORD"]
        update.tidy(); assert not list(site.glob("~*"))
    else: assert r["error"] and now == before and not list(site.glob("eisencut-9*")) and not update.status()["ready"] and update.status()["failed"] and not (tmp_path / "evil.py").exists()
    assert bool(update.news()["error"]) == (case != "good") and not update.news()


def test_settings_refuse_nonsense(home):
    assert prefs.load()["updates"] == "auto"
    with pytest.raises(ValueError): prefs.save(dict(updates="sometimes"))
    with pytest.raises(ValueError): prefs.save(dict(colour="red"))
    (home).mkdir(exist_ok=True); (home / "settings.json").write_text("[broken"); assert prefs.load() == prefs.DEFAULTS


def test_an_older_study_stays_valid(tmp_path):
    from eisencut import media
    f = tmp_path / "a.mp4"; f.write_bytes(b"x"); p, new, cf = media._entry(f, tmp_path)
    old = media.STUDY; media.STUDY = media.OLDER[0]
    try: k6, c6 = media._entry(f, tmp_path)[1:]
    finally: media.STUDY = old
    assert k6 != new and k6[:4] == new[:4]
    c6.parent.mkdir(parents=True, exist_ok=True); c6.write_text("{}"); assert media._entry(f, tmp_path)[1] == k6


def test_the_old_studio_hangs_up():
    """After an update the browser must not go on talking to the old process over a connection it kept."""
    import http.client, threading
    from http.server import BaseHTTPRequestHandler
    from eisencut.studio import Server
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def do_GET(self): self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
        def log_message(self, *a): pass
    srv = Server(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
    for _ in range(2): c.request("GET", "/"); assert c.getresponse().read() == b"ok"
    srv.shutdown(); srv.hang_up(); c.auto_open = 0
    with pytest.raises((OSError, http.client.HTTPException)): c.request("GET", "/"); c.getresponse()
