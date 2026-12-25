"""Does a transition suit these two shots? Looks at the pictures beside a cut and finds what it could work with.

An eye that is large and sharp enough to dive into, two heads that can take each other's place, a figure that comes off
its background cleanly. `fill` measures what a chosen transition needs; when it is not there the cut keeps its name but is
drawn as its plainer stand-in (see library.settle), so nothing is ever half done. `stage` chooses where such transitions belong.
"""
from __future__ import annotations
import math
import cv2
import numpy as np
from . import engine, library, media

LOOK = 540                                                          # height of the pictures that are searched
_MISS = {"seen", "fits", "path", "a", "b", "r", "at", "to"}         # what a measurement writes


# ---------------------------------------------------------------- what is in a picture

def heads(im) -> list[dict]:
    """Faces with their eyes, largest first: box, height, eyes (left, right) as shares of the picture."""
    from .matte import face_model
    try: p = face_model()
    except OSError: return []
    H, W = im.shape[:2]; k = min(1., 960 / W); s = cv2.cvtColor(cv2.resize(im[..., :3], None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else im[..., :3], cv2.COLOR_RGB2BGR); h, w = s.shape[:2]
    try: _, F = cv2.FaceDetectorYN.create(str(p), "", (w, h), .7).detect(s)
    except (cv2.error, AttributeError): return []
    out = [dict(box=[f[0] / w, f[1] / h, (f[0] + f[2]) / w, (f[1] + f[3]) / h], h=float(f[3] / h), eyes=sorted([(float(f[4] / w), float(f[5] / h)), (float(f[6] / w), float(f[7] / h))]), nose=(float(f[8] / w), float(f[9] / h))) for f in (F if F is not None else [])]
    return sorted(out, key=lambda q: -q["h"])


def _disc(g, x, y, lo, hi):
    """The dark disc near (x, y) in a grey picture: centre, radius and how much darker it is than the ring round it."""
    best = (-1., x, y, lo); n = 9
    for r in np.linspace(lo, hi, n):
        R = int(math.ceil(r * 1.75)); yy, xx = np.mgrid[-R:R + 1, -R:R + 1]; d = np.hypot(xx, yy); a = (d <= r * .92).astype(np.float32); b = ((d > r * 1.12) & (d <= r * 1.7) & (np.abs(yy) < r * .75)).astype(np.float32)      # the white of the eye lies left and right of the iris
        k = b / b.sum() - a / a.sum(); m = int(R + lo * 1.6); x0, y0 = int(x) - m - R, int(y) - m - R; q = g[max(0, y0):int(y) + m + R + 1, max(0, x0):int(x) + m + R + 1]
        if min(q.shape) <= 2 * R + 2: continue
        v = cv2.filter2D(q, cv2.CV_32F, k, borderType=cv2.BORDER_REPLICATE)[R:-R, R:-R]; yy, xx = np.mgrid[:v.shape[0], :v.shape[1]]; v = v * np.exp(-((xx + R + max(0, x0) - x) ** 2 + (yy + R + max(0, y0) - y) ** 2) / (2 * (1.1 * lo) ** 2)); j = np.unravel_index(np.argmax(v), v.shape); s = float(v[j]) * (1 + .12 * (r - lo) / max(1e-6, hi - lo))
        if s > best[0]: best = (s, max(0, x0) + R + j[1], max(0, y0) + R + j[0], float(r))
    return best


def eye(im, F, near=None) -> dict | None:
    """The eye that is best to fall into, of the faces F: at (x, y), r (iris, share of the height), and how good it is, 0..1."""
    H, W = im.shape[:2]; g = im[..., :3].astype(np.float32).mean(2) / 255; best = None
    for f in F[:3]:
        (ax, ay), (bx, by) = f["eyes"]; gap = math.hypot((ax - bx) * W, (ay - by) * H); turned = abs(f["nose"][0] - (ax + bx) / 2) * W / max(gap, 1); base = max(gap * .115, f["h"] * H * .030)
        for x, y in f["eyes"]:
            if not (.04 < x < .96 and .06 < y < .94) or base < 2.2: continue
            s, u, v, r = _disc(g, x * W, y * H, base * .75, base * 1.75)
            if s < .035: continue
            o = dict(at=[round(u / W, 4), round(v / H, 4)], r=round(r / H, 5), good=float(np.clip(min(1, s / .16) * min(1, r / H / .016) * (1 - .5 * min(1, turned)), 0, 1)))
            if near: o["good"] *= math.exp(-((o["at"][0] - near[0]) ** 2 + (o["at"][1] - near[1]) ** 2) / .01)
            if not best or o["good"] > best["good"]: best = o
    return best


def disc(im) -> dict | None:
    """Something else that is round and dark and could be fallen into: a wheel, a lens, a tunnel, a pupil without a face."""
    H, W = im.shape[:2]; g = cv2.GaussianBlur(cv2.cvtColor(im[..., :3], cv2.COLOR_RGB2GRAY), (0, 0), 1.6); C = cv2.HoughCircles(g, cv2.HOUGH_GRADIENT_ALT, 1.5, H / 6, param1=260, param2=.9, minRadius=int(H * .025), maxRadius=int(H * .24))
    if C is None: return None
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1); best = None
    for x, y, r in C[0][:12, :3]:
        a = np.linspace(0, 2 * np.pi, 48, endpoint=False); u, v = np.clip((x + r * np.cos(a)).astype(int), 0, W - 1), np.clip((y + r * np.sin(a)).astype(int), 0, H - 1); out = gx[v, u] * np.cos(a) + gy[v, u] * np.sin(a); full = float((out > 40).mean())      # bright outside, dark inside, nearly all the way round
        if full < .8 or not (.12 < x / W < .88 and .12 < y / H < .88): continue
        o = dict(at=[round(float(x / W), 4), round(float(y / H), 4)], r=round(float(r / H), 5), good=round(.75 * full, 3))
        if not best or o["good"] > best["good"]: best = o
    return best


