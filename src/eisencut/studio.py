"""Eisencut Studio: the editor window. A small server on this computer only; the page it serves is the whole interface.

    eisencut studio [project folder]
"""
from __future__ import annotations
import hashlib, json, mimetypes, os, re, secrets, shutil, socket, struct, subprocess, sys, threading, time, traceback, webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import cv2
import numpy as np
from . import __version__, _core, prefs, update, engine, ff, hear, idle, invent, library, looks, media, review, sound
from .project import CLIP_KEYS, Project
from .text import FONTS

UI = Path(__file__).parent / "ui"
HOME = prefs.HOME
RANGE = dict(ex=(-3, 3), con=(-.3, 1), piv=(.1, .8), sat=(0, 2), temp=(-1, 1), tint=(-1, 1), lift=(0, .3), crisp=(0, 1.5), hue=(-180, 180), split=(0, 2), duo=(0, 1), bloom=(0, 1.5), halation=(0, 1.5), grain=(0, 1.5), vignette=(0, 1), ca=(0, 2), dust=(0, 1.5), embers=(0, 1.5), leak=(0, 1), flare=(0, 1))
NAMES = dict(ex="Exposure", con="Contrast", piv="Pivot", sat="Saturation", temp="Temperature", tint="Tint", lift="Fade", crisp="Clarity", hue="Hue", split="Split tone", duo="Duotone", bloom="Glow", halation="Halation", grain="Grain", vignette="Vignette", ca="Fringing", dust="Dust", embers="Embers", leak="Light leak", flare="Flare", shA="Shadow colour", hiA="Highlight colour", d0="Duotone dark", d1="Duotone mid", d2="Duotone light", halC="Halation colour", partC="Particle colour")
CUT_ABOUT = dict(whip=("Movement", "Fast blurred pan"), push=("Movement", "Rush forward into the next shot"), pull=("Movement", "Rush back out of the shot"), spin=("Movement", "Full rotation"), roll=("Movement", "Quarter roll with blur"), drop=("Movement", "Falls into place"), shake=("Movement", "Impact shake"),
                 dissolve=("Light", "Cross dissolve"), luma=("Light", "Bright parts arrive first"), flash=("Light", "White flash"), dip=("Light", "Through black"), defocus=("Light", "Out of focus and back"), burn=("Light", "Film burns through"), leak=("Light", "Warm light floods in"),
                 ink=("Organic", "Ink runs down"), liquid=("Organic", "Both shots melt"), tear=("Organic", "Torn paper"), swirl=("Organic", "Pulled round a point"),
                 portal=("Shape", "Through the subject"), iris=("Shape", "Opening circle"), slices=("Shape", "Sliding panels"), wipe=("Shape", "Edge wipe"), blinds=("Shape", "Bands open"), tiles=("Shape", "Flipping squares"), stripes=("Shape", "Colour bars sweep"), mirror=("Shape", "Kaleidoscope fold"), subject=("Shape", "The figure lands first"), halftone=("Shape", "Printed dots grow"),
                 glitch=("Digital", "Signal breaks"), mosaic=("Digital", "Pixels swap"), scan=("Digital", "Bright line draws"), negative=("Digital", "Two negative frames"), strip=("Digital", "Film slips in the gate"), shatter=("Digital", "Breaks like glass"), echo=("Movement", "Ghosted rush"))
FX_LEN = dict(flash=.35, punch=.4, shake=.5, negative=.085, ink=.125, edge=.085, rgb=.4, radial=.4, glitch=.3, black=.2, dim=.5, flare=.8, strobe=.4)


def catalog(P: Project | None = None) -> dict:
    """Everything the library and the inspector can offer."""
    own = (P.d.get("plan") or {}) if P else {}
    cuts = [dict(name=k, group=CUT_ABOUT.get(k, ("More", ""))[0], about=CUT_ABOUT.get(k, ("", library.CUTS.get(k, {}).get("about", "")))[1], dur=engine.cut_len({}, k), before=float(library.CUTS[k].get("before", .5)) if k in library.CUTS else .5, dir=k in ("whip", "push", "roll", "spin", "wipe", "blinds", "stripes", "scan", "strip", "leak"), at=k in ("portal", "iris", "swirl", "tiles", "shatter", "echo"), color=k in ("stripes", "scan", "wipe", "leak")) for k in [*engine.CUTS, *library.CUTS] if k != "cut"]
    cuts += [dict(name=k, group="This project", about="Written for this edit", dur=float((v if isinstance(v, dict) else {}).get("dur", .6)), before=float((v if isinstance(v, dict) else {}).get("before", .5)), dir=True, at=True, color=True) for k, v in (own.get("transitions") or {}).items()]
    fx = [dict(name=k, about=v["about"], color=k in ("print", "tint")) for k, v in library.FX.items()] + [dict(name=k, about="Written for this edit", color=True, own=True) for k in (own.get("effects") or {})]
    return dict(cuts=cuts, fx=fx, hits=[dict(name=k, dur=FX_LEN.get(k, .4)) for k in engine.HITS], looks=[dict(name=k, values={**looks.BASE, **v}) for k, v in looks.LOOKS.items()], base=looks.BASE, ranges=RANGE, names=NAMES, fonts=list(FONTS), text_in=["blur", "letters", "rise", "slam", "track", "flicker", "type", "whip", "drop", "scatter", "fade", "cut"], text_out=["blur", "fade", "whip", "zoom", "scatter", "track", "flicker", "cut"], sounds=sound.KINDS, families=list(invent.FAMILIES), styles=["auto", *invent.HINTS])


