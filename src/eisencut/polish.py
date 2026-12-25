"""The checks an editor makes after every pass, made automatically.

Each rule here exists because an edit once went wrong without it. `polish` changes only what is broken and
reports every change, so whoever directs can overrule it.
"""
from __future__ import annotations
import copy, json, math, time
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from . import engine, ff, library, media, natural, segments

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
        [t.pop(k, None) for k in ("pin", "ghost")]
        if not t.get("fit"): t["size"] = round(float(t.get("size", .12)) * float(np.clip(a1 / a0, .3, 3)) ** (.2 if a1 < 1 else .55), 4)          # on a tall screen lines break instead of shrinking
        pos = t.get("pos", "auto")
        if isinstance(pos, list) and not t.get("fit"):
            if t.get("layer") != "behind" and (abs(pos[0] - .5) > .02 or turn): t["pos"] = "auto"      # laid out again on the new picture
        if t.get("fit") == "block": t.update(width=round(float(t.get("width", .5)) * (1.65 if a1 < 1 <= a0 else .6 if a0 < 1 <= a1 else 1), 2), pos="auto"); t.pop("row", None)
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
    _filled(p, info, say); natural.speak(p, info, p.get("_type"))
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
        if any("_stage" in t for t in p.get("text", [])): _stage(p, r, root, info, say) if can else _nobody(p)
        _words(p, r, say, can)
        if can: _pins(p, r, say)
    finally: r.close()
    if (f := ff.cache_dir(root) / "subjects.json") and str(f) in _seen: ff.dump(_seen[str(f)], f)