def figure(mask) -> dict | None:
    """Centre, size and share of the picture of a figure, from its cut-out."""
    m = mask > .5; a = float(m.mean())
    if a < .012: return None
    n, L, S, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8)); big = 1 + int(np.argmax(S[1:, 4])); q = L == big; ys, xs = np.where(q); H, W = m.shape; x0, x1 = np.percentile(xs, (1, 99)) / W; y0, y1 = np.percentile(ys, (1, 99)) / H
    return dict(box=[float(x0), float(y0), float(x1), float(y1)], area=a, one=float(q.sum() / m.sum()), c=[float((x0 + x1) / 2), float((y0 + y1) / 2)], h=float(y1 - y0))


# ---------------------------------------------------------------- beside a cut

class Look:
    """The bare pictures of an edit, without words, impacts or transitions."""
    def __init__(self, plan, root):
        self.plan = plan; bare = dict(plan, clips=[{k: v for k, v in c.items() if k not in ("cut", "fx", "subject", "depth", "panes", "look")} for c in plan["clips"]], text=[], hits=[], bars=[], look="clean", camera=dict(handheld=0))
        W, H = plan.get("size", [1920, 1080]); self.r = engine.Renderer(bare, root, min(LOOK, H) if W >= H else min(960, H), "draft"); self.F = {}; self.M = {}; self.H = {}; self.asp = W / H

    def close(self): self.r.close()

    def see(self, T):
        T = [round(t, 3) for t in T]; new = sorted({t for t in T if t not in self.F})
        if new: self.F.update(zip(new, self.r.frames(new)))
        return [self.F[t] for t in T]

    def at(self, t): return self.see([t])[0]

    def heads(self, t):
        t = round(t, 3)
        if t not in self.H: self.H[t] = heads(self.at(t))
        return self.H[t]

    def mask(self, i, t, rough=True):
        k = (i, round(t, 3), rough)
        if k not in self.M: self.M[k] = self.r.mask(i, t, rough)
        return self.M[k]

    def times(self, i) -> tuple[float, float, float]:
        """Start of the transition into clip i, the cut, and its end."""
        W = engine.windows(self.plan, [engine.Clip(c, self.r.info.get(c.get("src")), self.asp) for c in self.plan["clips"]], i); return W[2], self.plan["clips"][i]["start"], W[3]