class Studio:
    """One open project and the renderer that shows it."""
    def __init__(self):
        self.P: Project | None = None; self.lock = threading.RLock(); self.r = None; self.rk = None; self.play_id = 0; self.jobs = {}; self.busy = ""; self.two = None; self.pool = ThreadPoolExecutor(6); self.tiles = ThreadPoolExecutor(1); self.key = secrets.token_urlsafe(18); self.mt = 0; self.wav_lock = threading.Lock(); self.bell = threading.Condition(); self.seen = (None, 0, 0.)

    # ---- project
    def need(self) -> Project:
        if not self.P: raise ValueError("open a project first")
        return self.P

    def open(self, folder):
        with self.lock:
            self.P = Project(folder); self.mt = self._mtime(); self._drop(); f = HOME / "recent.json"; HOME.mkdir(parents=True, exist_ok=True); L = [x for x in self.recent() if x["dir"] != str(self.P.dir)]
            ff.dump([dict(dir=str(self.P.dir), name=self.P.dir.name, time=int(time.time())), *L][:24], f)
        if self.waiting() and not self.busy: self.work("Watching the footage", lambda: self.watched(self.P))
        elif not self.waiting(): self.tiles.submit(self.warm)
        return self.state()

    def watched(self, P):
        n = len(P.infos); self.pool.submit(self.heard); return n

    def heard(self) -> list[dict]:
        """The best sounds of every file: whole spoken lines first, then sharp ones."""
        P = self.need(); out = []
        for i in self.studied(P):
            if i["kind"] != "video": continue
            g = hear.study(i, P.dir); L = sorted((l for l in g["lines"] if hear.good(l) > -.15), key=lambda l: -hear.good(l))[:14]; H = sorted((h for h in g["hits"] if h[1] > .3), key=lambda h: -h[1])[:14]
            out.append(dict(path=i["path"], name=Path(i["path"]).name, lines=[dict(a=l["a"], dur=round(l["b"] - l["a"], 2), text=l.get("text", "")) for l in sorted(L, key=lambda l: l["a"])], hits=[dict(a=max(0, h[0] - .03), dur=round(min(1.5, h[2] + .25), 2)) for h in sorted(H, key=lambda h: h[0])]))
        return out

    def snippet(self, src, a, d) -> bytes:
        if src not in self.need().d["assets"]: raise ValueError("not part of this project")
        x = ff.audio(src, 24000, max(0, a), min(12, max(.1, d)), 1); x = np.clip(x * min(8, .5 / max(.02, float(np.abs(x).max(initial=0)))), -1, 1); b = (x * 32767).astype("<i2").tobytes()
        return b"RIFF" + struct.pack("<I", 36 + len(b)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 24000, 48000, 2, 16) + b"data" + struct.pack("<I", len(b)) + b

    def warm(self):
        """Choose the sample shots before the library is opened, so its pictures come at once."""
        try: self.pair(self.P, self.studied(self.P))
        except Exception: pass          # the library asks again and says what is wrong

    def studied(self, P): return [i for p in P.d["assets"] if media.known(p, P.dir) for i in [media.analyze(p, P.dir)] if i["shots"]]

    def waiting(self) -> list[str]:
        """Files of the open project that have not been studied yet. Nothing can be shown from them until then."""
        return [p for p in self.P.d["assets"] if Path(p).exists() and not media.known(p, self.P.dir)] if self.P else []

    def recent(self):
        f = HOME / "recent.json"
        try: L = json.loads(f.read_text("utf8"))
        except (OSError, ValueError): return []
        out = []
        for x in L:
            p = Path(x["dir"]) / "eisencut.json"
            if p.exists():
                try: d = json.loads(p.read_text("utf8")); q = d.get("plan") or {}; C = q.get("clips") or []; x.update(clips=len(C), length=C[-1]["end"] if C else 0, song=Path(d["song"]).stem if d.get("song") else "", size=q.get("size")); out.append(x)
                except (OSError, ValueError): pass
        return out

    def poster(self, folder) -> bytes:
        """One good frame of a recent project, kept until the edit changes."""
        if folder not in {x["dir"] for x in self.recent()}: raise ValueError("not a recent project")
        d = Path(folder); f = ff.cache_dir(d) / "poster.jpg"; src = d / "eisencut.json"
        if f.exists() and f.stat().st_mtime >= src.stat().st_mtime: return f.read_bytes()
        p = json.loads(src.read_text("utf8")).get("plan")
        if not p: raise ValueError("not cut yet")
        r = engine.Renderer(p, d, 270, "draft")
        try: F = r.frames([r.dur * u for u in (.22, .37, .52, .71)])
        finally: r.close()
        im = max(F, key=lambda x: float(x.std()) - .4 * abs(float(x.mean()) - 105) + 40 * bool(media.faces(x)) + min(40., float(cv2.Laplacian(x, cv2.CV_32F).std()))); b = jpg(im, 86); f.write_bytes(b); return b

    def _mtime(self): return self.P.f.stat().st_mtime if self.P and self.P.f.exists() else 0

    def fresh(self):
        """Take in what another program (Claude, the command line) saved to the same project."""
        if self.P and self._mtime() != self.mt:
            with self.lock:
                try: self.P = Project(self.P.dir); self.mt = self._mtime()
                except ValueError: pass
        return self.P

    def saved(self): self.mt = self._mtime(); self.ring()

    def ring(self):
        """Tell a waiting window that there is something new."""
        with self.bell: self.bell.notify_all()

    def rev(self, seen=None, wait=0.):
        """What the window has to know about. With `wait` the answer comes once it differs from what was `seen`, or after that many seconds: a window that asks like this gets news at once and costs nothing in between."""
        end = time.monotonic() + min(wait, 60)
        while True:
            r = self._rev(); k = hashlib.md5(json.dumps(r).encode()).hexdigest()[:12]
            if k != seen or time.monotonic() >= end: return dict(r, seen=k)
            with self.bell: self.bell.wait(1.)                      # another program may write to the project: look once a second

    def _rev(self):
        from . import matte
        P = self.fresh(); A = P.d["assets"] if P else []; part = {k: round(v, 3) for k, v in list(media.PROGRESS.items())}; k = (self.mt, str(P.dir) if P else "", tuple(A), self.busy, tuple(part)); now = time.monotonic()
        if self.seen[0] != k or now - self.seen[2] > 20: self.seen = (k, sum(media.known(p, P.dir) for p in A), now)
        return dict(app=__version__, update=brief(), loading=dict(matte.loading), version=P.d["version"] if P else 0, busy=self.busy, dir=str(P.dir) if P else "", assets=len(A), known=self.seen[1], progress=part, song=P.d["song"] if P else "")

    def state(self):
        P = self.fresh()
        if not P: return dict(project=None, recent=self.recent())
        s = P.song; A = []
        for p in P.d["assets"]:
            if not Path(p).exists(): A.append(dict(path=p, name=Path(p).name, missing=True, shots=[])); continue
            if not media.known(p, P.dir): A.append(dict(path=p, name=Path(p).name, pending=True, shots=[])); continue
            i = media.analyze(p, P.dir); A.append(dict(path=p, name=Path(p).name, kind=i["kind"], w=i["width"], h=i["height"], duration=i["duration"], fps=i["fps"], shots=[{k: x.get(k) for k in ("id", "start", "end", "peak", "action", "light", "camera")} for x in i["shots"]]))
        song = dict(path=P.d.get("song") or "", name=Path(s["path"]).stem, duration=s["duration"], bpm=s["bpm"], key=s["key"], mood=s["mood"]["tags"], beats=s["beats"], bars=s["bars"], sections=s["sections"], drops=s["drops"], hits=[[h["t"], h["kind"], h["s"]] for h in s["hits"]], rate=s["curves"]["rate"], level=[round(v, 3) for v in s["curves"]["level"]], bass=[round(v, 3) for v in s["curves"]["bass"]], words=s["words"]) if s else None
        return dict(project=dict(dir=str(P.dir), name=P.dir.name), version=P.d["version"], plan=P.d.get("plan"), song=song, assets=A, tags=P.d["tags"], catalog=catalog(P), busy=self.busy, treatment=P.d.get("treatment"))

    def versions(self):
        P = self.need(); out = []
        for f in sorted((P.dir / "versions").glob("v*.json"), reverse=True)[:60]:
            try: d = json.loads(f.read_text("utf8")); out.append(dict(v=int(f.stem[1:]), note=d.get("note", ""), time=d.get("time", ""), clips=len(d["plan"]["clips"])))
            except (OSError, ValueError, KeyError): pass
        return out

    # ---- pictures
    def _drop(self):
        if self.r: self.r.close()
        self.r = self.rk = None

    def _rest(self):
        """The window has been left alone for minutes: give back what the picture in it needs. The next one brings it back in a moment."""
        if not self.lock.acquire(timeout=1): return False
        try: self._drop()
        finally: self.lock.release()

    def renderer(self, h, plan=None):
        P = self.need(); p = plan or P.plan; k = (hashlib.md5(json.dumps(p, sort_keys=True, default=str).encode()).hexdigest(), h)
        if self.rk != k: self._drop(); self.r = engine.Renderer(p, P.dir, h, "draft"); self.rk = k
        return self.r

    def frame(self, t, h, plan=None):
        self.ready(plan)
        idle.hold("viewer", self._rest, 240.)
        with self.lock:
            r = self.renderer(h, plan); im = r.frame(min(max(0, t), max(0, r.dur - 1e-3)))
        return jpg(im, 90)

    def ready(self, plan=None):
        w = self.waiting(); used = {q.get("src") for c in (plan or self.need().plan)["clips"] for q in [c, *(c.get("panes") or [])]} if w else set()
        if used & set(w): raise ValueError("still watching the footage")

    def play(self, t, h, write):
        """Stream the edit as JPEG pictures, each with its length in front, for as long as someone is watching."""
        self.play_id += 1; me = self.play_id; P = self.need(); r = engine.Renderer(P.plan, P.dir, h, "draft"); srv = socket.create_server(("127.0.0.1", 0)); srv.settimeout(20); n = max(1, int(round((r.dur - t) * r.fps))); err = []
        def run():
            try: r.ahead(np.arange(n) / r.fps + t, lambda: me == self.play_id); r.core.render(float(t), n, [], ["-c:v", "mjpeg", "-q:v", "3", "-huffman", "default", "-pix_fmt", "yuvj420p", "-f", "mjpeg", f"tcp://127.0.0.1:{srv.getsockname()[1]}"])
            except Exception as e: err.append(e)
            finally:
                try: socket.create_connection(srv.getsockname(), .2).close()
                except OSError: pass
        th = threading.Thread(target=run, daemon=True); th.start(); c = None
        try:
            c, _ = srv.accept(); c.settimeout(30); b = bytearray(); a = 0
            while me == self.play_id:
                d = c.recv(1 << 17)
                if not d: break
                b += d
                while True:                                         # pictures end with FFD9, which never occurs inside one
                    e = b.find(b"\xff\xd9", a)
                    if e < 0: a = max(0, len(b) - 1); break
                    write(struct.pack("<I", e + 2) + bytes(b[:e + 2])); del b[:e + 2]; a = 0
        except (OSError, ConnectionError): pass
        finally:
            r.core.stop(); c and c.close(); srv.close(); th.join(10); r.close()

    def thumb(self, src, t, h, shot=None):
        if not media.known(src, self.need().dir): raise ValueError("still watching the footage")
        P = self.need(); src = str(Path(src))
        if src not in P.d["assets"] and src not in {c.get("src") for c in (P.d.get("plan") or {}).get("clips", [])}: raise ValueError("not part of this project")
        i = media.analyze(src, P.dir); f = ff.cache_dir(P.dir) / "thumbs" / f"{i['key']}-{int(t * 10)}-{h}.jpg"
        if f.exists(): return f.read_bytes()
        if shot and (g := f.with_name(f"{i['key']}-s{int(shot.split('.')[-1])}.jpg")).exists(): return g.read_bytes()
        w = max(2, round(h * i["width"] / i["height"]))
        if i["kind"] == "image": im = cv2.resize(media.imread(src)[..., :3], (w, h), interpolation=cv2.INTER_AREA)
        else:
            from . import segments
            n = int(min(max(0, t), i["duration"] - .1) * i["fps"]); g = segments.find(i, n, n, P.dir); im = segments.still(i, g, n, w) if g else media.frame(src, n / i["fps"], w, i["crop"])
        b = jpg(im, 82); f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b); return b

    def pair(self, P, A):
        """Two good-looking, different shots for the samples in the library: people first, never a title card."""
        k = "|".join(i["key"] for i in A)
        if self.two and self.two[0] == k: return self.two[1]
        f = ff.cache_dir(P.dir) / "tiles" / "pair.json"; by = {s["id"]: (s, i) for i in A for s in i["shots"]}
        try: got = json.loads(f.read_text()); ids = got["ids"] if got["key"] == k else []
        except (OSError, ValueError, KeyError): ids = []
        if len(ids) != 2 or any(x not in by for x in ids):
            score = lambda s: s["contrast"] + .9 * s["sat"] - 2.2 * abs(s["light"] - .42) - .5 * max(0, s["action"] - .5)
            S = sorted((q for q in by.values() if q[1]["kind"] == "image" or q[0]["end"] - q[0]["start"] > 1.2), key=lambda q: -score(q[0]))[:18] or list(by.values())[:2]; L = []
            with ThreadPoolExecutor(6) as X: pics = list(X.map(lambda q: media.frame(q[1]["path"], 0 if q[1]["kind"] == "image" else q[0]["start"] + .4 * (q[0]["end"] - q[0]["start"]), 640, q[1].get("crop")), S))
            for (s, i), im in zip(S, pics):
                if im.shape[2] > 3: im = im[..., :3]
                if i["kind"] == "video" and media.letters(im) >= 10: continue
                try: F = media.faces(im)
                except Exception: F = []                                    # no face model yet: judge by light and colour alone
                L.append((score(s) + (.9 if F else 0), s, i))
            L.sort(key=lambda q: -q[0]); L = L or [(0, *S[0])]; a = L[0]; b = max(L[1:7] or [a], key=lambda q: q[0] + 1.5 * abs(q[1]["warm"] - a[1]["warm"]) + abs(q[1]["light"] - a[1]["light"]))
            ids = [a[1]["id"], b[1]["id"]]; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(dict(key=k, ids=ids)))
        self.two = (k, [by[x] for x in ids]); return self.two[1]

    def tile(self, kind, name):
        """A small strip of pictures that shows what a library item does, made from the project's own footage."""
        P = self.need(); A = self.studied(P)
        if not A: raise ValueError("add footage first")
        a, b = self.pair(P, A); own = (P.d.get("plan") or {}); code = json.dumps((own.get("transitions" if kind == "cut" else "effects") or {}).get(name, ""))
        f = ff.cache_dir(P.dir) / "tiles" / (hashlib.md5(f"3{kind}{name}{code}{a[0]['id']}{b[0]['id']}{library.CUTS.get(name) or library.FX.get(name)}".encode()).hexdigest() + ".jpg")
        if f.exists(): return f.read_bytes()
        clip = lambda q, s, e, **k: dict(id=f"x{s}", src=q[1]["path"], start=s, end=e, speed=.7, **({"in": q[0]["start"] + .15} if q[1]["kind"] == "video" else {}), **k); p = dict(size=[1920, 1080], fps=24, look="clean", clips=[], text=[], hits=[], camera=dict(handheld=0), transitions=own.get("transitions") or {}, effects=own.get("effects") or {}); n = 14
        if kind == "cut": p["clips"] = [clip(a, 0, 1.), clip(b, 1., 2., cut=dict(type=name))]
        elif kind == "fx": p["clips"] = [clip(a, 0, 1.2, fx=name)]
        elif kind == "look": p["clips"] = [clip(a, 0, 1.2)]; p["look"] = name; n = 1
        elif kind == "hit": p["clips"] = [clip(a, 0, 1.2)]; p["hits"] = [dict(t=.4, type=name, amount=1, dur=FX_LEN.get(name, .4))]
        elif kind == "text": p["clips"] = [dict(id="x", src=None, color="#24262b", start=0, end=2)]; p["text"] = [dict(text="Title", start=.15, end=1.9, font="wide", size=.24, pos=[.5, .5], glow=0, **{"in": name})]
        with self.lock: busy = self.play_id
        r = engine.Renderer(p, P.dir, 108, "draft")
        try:
            if kind == "cut": _, _, x, y = r.windows(1); T = np.linspace(max(0, min(x, .97) - .03), max(y, 1.03) + .03, n)
            elif kind == "text": T = np.linspace(.12, 1.2, n)
            else: T = np.linspace(.3, .95, n) if n > 1 else [.5]
            F = r.frames(T)
        finally: r.close()
        b = jpg(np.hstack(F), 84); f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b); return b

    def wav(self) -> Path:
        P = self.need(); p = P.plan; C = p["clips"]; dur = max(c["end"] for c in C); k = hashlib.md5(json.dumps([p.get("song"), p.get("sfx"), p.get("loudness", -14), dur, [(c.get("src"), c.get("in"), c["start"], c["end"], c.get("speed"), c.get("sound"), c.get("duck")) for c in C if c.get("sound")]], default=str).encode()).hexdigest()[:16]; f = ff.cache_dir(P.dir) / "mix" / f"{k}.wav"
        with self.wav_lock:
            if not f.exists():
                f.parent.mkdir(parents=True, exist_ok=True); t = f.with_suffix(".part.wav"); sound.mix(p, t, dur); t.replace(f)
                for old in sorted(f.parent.glob("*.wav"), key=lambda q: q.stat().st_mtime)[:-6]: old.unlink(missing_ok=True)
        return f

    # ---- slow work, one at a time, visible in the window
    def work(self, name, f):
        if self.busy: raise ValueError(f"still busy: {self.busy}")
        self.busy = name; j = f"j{len(self.jobs) + 1}"; J = self.jobs[j] = dict(state="running", name=name, error=""); self.ring()
        def go():
            try:
                with ff.calm(): J["result"] = f()
                J["state"] = "done"
            except Exception as e:
                J.update(state="failed", error=str(e) or type(e).__name__)
                if not isinstance(e, (ValueError, RuntimeError, OSError)): traceback.print_exc()
            finally: self.busy = ""; self.saved()
        threading.Thread(target=go, daemon=True).start(); return dict(job=j)

    exporting = None

    def export(self, folder, name, given):
        from . import export as X
        P = self.need(); P.plan; s = X.settings(given); name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name or "").strip(" .") or f"{P.dir.name}-v{P.d['version']:03d}"; ext = X.FORMATS[s["format"]]; name = name[:-len(ext)] if name.lower().endswith(ext) else name; d = Path(folder) if folder else P.dir; J = {}
        if not d.is_dir(): raise ValueError(f"there is no folder {d}")
        def f():
            t = [time.time(), 0]; t0 = time.time()
            def prog(k, n, part, parts):
                if part != t[1]: t[:] = [time.time(), part]
                J.update(done=k, total=n, part=part, parts=parts, fps=k / max(.1, time.time() - t[0])); return not J.get("stop")
            self.exporting = J
            try: done = X.run(P, d / (name + ext), s, prog)
            except X.Stopped: return dict(stopped=True, files=[])
            finally: self.exporting = None
            i = ff.probe(str(done[0])) if s["format"] not in ("wav", "mp3") else {}
            return dict(out=str(done[0]), files=[dict(path=str(o), size=o.stat().st_size) for o in done], size=sum(o.stat().st_size for o in done), seconds=round(time.time() - t0, 1), width=i.get("width"), height=i.get("height"))
        q = self.work("Exporting", f); self.jobs[q["job"]]["progress"] = J; return q

    # ---- settings and updates
    def settings(self):
        """Everything the Settings window shows."""
        from . import matte
        size = lambda d: sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) if d.exists() else 0
        with self.lock: gpu = (self.r or engine.Renderer(dict(size=[64, 36], clips=[]), ".", 36, "draft")).core.renderer
        return dict(prefs=prefs.load(), update=update.status(), graphics=gpu, ffmpeg=ff.ffmpeg(), python=sys.version.split()[0], home=str(HOME), models=dict(path=str(matte._dir()), size=size(matte._dir())), cache=dict(size=size(ff.cache_dir(self.P.dir)) if self.P else 0, name=self.P.dir.name if self.P else ""))

    def clear(self):
        """Throw away what can be worked out again. The project, its versions and its media are not touched."""
        P = self.need()
        if self.busy: raise ValueError(f"wait until this is done: {self.busy}")
        with self.lock:
            self._drop(); _core.forget()
            for n in ("shots", "tiles", "mix", "matte", "thumbs"): shutil.rmtree(ff.cache_dir(P.dir) / n, ignore_errors=True)
        return self.settings()

    leave = None

    def install(self):
        """Fetch the new version if that has not happened yet, then close; `main` puts it in place and starts it."""
        if self.busy: raise ValueError(f"wait until this is done: {self.busy}")
        if not self.leave: raise ValueError("start the Studio with 'eisencut studio' to update from here")
        def f():
            update.fetch()
            if not update.status()["ready"]: raise RuntimeError("There is nothing to install.")
            self.leave(); return {}
        return self.work("Downloading the update", f)

    def export_stop(self):
        if self.exporting is not None: self.exporting["stop"] = True
        return dict(ok=True)


