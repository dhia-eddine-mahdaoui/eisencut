"""The renderer as Python sees it. All drawing, decoding and encoding happens in the Rust core (`rust/`)."""
from __future__ import annotations
import atexit, hashlib, json, math, threading, weakref
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from . import _core, ff, idle, library, media, segments
from .looks import look
from . import matte
from .matte import MatteCache, carry_over, fill
from .text import TextLayer, rgb  # noqa: F401

MOTION = {"whip", "push", "pull", "spin", "roll", "drop", "shake"}
BLEND = {"dissolve", "luma", "ink", "portal", "iris", "slices", "burn", "glitch", "wipe"}
SPECIAL = {"cut", "flash", "dip", "defocus", "negative", "subject"}
CUTS = sorted(MOTION | BLEND | SPECIAL)
HITS = ["flash", "punch", "shake", "negative", "ink", "edge", "rgb", "radial", "glitch", "black", "dim", "flare", "strobe"]
BEFORE = .32                                                        # share of a camera move before the cut, as in rust/moves.rs
LEN = dict(whip=.55, push=.62, pull=.62, spin=.62, roll=.62, drop=.55, shake=.3, dissolve=.8, luma=.7, ink=.8, portal=.6, iris=.5, slices=.75, burn=.8, glitch=.35, wipe=.45, cut=0, flash=.3, dip=.8, defocus=.7, negative=.17, subject=.55)


def shader_cut(plan, k) -> dict | None:
    """Settings of a transition that is a shader, or None for the built-in ones."""
    own = (plan.get("transitions") or {}).get(k)
    if own is not None: return own if isinstance(own, dict) else {}
    return None if k in CUTS else library.CUTS.get(k)


def cut_len(plan, k): q = shader_cut(plan, k); return float(q.get("dur", .6)) if q is not None else LEN.get(k, .6)


def scene_key(plan, t) -> str:
    """What the motion behind a text was measured on. When any of it changes, the measurement no longer counts."""
    c = next((c for c in plan["clips"] if c["start"] <= t["start"] + .02 < c["end"]), None)
    return hashlib.md5(json.dumps([plan.get("size"), t["start"], plan.get("camera"), *([c["start"], c["end"], *(c.get(k) for k in ("in", "speed", "zoom", "focus", "move", "rotate", "reverse", "fit")), Path(str(c.get("src"))).name] if c else [])], default=str).encode()).hexdigest()[:8]


def flat(plan: dict) -> dict:
    """The plan as it can be drawn here: without the figure model, words come to the front and depth is left out."""
    if any("pin" in t and t["pin"][0] != scene_key(plan, t) for t in plan.get("text") or []):      # measured on a picture that has changed since
        plan = dict(plan, text=[{k: v for k, v in t.items() if k != "pin" or v[0] == scene_key(plan, t)} for t in plan["text"]])
    plan = library.settle(plan)
    if any(q.get("key") == "figure" for q in plan.get("pictures") or []) and not matte.ready("general"): plan = dict(plan, pictures=[{k: v for k, v in q.items() if k != "key" or v != "figure"} for q in plan["pictures"]])
    C = plan["clips"]; T = plan.get("text") or []; cut = {id(c) for i, c in enumerate(C) if library.wants_figure(plan, i)}; sub = lambda c: c.get("subject") or c.get("depth") or (c.get("cut") or {}).get("type") == "subject" or id(c) in cut
    K = {(c.get("subject") or {}).get("model") or plan.get("subject_model", "general") for c in C if sub(c)} | ({plan.get("subject_model", "general")} if any(t.get("layer") == "behind" for t in T) else set())
    if all(matte.ready(k) for k in K): return plan
    plan = library.settle(plan, False); C = plan["clips"]
    return dict(plan, clips=[{k: ({**v, "type": "flash"} if k == "cut" and v.get("type") == "subject" else v) for k, v in c.items() if k not in ("subject", "depth")} for c in C], text=[{k: v for k, v in t.items() if not (k == "layer" and v == "behind")} for t in T])


