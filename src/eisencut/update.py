"""Updates. Looks for a new release on GitHub, fetches and checks it in the background, and puts it in place on the next start.

Nothing is replaced while someone is working, the download must match the checksum that GitHub publishes, and if the new
version does not start, the old one is put back.
"""
from __future__ import annotations
import email, hashlib, importlib.metadata as meta, json, platform, re, shutil, subprocess, sys, threading, time, urllib.error, urllib.request, zipfile
from pathlib import Path
from . import __version__, ff, prefs

REPO = "dhia-eddine-mahdaoui/eisencut"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
FILES = f"https://github.com/{REPO}/releases/download/"
EVERY = 20 * 3600
_lock = threading.Lock()
state = dict(step="", done=0, total=0, error="")          # "", looking, downloading


def _dir() -> Path: d = prefs.HOME / "update"; d.mkdir(parents=True, exist_ok=True); return d


def _read(name) -> dict:
    try: d = json.loads((_dir() / name).read_text("utf8")); return d if isinstance(d, dict) else {}
    except (OSError, ValueError): return {}


def _write(name, d): t = _dir() / (name + ".part"); t.write_text(json.dumps(d, indent=1), "utf8"); t.replace(_dir() / name)


def number(v: str) -> tuple:
    m = re.match(r"v?(\d+)\.(\d+)(?:\.(\d+))?$", str(v).strip()); return tuple(int(x or 0) for x in m.groups()) if m else (0, 0, 0)


def from_source() -> bool:
    """A copy that runs from a checkout is updated with git, not by replacing files."""
    try: d = meta.distribution("eisencut"); u = json.loads(d.read_text("direct_url.json") or "{}"); return bool((u.get("dir_info") or {}).get("editable")) or not (Path(str(d.locate_file("eisencut"))).resolve() == Path(__file__).resolve().parent)
    except (meta.PackageNotFoundError, ValueError): return True


def _mine(assets) -> dict | None:
    """The wheel for this computer."""
    m = platform.machine().lower(); arm = m in ("arm64", "aarch64")
    ok = (lambda n: n.endswith("win_arm64.whl" if arm else "win_amd64.whl")) if sys.platform == "win32" else (lambda n: "macosx" in n and ("universal2" in n or ("arm64" if arm else "x86_64") in n)) if sys.platform == "darwin" else (lambda n: "linux" in n and n.endswith("aarch64.whl" if arm else "x86_64.whl"))
    return next((a for a in assets if a["name"].startswith("eisencut-") and a["name"].endswith(".whl") and ok(a["name"])), None)