def jpg(im, q=88) -> bytes: return cv2.imencode(".jpg", im[..., ::-1], [1, q])[1].tobytes()


def pick(kind, title, start="") -> list[str]:
    """The system's own file dialog, in a process of its own so it can never freeze the window."""
    code = ("import sys,json,tkinter as tk\nfrom tkinter import filedialog as F\nsys.stdout.reconfigure(encoding='utf8')\nr=tk.Tk();r.withdraw();r.attributes('-topmost',True)\nk,t,s=sys.argv[1:4];o=dict(title=t,initialdir=s or None,parent=r)\n"
            "V=[('Video and images','*.mp4 *.mov *.mkv *.webm *.avi *.m4v *.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff'),('All files','*.*')];A=[('Audio','*.mp3 *.wav *.flac *.m4a *.ogg *.aac'),('All files','*.*')]\n"
            "x=list(F.askopenfilenames(filetypes=V,**o)) if k=='media' else [F.askopenfilename(filetypes=A,**o)] if k=='audio' else [F.askopenfilename(filetypes=[('Lyrics','*.lrc *.srt'),('All files','*.*')],**o)] if k=='lyrics' else [F.asksaveasfilename(defaultextension='.mp4',filetypes=[('MP4 video','*.mp4')],**o)] if k=='save' else [F.askdirectory(**o)]\nprint(json.dumps([v for v in x if v]))")
    try: p = subprocess.run([sys.executable, "-c", code, kind, title, start], capture_output=True, text=True, encoding="utf8", timeout=900, **ff.NOWIN); return json.loads(p.stdout.strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError): raise ValueError("the file dialog could not be opened; type the path instead") from None


