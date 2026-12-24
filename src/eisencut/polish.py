"""The checks an editor makes after every pass, made automatically.

Each rule here exists because an edit once went wrong without it. `polish` changes only what is broken and
reports every change, so whoever directs can overrule it.
"""
from __future__ import annotations
import copy, json, math
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from . import engine, ff, library, media, segments

NEXT_EARLY = engine.BLEND | {"defocus"}                             # the arriving shot is visible before the cut
PREV_LATE = engine.BLEND | {"defocus", "subject"}                   # the leaving shot is visible after it
SPOTS = [(.5, .78), (.5, .22), (.3, .5), (.7, .5), (.28, .76), (.72, .76), (.28, .24), (.72, .24), (.5, .5)]


class _Win:
    """Transition windows without a graphics context."""
    def windows(self, i): return engine.windows(self.plan, self.clips, i)

    def __init__(self, plan, root):
        self.plan = plan; own = set(library.CUTS) | set(plan.get("transitions") or {}); self.early, self.late = NEXT_EARLY | own, PREV_LATE | own
        W, H = plan.get("size", [1920, 1080]); self.info = {c["src"]: media.analyze(c["src"], root) for c in plan["clips"] if c.get("src")}
        self.clips = [engine.Clip(c, self.info.get(c.get("src")), W / H) for c in plan["clips"]]


def polish(plan: dict, song: dict | None = None, root=".", visual=True) -> tuple[dict, list[str]]:
    p = copy.deepcopy(plan); log = []; say = lambda c, m: log.append(f"{c['id'] if isinstance(c, dict) and 'id' in c else c}: {m}")
    C = p["clips"]; C.sort(key=lambda c: c["start"])
    joints(C, song, p, say); handles(p, root, say); transitions(p, root, say); handles(p, root, say); safety(p, say)
    if visual: look_at(p, root, say)
    reading(p, say); return p, log


SHAPES = {"wide": (16, 9), "phone": (9, 16), "portrait": (4, 5), "square": (1, 1), "cinema": (64, 27)}


def shape(name, like=(1920, 1080)) -> tuple[int, int]:
    """"phone", "9:16" or "1080x1920" as a size, as fine as the edit already is."""
    s = str(name).lower().strip()
    if "x" in s: w, h = (int(v) for v in s.split("x")); return w // 2 * 2, h // 2 * 2
    if s not in SHAPES and ":" not in s: raise ValueError(f"unknown shape '{name}'. Use {', '.join(SHAPES)}, a ratio like 9:16, or a size like 1080x1920")
    a, b = SHAPES.get(s) or [float(v) for v in s.split(":")]; k = min(like); return (k, round(k * b / a / 2) * 2) if a < b else (round(k * a / b / 2) * 2, k)


def _lines(w, n):
    """Words over n lines, as even as they can be."""
    import itertools
    cut = lambda c: [" ".join(w[a:b]) for a, b in zip((0, *c), (*c, len(w)))]
    return "\n".join(min((cut(c) for c in itertools.combinations(range(1, len(w)), n - 1)), key=lambda x: sum(len(l) ** 2 for l in x)))