class Clip:
    """One clip's time map: from the edit's clock to its source's clock."""

    def __init__(self, c: dict, info: dict | None, asp: float):
        self.c, self.info, self.asp = c, info, asp; self.t0, self.t1 = float(c["start"]), float(c["end"]); d = max(1e-3, self.t1 - self.t0)
        sp = c.get("speed", 1); self.sp = [[0, sp], [1, sp]] if isinstance(sp, (int, float)) else [[float(a), float(b)] for a, b in sp]
        n = 200; u = np.linspace(0, 1, n + 1); xs, ys = zip(*self.sp); v = np.interp(u, xs, ys)
        if len(xs) > 2: k = np.hanning(15); k /= k.sum(); v = np.convolve(np.pad(v, 7, "edge"), k, "valid")     # rounded corners on speed ramps
        self.v = v; self.S = np.r_[0, np.cumsum((v[1:] + v[:-1]) / 2)] * d / n; self.u = u; self.d = d
        self.a0 = float(c.get("in", 0)); self.rev = bool(c.get("reverse")); self.sa = info["width"] / info["height"] if info else asp
        m = self.a0 + self.S[-1] / 2; sh = next((q for q in info["shots"] if q["start"] <= m < q["end"]), info["shots"][0]) if info and info["shots"] else None
        self.light = sh["light"] if sh else .4

    def src_t(self, t):
        u = (t - self.t0) / self.d; s = float(np.interp(u, self.u, self.S)) + min(0, u) * self.d * self.v[0] + max(0, u - 1) * self.d * self.v[-1]
        return self.a0 + (float(self.S[-1]) - s if self.rev else s)


def windows(plan, clips, i):
    """The cut into clip i: its settings, type, and when the transition starts and ends."""
    cut = dict(clips[i].c.get("cut") or {"type": "cut"}); k = cut.get("type", "cut"); own = shader_cut(plan, k); d = float(cut.get("dur", cut_len(plan, k))); t = clips[i].t0
    if own is not None: a = min(1, max(0, float(own.get("before", .5)))); b = 1 - a
    else: a, b = (BEFORE, 1 - BEFORE) if k in MOTION else (.0, 1.) if k in ("flash", "slices", "subject", "negative") else (.5, .5) if k in ("dip", "defocus", "burn", "glitch") else (.35, .65)
    d = min(d, 1.7 * (clips[i].t1 - t)); pre = d * a
    if i: pre = min(pre, .8 * (t - clips[i - 1].t0))
    return cut, k, t - pre, t + d * b


_v = (np.arange(256) / 255) ** 2.2; _LUT = np.round(255 * np.where(_v <= .0031308, 12.92 * _v, 1.055 * np.maximum(_v, 1e-9) ** (1 / 2.4) - .055)).astype(np.uint8)       # the texture hardware decodes sRGB; the film works in gamma 2.2


def _image(name, path, h, key, matte, depth, root):
    """A still at working size, its subject in alpha, and for depth the same picture with the figure painted out. The core asks for it when it is drawn, and remembers it."""
    im = media.imread(path); k = min(1, h / im.shape[0]); w, h = (max(2, int(round(v * k / 2) * 2)) for v in (im.shape[1], im.shape[0])); f = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA); back = []; del im
    if f.shape[2] == 3:
        a = cv2.resize(MatteCache(root, key, matte).get(0, f), (w, h)) if matte else np.full((h, w), 255, np.uint8); f = np.dstack([f, a])
    if depth:
        W = 512; H = int(W * h / w); s = cv2.resize(f[..., :3], (W, H), interpolation=cv2.INTER_AREA); m = cv2.dilate((cv2.resize(f[..., 3], (W, H)) > 25).astype(np.uint8), np.ones((9, 9), np.uint8))
        p = cv2.inpaint(s, m, 5, cv2.INPAINT_TELEA); p = np.where(m[..., None] > 0, cv2.GaussianBlur(p, (0, 0), 5), p); big = cv2.resize(p, (w, h), interpolation=cv2.INTER_CUBIC); a = cv2.GaussianBlur(cv2.resize(m.astype(np.float32), (w, h)), (0, 0), 3)[..., None]
        o = f.copy(); o[..., :3] = np.clip(f[..., :3] * (1 - a) + big * a, 0, 255); o[..., 3] = 0; o[..., :3] = _LUT[o[..., :3]]; back = [(name + ":bg", w, h, o.tobytes())]
    f = f.copy(); f[..., :3] = _LUT[f[..., :3]]; return [(name, w, h, f.tobytes()), *back]