def brief():
    """What the window needs to know about updates, asked all the time, so kept for a while."""
    if time.time() - _brief[0] > 20 or update.state["step"]: u = update.status(); _brief[:] = [time.time(), dict(latest=u["latest"], newer=u["newer"], ready=u["ready"], source=u["source"], mode=prefs.load()["updates"], step=u["step"], part=round(u["done"] / u["total"], 3) if u["total"] else 0)]
    return _brief[1]


_brief = [0., {}]


def routes(S: Studio):
    """(method, path) -> function(query, body) giving JSON."""
    def plan(q, b):
        P = S.need(); S.fresh(); P = S.P
        if b.get("base") is not None and b["base"] != P.d["version"]: raise ValueError("changed elsewhere")
        with S.lock: v = P.commit(b["plan"], b.get("note", "")); S.saved(); return dict(version=v)
    def direct(q, b):
        P = S.need(); size = tuple(b.get("size") or (1920, 1080)); tr = b["treatment"]; seed = int(b.get("seed") or 7)
        def f(): P.direct(tr, size, None, seed); return dict(notes=P.notes, repairs=len(P.log), style=P.made)
        return S.work("Cutting the edit to the music", f)
    def assets(q, b):
        P = S.need(); L = b["paths"]; return S.work("Watching the footage", lambda: (P.add_assets(L), S.watched(P))[1])
    def song(q, b):
        P = S.need(); return S.work("Listening to the song", lambda: P.set_song(b["path"], b.get("lyrics"))["bpm"])
    def drop_asset(q, b):
        P = S.need(); P.d["assets"] = [a for a in P.d["assets"] if a != b["path"]]; P.save(); S.saved(); return {}
    def blank(q, b):
        P = S.need(); s = P.song; d = min(float(b.get("length") or 30), s["duration"] if s else 1e9)
        p = dict(version=1, title=P.dir.name, size=b.get("size") or [1920, 1080], fps=24, look="clean", song=dict(path=s["path"], start=0, end=d, fade_in=.05, fade_out=1.) if s else None, clips=[dict(id="c1", src=None, color="#000000", start=0, end=d)], text=[], hits=[], sfx=[])
        if not s: raise ValueError("add a song first")
        return dict(version=P.commit(p, "empty timeline"))
    def restore(q, b): v = S.need().restore(b["version"]); S.saved(); return dict(version=v)
    def polish(q, b): P = S.need(); return S.work("Checking framing, light and words", lambda: P.polish())
    def reshape(q, b): P = S.need(); return S.work("Framing every shot again", lambda: P.reshape(b["to"])["size"])
    def place(q, b): P = S.need(); return S.work("Finding a place behind the figure", lambda: dict(zip(("text", "note"), __import__("eisencut.polish", fromlist=["place"]).place(P.plan, int(b["i"]), P.dir))))
    def critique(q, b): P = S.need(); return S.work("Reviewing the edit", lambda: review.critique(P.plan, P.song, P.dir))
    def new(q, b):
        d = Path(b["folder"]); n = re.sub(r'[<>:"/\\|?*]+', " ", b.get("name") or "").strip(); d = d / n if n else d
        if not (d / "eisencut.json").exists(): Project(d).save()
        return S.open(d)
    def reveal(q, b):
        p = Path(b["path"])
        if not p.exists(): raise ValueError("the file is gone")
        if sys.platform == "win32": subprocess.Popen(["explorer", "/select,", str(p)])
        else: subprocess.Popen(["open", "-R", str(p)] if sys.platform == "darwin" else ["xdg-open", str(p.parent)])
        return {}
    return {
        ("GET", "state"): lambda q, b: S.state(), ("GET", "rev"): lambda q, b: S.rev(q.get("seen"), float(q.get("wait", 0))), ("GET", "recent"): lambda q, b: S.recent(), ("GET", "versions"): lambda q, b: S.versions(), ("GET", "job"): lambda q, b: S.jobs[q["id"]],
        ("POST", "open"): lambda q, b: S.open(b["dir"]), ("POST", "new"): new, ("POST", "plan"): plan, ("POST", "direct"): direct, ("POST", "assets"): assets, ("POST", "remove_asset"): drop_asset, ("POST", "song"): song, ("POST", "blank"): blank, ("POST", "restore"): restore, ("POST", "polish"): polish, ("POST", "reshape"): reshape, ("POST", "critique"): critique, ("POST", "place"): place, ("GET", "heard"): lambda q, b: S.heard(),
        ("POST", "export"): lambda q, b: S.export(b.get("folder"), b.get("name"), b.get("settings")), ("POST", "export-stop"): lambda q, b: S.export_stop(), ("POST", "exists"): lambda q, b: any((Path(b["folder"]) / x).exists() for x in b["names"]), ("POST", "pick"): lambda q, b: pick(b["kind"], b.get("title", "Choose"), b.get("start", "")), ("POST", "reveal"): reveal,
        ("GET", "settings"): lambda q, b: S.settings(), ("POST", "settings"): lambda q, b: prefs.save(b), ("POST", "clear"): lambda q, b: S.clear(), ("POST", "update-check"): lambda q, b: update.check(True), ("POST", "update-install"): lambda q, b: S.install(), ("GET", "news"): lambda q, b: update.news(),
        ("POST", "check"): lambda q, b: __import__("eisencut.project", fromlist=["check"]).check(b["plan"]),
    }