def reshape(plan: dict, size, song=None, root=".", visual=True) -> tuple[dict, list[str]]:
    """The same edit for another screen: every shot framed again on its subject, words laid out again to fit."""
    from .text import TextLayer
    p = copy.deepcopy(plan); W0, H0 = p["size"]; W, H = size; p["size"] = [W, H]; a0, a1 = W0 / H0, W / H; turn = (a0 > 1.05) != (a1 > 1.05)
    if (W, H) == (W0, H0): return p, []
    for c in p["clips"]:
        for q in c.get("panes") or []:
            if turn and q.get("rect"): x, y, w, h = q["rect"]; q["rect"] = [y, x, h, w]; q["from"] = {"up": "left", "down": "right", "left": "up", "right": "down"}.get(q.get("from"), q.get("from"))
    for t in p.get("text", []):
        if not t.get("fit"): t["size"] = round(float(t.get("size", .12)) * float(np.clip(a1 / a0, .3, 3)) ** (.2 if a1 < 1 else .55), 4)          # on a tall screen lines break instead of shrinking
        pos = t.get("pos", "auto")
        if isinstance(pos, list) and not t.get("fit"):
            if t.get("layer") != "behind" and (abs(pos[0] - .5) > .02 or turn): t["pos"] = "auto"      # laid out again on the new picture
        if t.get("fit"): continue
        for n in (2, 3):
            w = t["text"].split()
            if a1 >= 1 or n > len(w) or t["text"].count("\n") >= n - 1 or TextLayer(t, W, H).over <= (1 if n == 2 else 1.25): continue          # a little smaller beats a third line
            t["text"] = _lines(w, n); t["leading"] = max(float(t.get("leading") or 0), 1.55)
        o = TextLayer(t, W, H).over
        if o > 1: t["size"] = round(t["size"] / o, 4)
        b = TextLayer(dict(t, pos=[.5, .5]) if t.get("pos") == "auto" else t, W, H).box; hw = (b[2] - b[0]) / 2
        if t.get("pos") != "auto" and hw < .47 and not (b[0] > .02 and b[2] < .98): t["pos"] = [round(min(max(t["pos"][0], .03 + hw), .97 - hw), 3), t["pos"][1]]
    if p.get("bars") and a1 < 1.2: p.pop("bars")
    return polish(p, song, root, visual)


# ---------------------------------------------------------------- time

def joints(C, song, p, say):
    for x, y in zip(C, C[1:]):
        g = y["start"] - x["end"]
        if abs(g) > .002:
            if g > .6: say(x, f"held {g:.2f}s longer to close a gap")
            x["end"] = y["start"]
    if not song: return
    a = p["song"].get("start", 0); B = np.array(song["beats"]); H = np.array([h["t"] for h in song["hits"] if h["s"] > .3] or [-99.]); g = np.sort(np.r_[B, (B[1:] + B[:-1]) / 2, H]) if len(B) > 1 else H; D = [d["t"] - a for d in song["drops"]]
    for x, y in zip(C, C[1:]):
        t = y["start"]; n = D[int(np.argmin([abs(d - t) for d in D]))] if D and min(abs(d - t) for d in D) < .16 else float(g[np.argmin(np.abs(g - t - a))]) - a
        if .012 < abs(n - t) < .09 and n - x["start"] > .12 and y["end"] - n > .12 and not y.get("free"):
            x["end"] = y["start"] = round(n, 4)


def handles(p, root, say):
    """A shot must not run into the next cut of its own source, not even under a transition."""
    W = _Win(p, root); C = p["clips"]
    for i, c in enumerate(W.clips):
        s = c.info
        for pn in c.c.get("panes") or []:
            q = media.analyze(pn["src"], root)
            if q["kind"] == "video": _inside(pn, q, c.d - float(pn.get("at", 0)), 0, 0)
        if not s or s["kind"] != "video" or c.c.get("allow_cuts"): continue
        lo, hi = c.t0, c.t1
        if i and W.windows(i)[1] in W.early: lo = W.windows(i)[2]
        if i + 1 < len(W.clips) and W.windows(i + 1)[1] in W.late: hi = W.windows(i + 1)[3]
        rev = c.rev; x0, x1 = sorted((c.src_t(lo), c.src_t(hi))); m = c.a0 + min(c.S[-1] * .4, 1.); sh = next((q for q in s["shots"] if q["id"] == c.c.get("shot") and q["start"] - .2 <= m < q["end"] + 3), None) or next((q for q in s["shots"] if q["start"] <= m < q["end"]), min(s["shots"], key=lambda q: abs((q["start"] + q["end"]) / 2 - m)))
        a, b = sh["start"] + .045, sh["end"] - .06
        if x0 >= a - .001 and x1 <= b + .001: continue
        k = 1.
        if x1 - x0 > b - a:
            k = max(.3, (b - a) / (x1 - x0)); sp = c.c.get("speed", 1); c.c["speed"] = round(sp * k, 3) if isinstance(sp, (int, float)) else [[u, round(v * k, 3)] for u, v in sp]
        pre = (c.a0 - x0) * k; tot = (x1 - x0) * k; new = c.a0
        if new - pre < a: new = a + pre
        if new - pre + tot > b: new = b - tot + pre
        c.c["in"] = round(max(new, sh["start"] + .03), 3); say(c.c, "kept inside one shot" + (f", slowed to {k:.0%}" if k < .97 else "")); C[i] = c.c