def _pair(L, i, tc) -> tuple | None:
    """What two shots have in common that one can take the place of the other: eyes, else heads, else whole figures."""
    L.see([tc - .02, tc + .03]); A, B = L.heads(tc - .02), L.heads(tc + .03); asp = L.asp
    alone = lambda F: F and F[0]["h"] > .17 and (len(F) < 2 or F[1]["h"] < .5 * F[0]["h"])      # one face the eye rests on, not a group
    if alone(A) and alone(B):
        def pose(f):
            (x0, y0), (x1, y1) = f["eyes"]; return [round((x0 + x1) / 2, 4), round((y0 + y1) / 2, 4), round(f["h"], 4), round(math.atan2(y1 - y0, (x1 - x0) * asp), 4)]
        return pose(A[0]), pose(B[0]), "eyes"
    if A and B or not _models(): return None
    x, y = figure(L.mask(i - 1, tc - .02)), figure(L.mask(i, tc + .03))
    if x and y and x["one"] > .85 and y["one"] > .85: return [*x["c"], x["h"], 0.], [*y["c"], y["h"], 0.], "figures"
    return None


def _models() -> bool:
    from . import matte
    return matte.ready() and matte.ready(matte.FAST)


def _path(L, T, tc):
    """Follow an eye through the frames of the transition."""
    out = []; near = None
    for t, im in zip(T, L.see(T)):
        F = L.heads(t); e = eye(im, F, near) if F else disc(im)     # without anybody in the picture: a wheel, a lens, a tunnel
        if e and e["good"] > .08: out.append([round(t - tc, 3), *e["at"], e["r"], e["good"]]); near = e["at"]
    if len(out) < max(2, len(T) // 2): return None
    r = float(np.median([q[3] for q in out])); return [[q[0], q[1], q[2], round(r, 5)] for q in out], float(np.median([q[4] for q in out]))


def measure(L, i, need, careful=True) -> dict | None:
    """What the cut into clip i needs, as settings of the cut, with `good` from 0 to 1. None when the pictures do not have it.

    Not `careful`: judged with the small figure model alone, which is quick; `holds` then has to be asked about the one that is chosen."""
    a, tc, b = L.times(i); C = L.plan["clips"]
    if not C[i].get("src") or not C[i - 1].get("src") or C[i].get("panes") or C[i - 1].get("panes"): return None
    if need in ("eye", "eye_in"):
        T = np.linspace(max(a, C[i - 1]["start"]), tc - .02, 5) if need == "eye" else np.linspace(tc + .02, min(b, C[i]["end"] - .02), 5); g = _path(L, [float(t) for t in T], tc)
        return dict(path=g[0], at=g[0][-1 if need == "eye" else 0][1:3], r=g[0][0][3], good=g[1]) if g else None
    if need in ("pair", "figures", "two"):
        g = _pair(L, i, tc)
        if not g: return None
        x, y, kind = g; k = abs(math.log(x[2] / y[2])); far = math.hypot((x[0] - y[0]) * L.asp, x[1] - y[1])
        if need == "pair" and kind == "figures" and same_shape(L.mask(i - 1, tc - .02), L.mask(i, tc + .03), x, y) < .7: return None      # two outlines that only roughly agree look like a plain dissolve
        if need == "pair":
            bare = max(uncovered(x, y, L.asp), uncovered(y, x, L.asp)); return dict(a=x, b=y, good=max(0., 1 - k / 1.0) * max(0., 1 - far / 1.1) * max(0., 1 - bare / BARE)) if k < .9 and bare < BARE else None
    if not _models(): return None
    good = 1.; o = {}
    for bit, j, t in ((1, i - 1, tc - .03), (2, i, tc + .04)):
        if not (3 if need in ("figures", "two") else 2 if need == "figure_in" else 1) & bit: continue
        m = L.mask(j, t); f = figure(m) if m is not None else None
        if not f or not .03 < f["area"] < .62 or f["one"] < .92 or not somebody(f, m, L.heads(t)) or careful and not clean(L, j, t, m): return None
        if len(F := L.heads(t)) > 1 and F[1]["h"] > max(.1, .6 * F[0]["h"]): good *= .4             # two people make one odd shape
        o["a" if bit == 1 else "b"] = [round(f["c"][0], 4), round(min(f["c"][1], f["box"][1] + .3), 4), round(f["h"], 4), 0.]; good *= min(1., .45 + 2.5 * f["area"]) * f["one"]
        # a figure cut off by the side of the picture shows that edge when it moves
        cut_off = (f["box"][0] < .012) + (f["box"][2] > .988); good *= (1., .55, .3)[cut_off]
    if need == "door":                                              # what lies behind it must be told apart from what is round it
        p, q = (cv2.cvtColor(x, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255 for x in L.see([tc - .03, tc + .04])); good *= min(1., abs(float(p[m < .5].mean() if (m < .5).any() else 0) - float(q[m > .5].mean())) / .14)
    if need == "figure_in" and f["box"][1] < .012: good *= .4                 # a head cut off at the top cannot rise into a picture
    if need in ("figures", "two"):
        k = abs(math.log(x[2] / y[2])); o.update(a=x, b=y) if kind == "eyes" else None; reach = covers(L.mask(i - 1, tc - .03), x, y, L.asp); good *= max(.2, 1 - k / 1.4) * reach
        if need == "figures" and reach < .5: return None                                  # its cut-off side would float in the middle of the next picture
    return dict(o, good=good)


def agree(rough, m, least=.42) -> bool:
    """Do both models see the same figure? Little is enough for a small move, where a soft edge does not show; a line drawn along the edge needs a lot."""
    a, b = rough > .5, m > .5; return float((a & b).mean()) > least * float((a | b).mean())


def holds(L, i, need) -> bool:
    """The careful half of `measure`: do the figures this needs come off cleanly?"""
    tc = L.plan["clips"][i]["start"]; bits = dict(figure=1, door=1, figure_in=2, figures=3, two=3).get(need, 0)
    return all(clean(L, j, t, L.mask(j, t)) for bit, j, t in ((1, i - 1, tc - .03), (2, i, tc + .04)) if bits & bit)


def same_shape(m, n, a, b) -> float:
    """How well the outlines of two figures agree once they are laid on each other, 0..1."""
    H, W = m.shape; k = a[2] / b[2]; M = np.float32([[k, 0, (a[0] - b[0] * k) * W], [0, k, (a[1] - b[1] * k) * H]]); q = cv2.warpAffine(n.astype(np.float32), M, (W, H)) > .5; p = m > .5
    return float((p & q).sum() / max(1, (p | q).sum()))


BARE = .06


def uncovered(own, other, asp) -> float:
    """Halfway through a match both pictures lie between the two poses. How far past its own edge a picture is then seen, in heights: its mirrored rim would show there."""
    w = lambda p: p[3] if len(p) > 3 else 0.; now = [(own[0] + other[0]) / 2, (own[1] + other[1]) / 2, math.sqrt(own[2] * other[2])]; r = (w(other) - w(own)) / 2; s, c = math.sin(r), math.cos(r); out = 0.
    for u in (0., 1.):
        for v in (0., 1.):
            x, y = (u - now[0]) * asp, v - now[1]; x, y = (c * x + s * y) * own[2] / now[2], (c * y - s * x) * own[2] / now[2]; px, py = own[0] + x / asp, own[1] + y; out = max(out, -px * asp, (px - 1) * asp, -py, py - 1)
    return out


def covers(m, a, b, asp) -> float:
    """Carried from pose a to pose b, does the figure still reach the sides of the picture that cut it off? 1 when it does."""
    f = figure(m); k = b[2] / a[2]; x0, y0, x1, y1 = f["box"]; gap = 0.
    if y1 > .985: gap = max(gap, 1 - (b[1] + (1 - a[1]) * k))
    if x0 < .015: gap = max(gap, (b[0] - a[0] * k) * asp)
    if x1 > .985: gap = max(gap, (1 - (b[0] + (1 - a[0]) * k)) * asp)
    if y0 < .015: gap = max(gap, b[1] - a[1] * k)
    return float(np.clip(1 - gap / .22, 0, 1))


def somebody(f, m, F) -> bool:
    """Is this someone or something seen as a whole, and not a shoulder or a handle at the edge? A face inside the shape says yes at once."""
    H, W = m.shape
    if any(q["h"] > .1 and m[min(H - 1, int((q["box"][1] + q["box"][3]) / 2 * H)), min(W - 1, int((q["box"][0] + q["box"][2]) / 2 * W))] > .5 for q in F): return True
    x0, y0, x1, y1 = f["box"]; return x0 > .015 and x1 < .985 and y0 > .015 and f["h"] > .35


def clean(L, i, t, rough) -> bool:
    """Would the careful cut-out hold up when it is moved? (polish.sure: two models agree, sharp edge, no face left out.)"""
    from .polish import sure
    m = L.mask(i, t, False); return m is not None and sure(m, rough, L.at(t))


def fill(plan, root) -> list[str]:
    """Measure what the plan's transitions need where it is missing or out of date. Changes the plan's cuts."""
    C = plan["clips"]; todo = [i for i in range(1, len(C)) if library.own(plan, library._type(C[i])).get("needs") and C[i]["cut"].get("seen") != library.sight(plan, i)]; say = []
    if not todo: return say
    L = Look(plan, root)
    try:
        for i in todo:
            k = C[i]["cut"]["type"]; g = measure(L, i, library.own(plan, k)["needs"]); cut = {q: v for q, v in C[i]["cut"].items() if q not in _MISS}
            if g: g.pop("good"); cut.update(g)
            else: cut["fits"] = False; say.append(f"{C[i].get('id')}: {k} finds nothing to work with here, shown as {library.instead(plan, cut)['type']}")
            C[i]["cut"] = dict(cut, seen=library.sight(plan, i))
    finally: L.close()
    return say


def person(infos, k=0):
    """The k-th best shot of somebody seen close, as (shot, file)."""
    S = sorted(((s, i) for i in infos for s in i["shots"] if .16 < s.get("face", 0) < .62 and (i["kind"] == "image" or s["end"] - s["start"] > 1.3)), key=lambda q: -(q[0]["contrast"] + q[0]["sat"] - 2 * abs(q[0]["light"] - .42) - 1.2 * abs(q[0]["face"] - .36)))
    return S[k] if k < len(S) else None


def sample(name, infos, root, clip, pair, plan) -> list[dict]:
    """Two clips that show what a transition does, with shots that have what it needs."""
    need = library.own(plan, name).get("needs"); P = [q for q in (person(infos, k) for k in range(5)) if q]; tries = [pair] if not need else [q for q in ((P[0], P[1]) if len(P) > 1 else None, (P[1], P[0]) if len(P) > 1 else None, (P[2], P[0]) if len(P) > 2 else None, (P[0], pair[1]) if P else None, (P[3], P[2]) if len(P) > 3 else None) if q and q[0][0]["id"] != q[1][0]["id"]] or [pair]
    for a, b in tries:
        C = [clip(a, 0, 1.), clip(b, 1., 2., cut=dict(type=name))]; fill(dict(plan, clips=C), root)
        if C[1]["cut"].get("fits") is not False: return C
    return C


# ---------------------------------------------------------------- where they belong

RUSH = {"eye", "eyeout", "through", "pass", "stay", "layers", "swoop"}         # these move enough to be heard


def _free(C, i) -> bool:
    """May this cut be given another transition? Not when the director asked for it, and not inside one shot."""
    a, b = C[i - 1], C[i]
    return not (b.get("_own") or not a.get("src") or not b.get("src") or a.get("panes") or b.get("panes") or a.get("shot") and a.get("shot") == b.get("shot") or (a.get("subject") or {}).get("bg") or (b.get("subject") or {}).get("bg"))


def _room(L, plan, i, q) -> float | None:
    """How long a transition can be here (seconds), or None. The leaving shot must go on after the cut and the arriving one must have begun before it."""
    C = plan["clips"]; A, B = (engine.Clip(c, L.r.info.get(c.get("src")), L.asp) for c in C[i - 1:i + 1]); d, z = float(q.get("dur", .6)), float(q.get("before", .5)); d = min(d, .8 * A.d / max(z, .05), .92 * B.d / max(1 - z, .05))
    for k, t, late in ((A, A.t1 + d * (1 - z), True), (B, B.t0 - d * z, False)):
        if not k.info or k.info["kind"] != "video": continue
        m = k.src_t((k.t0 + k.t1) / 2); s = next((s for s in k.info["shots"] if s["start"] <= m < s["end"]), None)
        if not s: return None
        x = k.src_t(t); over = max(s["start"] + .04 - x, x - s["end"] + .05, 0)
        if over > .5: return None                                   # polish.handles can shift a shot a little, not this much
    return d if d > .7 * float(q.get("dur", .6)) else None


def finish(plan, song, root, made, rnd) -> list[str]:
    """Everything an edit makes from what is in its pictures, with one set of renderers: transitions, accents, depth."""
    from .polish import handles
    if len(plan["clips"]) < 3 or not made.get("craft") or made.get("craft_amount", 0) <= 0: return []
    L = Look(plan, root)
    try: took, say = stage(plan, L, song, made["craft"], made["craft_amount"], made.get("glow"), rnd, made.get("mix", .25)); say += depth(plan, L, rnd)
    finally: L.close()
    handles(plan, root, lambda c, m: say.append(f"{c.get('id')}: {m}"))
    return say


def stage(plan, L, song, craft, amount, accent, rnd, mix) -> tuple[list[int], list[str]]:
    """Give the cuts that matter a transition made from what is in their pictures. `craft`: {name: weight}, this edit's own few.

    Most cuts stay as they are. The strongest moments are looked at first, and a transition is only used where the
    pictures have what it needs; a cut that finds nothing keeps what it had.
    """
    C = plan["clips"]; say = []; dur = max(c["end"] for c in C)
    a0 = plan["song"].get("start", 0); HT = np.array([h["t"] - a0 for h in song["hits"]] or [-99.]); HS = np.array([h["s"] for h in song["hits"]] or [0.]); E = [s["start"] - a0 for s in song["sections"]]; D = plan.get("_drops") or [d["t"] - a0 for d in song["drops"]]
    def worth(i):
        t = C[i]["start"]; return 1.2 * float(HS[np.abs(HT - t) < .08].max(initial=0)) + .9 * any(abs(t - e) < .15 for e in E) + 1.4 * any(abs(t - d) < .15 for d in D) + .5 * min(1.5, C[i]["end"] - t) + .4 * min(1.5, t - C[i - 1]["start"]) + .5 * rnd.random()
    I = sorted((i for i in range(1, len(C)) if _free(C, i)), key=worth, reverse=True); n = max(1, round(amount * dur / 5)); took = []; count = {}; tries = 2 * n + 3
    for i in I[: 3 * n + 4]:
        if len(took) >= n: break
        t = C[i]["start"]
        if any(abs(t - C[j]["start"]) < 1.7 for j in took): continue
        old = C[i].get("cut"); L1 = []
        for k, w in craft.items():
            q = library.own(plan, k); d = _room(L, plan, i, q)
            if d is None or count.get(k, 0) >= 2 + (dur > 40) or any(C[j]["cut"]["type"] == k and abs(C[j]["start"] - t) < 6 for j in took): continue
            C[i]["cut"] = dict(type=k, dur=round(d, 3)); g = measure(L, i, q["needs"], False) if q.get("needs") else dict(good=.45)
            if g and g["good"] >= .3: L1.append(((.4 + g["good"]) * w * .5 ** count.get(k, 0) * rnd.uniform(.8, 1.2), k, C[i]["cut"]))
        best = None
        for _, k, cut in sorted(L1, key=lambda x: -x[0]):           # the large model only looks at what would be used
            need = library.own(plan, k).get("needs")
            if need in ("figure", "door", "figure_in", "figures", "two"):
                if tries <= 0: continue
                tries -= 1
                if not holds(L, i, need): continue
            best = cut; break
        if best:
            k = best["type"]; C[i]["cut"] = best; d = _way(plan, L, i, k); best.update({"dir": d} if d else {}); took.append(i); count[k] = count.get(k, 0) + 1; say.append(f"{C[i].get('id')}: {k}, the pictures suit it")
        elif old: C[i]["cut"] = old
        else: C[i].pop("cut", None)
    say += _thin(plan, took, worth, mix)
    if "match" in craft: _matches(plan, L, rnd, took, say)
    if accent: _accents(plan, L, song, a0, accent, took, rnd, say)
    for i in took:                                                  # one quiet rush of air under a move that travels
        if C[i]["cut"]["type"] in RUSH and not any(abs(s["t"] - C[i]["start"]) < .3 for s in plan.get("sfx", [])): plan.setdefault("sfx", []).append(dict(t=round(C[i]["start"], 3), type="whoosh", gain=.08, dur=.5))
    return took, say


def _thin(plan, took, worth, mix) -> list[str]:
    """Everything else steps back: most cuts are plain, none sits right beside a large one, and no movement is used until it is a habit."""
    C = plan["clips"]; I = [i for i in range(1, len(C)) if library._type(C[i]) != "cut" and i not in took and not C[i].get("_own")]; room = max(1, round((.08 + .45 * mix) * len(C)) - len(took)); seen = {}; n = 0
    for i in sorted(I, key=worth, reverse=True):
        k = library._type(C[i])
        if room > 0 and seen.get(k, 0) < 2 and not any(abs(C[i]["start"] - C[j]["start"]) < 1. for j in took): room -= 1; seen[k] = seen.get(k, 0) + 1
        else:                                                       # and the rush of air that went with it
            C[i].pop("cut"); n += 1; plan["sfx"] = [s for s in plan.get("sfx", []) if s.get("type") != "whoosh" or abs(s["t"] - C[i]["start"]) > .02]
    return [f"{n} cuts made plain so the others are felt"] if n else []


def _way(plan, L, i, k):
    """The side a figure comes from or leaves to: along its own movement, else from where there is room."""
    if k not in ("carry", "pass", "layers"): return None
    C = plan["clips"]; j = i if k == "carry" else i - 1; c = C[j]; inf = L.r.info.get(c["src"]) or {}; s = next((s for s in inf.get("shots", []) if s["id"] == c.get("shot")), {}); fx = (s.get("flow") or [0, 0])[0]
    if k == "carry":
        f = figure(L.mask(i, C[i]["start"] + .04)); down = f and f["box"][3] > .93
        return "up" if down and abs(fx) < .15 else "left" if f and f["c"][0] > .5 else "right"       # someone cut off at the waist can only rise from below
    if abs(fx) > .08: return "right" if fx > 0 else "left"
    f = figure(L.mask(i - 1, C[i]["start"] - .03)); return "right" if f and f["c"][0] > .5 else "left"


def _matches(plan, L, rnd, took, say):
    """Plain cuts from face to face: where the heads nearly agree, let the eyes stay in place. It reads as a clean cut that feels inevitable."""
    C = plan["clips"]; last = -9.; q = library.CUTS["match"]; left = max(1, round(C[-1]["end"] / 10)) - sum(library._type(C[i]) == "match" for i in took)
    for i in range(1, len(C)):
        if left <= 0: break
        t = C[i]["start"]
        if i in took or library._type(C[i]) != "cut" or not _free(C, i) or t - last < 2.4: continue
        d = _room(L, plan, i, dict(q, dur=min(.6, 1.5 * (C[i]["end"] - t))))
        if d is None: continue
        g = _pair(L, i, t)
        if not g or g[2] != "eyes" or abs(math.log(g[0][2] / g[1][2])) > .55 or math.hypot((g[0][0] - g[1][0]) * L.asp, g[0][1] - g[1][1]) > .55 or abs(g[0][3] - g[1][3]) > .3: continue
        C[i]["cut"] = dict(type="match", dur=round(d, 3)); last = t; left -= 1; say.append(f"{C[i].get('id')}: eyes held in place through the cut")


def _accents(plan, L, song, a0, accent, took, rnd, say):
    """On one to three of the hardest beats, light answers round the figure."""
    C = plan["clips"]; H = sorted((h for h in song["hits"] if h["s"] > .6 and 0 < h["t"] - a0 < C[-1]["end"]), key=lambda h: -h["s"] - .3 * rnd.random()); used = []; kind, col = accent; tries = 6
    if not _models(): return
    for h in H[:24]:
        t = h["t"] - a0; i = next((i for i, c in enumerate(C) if c["start"] - .02 <= t < c["end"] - .35), None)
        if i is None or not C[i].get("src") or C[i].get("panes") or C[i].get("subject") or i in took or i + 1 in took or library._type(C[i]) != "cut" and t - C[i]["start"] < .5 or any(abs(t - u) < 3 for u in used): continue
        m = L.mask(i, t + .05); f = figure(m) if m is not None else None
        if not f or not .06 < f["area"] < .5 or f["one"] < .85 or float(L.at(t + .05).mean()) < 38 or tries <= 0: continue
        tries -= 1
        if not clean(L, i, round(t + .05, 3), m) or not agree(m, L.mask(i, t + .05, False), .8): continue
        d = round(min(.75, C[i]["end"] - t), 3); used.append(t); plan.setdefault("hits", []).append(dict(t=round(max(t, C[i]["start"]), 3), type=kind, amount=1, dur=d, color=col, at=[round(f["c"][0], 3), round(f["box"][1] + .25 * f["h"], 3)])); say.append(f"{C[i].get('id')}: {kind} on the beat at {t:.1f}s")
        if len(used) >= max(1, min(3, round(C[-1]["end"] / 12))): break


# ---------------------------------------------------------------- depth inside a shot

def depth(plan, L, rnd, amount=.4) -> list[str]:
    """A few shots get a camera that moves in depth: the figure and its world part company. Only calm, long enough shots with a figure that comes off cleanly."""
    C = plan["clips"]; say = []; n = max(1, round(amount * C[-1]["end"] / 8)); had = -9.; tries = n + 1
    if not _models(): return say
    for i, c in enumerate(C):                                       # photos were given depth before anybody looked at their cut-outs
        if c.get("depth") and c.get("src"):
            t = round((c["start"] + c["end"]) / 2, 3); m = L.mask(i, t); f = figure(m) if m is not None else None
            if not f or f["one"] < .8 or not agree(m, L.mask(i, t, False)): c.pop("depth"); say.append(f"{c.get('id')}: its figure does not come off cleanly, so no depth")
    I = [i for i, c in enumerate(C) if c.get("src") and not c.get("_own") and c["end"] - c["start"] > 1.1 and not any(c.get(k) for k in ("panes", "subject", "hold", "fx")) and not library.wants_figure(plan, i)]
    for i in sorted(I, key=lambda i: C[i]["start"] - C[i]["end"]):
        c = C[i]; t = (c["start"] + c["end"]) / 2; T = [round(x, 3) for x in (c["start"] + .06, t, c["end"] - .06)]
        if n <= 0 or tries <= 0: break
        if abs(t - had) < 4: continue
        F = [figure(m) if (m := L.mask(i, x)) is not None else None for x in T]
        if not all(f and .05 < f["area"] < .7 and f["one"] > .85 for f in F) or max(abs(F[0]["c"][k] - F[2]["c"][k]) for k in (0, 1)) > .16: continue      # it holds for the whole shot and stays about where it is
        tries -= 1
        if not somebody(F[1], L.mask(i, T[1]), L.heads(T[1])) or not all(clean(L, i, x, L.mask(i, x)) for x in T): continue
        inf = L.r.info.get(c["src"]) or {}; free = F[1]["box"][0] > .02 and F[1]["box"][2] < .98; k = rnd.choice(["dolly", "layers", "orbit"] if free else ["dolly", "layers"])
        c["move"] = dict(type=k, amount=round({"dolly": .13, "orbit": .12, "layers": .11}[k] * rnd.uniform(.85, 1.15), 3), ease="inout", **({"dir": rnd.choice(["left", "right"])} if k == "orbit" else {})); c["depth"] = .01 if inf.get("kind") != "image" else .3; had = t; n -= 1; say.append(f"{c.get('id')}: {k}, the figure moves apart from its world")
    return say