def handler(S: Studio, port_of):
    R = routes(S)

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass

        def _send(self, body: bytes, kind="application/json", code=200, cache="no-store", extra=()):
            self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body))); self.send_header("Cache-Control", cache); self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in extra: self.send_header(k, v)
            self.end_headers(); self.wfile.write(body)

        def _ok(self, q):
            """Only this window may talk to the server: right host, and the key it was opened with."""
            h = (self.headers.get("Host") or "").rsplit(":", 1)[0]; k = self.headers.get("X-Key") or q.get("k") or ""
            return h in ("127.0.0.1", "localhost") and secrets.compare_digest(k, S.key)

        def _file(self, p: Path, kind):
            n = p.stat().st_size; m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or ""); a, b = 0, n - 1
            if m and (m[1] or m[2]): a = int(m[1]) if m[1] else max(0, n - int(m[2])); b = min(n - 1, int(m[2])) if m[1] and m[2] else n - 1
            self.send_response(206 if m else 200); self.send_header("Content-Type", kind); self.send_header("Accept-Ranges", "bytes"); self.send_header("Content-Length", str(b - a + 1)); self.send_header("Cache-Control", "no-store")
            if m: self.send_header("Content-Range", f"bytes {a}-{b}/{n}")
            self.end_headers()
            with open(p, "rb") as f: f.seek(a); shutil.copyfileobj(_Part(f, b - a + 1), self.wfile, 1 << 18)

        def _go(self, method):
            u = urlsplit(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}; p = u.path
            try:
                if not p.startswith("/api/"):
                    if method != "GET": return self._send(b"", code=405)
                    f = (UI / (p.lstrip("/") or "index.html")).resolve() if not p.startswith("/fonts/") else (UI.parent / "fonts" / Path(p).name)
                    if not (f.is_file() and (UI in f.parents or p.startswith("/fonts/"))): return self._send(b"not found", "text/plain", 404)
                    kind = {".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8", ".svg": "image/svg+xml", ".ttf": "font/ttf"}.get(f.suffix) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"; return self._send(f.read_bytes(), kind)
                if not self._ok(q): return self._send(json.dumps(dict(error="this window is not allowed to talk to Eisencut; open it again from the app")).encode(), code=403)
                p = p[5:]; n = int(self.headers.get("Content-Length") or 0); raw = self.rfile.read(n) if n and p != "upload" else b""
                if p == "frame":
                    body = json.loads(raw) if raw else {}; return self._send(S.frame(float(q.get("t", 0)), int(q.get("h", 540)), body.get("plan")), "image/jpeg")
                if p == "thumb": return self._send(S.pool.submit(S.thumb, q["src"], float(q.get("t", 0)), min(360, int(q.get("h", 72))), q.get("shot")).result(), "image/jpeg", cache="private, max-age=86400")
                if p == "tile": return self._send(S.tiles.submit(S.tile, q["kind"], q["name"]).result(), "image/jpeg", cache="private, max-age=600")
                if p == "poster": return self._send(S.tiles.submit(S.poster, q["dir"]).result(), "image/jpeg", cache="no-cache")
                if p == "snippet": return self._send(S.snippet(q["src"], float(q.get("a", 0)), float(q.get("d", 2))), "audio/wav")
                if p == "audio": return self._file(S.wav(), "audio/wav")
                if p == "play":
                    S.ready()
                    self.send_response(200); self.send_header("Content-Type", "application/octet-stream"); self.send_header("Cache-Control", "no-store"); self.send_header("Connection", "close"); self.end_headers(); self.close_connection = True
                    return S.play(float(q.get("t", 0)), int(q.get("h", 540)), self.wfile.write)
                if p == "upload" and method == "POST":              # dropped files are copied into the project; originals stay where they are
                    P = S.need(); d = P.dir / "media"; d.mkdir(exist_ok=True); f = d / re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", Path(q["name"]).name)
                    if f.exists() and f.stat().st_size != n: f = f.with_stem(f"{f.stem}-{secrets.token_hex(2)}")      # another file that happens to share the name
                    with open(f, "wb") as o: shutil.copyfileobj(_Part(self.rfile, n), o, 1 << 20)
                    return self._send(json.dumps(dict(path=str(f))).encode())
                g = R.get((method, p))
                if not g: return self._send(b'{"error":"unknown request"}', code=404)
                self._send(json.dumps(g(q, json.loads(raw) if raw else {}), default=float).encode())
            except (ConnectionError, BrokenPipeError): self.close_connection = True
            except Exception as e:
                if not isinstance(e, (ValueError, RuntimeError, OSError, KeyError)): traceback.print_exc()
                try: self._send(json.dumps(dict(error=str(e) if not isinstance(e, KeyError) else f"missing: {e}")).encode(), code=400)
                except (ConnectionError, OSError): self.close_connection = True

        def do_GET(self): self._go("GET")
        def do_POST(self): self._go("POST")
    return H