def _inside(pn, info, d, pre, post):
    x = float(pn.get("in", 0)); sh = next((q for q in info["shots"] if q["start"] <= x + .1 < q["end"]), None)
    if sh and x + d > sh["end"] - .06:
        pn["in"] = round(max(sh["start"] + .05, sh["end"] - .06 - d), 3)
        if sh["end"] - .06 - pn["in"] < d: pn["speed"] = round(max(.3, (sh["end"] - .06 - pn["in"]) / d), 3)


def transitions(p, root, say):
    C = p["clips"]; seen = {}
    for i, c in enumerate(C):
        cut = c.get("cut"); k = (cut or {}).get("type", "cut"); d = c["end"] - c["start"]; pd = C[i - 1]["end"] - C[i - 1]["start"] if i else 0
        if cut and i:
            blank = not C[i - 1].get("src") and not C[i - 1].get("panes")
            if blank and k in engine.MOTION | {"negative", "subject", "portal", "slices", "glitch"}: c.pop("cut"); k = "cut"
            elif min(d if c.get("src") else 9, pd) < .24 and k not in ("cut", "negative", "flash"): say(c, f"{k} needs more room than {min(d, pd):.2f}s, plain cut instead"); c.pop("cut"); k = "cut"
            elif k != "cut":
                L = float(cut.get("dur", engine.cut_len(p, k))); mx = .95 * min(d if c.get("src") else 2 * d, pd) + .08
                if k in ("dissolve", "luma", "dip", "defocus", "ink", "burn", "portal") and min(d, pd) > 2.2 and "dur" not in cut: L *= 1.25
                if L > mx: L = mx
                cut["dur"] = round(L, 3)
        if not c.get("src"): continue
        # the same moment twice, or a jump cut that looks like a mistake
        info = media.analyze(c["src"], root)
        if i and C[i - 1].get("src") == c["src"] and k == "cut":
            a, b = C[i - 1], c
            near = info["kind"] == "image" or abs(b.get("in", 0) - a.get("in", 0) - pd) < 1.2 and any(s["start"] <= a.get("in", 0) + .05 and b.get("in", 0) < s["end"] for s in info["shots"] if s["start"] <= b.get("in", 0) + .02 < s["end"])
            if near and abs(math.log(float(b.get("zoom", 1)) / float(a.get("zoom", 1)))) < .14: b["zoom"] = round(float(a.get("zoom", 1)) * 1.24, 3); say(b, "stepped closer so the cut inside one shot looks meant")


def safety(p, say):
    """Never more than three flashes in any second."""
    F = sorted([(c["start"], c) for c in p["clips"] if (c.get("cut") or {}).get("type") in ("negative", "flash")] + [(h["t"], h) for h in p.get("hits", []) if h["type"] in ("flash", "negative", "ink", "edge", "strobe")], key=lambda x: x[0]); keep = []
    for t, x in F:
        keep = [q for q in keep if t - q < 1.0]
        if len(keep) >= 2 and t - keep[-1] > .02:
            if "id" in x: x.pop("cut"); say(x, "flash removed, three in a second is unsafe")
            else: p["hits"].remove(x); say(f"{t:.2f}s", f"{x['type']} removed, three flashes in a second is unsafe")
        elif not keep or t - keep[-1] > .02: keep.append(t)


# ---------------------------------------------------------------- pictures

def _box(m):
    from .matte import subject_box
    return subject_box((m * 255).astype(np.uint8) if m.dtype != np.uint8 else m)