_free = []; _all = weakref.WeakSet(); _lock = threading.Lock()                               # graphics contexts are kept and reused


def core():
    _core.threads(ff.cores())
    with _lock:
        if _free: return _free.pop()
    c = _core.Core(); _all.add(c); return c


def _used():
    """The core remembers pictures and leaves a decoder open for the next question nearby. Both go when none comes."""
    idle.hold("decoders", lambda: _core.forget(6.) == 0, 8.); idle.hold("pictures", lambda: _core.forget() and None, 90.)


def _rest():
    with _lock: C = _free[:]; _free.clear()
    for c in C: c.close()


@atexit.register
def _end():
    """Close every context before Python goes: drivers do not like to be left alone at the end."""
    for c in list(_all): c.close()


class Renderer:
    def __init__(self, plan: dict, root=".", height: int | None = None, quality="final"):
        plan = flat(plan); self.plan, self.root, self.q = plan, str(root), quality; W, H = plan.get("size", [1920, 1080])
        if height and height != H: W, H = int(round(W * height / H / 2) * 2), int(round(height / 2) * 2)
        self.W, self.H = W, H = W // 2 * 2, H // 2 * 2; self.asp = W / H; self.fps = float(plan.get("fps", 30)); C = plan["clips"]
        P = {q["src"] for c in C for q in [c, *(c.get("panes") or [])] if q.get("src")} | {q["src"] for q in plan.get("pictures") or []}
        with ThreadPoolExecutor(8) as ex: self.info = dict(zip(P, ex.map(lambda s: media.analyze(s, root), P))); self.probe = dict(zip(P, ex.map(lambda s: None if media.is_image(s) else ff.probe(str(s)), P)))
        self.clips = [Clip(c, self.info.get(c.get("src")), self.asp) for c in C]; self.dur = max([c.t1 for c in self.clips] + [0]); self.look = look(plan.get("look"))
        self.pics = [Clip(q, self.info[q["src"]], self.asp) for q in plan.get("pictures") or []]
        with ThreadPoolExecutor(6) as ex: self.text = list(ex.map(lambda q: TextLayer(q[1], W, H, q[0]), enumerate(plan.get("text", []))))
        if quality != "master": segments.of_plan(plan, self.info, self.root)
        self.core = core(); self._ask = {}
        try: self._load()
        except BaseException: self.close(); raise

    def windows(self, i): return windows(self.plan, self.clips, i)

    def _span(self, i):
        """When clip i can be on screen, transitions included."""
        return min(self.clips[i].t0, self.windows(i)[2]), max(self.clips[i].t1, self.windows(i + 1)[3]) if i + 1 < len(self.clips) else self.clips[i].t1

    def _matte(self, i):
        """Which subject model clip i needs, if any."""
        c = self.clips[i]
        if not c.info or c.info.get("alpha"): return None
        s = c.c.get("subject"); need = bool(s) or bool(c.c.get("depth")) or (c.c.get("cut") or {}).get("type") == "subject" or library.wants_figure(self.plan, i) or any(t.behind and t.t0 < c.t1 + .5 and t.t1 > c.t0 - .5 for t in self.text)
        return ((s or {}).get("model") or self.plan.get("subject_model", "general")) if need else None

    def _source(self, q, info, asp, matte, jobs, k_=None, lo=0, hi=0):
        zoom = float(q.get("zoom", 1)); keys = (q.get("move") or {}).get("keys") if isinstance(q.get("move"), dict) else None
        if keys: zoom *= max(float(k[3]) if len(k) > 3 else 1 for k in keys)
        sw, sh = info["width"], info["height"]; h = max(2, int(self.H * zoom * max(1, asp / (sw / sh)) * 1.02)); img = info["kind"] == "image"
        if img:
            h = min(h, 4320); dp = bool(q.get("depth")); matte and carry_over(info, matte, self.root); k = f"{info['key']}-{h}-{matte}-{int(dp)}"; jobs[k] = (info["path"], h, info["key"], matte, dp, self.root); return dict(path=info["path"], image=True, w=2, h=2, fps=1, n=1, alpha=bool(info.get("alpha")), key=k, matte=matte or "")
        want = min(1, h / sh); tw, th = (max(2, int(round(v * want / 2) * 2)) for v in (sw, sh)); k = 1 if want > .5 else want; w, h = (int(round(v * k / 2) * 2) for v in (sw, sh)); pr = self.probe[q["src"]]
        fps = info["fps"] or 25; T = [k_.src_t(lo + (hi - lo) * i / 12) for i in range(13)]; n = int(info["duration"] * fps); got = segments.find(info, max(0, int(min(T) * fps) - 2), min(n - 1, int(max(T) * fps) + 5), self.root) if self.q != "master" else None
        if got: return dict(self._cached(info, *got, tw, th), n=max(1, n - 1), fps=fps, tw=tw, th=th, bt709=pr.get("bt709", pr["height"] >= 720), alpha=False, key=f"{info['key']}-{tw}x{th}", **({"matte": str(MatteCache(self.root, info["key"], matte).d)} if matte else {}))
        return dict(path=info["path"], image=False, w=w, h=h, tw=tw, th=th, scale=k < 1, fps=info["fps"] or 25, n=max(1, int(info["duration"] * (info["fps"] or 25)) - 1), crop=info["crop"], full=pr.get("full", False), bt709=pr.get("bt709", pr["height"] >= 720), alpha=False, key=f"{info['key']}-{tw}x{th}", **({"matte": str(MatteCache(self.root, info["key"], matte).d)} if matte else {}))

    def _cached(self, info, path, off, tw, th):
        """Frames from the shot cache; tiny previews let ffmpeg shrink them."""
        w, h = segments.size(info); s = th < h * .4; return dict(path=path, off=off, image=False, w=tw if s else w, h=th if s else h, scale=s, crop=[0, 0, 0, 0], full=False)

    def _load(self):
        p = self.plan; jobs = {}; out = []; pl = p.get("look")
        for i, c in enumerate(self.clips):
            q = dict(c.c, _look=look(pl, c.c.get("look")), _sa=c.sa, _light=c.light)
            if c.info: q["_src"] = self._source(c.c, c.info, self.asp, self._matte(i), jobs, c, *self._span(i))
            pn = []
            for x in c.c.get("panes") or []:
                if not x.get("src"): continue
                f = self.info[x["src"]]; r = x["rect"]; k = Clip(dict(x, start=c.t0 + float(x.get("at", 0)), end=c.t1), f, self.asp * r[2] / r[3]); pn.append(dict(x, _look=look(pl, c.c.get("look"), x.get("look")), _sa=k.sa, _light=k.light, _src=self._source(dict(x, zoom=float(x.get("zoom", 1)) * r[3]), f, self.asp * r[2] / r[3], None, jobs, k, k.t0, self._span(i)[1])))
            if pn: q["panes"] = pn
            out.append(q)
        P = []; G = p.get("groups") or {}
        for k in self.pics:
            q = k.c; r = q.get("crop") or [0, 0, 1, 1]; top = min(3., self._core_largest(q, G.get(q.get("group")) or {})); P.append(dict(q, _look=None, _sa=k.sa, _src=self._source(dict(src=q["src"], zoom=top / r[3]), k.info, k.sa, "general" if q.get("key") == "figure" and not k.info.get("alpha") else None, jobs, k, k.t0, k.t1)))
        T = [dict(t.s, _layout=t.layout()) for t in self.text]; cam = p.get("camera") or {}
        js = dict(w=self.W, h=self.H, fps=self.fps, final=self.q != "draft", clips=out, hits=sorted(p.get("hits", []), key=lambda h: h["t"]), text=T, shutter=p.get("shutter", .75), handheld=cam.get("handheld", .15), match=p.get("match", .5), bars=p.get("bars") or [], flare=self.look["flare"], _look=self.look, pictures=P, groups=G, transitions=library.transitions(p), effects=library.effects(p))
        try: self.core.load(json.dumps(js, default=float), [t.atlas.tobytes() for t in self.text], list(jobs), lambda k: _image(k, *jobs[k]), ff.ffmpeg())
        except RuntimeError as e: raise ValueError(str(e)) from None

    @staticmethod
    def _core_largest(q, g):
        from ._core import largest
        return largest(json.dumps(q, default=float), json.dumps(g, default=float))

    def set_look(self, i, lk): self.core.set_look(i, json.dumps(look(self.plan.get("look"), lk)))

    def _figure_of(self, i, j):
        """The file and the kind of cut-out behind an answer of the core: a clip, or picture j when i is past the last clip."""
        return (self.clips[i].info["path"], self._matte(i) or "general") if i < len(self.clips) else (self.pics[j - 1].info["path"], "general")

    def prepare(self, times, only=None):
        """Work out the subject mattes these moments need, before drawing."""
        by = {}
        for i, j, f in self.core.mattes(list(map(float, times)), only): by.setdefault(self._figure_of(i, j), set()).add(f)
        for (path, kind), F in by.items(): fill(self.info[self._src_of(path)], kind, sorted(F), self.root)

    def ahead(self, times, going=lambda: True):
        """Like `prepare`, but only the first stretch is waited for. The others are made in the order of the film while the drawing goes on, which waits for a mask it runs into. Ends early once `going` says no. The answer is a function that waits for the rest and raises what went wrong there."""
        by = {}
        for i, j, f in self.core.mattes(list(map(float, times)), None): by.setdefault(self._figure_of(i, j), {}).setdefault(f, i if i < len(self.clips) else sum(c.t0 <= self.pics[j - 1].t0 for c in self.clips) - 1)
        L = sorted(((min(F[f] for f in r), k, r) for k, F in by.items() for r in matte.runs(self.info[self._src_of(k[0])], k[1], F, self.root)), key=lambda q: (q[0], q[2][0]))
        if not L: matte.release(); return lambda: None              # every figure is cut out, and the drawing needs the memory
        ex = ThreadPoolExecutor(min(matte.side_by_side(k[1]) for _, k, _ in L)); make = lambda q: going() and matte.make(self.info[self._src_of(q[1][0])], q[1][1], q[2], self.root); _core.coming(1)
        try: J = [ex.submit(make, q) for q in L]; J[0].result()
        except BaseException: going = lambda: False; raise
        finally: threading.Thread(target=lambda: (ex.shutdown(), _core.coming(-1)), daemon=True).start()
        return lambda: [j.result() for j in J]

    def _src_of(self, path): return next(s for s, i in self.info.items() if i["path"] == path)

    def frames(self, times) -> list[np.ndarray]:
        """RGB pictures at these times. Much faster in one call than one by one."""
        _used(); T = [float(t) for t in times]; o = sorted(range(len(T)), key=lambda k: T[k]); S = [T[k] for k in o]; self.prepare(S); B = self.core.frames(S); out = [None] * len(T)
        for k, b in zip(o, B): out[k] = np.frombuffer(b, np.uint8).reshape(self.H, self.W, 3)
        return out

    def frame(self, t: float) -> np.ndarray: return self.frames([t])[0]

    def _helper(self, rough):
        """The same edit with every figure cut out, for questions about where people are. One for all questions."""
        k = "fast" if rough else "general"
        if k not in self._ask: self._ask[k] = Renderer(dict(self.plan, clips=[dict(q.c, subject={"bg_blur": 0, **({"model": k} if rough else {k_: v for k_, v in (q.c.get("subject") or {}).items() if k_ == "model"})}) if q.info else q.c for q in self.clips], text=[], hits=[]), self.root, self.H, self.q)
        return self._ask[k]

    def scout(self, times, rough=True, only=None):
        """Prepare many masks side by side, for all clips or `only` one: asked for one after another, the exact ones take more than a second each."""
        self._helper(rough).prepare(times, only)

    def mask(self, i, t, rough=False):
        """Where the figure of clip i is on screen, 0..1, or None if the clip has no picture. `rough` uses the small model: quick, and good enough to plan with."""
        c = self.clips[i]
        if not c.info: return None
        if rough or not self._matte(i) and not c.info.get("alpha"):  # a clip that never asked for one: ask on its behalf, through one helper for all of them
            return self._helper(rough).mask(i, t)
        _used(); self.prepare([t], i); b = self.core.mask(i, float(t)); return None if b is None else np.frombuffer(b, np.uint8).reshape(self.H, self.W).astype(np.float32) / 255

    def close(self):
        for r in self._ask.values(): r.close()
        self._ask = {}
        if self.core is not None:
            with _lock: keep = len(_free) < 2; keep and _free.append(self.core)
            if not keep: self.core.close()                          # each holds its buffers on the graphics card, so only two wait for the next plan
            self.core = None; idle.hold("graphics", _rest, 60.)