class _Part:
    def __init__(self, f, n): self.f, self.n = f, n
    def read(self, k=-1): d = self.f.read(min(self.n, k if k > 0 else self.n)); self.n -= len(d); return d


def window(url):
    """An app window without browser bars when Chrome or Edge is there, otherwise a normal tab."""
    for n in ("msedge", "chrome", "google-chrome", "chromium", "chromium-browser"):
        e = shutil.which(n) or next((str(p) for b in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if os.environ.get(b) for p in [Path(os.environ[b]) / ("Microsoft/Edge/Application/msedge.exe" if n == "msedge" else "Google/Chrome/Application/chrome.exe")] if n in ("msedge", "chrome") and p.exists()), None)
        if e: subprocess.Popen([e, f"--app={url}", "--window-size=1600,960"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); return
    webbrowser.open(url)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, *a): self.open = set(); self.lock = threading.Lock(); super().__init__(*a)

    def process_request(self, request, address):
        with self.lock: self.open.add(request)
        super().process_request(request, address)

    def shutdown_request(self, request):
        with self.lock: self.open.discard(request)
        super().shutdown_request(request)

    def hang_up(self):
        """Close for good. A browser keeps its connections, and would go on talking to this process after a new one took over."""
        self.server_close()
        with self.lock: L = list(self.open)
        for r in L:
            try: r.shutdown(socket.SHUT_RDWR)
            except OSError: pass

    def handle_error(self, request, address):                       # a window that closes in the middle of an answer is no error
        if not isinstance(sys.exc_info()[1], ConnectionError): super().handle_error(request, address)