def _head(b):
    if b.get("face"): f = b["face"]; return [(f[0] + f[2]) / 2, min(.9, (f[1] + f[3]) / 2 + .06)]
    return [b["center"][0], round(b["box"][1] + min(.42 * (b["box"][3] - b["box"][1]), .3), 3)]


def look_at(p, root, say):
    """Render one honest frame of every shot and fix what an eye would catch."""
    W, H = p["size"]; asp = W / H; info = {c["src"]: media.analyze(c["src"], root) for c in p["clips"] if c.get("src")}; can = _matte_ok(); segments.of_plan(p, {**info, **{q["src"]: media.analyze(q["src"], root) for c in p["clips"] for q in c.get("panes") or [] if q.get("src")}}, root)
    _filled(p, info, say)
    # framing first: when a picture is cropped, the subject decides what stays
    crop = lambda c: abs(math.log(info[c["src"]]["width"] / info[c["src"]]["height"] / asp)) > .16 or float(c.get("zoom", 1)) > 1.12
    todo = [c for c in p["clips"] if can and c.get("src") and not c.get("focus") and crop(c)]
    if todo:
        with ThreadPoolExecutor(6) as ex: got = list(ex.map(lambda c: subject_at(c, info[c["src"]], root), todo))
        for c, b in zip(todo, got):
            if b: c["focus"] = [round(v, 3) for v in _head(b)]
        n = sum(1 for b in got if b); say("framing", f"{n} of {len(todo)} cropped shots framed on their subject")
        for x, y in zip(p["clips"], p["clips"][1:]):                # a closer step keeps the framing of the shot it steps into
            if y in todo and x.get("src") == y.get("src") and x.get("focus") and abs(y.get("in", 0) - x.get("in", 0)) < 1.5 and float(y.get("zoom", 1)) > float(x.get("zoom", 1)): y["focus"] = x["focus"]
    bare = dict(p, text=[], hits=[], bars=None); bare.pop("bars"); r = engine.Renderer(bare, root, 180 if W >= H else 320, "draft"); quiet = lambda i: _still(r, i); up, dn = set(), set()
    try:
        todo = [i for i, c in enumerate(r.clips) if c.c.get("src")]
        for _ in range(2):                                          # look, correct, look again
            again = []
            for i, im in zip(todo, r.frames([quiet(i) for i in todo])):
                q = r.clips[i].c; g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255; m = float(g.mean()); hi = float((g > .965).mean()); ex = float((q.get("look") or {}).get("ex", 0)) if isinstance(q.get("look"), dict) else 0; d = 0; p90 = float(np.percentile(g, 92))
                cap = float(p.get("light_max", .5))
                if m > cap and hi > .1 or m > cap + .06: d = max(-1.1, 1.35 * math.log2(cap / m) - .5 * min(1, hi))
                elif m < .125 and p90 < .5: d = min(.9, 1.5 * math.log2(.16 / max(m, .03)))
                if not d or abs(ex + d) > 1.7: continue
                lk = q.get("look") or {}; lk = {"preset": lk} if isinstance(lk, str) else dict(lk); lk["ex"] = round(ex + d, 2); q["look"] = lk; r.set_look(i, lk); again.append(i); (up if d > 0 else dn).add(q["id"])
            todo = again
            if not todo: break
        for n, L in (("raised", up), ("lowered", dn)):
            if L: say("exposure", f"{n} on {len(L)} shots: {', '.join(sorted(L, key=lambda x: (len(x), x)))}")
        if can: _subjects(p, r, root, info, say)
        _words(p, r, say, can)
    finally: r.close()
    if (f := ff.cache_dir(root) / "subjects.json") and str(f) in _seen: ff.dump(_seen[str(f)], f)