def check(force=False) -> dict:
    """Ask GitHub, at most once a day unless forced. Raises only when forced."""
    old = _read("latest.json")
    if not force and (prefs.load()["updates"] == "off" or time.time() - old.get("checked", 0) < EVERY): return status()
    with _lock:
        state.update(step="looking", error="")
        try:
            q = urllib.request.Request(API, headers={"User-Agent": "eisencut", "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(q, timeout=15) as r: d = json.loads(r.read(1 << 20))
            a = _mine(d.get("assets") or []); _write("latest.json", dict(version=d["tag_name"].lstrip("v"), notes=(d.get("body") or "")[:20000], page=f"https://github.com/{REPO}/releases/tag/{d['tag_name']}", date=(d.get("published_at") or "")[:10], checked=time.time(), file=dict(name=a["name"], url=a["browser_download_url"], size=a["size"], sha=(a.get("digest") or "").removeprefix("sha256:")) if a else None))
        except urllib.error.HTTPError as e:
            if e.code == 404: _write("latest.json", dict(version=__version__, checked=time.time()))          # nothing released yet
            elif force: raise RuntimeError("GitHub did not answer as expected. Try again later.") from None
        except (OSError, ValueError, KeyError) as e:
            if force: raise RuntimeError("Could not reach GitHub. Check the internet connection.") from e
        finally: state["step"] = ""
    return status()


def status() -> dict:
    l = _read("latest.json"); r = _read("ready.json"); v = l.get("version") or __version__; new = number(v) > number(__version__)
    return dict(current=__version__, latest=v, newer=new, ready=bool(new and r.get("version") == v and Path(r.get("file", "")).is_file()), notes=l.get("notes", "") if new else "", page=l.get("page", ""), date=l.get("date", ""), checked=l.get("checked", 0), size=(l.get("file") or {}).get("size", 0), source=from_source(), failed=_read("last.json").get("error", "") if _read("last.json").get("to") == v else "", **{k: state[k] for k in ("step", "done", "total", "error")})


def fetch() -> dict:
    """Download the newest version and check it. It is not installed yet."""
    s = status(); f = _read("latest.json").get("file")
    if not s["newer"] or s["ready"]: return s
    if s["source"]: raise RuntimeError("This copy runs from source. Update it with git pull.")
    if not f: raise RuntimeError(f"There is no ready-made version {s['latest']} for this computer. See {s['page']}")
    if not f["url"].startswith(FILES) or not re.fullmatch(r"[0-9a-f]{64}", f["sha"]) or not re.fullmatch(r"[\w.\-]+\.whl", f["name"]): raise RuntimeError("The release has no checksum, so it was not installed.")
    with _lock:
        if status()["ready"]: return status()
        p = _dir() / f["name"]; t = p.with_suffix(".part"); H = hashlib.sha256(); state.update(step="downloading", done=0, total=f["size"], error="")
        try:
            with urllib.request.urlopen(urllib.request.Request(f["url"], headers={"User-Agent": "eisencut"}), timeout=30) as r, open(t, "wb") as o:
                while b := r.read(1 << 17):
                    o.write(b); H.update(b); state["done"] += len(b)
                    if state["done"] > f["size"] + 1024: raise RuntimeError("The download is larger than announced, so it was thrown away.")
            if H.hexdigest() != f["sha"]: raise RuntimeError("The download does not match its checksum, so it was thrown away.")
            t.replace(p); _write("ready.json", dict(version=s["latest"], file=str(p), sha=f["sha"]))
            for q in _dir().glob("*.whl"):
                if q != p: q.unlink(missing_ok=True)
        except OSError as e: state["error"] = "The download stopped. Check the internet connection."; raise RuntimeError(state["error"]) from e
        except RuntimeError as e: state["error"] = str(e); raise
        finally: state["step"] = ""; t.unlink(missing_ok=True)
    return status()


def background(found=lambda s: None):
    """Look now and then, as the person chose. Never raises."""
    def go():
        while True:
            try:
                s = check()
                if s["newer"] and not s["ready"] and prefs.load()["updates"] == "auto" and not s["source"] and not s["failed"]: s = fetch()
                found(s)
            except Exception as e: state["error"] = str(e)
            time.sleep(3600)
    threading.Thread(target=go, daemon=True).start()


def _pip() -> list[str]:
    import importlib.util
    if importlib.util.find_spec("pip"): return [sys.executable, "-m", "pip", "install", "--upgrade", "--no-input", "--disable-pip-version-check"]
    if u := shutil.which("uv"): return [u, "pip", "install", "--python", sys.executable]
    raise RuntimeError("pip is missing from this Python, so the update has to be installed by hand.")


def apply() -> dict:
    """Put the fetched version in place. The caller must start a new process afterwards: this one still runs the old code.

    pip only brings what the new version needs. It cannot replace the package itself, because on Windows the `eisencut`
    command that started this process is in use. The files are exchanged here, one by one, and every move can be undone."""
    r = _read("ready.json"); w = Path(r.get("file", "")); out = {"from": __version__, "to": r.get("version", ""), "time": time.time(), "error": ""}; undo = None
    try:
        if from_source(): raise RuntimeError("This copy runs from source. Update it with git pull.")
        if number(r.get("version", "")) <= number(__version__): raise RuntimeError("There is nothing to install.")
        if not w.is_file() or hashlib.sha256(w.read_bytes()).hexdigest() != r["sha"]: raise RuntimeError("The downloaded file has changed. Look for updates again.")
        site = Path(__file__).resolve().parent.parent; new = site / f"~eisencut-new-{time.time_ns()}"
        try:
            needs = _unpack(w, new, site)
            if needs:
                p = subprocess.run([*_pip(), *needs], capture_output=True, text=True, encoding="utf8", errors="replace", cwd=_dir(), timeout=900, **ff.NOWIN); (_dir() / "install.log").write_text(p.stdout + p.stderr, "utf8")
                if p.returncode: raise RuntimeError(f"Something that version {r['version']} needs could not be installed, so {__version__} stays. Details are in {_dir() / 'install.log'}")
            undo = _swap(new, site)
            q = subprocess.run([sys.executable, "-B", "-c", "import eisencut, eisencut._core, eisencut.studio, eisencut.cli; print(eisencut.__version__)"], capture_output=True, text=True, cwd=_dir(), timeout=120, **ff.NOWIN)
            if q.stdout.strip() != r["version"]: (_dir() / "install.log").write_text(q.stdout + q.stderr, "utf8"); raise RuntimeError(f"Version {r['version']} did not start on this computer, so {__version__} was put back.")
        except BaseException:
            if undo: undo()
            raise
        finally: shutil.rmtree(new, ignore_errors=True)
    except (OSError, KeyError, ValueError, RuntimeError, zipfile.BadZipFile, subprocess.SubprocessError) as e: out["error"] = "The downloaded file is damaged. Look for updates again." if isinstance(e, zipfile.BadZipFile) else str(e)
    _write("last.json", out); (_dir() / "ready.json").unlink(missing_ok=True); w.unlink(missing_ok=True) if w.name.endswith(".whl") else None
    return out


def _unpack(wheel: Path, to: Path, site: Path) -> list[str]:
    """Open the wheel next to the installed package. Returns what it needs."""
    with zipfile.ZipFile(wheel) as z:
        if any(not re.match(r"eisencut(-[\w.]+\.dist-info)?/", n) or ".." in n.split("/") for n in z.namelist()): raise RuntimeError("The download holds files that do not belong to Eisencut, so it was not installed.")
        z.extractall(to)
    info = next(to.glob("eisencut-*.dist-info")); old = next(site.glob("eisencut-*.dist-info"), None); (info / "INSTALLER").write_text("pip\n", "utf8")
    if old and (old / "RECORD").is_file():                           # pip keeps knowing the command it made, for a later uninstall
        with open(info / "RECORD", "a", encoding="utf8", newline="") as f: f.writelines(l + "\n" for l in (old / "RECORD").read_text("utf8").splitlines() if l.startswith("..")); f.write(f"{info.name}/INSTALLER,,\n")
    need = email.message_from_string((info / "METADATA").read_text("utf8")).get_all("Requires-Dist") or []; return [n for n in need if "extra ==" not in n]


def _swap(new: Path, site: Path):
    """Exchange the files of the package. Returns a function that brings the old ones back. A file in use can be moved, though not deleted."""
    trash = site / f"~eisencut-old-{time.time_ns()}"; done = []

    def move(a: Path, b: Path):
        b.parent.mkdir(parents=True, exist_ok=True)
        for n in range(6):
            try: a.rename(b); return
            except PermissionError:                                  # a virus scanner looks at new files for a moment
                if n == 5: raise
                time.sleep(.3)

    def clear():                                                     # an empty dist-info would look like an installed version
        for d in [site / "eisencut", *site.glob("eisencut-*.dist-info")]:
            for q in sorted((x for x in d.rglob("*") if x.is_dir()), reverse=True):
                try: q.rmdir()
                except OSError: pass
            try: d.rmdir()
            except OSError: pass

    def undo():
        for q in (site / "eisencut").rglob("__pycache__"): shutil.rmtree(q, ignore_errors=True)
        for a, b in reversed(done): move(b, a)
        clear()
    try:
        for root in [site / "eisencut", *site.glob("eisencut-*.dist-info")]:
            for f in [x for x in root.rglob("*") if x.is_file()]: b = trash / f.relative_to(site); move(f, b); done.append((f, b))
        for f in [x for x in new.rglob("*") if x.is_file()]: b = site / f.relative_to(new); move(f, b); done.append((f, b))
        clear()
    except BaseException: undo(); raise
    return undo


def tidy():
    """Remove what the last update could not delete because it was still running."""
    if from_source(): return
    for p in Path(__file__).resolve().parent.parent.glob("~*isencut*"):
        if time.time() - p.stat().st_ctime > 60 or "-new-" not in p.name: shutil.rmtree(p, ignore_errors=True)


def news() -> dict:
    """What the last update did, told once."""
    l = _read("last.json")
    if not l or l.get("told"): return {}
    _write("last.json", {**l, "told": True}); return l