def main(project=None, port=0, show=True, key=None):
    update.tidy(); again = lambda: ["studio", *([str(project)] if project else []), "--port", str(port), "--key", key, "--no-window"]
    if update.status()["ready"] and prefs.load()["updates"] == "auto":          # fetched last time; nobody is working yet
        print(f"Updating to Eisencut {update.status()['latest']}...", flush=True); r = update.apply(); print(r["error"] or "Done.", flush=True)
        if not r["error"]: return _run([*(["studio"] + ([str(project)] if project else [])), "--port", str(port), *(["--key", key] if key else []), *([] if show else ["--no-window"])])
    S = Studio(); S.key = key = key or S.key; srv = Server(("127.0.0.1", port), handler(S, None)); port = srv.server_address[1]
    def leave(): time.sleep(.4); srv.shutdown()
    S.leave = lambda: threading.Thread(target=leave, daemon=True).start()
    if project: S.open(project)
    url = f"http://127.0.0.1:{port}/?k={S.key}"; print(f"Eisencut Studio is open at {url}\nClose it with Ctrl+C.", flush=True)
    if show: window(url)
    update.background()
    try: srv.serve_forever()
    except KeyboardInterrupt: return 0
    srv.hang_up(); project = S.P.dir if S.P else None; S._drop(); print("Updating...", flush=True); r = update.apply(); print(r["error"] or f"Eisencut {r['to']} is in place.", flush=True)
    return _run(again())


def _run(args) -> int:
    """Hand this terminal over to a new process, which runs the new code."""
    try: return subprocess.call([sys.executable, "-m", "eisencut", *args])
    except KeyboardInterrupt: return 0