def _filled(p, info, say):
    """When the subject has left the picture before the cut, use an earlier or later stretch of the same shot."""
    for c in p["clips"]:
        s = info.get(c.get("src"))
        if not s or s["kind"] != "video" or c.get("in") is None or c.get("allow_cuts") or c.get("reverse"): continue
        k = engine.Clip(c, s, 1.78); x0, x1 = sorted((k.src_t(k.t0), k.src_t(k.t1 - .01))); sh = next((q for q in s["shots"] if q["start"] - .05 <= (x0 + x1) / 2 < q["end"]), None); L = x1 - x0
        bad = [(a, b, 1) for a, b in (sh or {}).get("empty") or []] + [(a - .3, b + .3, 3) for a, b in (sh or {}).get("text") or []]          # a stretch with a title or a credit is worse than an empty one
        if not bad or L < .2: continue
        over = lambda d: sum(w * max(0., min(x1 + d, sh["start"] + b) - max(x0 + d, sh["start"] + a)) for a, b, w in bad) / L
        if over(0) < .22: continue
        D = [d for d in np.linspace(sh["start"] + .05 - x0, sh["end"] - .1 - x1, 41) if sh["end"] - sh["start"] > L + .15]
        d = min(D, key=lambda d: (round(over(d), 2), abs(d)), default=0.)
        if over(d) < over(0) - .15: c["in"] = round(float(c["in"] + d), 3); say(c, "moved inside its shot, the picture was running empty or into a title")


def _still(r, i):
    """A moment of clip i with no transition over it."""
    c = r.clips[i]; a = r.windows(i)[3] if i else c.t0; b = r.windows(i + 1)[2] if i + 1 < len(r.clips) else c.t1
    return min(c.t1 - .01, max(c.t0, (a + b) / 2 if b > a else (c.t0 + c.t1) / 2))


def _matte_ok():
    from . import matte
    return matte.ready() and matte.ready(matte.FAST)


_seen: dict = {}


def subject_at(c, info, root, t=None):
    """Where the figure is in the source picture, or None. Remembered, because edits ask about the same moments again and again."""
    f = ff.cache_dir(root) / "subjects.json"; M = _seen.get(str(f))
    if M is None:
        try: M = json.loads(f.read_text("utf8"))
        except (OSError, ValueError): M = {}
        _seen[str(f)] = M
    k = engine.Clip(c, info, 1.78); n = 0 if info["kind"] == "image" else int(min(max(0, k.src_t(t if t is not None else k.t0 + k.d * .45)), info["duration"] - .05) * info["fps"]); key = f"{info['key']}@{n}@{(c.get('subject') or {}).get('model') or ''}"
    if key not in M: b = _subject_at(c, info, root, t); M[key] = {q: np.asarray(v).tolist() for q, v in b.items()} if b else None
    return copy.deepcopy(M[key])


def _subject_at(c, info, root, t=None):
    """Where the figure is in the source picture, or None."""
    from .matte import FAST, MatteCache, infer, subject_box
    k = engine.Clip(c, info, 1.78); mc = MatteCache(root, info["key"], (c.get("subject") or {}).get("model") or "general")
    if info["kind"] == "image": im = media.imread(info["path"])[..., :3]; im = cv2.resize(im, (960, round(960 * im.shape[0] / im.shape[1])), interpolation=cv2.INTER_AREA); return _face(im, subject_box(mc.get(0, im)))
    x = k.src_t(t if t is not None else k.t0 + k.d * .45); x = min(max(0, x), info["duration"] - .05); n = int(x * info["fps"]); g = segments.find(info, n, n, root); f = segments.still(info, g, n) if g else media.frame(info["path"], x, 640, info["crop"]); return _face(f, subject_box(infer(f, FAST)))


def _face(im, b):
    """A face inside the figure is what people look at, so frame on that."""
    if not b: return b
    F = [f for f in media.faces(im) if b["box"][0] - .03 <= (f[0] + f[2]) / 2 <= b["box"][2] + .03 and b["box"][1] - .05 <= (f[1] + f[3]) / 2 <= b["box"][1] + .75 * (b["box"][3] - b["box"][1])]
    if F: b["face"] = F[0]
    return b