def _filled(p, info, say):
    """When the subject has left the picture before the cut, use an earlier or later stretch of the same shot."""
    for c in p["clips"]:
        s = info.get(c.get("src"))
        if not s or s["kind"] != "video" or c.get("in") is None or c.get("allow_cuts") or c.get("reverse") or c.get("_line"): continue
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
    lane = []

    def when(t):                                                    # three looks at a text, or one at every shot it runs over
        a, b = t["start"], t["end"]; X = [(max(a, c.t0) + min(b, c.t1)) / 2 for c in r.clips if min(b, c.t1) - max(a, c.t0) > .16] if t.get("_lyric") or t.get("_said") else []; return [a + (b - a) * f for f in (.25, .6, .9)] if len(X) < 3 and not (len(X) == 2 and b - a < 1.2) else X[:6]
    every = sorted({x for t in p.get("text", []) for x in when(t)}); shot = dict(zip(every, r.frames(every))) if every else {}
    at = lambda x: next((k for k, c in enumerate(r.clips) if c.t0 <= x < c.t1), None); sung = [t for t in p.get("text", []) if t.get("layer") == "auto" or t.get("_lyric") or t.get("_said")]
    if sung and can: r.scout([x for t in sung for x in when(t) if at(x) is not None and r.clips[at(x)].c.get("src")])
    def worth(t):                                                   # a quick look with the small model before the slow one is asked
        X = [(x, at(x)) for x in when(t)]
        if not can or any(k is None or not r.clips[k].c.get("src") for _, k in X): return False
        big = t["_big"]; q = {k: v for k, v in t.items() if k not in ("_big", "layer", "pos", "size")}; q.update(big, layer="behind", _try=dict(t)); M = [r.mask(k, x, True) for x, k in X]
        if not .03 < float((M[1] > .5).mean()) < .6: return False
        return _behind(q, [cv2.cvtColor(shot[x], cv2.COLOR_RGB2GRAY).astype(np.float32) / 255 for x, _ in X], M, r, lambda *z: None, TextLayer) > -5
    for t in p.get("text", []):
        if t.pop("_laid", None): continue                           # `_stage` has already looked
        if t.get("layer") == "auto" and not worth(t): t.pop("layer"); t.pop("_big", None)
        if t.get("_wall"):                                          # rows of words fill the picture, so somebody must stand in front of them
            x = when(t)[1]; k = at(x); m = r.mask(k, x, True) if can and k is not None and r.clips[k].c.get("src") else None; u = r.clips[k].t1 > t["end"] - .1 if k is not None else False
            if m is not None and u and .08 < float((m > .5).mean()) < .6 and sure(r.mask(k, x), m, shot[x]): t.pop("_else"); continue
            own = t.pop("_else"); t.clear(); t.update(own)
        T = when(t); idx = [next((k for k, c in enumerate(r.clips) if c.t0 <= x < c.t1), None) for x in T]; F = []; M = []; N = []
        if can and t.get("layer") in ("behind", "auto"):
            for i in {k for k in idx if k is not None and r.clips[k].c.get("src")}: r.scout([x for x, k in zip(T, idx) if k == i], False, i)
        for x, k in zip(T, idx):
            if k is None: continue
            im = shot[x]; F.append(cv2.cvtColor(im, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255); N.append(_facemap(im) if can else None); M.append(r.mask(k, x) if can and r.clips[k].c.get("src") and t.get("layer") in ("behind", "auto") else None)
        if not F: continue
        if t.get("layer") == "auto":                                 # a sung line that may go behind someone, if someone is there
            big = t.pop("_big", {}); t.pop("layer"); own = dict(t); t.update(big, layer="behind", _try=own)
            [t.pop(k, None) for k in ("pos", "size") if k not in big]
            if not any(m is not None and .03 < float((m > .5).mean()) < .6 for m in M): t.clear(); t.update(own)
        if "_try" in t and not (M and M[len(M) // 2] is not None and sure(M[len(M) // 2], r.mask(idx[len(M) // 2], T[len(M) // 2], True), shot[T[len(M) // 2]])): own = t.pop("_try"); t.clear(); t.update(own)
        if t.get("layer") == "behind":
            _behind(t, F, M, r, say, TextLayer)
            if t.get("layer") == "behind": continue
        if t.get("_spot") or t.get("pos", "auto") == "auto" and t.get("fit") in (None, "block"):
            por = r.H > r.W; ours = bool(t.get("_lyric") or t.get("_said"))
            spots = [(.5, .74), (.5, .26), (.5, .62), (.5, .38), (.5, .5)] if por else [(.5, .5), (.5, .74), (.5, .26), (.28, .5), (.72, .5)] if t.get("_spot") else [(.27, .5), (.73, .5), (.5, .5), (.5, .7), (.5, .3)] if t.get("fit") else SPOTS; best = (1e9, spots[0], 1., list(spots[0])); near = lane[-1] if lane and abs(lane[-1][1] - t["start"]) < .5 else None
            if near and t.get("_spot") and near[2] == t["_spot"] and near[3] == idx[0]: spots = [near[0]]      # one phrase stays in one place as long as the picture does
            if ours and can:                                        # a drawn face is not always known as one, but the top of a figure is where it is
                for j, (x, k) in enumerate(q for q in zip(T, idx) if q[1] is not None):
                    if r.clips[k].c.get("src"): N[j] = np.maximum(N[j], _brow(r.mask(k, x, True), N[j].shape))
            for z in (1., .78, .6) if ours else (1.,):              # smaller beats across somebody's eyes
                key = "width" if t.get("fit") else "size"; B = TextLayer(dict(t, pos=[.5, .5], **({key: float(t.get(key) or .5) * z} if z < 1 else {})), r.W, r.H).box
                if not B: break
                mx, my = (B[0] + B[2]) / 2, (B[1] + B[3]) / 2      # a spot is where the middle of the words goes, however their rows are aligned
                up = (B[3] - B[1]) * float(t.get("echo_gap") or 1.3) * .9 * int(t.get("echo") or 0)
                for n, s in enumerate(spots):
                    dx, dy = s[0] - mx, s[1] - my; b = [B[0] + dx, B[1] + dy, B[2] + dx, B[3] + dy]
                    if b[0] < .03 or b[2] > .97 or b[1] < .03 or b[3] > .97: continue
                    sc = .035 * n + .6 * (1 - z); wide = [b[0], max(0., b[1] - up), b[2], min(1., b[3] + up)]
                    for f, m in zip(F, N): q = _cut(f, b); sc += 1.6 * float(np.abs(np.diff(q, axis=1)).mean()) * 4 + .5 * max(0, float(q.mean()) - .45) + (2.2 * float(_cut(m, wide).mean()) if m is not None else 0)
                    if near: sc += .5 * (abs(near[0][0] - s[0]) + abs(near[0][1] - s[1]))      # stay where the eye already is
                    if sc < best[0]: best = (sc, s, z, [round(.5 + dx, 3), round(.5 + dy, 3)])
            if best[2] < 1: t[key] = round(float(t.get(key) or .5) * best[2], 3)
            t["pos"] = best[3]; lane.append((best[1], t["end"], t.get("_spot"), idx[-1]))
        L = TextLayer(t, r.W, r.H); bg = float(np.mean([_cut(f, L.box).mean() for f in F])); busy = float(np.mean([_cut(f, L.box).std() for f in F]))
        low = float(np.mean([np.percentile(_cut(f, L.box), 12) for f in F]))
        if "fill" not in t and bg > .7 and low > .55 and t.get("size", .12) < .2: t.update(fill="#14100d", glow=0, shadow=0); say(f"text '{t['text'][:18]}'", "dark letters on a bright picture")
        elif bg > .4 or busy > .2: t["shadow"] = 1.; t.setdefault("fill", "#ffffff"); t["glow"] = min(.25, float(t.get("glow", .35)))


def _brow(m, shape):
    """The top of the figure as a soft map: where a face is, also when no detector knows this kind of face."""
    out = np.zeros(shape, np.float32)
    if m is None: return out
    m = cv2.resize(m.astype(np.float32), (shape[1], shape[0]), interpolation=cv2.INTER_AREA) > .5; H, W = shape; rows = np.nonzero(m.sum(1) > .03 * W)[0]
    if not len(rows) or not .02 < m.mean() < .8: return out
    y = rows[0]; w = float(np.median(m[y:y + max(2, len(rows) // 4)].sum(1))); e = int(min(y + max(1.5 * w, .3 * len(rows)), y + .62 * H)); out[y:e] = m[y:e] * .75; return out


def _facemap(im):
    m = np.zeros(im.shape[:2], np.float32); H, W = m.shape
    for a, b, c, d in media.faces(im): m[int(max(0, b) * H):int(d * H) + 1, int(max(0, a) * W):int(c * W) + 1] = 1
    return m


def _cut(f, b):
    H, W = f.shape; x0, x1 = int(max(0, b[0]) * W), int(min(1, b[2]) * W); y0, y1 = int(max(0, b[1]) * H), int(min(1, b[3]) * H); q = f[y0:max(y1, y0 + 2), x0:max(x1, x0 + 2)]; return q if q.size and min(q.shape) > 1 else f


def _behind(t, F, M, r, say, TL):
    """A word behind someone must still be a word, and someone must really stand in front of it: that overlap is the whole effect."""
    name = f"text '{t['text'][:18]}'"; ms = [m for m in M if m is not None]; area = float(np.mean([(m > .5).mean() for m in ms])) if ms else 0; own = t.pop("_try", None)

    def seen(v):
        """Worst letter, average letter, and how much of the word the figure covers."""
        L = TL(v, r.W, r.H); out = []; each = []; b0 = L.box
        if b0[0] < -.01 or b0[2] > 1.01 or b0[1] < -.01 or b0[3] > 1.01 or L.tall > 3.2: return 0, 0, 0, 0
        for g in L.G:
            x0, y0, x1, y1 = g["r"]; pad = .16 * (y1 - y0); b = (x0 / L.asp + .5 + pad * .5 / L.asp, y0 + .5 + pad, x1 / L.asp + .5 - pad * .5 / L.asp, y1 + .5 - pad); h = [float((_cut(m, b) > .5).mean()) for m in ms]; out.append(1 - max(h)); each.append(h)
        if each and (q := np.mean(each, axis=0)).min() < .3 * q.max(): return 0, 0, 0, 0      # whoever stood in front has gone, or someone else is meant now
        return (min(out), float(np.mean(out)), 1 - float(np.mean(out)), L.th - .45 * max(0, L.tall - 1.7)) if out else (0, 0, 0, 0)
    if .02 < area < .72:
        wide = {k: v for k, v in t.items() if k not in ("fit", "stretch", "pos", "size")}; b = _box(np.max(ms, axis=0)) or dict(box=[.3, .2, .7, 1.]); hy = b["box"][1]; words = str(t["text"]).split(); best = (-9, None, None); V = [t]
        V += [dict(wide, fit="width", pos=[.5, round(min(.78, max(.2, y)), 3)]) for y in (.3, .5, .7, hy + .02, hy + .14, hy + .28)] + [dict(wide, fit="frame")] + [dict(wide, size=z, pos=[x, y]) for z in (.3, .22) for x in (.3, .5, .7) for y in (.3, .5)]
        if len(words) == 2 and "\n" not in t["text"]: V += [dict(wide, text="\n".join(words), fit=f, pos=[.5, .45], leading=1.1) for f in ("width", "frame")]
        if len(words) > 1 and "\n" not in t["text"]:                 # words on either side of whoever stands in the middle
            k = min(range(1, len(words)), key=lambda k: abs(len(" ".join(words[:k])) - len(" ".join(words[k:])))); V += [dict(wide, text=" ".join(words[:k]) + " " * g + " ".join(words[k:]), fit="width", pos=[.5, round(min(.7, max(.2, y)), 3)]) for g in (4, 8, 13) for y in (.3, hy + .1, hy + .24)]
        for n, v in enumerate(V):
            v = {k: x for k, x in v.items() if x is not None}; lo, av, over, th = seen(v)
            if over < .03: continue                                 # nobody in front of it: no effect
            for ghost in (0, .6):                                  # an outline over the figure keeps a word readable that is covered further
                if lo > (.12 if ghost else .30) and av > (.58 if ghost else .64):
                    sc = 1.1 * min(over, .3) / .3 + .8 * min(th, .6) / .6 + .5 * av - .7 * bool(ghost) + .25 * (n == 0) - .8 * max(0, over - .36)
                    if sc > best[0]: best = (sc, v, ghost)
        if best[1] is not None:
            v, ghost = best[1:]
            if v is not t: say(name, "laid out behind the figure so that it can still be read"); t.clear(); t.update(v)
            if ghost: t["ghost"] = max(ghost, float(t.get("ghost") or 0))
            _tone(t, F, ms, r, TL); return best[0]
    t["layer"] = "front"; big = bool(t.pop("fit", None)); t.pop("stretch", None); t.pop("ghost", None)
    if own: t.clear(); t.update(own); return -9                      # it was only a try: back to how the words were
    if big:                                                         # on top it must leave the picture visible: smaller, wide, crisp
        por = r.H > r.W; n = max(len(x) for x in str(t["text"]).split("\n")); t["size"] = min(.30, (.62 if por else 1.5) / max(2, n)); t["tracking"] = .02; t["glow"] = .12; t["shadow"] = .7; t["pos"] = "auto"
    say(name, "nobody clear to stand in front of it, so it sits on top" if area <= .02 or area >= .72 else "the figure would hide too much of it, so it sits on top")


def _tone(t, F, ms, r, TL):
    """Giant letters need to stand off from the scene around the figure: dark ones on bright pictures, light ones on dark."""
    if t.get("blend") == "difference": t["fill"] = "#ffffff"; return      # dark letters would change nothing
    b = TL(t, r.W, r.H).box; bg = []
    for f, m in zip(F, ms): q, w = _cut(f, b), 1 - _cut(m, b); bg.append(float((q * w).sum() / max(1e-3, w.sum())))
    bg = float(np.mean(bg)) if bg else .4; L = t.get("fill"); L = L if isinstance(L, list) else [L or "#ffffff"]; lum = lambda c: float(np.dot(engine.rgb(c), (.3, .59, .11)))
    if "fill" in t and all(abs(lum(c) - bg) > .24 for c in L): return
    if bg > .5: t.update(fill="#120c0a", glow=0, shadow=0); t.pop("blend", None)
    elif "fill" in t: t.update(fill=max(L, key=lum) if max(map(lum, L)) - bg > .3 else "#ffffff")


def sure(m, rough, im) -> bool:
    """Is this cut-out good enough to hide letters behind? Two models must agree, its edge must be an edge, and no face may be left outside."""
    a, b = m > .5, rough > .5; u = float((a | b).mean())
    if u < .02 or float((a & b).mean()) / u < .55 or float(((m > .15) & (m < .85)).mean()) > .28 * float((m > .15).mean()): return False
    H, W = m.shape
    return all(float(_cut(m, (f[0] + .2 * (f[2] - f[0]), f[1] + .15 * (f[3] - f[1]), f[2] - .2 * (f[2] - f[0]), f[3] - .1 * (f[3] - f[1]))).mean()) > .7 for f in media.faces(im) if f[3] - f[1] > .12)


def _stage(p, r, root, info, say):
    """Words without a time of their own go to the shots where they look best: a clear figure, room around it, long enough to read."""
    T = [t for t in p.get("text", []) if "_stage" in t]; C = p["clips"]; taken = [(t["start"], t["end"]) for t in p.get("text", []) if "_stage" not in t]
    if not T: return
    first = [i for i, c in enumerate(C) if c.get("src") and not c.get("panes") and not str((c.get("subject") or {}).get("bg", "")).startswith("#")]
    with ThreadPoolExecutor(6) as ex: B = dict(zip(first, ex.map(lambda i: subject_at(C[i], info[C[i]["src"]], root), first)))
    def fit(i):                                                     # how good a stage this is, judged from the figure's box alone
        b = B[i]
        if not b: return -.6
        w = b["box"][2] - b["box"][0]; h = b["box"][3] - b["box"][1]; return 1.2 - 2.2 * abs(b["area"] - .2) - .9 * max(0, w - .6) + .4 * min(1, h) - 1.2 * (b["area"] < .04)
    def room(c):                                                    # the longest part of a shot that no other words use
        q = [(c["start"], c["end"])]
        for a, b in taken: q = [z for x, y in q for z in ((x, min(y, a)), (max(x, b), y)) if z[1] - z[0] > .05]
        return max(q, key=lambda z: z[1] - z[0], default=(c["start"], c["start"]))
    span = lambda c: (room(c)[0] + .07, min(room(c)[1] - .02, room(c)[0] + 3.27)); look = lambda c, F: [span(c)[0] + (span(c)[1] - span(c)[0]) * f for f in F]; ROUGH = (.15, .55, .95); known = set(); t0 = time.time()
    for t in T:
        lo, hi, want = t.pop("_stage"); need = .5 + .16 * len(str(t["text"]).split()); slots = lambda least: [i for i in first if C[i]["start"] >= lo - .01 and C[i]["start"] < hi and room(C[i])[1] - room(C[i])[0] > least] if can_stage(t) else []; G = (not t.get("_hard") and slots(max(need, 1.05))) or slots(need)
        if not G: p["text"].remove(t); say(f"text '{t['text'][:18]}'", "left out, no shot had room for it"); p.setdefault("notes", []).append(f"no shot had room for the words '{t['text']}', so they were left out"); continue
        L = sorted(G, key=lambda i: -(fit(i) + .8 * bool(C[i].get("_star") and not t.get("_hard")) + .75 * min(2.4, room(C[i])[1] - room(C[i])[0]) - (.5 * abs(C[i]["start"] - want) / max(1, hi - lo) if want is not None else 0)))[:8]; done = None
        from .text import TextLayer; R = []

        def attempt(i, real=None):
            """Lay the words out in this shot with the quick masks; `real` replaces the middle one."""
            c = C[i]; a, b = span(c); X = look(c, ROUGH if real is not None else ROUGH[::2]); M = [r.mask(i, x, True) for x in X]
            if M[0] is None: return -9, None
            F = [np.full(M[0].shape, .4, np.float32)] * len(X)
            if real is not None: F = [cv2.cvtColor(f, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255 for f in r.frames(X)]; M[1] = real
            q = dict(t, start=a if t.get("_hard") else a + .05, end=b, layer="behind", _try=dict(t)); q.pop("_hard", None); s = _behind(q, F, M, r, lambda *z: None, TextLayer); return s, q

        def proof(i):
            """The good mask of this shot, or None when it cannot be trusted."""
            x = look(C[i], ROUGH)[1]; m = r.mask(i, x); return m if sure(m, r.mask(i, x, True), r.frames([x])[0]) else None

        def settle(i):
            """Lay the words out with the good mask, or say no."""
            m = proof(i)
            if m is None: return None
            s, q = attempt(i, m)
            if s < -5: return None
            t.clear(); t.update(q, _laid=True); return q["start"], q["end"]
        bad = set(); L = L[:1 if time.time() - t0 > 15 else 4 if t.get("_hard") else 6]; new = [i for i in L if i not in known and not (L[0] == i and C[i].get("_star"))]
        for n, i in enumerate(L):
            if n == 1 and new: r.scout([x for k in new for x in look(C[k], ROUGH[::2])]); known.update(new)
            s, q = attempt(i); R.append((s + .55 * min(2.4, room(C[i])[1] - room(C[i])[0]) + .5 * bool(C[i].get("_star")) - .05 * n, i))      # a quick look at all of them
            if n == 0 and s > .8 and C[i].get("_star"):             # the shot was chosen for this: when it holds, look no further
                bad.add(i); done = settle(i)
                if done: break
        if not done:
            for s, i in sorted((x for x in R if x[1] not in bad), reverse=True)[:3 if time.time() - t0 < 15 else 1]:      # and a proper one at the best
                if s > -5 and (done := settle(i)): break
        hard = t.get("_hard")
        if not done: i = L[0]; done = (span(C[i])[0] + .03, span(C[i])[1]); t.pop("layer", None); t["_flat"] = True
        t["start"], t["end"] = round(done[0], 3), round(done[1], 3); taken.append(done); t.pop("_hard", None)
        if t.pop("_flat", None): t["layer"] = "front"; t.pop("fit", None); t.pop("stretch", None); t["pos"] = "auto"; por = r.H > r.W; t["size"] = round(min(.28 if hard else .17, (.7 if por else 1.3) / max(3, max(len(x) for x in str(t["text"]).split("\n")))), 3); t["shadow"] = .6


def _nobody(p):
    """Without the figure model there is nobody to stand behind: the words take the longest shots."""
    for t in [t for t in p["text"] if "_stage" in t]:
        lo, hi, _ = t.pop("_stage"); t.pop("_hard", None); c = max((c for c in p["clips"] if c.get("src") and lo - .01 <= c["start"] < hi and not any(u is not t and "_stage" not in u and u["start"] < c["end"] and u["end"] > c["start"] for u in p["text"])), key=lambda c: c["end"] - c["start"], default=None)
        if not c: p["text"].remove(t); continue
        [t.pop(k, None) for k in ("fit", "stretch", "layer")]; t.update(start=round(c["start"] + .1, 3), end=round(c["end"] - .04, 3), size=.13, pos="auto", shadow=.6)


def stage(infos, root, size):
    """A quick judge for title shots: is someone there, and is there room for a word around them once the picture is cropped to the format?"""
    from .matte import FAST, ready
    if not ready(FAST): return None
    I = {i["path"]: i for i in infos}; asp = size[0] / size[1]

    def one(s, at):
        i = I[s["src"]]; b = subject_at(dict(src=s["src"], start=0, end=1, speed=1, **{"in": at}), i, root, 0.)
        if not b or b["area"] < .02: return -.6
        x0, y0, x1, y1 = b["box"]; k = min(1., asp / s["sa"]); w = min(1., (x1 - x0) / k); return 1 - 1.6 * max(0, w - .72) - 2.2 * max(0, .2 - y0) - 12 * max(0, .13 - min(1, b["area"] / k))

    def judge(S):
        """For every shot: how good, and at which source second."""
        T = [[0.] if s["kind"] == "image" else [s["start"] + s["d"] * f for f in ((.4,) if s["d"] < 2 else (.3, .7) if s["d"] < 6 else (.2, .5, .8))] for s in S]; out = []
        with ThreadPoolExecutor(8) as ex: V = list(ex.map(lambda q: one(*q), [(s, t) for s, L in zip(S, T) for t in L]))
        for L in T: v, V = V[:len(L)], V[len(L):]; n = int(np.argmax(v)); out.append((.75 * v[n] + .25 * max(v[max(0, n - 1):n] + v[n + 1:n + 2], default=v[n]), L[n]))
        return out
    return judge


def can_stage(t): return bool(str(t.get("text", "")).strip())


def place(plan, n, root) -> tuple[dict, str]:
    """One text laid out behind whoever is on screen with it, and fixed to the scene. Returns the text and what happened."""
    p = copy.deepcopy(plan); t = p["text"][n]; [t.pop(k, None) for k in ("pin", "ghost")]; W, H = p["size"]; own = dict(t); log = []; from .text import TextLayer
    if not _matte_ok(): return own, "The figure model is not available, so nobody can be cut out here."
    r = engine.Renderer({k: v for k, v in dict(p, text=[], hits=[]).items() if k != "bars"}, root, 180 if W >= H else 320, "draft")
    try:
        a, b = t["start"], t["end"]; X = [a + (b - a) * f for f in (.2, .55, .9)]; I = [next((k for k, c in enumerate(r.clips) if c.t0 <= x < c.t1 and c.info), None) for x in X]; X = [x for x, i in zip(X, I) if i is not None]; I = [i for i in I if i is not None]
        if not X: return own, "There is no picture under this text."
        F = [cv2.cvtColor(f, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255 for f in r.frames(X)]; t.update(layer="behind", _try={})
        for k in {*I}: r.scout([x for i, x in zip(I, X) if i == k], False, k)
        M = [r.mask(i, x) for i, x in zip(I, X)]; n_ = len(X) // 2
        if not sure(M[n_], r.mask(I[n_], X[n_], True), r.frames([X[n_]])[0]): return own, "The person here cannot be cut out cleanly, so the word would run over them. Try another shot."
        if _behind(t, F, M, r, lambda *z: None, TextLayer) < -5: return own, "Nobody here leaves room for a word behind them. Try another shot, or a shorter word."
        t.pop("_try", None); _pins(p, r, lambda c, m: log.append(m)); return t, "Placed behind the figure" + (" and fixed to the scene." if t.get("pin") else ".")
    finally: r.close()


def _track(r, i, t0, t1):
    if t1 - t0 < .45: return None
    n = int(min(60, max(6, round((t1 - t0) * 12)))); X = np.linspace(t0, t1, n + 1); G = [cv2.cvtColor(f, cv2.COLOR_RGB2GRAY) for f in r.frames(X)]; M = [r.mask(i, x, True) for x in (X[0], X[n // 2], X[n])]; H, W = G[0].shape; K = [[0., 0., 0., 1., 0.]]; T = np.eye(3)
    for k in range(n):
        m = M[min(2, round(2 * k / n))]; free = (cv2.erode((m < .3).astype(np.uint8), np.ones((9, 9), np.uint8)) if m is not None else np.ones((H, W), np.uint8)) * 255; P = cv2.goodFeaturesToTrack(G[k], 160, .01, 5, mask=free)
        if P is None or len(P) < 12: return None
        Q, ok, _ = cv2.calcOpticalFlowPyrLK(G[k], G[k + 1], P, None, winSize=(17, 17), maxLevel=3); B, ok2, _ = cv2.calcOpticalFlowPyrLK(G[k + 1], G[k], Q, None, winSize=(17, 17), maxLevel=3); g = (ok.ravel() > 0) & (ok2.ravel() > 0) & (np.abs(P - B).reshape(-1, 2).max(1) < .7)
        if g.sum() < 10: return None
        A, inn = cv2.estimateAffinePartial2D(P[g], Q[g], method=cv2.RANSAC, ransacReprojThreshold=1.2)
        if A is None or inn.mean() < .45: return None
        T = np.vstack([A, [0, 0, 1]]) @ T; s = math.hypot(T[0, 0], T[1, 0]); a = math.degrees(math.atan2(T[1, 0], T[0, 0])); c = T @ np.array([W / 2, H / 2, 1]); K.append([round(float(X[k + 1] - t0), 3), round(float((c[0] - W / 2) / H), 4), round(float((c[1] - H / 2) / H), 4), round(s, 4), round(a, 2)])
    K = np.array(K); far = float(np.hypot(K[:, 1], K[:, 2]).max())
    if far < .012 and abs(K[:, 3] - 1).max() < .012 or far > .42 or not .6 < K[-1, 3] < 1.8: return None
    w = np.array([1, 2, 3, 2, 1]) / 9; S = np.stack([np.convolve(np.r_[2 * K[0, j] - K[2:0:-1, j], K[:, j], 2 * K[-1, j] - K[-2:-4:-1, j]], w, "valid") for j in range(1, 5)], 1); S -= S[0] - np.array([0, 0, 1, 0]); return [[float(K[q, 0]), *[round(float(v), 4) for v in S[q]]] for q in range(len(K))]


def _hidden(t, m, k, r, TL) -> float:
    """How much of the worst letter the figure covers, with the words moved as `k` says."""
    _, x, y, s, _ = k; out = [0.]; L = TL(t, r.W, r.H)
    for g in L.G:
        x0, y0, x1, y1 = (g["r"][0] * s + x, g["r"][1] * s + y, g["r"][2] * s + x, g["r"][3] * s + y); d = .16 * (y1 - y0); b = (x0 / L.asp + .5, y0 + .5 + d, x1 / L.asp + .5, y1 + .5 - d)
        if b[2] > .01 and b[0] < .99: out.append(float((_cut(m, b) > .5).mean()))
    return max(out)


def _pins(p, r, say):
    """Words behind someone belong to the place: they move with it when the camera does."""
    from .text import TextLayer
    for t in p.get("text", []):
        if t.get("layer") != "behind" or "pin" in t or t.get("words") or t.get("tilt"): continue
        i = next((k for k, c in enumerate(r.clips) if c.t0 <= t["start"] + .02 < c.t1), None)
        if i is None or not r.clips[i].c.get("src") or t["end"] > r.clips[i].t1 + .03: continue
        K = _track(r, i, t["start"], t["end"])
        if not K: continue
        b = TextLayer(t, r.W, r.H).box; asp = r.W / r.H; z = K[-1]; off = max(abs(z[1]) / asp - min(b[0], 1 - b[2]), abs(z[2]) - min(b[1], 1 - b[3]))
        if off > .04: continue                                      # it would leave the picture
        q = [(k, r.mask(i, t["start"] + k[0], True)) for k in (K[len(K) // 2], z)]
        if not t.get("ghost") and max(_hidden(t, m, k, r, TextLayer) for k, m in q) > max(.7, max(_hidden(t, m, [0, 0, 0, 1, 0], r, TextLayer) for _, m in q) + .08): continue      # it would slide out of sight behind them
        t["pin"] = [engine.scene_key(p, t), *K]; say(f"text '{t['text'][:18]}'", "fixed to the scene, so it moves with the camera")


def reading(p, say):
    """Enough time to read, never two sentences at once, never over the edge of the edit."""
    ours = lambda t: t.get("_lyric") or t.get("_said"); X = sorted(p.get("text", []), key=lambda t: t["start"]); end = max(c["end"] for c in p["clips"])
    for t in [t for t in X if ours(t)]:                             # two texts at once are read as none
        for u in [u for u in p["text"] if u is not t and u["start"] < t["end"] - .02 and u["end"] > t["start"] + .02]:
            if t not in p["text"]: break
            if ours(u) and u["start"] >= t["start"]: t["end"] = round(u["start"] - .01, 3)
            elif not ours(u) and u["start"] > (t.get("words") or [t["start"]])[-1] + .2: t["end"] = round(u["start"] - .03, 3)
            elif not ours(u) and u["end"] < (t.get("words") or [t["end"]])[0] + .12: t["start"] = round(u["end"] + .02, 3)
            elif not ours(u): p["text"].remove(t); say(f"text '{t['text'][:18]}'", f"left out, '{u['text'][:18]}' is on screen")
    X = [t for t in X if t in p["text"]]
    for i, t in enumerate(X):
        n = len(str(t["text"]).split()); need = .24 + .17 * n; nx = next((u["start"] for u in X[i + 1:] if u["start"] > t["start"] + .05), end); t["end"] = min(t["end"], end - .02)
        if t["end"] - t["start"] < need and not t.get("words"): t["end"] = round(min(max(t["end"], t["start"] + need), max(nx - .03, t["end"]), end - .02), 3)
        if t["end"] - t["start"] < .12: p["text"].remove(t); say(f"text '{t['text'][:18]}'", "removed, no time to read it")