SPEED = {"preview": (24, "superfast"), "final": (17, "veryfast"), "master": (15, "slow")}


@ff.calm()
def render(plan, out, root=".", height=None, quality="final", t0=0.0, t1=None, audio=None, progress=None, crf=None, enc=None) -> str:
    """Draw and encode. `master` spends longer on compression for a smaller file of the same picture. `enc`: your own ffmpeg output settings. Rendering stops when `progress` returns False."""
    r = Renderer(plan, root, height, "draft" if quality in ("preview", "draft") else quality); t1 = min(t1 or r.dur, r.dur); n = max(1, int(round((t1 - t0) * r.fps))); out = str(out); Path(out).parent.mkdir(parents=True, exist_ok=True); q, ps = SPEED.get(quality, SPEED["preview"]); end = threading.Event(); halt = []
    def watch():
        while not end.wait(.4):
            if progress and progress(r.core.progress(), n) is False: halt.append(1); r.core.stop(); return
    try:
        threading.Thread(target=watch, daemon=True).start(); masks = r.ahead(np.arange(n) / r.fps + t0, lambda: not end.is_set() and not halt)
        if halt: raise RuntimeError("stopped")
        r.core.render(float(t0), n, ["-ss", f"{t0:.4f}", "-i", str(audio), "-map", "0:v", "-map", "1:a", *([] if enc else ["-c:a", "aac", "-b:a", "256k"])] if audio else [],
                      [*enc, "-t", f"{n / r.fps:.4f}", out] if enc else ["-c:v", "libx264", "-preset", ps, "-crf", str(crf or q), "-maxrate", "40M", "-bufsize", "80M", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-t", f"{n / r.fps:.4f}", "-movflags", "+faststart", out]); masks()
    except RuntimeError:
        if not halt: raise
    finally: end.set(); r.close()
    if halt:
        from .export import Stopped
        Path(out).unlink(missing_ok=True); raise Stopped("stopped")
    return out