def _subjects(p, r, root, info, say):
    for i, c in enumerate(r.clips):
        q = c.c; k = (q.get("cut") or {}).get("type")
        if k == "subject" and q.get("src"):
            al = r.mask(i, c.t0 + .1); ar = float((al > .5).mean()) if al is not None else 0      # the very cut-out the render will use
            if not .035 < ar < .75: q["cut"] = {"type": "push", "dur": .4}; say(q, "no clear figure for a subject landing, push instead")
        if k in ("portal", "iris") and "at" not in q["cut"] and i and p["clips"][i - 1].get("src"):
            a = r.mask(i - 1, c.t0 - .02); b = _box(a) if a is not None else None
            if b: q["cut"]["at"] = [round(v, 3) for v in _head(b)]; say(q, "portal opens on the subject")
        if (q.get("subject") or {}).get("bg") and q.get("src") and (q["subject"]["bg"].startswith("#") or q["subject"]["bg"] == "duo"):
            b = subject_at(q, info[q["src"]], root)
            if not b or not .06 < b["area"] < .7: q.pop("subject"); say(q, "no clear figure to cut out, whole picture instead")
        if q.get("depth") and info[q["src"]]["kind"] == "image":
            b = subject_at(q, info[q["src"]], root)
            if not b or b["area"] > .5: q.pop("depth", None); say(q, "no separate figure, so no depth")


# ---------------------------------------------------------------- words

def _words(p, r, say, can):
    from .text import TextLayer
    lane = []; when = lambda t: [t["start"] + (t["end"] - t["start"]) * f for f in (.25, .6, .9)]; every = sorted({x for t in p.get("text", []) for x in when(t)}); shot = dict(zip(every, r.frames(every))) if every else {}
    for t in p.get("text", []):
        T = when(t); idx = [next((k for k, c in enumerate(r.clips) if c.t0 <= x < c.t1), None) for x in T]; F = []; M = []; N = []
        for x, k in zip(T, idx):
            if k is None: continue
            im = shot[x]; F.append(cv2.cvtColor(im, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255); N.append(_facemap(im) if can else None); M.append(r.mask(k, x) if can and r.clips[k].c.get("src") and t.get("layer") == "behind" else None)
        if not F: continue
        if t.get("layer") == "behind":
            _behind(t, F, M, r, say, TextLayer)
            if t.get("layer") == "behind": continue
        if t.get("pos", "auto") == "auto" and not t.get("fit"):
            por = r.H > r.W; best = (1e9, SPOTS[0]); spots = [(.5, .74), (.5, .26), (.5, .62), (.5, .38), (.5, .5)] if por else SPOTS
            for n, s in enumerate(spots):
                L = TextLayer(dict(t, pos=list(s)), r.W, r.H); b = L.box
                if b[0] < .03 or b[2] > .97 or b[1] < .03 or b[3] > .97: continue
                sc = .035 * n
                for f, m in zip(F, N):
                    q = _cut(f, b); sc += 1.6 * float(np.abs(np.diff(q, axis=1)).mean()) * 4 + .5 * max(0, float(q.mean()) - .45) + (2.2 * float((_cut(m, b) > .5).mean()) if m is not None else 0)
                if lane and abs(lane[-1][1] - t["start"]) < .5: sc += .5 * (abs(lane[-1][0][0] - s[0]) + abs(lane[-1][0][1] - s[1]))     # stay where the eye already is
                if sc < best[0]: best = (sc, s)
            t["pos"] = list(best[1]); lane.append((best[1], t["end"]))
        L = TextLayer(t, r.W, r.H); bg = float(np.mean([_cut(f, L.box).mean() for f in F])); busy = float(np.mean([_cut(f, L.box).std() for f in F]))
        low = float(np.mean([np.percentile(_cut(f, L.box), 12) for f in F]))
        if "fill" not in t and bg > .7 and low > .55 and t.get("size", .12) < .2: t.update(fill="#14100d", glow=0, shadow=0); say(f"text '{t['text'][:18]}'", "dark letters on a bright picture")
        elif bg > .4 or busy > .2: t["shadow"] = 1.; t.setdefault("fill", "#ffffff"); t["glow"] = min(.25, float(t.get("glow", .35)))


def _facemap(im):
    m = np.zeros(im.shape[:2], np.float32); H, W = m.shape
    for a, b, c, d in media.faces(im): m[int(max(0, b) * H):int(d * H) + 1, int(max(0, a) * W):int(c * W) + 1] = 1
    return m


def _cut(f, b):
    H, W = f.shape; x0, x1 = int(max(0, b[0]) * W), int(min(1, b[2]) * W); y0, y1 = int(max(0, b[1]) * H), int(min(1, b[3]) * H); q = f[y0:max(y1, y0 + 2), x0:max(x1, x0 + 2)]; return q if q.size and min(q.shape) > 1 else f


def _behind(t, F, M, r, say, TL):
    """A word behind someone must still be a word: every letter needs to show, and there must be someone."""
    name = f"text '{t['text'][:18]}'"; ms = [m for m in M if m is not None]; area = float(np.mean([(m > .5).mean() for m in ms])) if ms else 0

    def seen(v):
        L = TL(v, r.W, r.H); out = []
        for g in L.G:
            x0, y0, x1, y1 = g["r"]; pad = .16 * (y1 - y0); b = (x0 / L.asp + .5 + pad * .5 / L.asp, y0 + .5 + pad, x1 / L.asp + .5 - pad * .5 / L.asp, y1 + .5 - pad); out.append(1 - max(float((_cut(m, b) > .5).mean()) for m in ms))
        return (min(out), float(np.mean(out))) if out else (0, 0)
    if .02 < area < .72:
        wide = {k: v for k, v in t.items() if k not in ("fit", "stretch", "pos", "size")}
        for v in (t, dict(wide, fit="width", pos=[.5, .3]), dict(wide, fit="width", pos=[.5, .7]), dict(wide, size=.30, pos=[.27, .3]), dict(wide, size=.30, pos=[.73, .3])):
            v = {k: x for k, x in v.items() if x is not None}; lo, av = seen(v)
            if lo > .30 and av > .62:
                if av < .995 or v is t:
                    if v is not t: t.clear(); t.update(v); say(name, "moved so every letter can be read")
                    _tone(t, F, r, TL); return
    t["layer"] = "front"; big = bool(t.pop("fit", None)); t.pop("stretch", None)
    if big:                                                         # on top it must leave the picture visible: smaller, wide, crisp
        por = r.H > r.W; n = max(len(x) for x in str(t["text"]).split("\n")); t["size"] = min(.30, (.62 if por else 1.5) / max(2, n)); t["tracking"] = .02; t["glow"] = .12; t["shadow"] = .7; t["pos"] = "auto"
    say(name, "nobody clear to stand in front of it, so it sits on top" if area <= .02 or area >= .72 else "the figure would hide too much of it, so it sits on top")


def _tone(t, F, r, TL):
    """Giant letters need to stand off from the background: dark ones on bright pictures."""
    if "fill" in t: return
    bg = float(np.mean([_cut(f, TL(t, r.W, r.H).box).mean() for f in F]))
    if bg > .5: t.update(fill="#120c0a", glow=0, shadow=0)


def reading(p, say):
    """Enough time to read, never two sentences at once, never over the edge of the edit."""
    X = sorted(p.get("text", []), key=lambda t: t["start"]); end = max(c["end"] for c in p["clips"])
    for i, t in enumerate(X):
        n = len(str(t["text"]).split()); need = .24 + .17 * n; nx = next((u["start"] for u in X[i + 1:] if u["start"] > t["start"] + .05), end); t["end"] = min(t["end"], end - .02)
        if t["end"] - t["start"] < need and not t.get("words"): t["end"] = round(min(max(t["end"], t["start"] + need), max(nx - .03, t["end"]), end - .02), 3)
        if t["end"] - t["start"] < .12: p["text"].remove(t); say(f"text '{t['text'][:18]}'", "removed, no time to read it")
