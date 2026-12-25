"""Make an edit again from its blueprint: the same shots where the footage has them, the closest ones where it does not.

`rebuild` writes a normal plan, so everything can be changed afterwards. `wish` bends a plan towards a feeling
without touching its structure more than it must.
"""
from __future__ import annotations
import copy
import math
from pathlib import Path
import numpy as np
from . import engine, library

PLAIN = dict(con=0, sat=1, crisp=0, bloom=0, halation=0, grain=.06, vignette=0, ca=0, dust=0)            # a measured grade already holds the look
STAND = dict(mask="slices", complex="dissolve", pull="pull", push="push")                               # until somebody looks at the pictures and knows better


# ---------------------------------------------------------------- time
def align(ref: dict, song: dict, ear_ref, ear_song) -> tuple[float, float]:
    """Where in the song the edit's own sound begins, and how sure that is (above .3 it is the same recording)."""
    from scipy import signal
    def bands(E): M = np.maximum(0, np.diff(E["M"], axis=0)); M = np.stack([M[:, k:k + 8].mean(1) for k in range(0, 64, 8)], 1); M = np.stack([np.convolve(x, [.25, .5, .25], "same") for x in M.T], 1); M = np.minimum(M, np.quantile(M, .99, 0) + 1e-6); M -= M.mean(0); return M / (M.std(0) + 1e-6)
    from .song import FPS
    a, b = bands(ear_ref), bands(ear_song); q = 1 / FPS; pad = len(a); b = np.pad(b, ((pad, pad), (0, 0))); c = sum(signal.fftconvolve(b[:, k], a[::-1, k], "valid") for k in range(a.shape[1])); e = np.cumsum(np.r_[0, (b * b).sum(1)]); e = e[pad:] - e[:-pad]; c = c[:len(e)] / np.sqrt(np.maximum(e, .25 * (a * a).sum()) * (a * a).sum()); k = int(np.argmax(c)); return round((k - pad) * q, 3), round(float(c[k]), 3)


def retime(b: dict, song: dict) -> tuple[float, list, float]:
    """Another song: its best start, and pairs (time in the reference, time in the new edit) that keep cuts on beats and the drop on the drop."""
    R = b["song"]; T = b["duration"]; rb = np.array(R["beats"]); nb = np.array(song["beats"]); per = lambda B: float(np.median(np.diff(B))) if len(B) > 2 else .5; r, n = per(rb), per(nb); step = min((.5, 1, 2), key=lambda s: abs(math.log(n * s / r)))
    drop = lambda S, lim: next((d["t"] if isinstance(d, dict) else d for d in S.get("drops") or [] if (d["t"] if isinstance(d, dict) else d) < lim and (d["t"] if isinstance(d, dict) else d) > 1), None); d0 = drop(R, T - 1); grid = nb if step == 1 else nb[::2] if step == 2 else np.sort(np.r_[nb, (nb[1:] + nb[:-1]) / 2]); need = len(rb)
    D = [d["t"] if isinstance(d, dict) else d for d in song.get("drops") or []]; k0 = int(np.argmin(np.abs(rb - d0))) if d0 else 0; best = None
    for d in D or [0.]:
        j = int(np.argmin(np.abs(grid - d))) - k0
        if j >= 0 and j + need <= len(grid): best = j; break
    if best is None: best = int(np.clip(int(np.argmin(np.abs(grid - D[0]))) - k0, 0, max(0, len(grid) - need))) if D else 0
    m = min(need, len(grid) - best); x, y = rb[:m], grid[best:best + m]
    if m < 2: return 0., [[0., 0.], [T, T]], 1.
    v = float((y[-1] - y[0]) / (x[-1] - x[0])); start = max(0., float(y[0] - x[0] * v)); P = [[0., 0.]] + [[float(p), float(q - start)] for p, q in zip(x, y) if p > .02]; P.append([T, P[-1][1] + (T - P[-1][0]) * v]); return round(start, 3), P, v


# ---------------------------------------------------------------- one shot
def _aspect(info): return info["width"] / info["height"]


def framing(path, asp, sa, flip=False) -> dict:
    """Measured framings [position, scale, angle, x, y] as a clip's own settings."""
    sc = max(asp / sa, 1.); K = []
    for u, k, a, x, y in path:
        c, s = math.cos(a), math.sin(a); ox, oy = k * (c * sa / 2 - s * .5) + x - asp / 2, k * (s * sa / 2 + c * .5) + y - .5; K.append([u, -ox if flip else ox, oy, k / sc, math.degrees(-a if flip else a)])
    K = np.array(K, float); span = np.ptp(K, 0)
    if len(K) == 1 or span[1] < .006 and span[2] < .006 and span[3] < .008 and span[4] < .3: m = np.median(K, 0); K = np.array([[0., *m[1:]]])
    else:
        if len(K) > 4: E = K.copy(); K[1:-1, 1:] = (E[:-2, 1:] + 2 * E[1:-1, 1:] + E[2:, 1:]) / 4 if span[1:3].max() < .05 else K[1:-1, 1:]
        keep = [0, len(K) - 1]; tol = np.array([.003, .003, .004, .15])                                   # only the keys that say something
        while True:
            keep.sort(); e = np.zeros(len(K))
            for i, j in zip(keep, keep[1:]):
                if j - i > 1: w = ((K[i:j + 1, 0] - K[i, 0]) / max(1e-6, K[j, 0] - K[i, 0]))[:, None]; e[i:j + 1] = np.abs((K[i, 1:] * (1 - w) + K[j, 1:] * w - K[i:j + 1, 1:]) / tol).max(1)
            if e.max() < 1.6: break
            keep.append(int(np.argmax(e)))
        K = K[sorted(keep)]
        for i, j, u in ((0, 1, 0.), (-1, -2, 1.)):
            if len(K) > 1 and abs(K[i, 0] - u) > .004: q = K[i] + (K[i] - K[j]) * min(.5, abs(u - K[i, 0]) / max(1e-6, abs(K[i, 0] - K[j, 0]))); q[0] = u; K = np.vstack([q, K]) if u == 0 else np.vstack([K, q])
    return dict(zoom=1, focus=[.5, .5], move=dict(keys=[[round(float(v), 4) for v in k] for k in K]))


def _speed(v, a, z, t0, t1):
    """Speeds measured over the clear part of a shot, stretched to its whole length."""
    if not isinstance(v, list): return v
    return [[0., v[0][1]], *[[round((a + u * (z - a) - t0) / (t1 - t0), 3), s] for u, s in v if t0 < a + u * (z - a) < t1], [1., v[-1][1]]]


def found_clip(s, f, info, asp, t0, t1) -> dict:
    """A shot of the reference whose footage is there. t0, t1: its place in the reference."""
    a, z = s["clear"]; v = f["speed"]; path = [[(a + u * (z - a) - t0) / (t1 - t0), *r] for u, *r in f["path"]]; c = dict(src=f["src"], allow_cuts=True, repeat_ok=True, look=dict(sat=f["look"]["sat"], curve=f["look"]["curve"]), **framing(path, asp, _aspect(info), f.get("mirror")))
    if f.get("mirror"): c["flip"] = True
    if f.get("still"): c["in"] = 0; return c
    sp = _speed(v, a, z, t0, t1); q = np.array(sp) if isinstance(sp, list) else np.array([[0, sp], [1, sp]]); u = np.linspace(0, 1, 201); y = np.interp(u, q[:, 0], q[:, 1]); S = np.r_[0, np.cumsum((y[1:] + y[:-1]) / 2)] * (t1 - t0) / 200; at = f["first"] - float(np.interp((a - t0) / (t1 - t0), u, S))
    if f.get("reverse"): c["reverse"] = True; at += float(S[-1]); c["speed"] = [[p, round(abs(w), 3)] for p, w in sp] if isinstance(sp, list) else round(abs(sp), 4)
    elif isinstance(sp, list): c["speed"] = [[p, max(.02, w)] for p, w in sp]
    else: c["speed"] = round(max(.02, sp), 4)
    c["in"] = round(max(0., at), 4); return c


# ---------------------------------------------------------------- shots that are not in the footage
def _cost(s, q, r):
    """How differently a footage shot q behaves from the reference's shot s; r holds the spread of both sides."""
    L = s["colour"]["light"]; cam = s["camera"]; e = 1.2 * abs((L[3] - r["l0"]) / r["l1"] - (q["light"] - r["m0"]) / r["m1"]) * .3 + 1.2 * abs((s["action"] - r["a0"]) / r["a1"] - (q["action"] - r["b0"]) / r["b1"]) * .4
    x, y = cam["pan"], cam["tilt"]; fx, fy = q["flow"]; e += .5 * ((abs(x) > .15 and x * fx < 0) + (abs(y) > .15 and y * fy < 0)); d = (s["end"] - s["start"]) - (q["end"] - q["start"] - .15) * 2; return e + max(0, d) * 2 + (3 if q.get("text") else 0) + .6 * (1 - q["sharp"])


def choose(b, found, infos, picks=None, about=None, tags=None) -> dict:
    """A footage shot for every shot of the reference that was not found: asked ones first, then the ones that behave alike."""
    Q = [dict(q, src=i["path"], kind=i["kind"]) for i in infos for q in i["shots"] if not (tags or {}).get(q["id"], {}).get("skip")]; by = {q["id"]: q for q in Q}; picks = {int(k): (dict(v) if isinstance(v, dict) else {"shot": v}) for k, v in (picks or {}).items()}; out = {}; S = b["shots"]
    for n, v in picks.items():
        if v.get("shot") not in by: raise ValueError(f"shot {n}: there is no footage shot '{v.get('shot')}'")
        out[n] = dict(by[v["shot"]], **{k: x for k, x in v.items() if k != "shot"})
    pool = [by[k] for k in about if k in by] if about else Q
    if not pool: return out
    st = lambda v: (float(np.median(v)), float(np.std(v)) + .02); l, a = st([s["colour"]["light"][3] for s in S]), st([s["action"] for s in S]); m, c = st([q["light"] for q in pool]), st([q["action"] for q in pool]); r = dict(l0=l[0], l1=l[1], m0=m[0], m1=m[1], a0=a[0], a1=a[1], b0=c[0], b1=c[1]); used: dict = {}
    for v in out.values(): used[v["id"]] = used.get(v["id"], 0) + 1
    for s in sorted(S, key=lambda s: -(s["end"] - s["start"])):     # long shots choose first: they are looked at longest
        n = s["n"]
        if n in out or n in found or s["colour"]["light"][-1] < .05: continue
        if s.get("like") in out and "like" in s: out[n] = dict(out[s["like"]], again=True); continue
        q = min(pool, key=lambda q: _cost(s, q, r) + 1.1 * used.get(q["id"], 0)); used[q["id"]] = used.get(q["id"], 0) + 1; out[n] = dict(q)
    return out


def tint(s, q) -> dict:
    """The reference's light and colour for a picture that is another one: tones are moved most of the way, never torn."""
    L = np.array(s["colour"]["light"]); T = np.array(s["colour"]["tint"]); lo, hi = max(0., q["light"] - .9 * q.get("contrast", .5)), min(1., q["light"] + 1.1 * q.get("contrast", .5) + .1); x = np.linspace(0, 1, 8); src = np.array([lo, lo + .12 * (q["light"] - lo), lo + .45 * (q["light"] - lo), q["light"], q["light"] + .45 * (hi - q["light"]), q["light"] + .8 * (hi - q["light"]), hi]); src = np.maximum.accumulate(src + np.arange(7) * 1e-3)
    y = np.interp(x, np.r_[-.05, src, 1.05], np.r_[0, L, max(L[-1], .92)]); y = .7 * y + .3 * x; y = np.minimum(np.diff(np.r_[2 * y[0] - y[1], y]).clip(.02, .34).cumsum() + min(y[0], .1), 1); w = np.stack([np.clip(1 - x * 2.4, 0, 1), 1 - np.clip(1 - x * 2.4, 0, 1) - np.clip(x * 2.4 - 1.4, 0, 1), np.clip(x * 2.4 - 1.4, 0, 1)], 1); K = np.clip(y[:, None] + .8 * w @ T, 0, 1)
    sat = float(np.clip(.35 + .65 * s["colour"]["sat"] / max(.03, q.get("sat", .3) * .45), 0, 1.5)); mono = s["colour"]["sat"] < .02; return dict(sat=0. if mono else round(sat * .75, 3), curve=np.round(K, 4).tolist())


def close_clip(s, q, t0, t1) -> dict:
    d = t1 - t0; have = q["end"] - q["start"] - .12; pk = q.get("at", q["start"] + q.get("peak", .5 * have)); sp = float(q.get("speed", 1 if have >= d else max(.3, have / d))); z = s["camera"]["zoom"]; at = float(np.clip(pk - min(.35 * d, .5) * sp, q["start"] + .05, max(q["start"] + .05, q["end"] - .06 - d * sp)))
    c = dict(src=q["src"], shot=q["id"], look=tint(s, q), speed=round(sp, 3), focus=q.get("focus", [.5, .42]), zoom=q.get("zoom", 1.04)); c["in"] = round(at if q["kind"] == "video" else 0, 3)
    c["move"] = q.get("move") or (dict(type="push" if z > 0 else "pull", amount=round(min(.3, abs(z) * d), 3)) if abs(z) * d > .02 else dict(type="left" if s["camera"]["pan"] < 0 else "right", amount=round(min(.16, abs(s["camera"]["pan"]) * d * .5), 3)) if abs(s["camera"]["pan"]) * d > .04 else dict(type="push", amount=.035)); return c


# ---------------------------------------------------------------- the whole
def rebuild(b: dict, found: dict, infos: list, song: dict, size, start=0., pairs=None, cuts=None, picks=None, about=None, words=None, tags=None, order=None, hits=True, own=None) -> tuple[dict, list[str]]:
    """A plan with the reference's structure. `found` from `place.locate`; `own` is the reference's own file when its pictures may be used."""
    asp = size[0] / size[1]; by = {i["path"]: i for i in infos}; S = b["shots"]; cuts = {int(k): (dict(v) if isinstance(v, dict) else {"type": v}) for k, v in (cuts or {}).items()}; pairs = pairs or [[0., 0.], [1e5, 1e5]]; px, py = zip(*pairs); to = lambda t: float(np.interp(t, px, py)); notes = []; found = {int(k): f for k, f in found.items() if f.get("src") in by and int(k) not in {int(x) for x in (picks or {})}}
    rest = choose(b, {**found, **({s["n"]: 1 for s in S} if own else {})}, infos, picks, about, tags); C = []; known = {*engine.CUTS, *library.CUTS}; seq = [int(n) for n in order] if order else [s["n"] for s in S]; nth = {s["n"]: s for s in S}
    if bad := [n for n in seq if n not in nth]: raise ValueError(f"the reference has no shots {bad}")
    if sorted(seq) != sorted(nth) and len(seq) != len(S): notes.append(f"{len(seq)} shots in the asked order fill {len(S)} places; the rest is repeated from its start")
    lit = lambda s: s["colour"]["light"][-1] > .045
    for i, place in enumerate(S):
        s = nth[seq[i % len(seq)]]; moved = s["n"] != place["n"]; t0, t1 = place["start"], place["end"]; n = s["n"]
        if t1 - t0 < 1.5 / b["fps"]: continue
        r0, r1 = (t0, t1) if not moved else (s["clear"][0], s["clear"][0] + (t1 - t0))
        if n in found: c = found_clip(s, found[n], by[found[n]["src"]], asp, r0, r1)
        elif n in rest: c = close_clip(place, rest[n], t0, t1)
        elif own and lit(s): c = own_clip(b, s, by[own], asp, r0, r1, t1 - t0)
        else: c = dict(src=None, color="#000000")
        c.update(id=f"s{place['n']}", start=to(t0), end=to(t1)); k = place.get("cut") or {}; ask = cuts.get(place["n"])
        v = to(t1) - to(t0); f = (t1 - t0) / v if v > 0 else 1
        if abs(f - 1) > .01 and c.get("src"): sp = c.get("speed", 1); c["speed"] = [[u, round(x * f, 3)] for u, x in sp] if isinstance(sp, list) else round(sp * f, 4)
        baked = own and C and c.get("src") == own == C[-1].get("src") and not moved and not ask and not C[-1].get("_moved")
        if ask and ask.get("type", "cut") != "cut": c["cut"] = dict({"dur": round(max(.12, min(k.get("dur", .4), 1.2)), 3)} if k.get("dur") else {}, **ask)
        elif not ask and k.get("type", "cut") != "cut" and not baked and C:
            q = STAND.get(k["type"], k["type"]); c["cut"] = {"type": q if q in known else "cut", "dur": round(float(np.clip(k["dur"], .1, 1.4)), 3), **({"dir": k["dir"]} if "dir" in k else {})}
            if k["type"] in ("mask", "complex"): notes.append(f"shot {place['n']} at {place['start']:.2f}s arrives in its own way ({k['type']}); '{q}' stands in for it until you choose one with `cuts`")
        c["_moved"] = moved; C.append(c)
    for c, d in zip(C, C[1:]): d["start"] = c["end"]
    [c.pop("_moved") for c in C]; C = C if own else _together(C, by); H = [dict(t=round(to(h["t"]), 3), type=h["type"], amount=round(h.get("amount", 1.), 2), dur=round(max(.05, h["dur"]), 3)) for h in b["hits"]] if hits and not (own and not order) else []; end = C[-1]["end"]
    p = dict(version=1, title=Path(b["path"]).stem, size=list(size), fps=round(min(60, b["fps"])) if abs(b["fps"] - round(b["fps"])) < .1 else b["fps"], song=dict(path=song["path"], start=round(max(0., start), 3), end=round(max(0., start) + end, 3), fade_in=0, fade_out=.0 if own or start == 0 else .3), look=PLAIN, match=0, shutter=0 if found or own else .6, clips=C, text=[dict(t) for t in words or []], hits=H, sfx=[], camera={})
    if b["bars"][0] and not own: p["bars"] = [[0, b["bars"][0]], [1e4, b["bars"][0]]]
    return p, notes


def own_clip(b, s, info, asp, t0, t1, d) -> dict:
    """A shot taken out of the reference itself, for changed versions of an edit whose footage is gone."""
    a, z = s["clear"]; sp = 1.
    if t0 != s["start"]: d1 = z - a; sp = 1. if d1 >= d else max(.25, d1 / d); t0 = a
    c = info.get("crop") or [0, 0, 0, 0]; A = b.get("area") or [0, 0, 1, 1]; full = b["height"] / A[3]; ch = full * (1 - c[1] - c[3]); k = ch / b["height"]; W = b["width"] / A[2]; x = (c[0] - A[0]) * W / b["height"]; y = (c[1] - A[1]) * full / b["height"]; ra = b["width"] / b["height"]; g = max(1., asp / ra); m = framing([[0., k * g, 0., x * g + (asp - ra * g) / 2, y * g + (1 - g) / 2]], asp, _aspect(info)); return dict(src=info["path"], allow_cuts=True, repeat_ok=True, speed=round(sp, 4), **{"in": round(max(0, t0), 4)}, **m)


def _together(C, by):
    """A cut that only the reader saw: two clips that run on in the same source are one."""
    out = []
    for c in C:
        p = out[-1] if out else None
        if p and p.get("src") and p.get("src") == c.get("src") and by[c["src"]]["kind"] == "video" and not c.get("cut") and not any(isinstance(x.get("speed"), list) or x.get("reverse") or len((x.get("move") or {}).get("keys") or []) != 1 for x in (p, c)):
            k0, k1 = p["move"]["keys"][0], c["move"]["keys"][0]; v = p.get("speed", 1); l0, l1 = p.get("look") or {}, c.get("look") or {}; same = (not l0 and not l1) or (l0 and l1 and np.abs(np.array(l0["curve"]) - np.array(l1["curve"])).mean() < .03)
            if abs(v - c.get("speed", 1)) < .04 and abs(p["in"] + v * (p["end"] - p["start"]) - c["in"]) < .06 and max(abs(x - y) for x, y in zip(k0[1:4], k1[1:4])) < .01 and same: p["end"] = c["end"]; continue
        out.append(c)
    return out


# ---------------------------------------------------------------- wishes
MOODS = dict(sadder=dict(colour=-.45, warmth=-.35, light=-.25, energy=-.7), happier=dict(colour=.35, warmth=.35, light=.35, energy=.3), brighter=dict(light=.6), darker=dict(light=-.6), calmer=dict(energy=-.6), wilder=dict(energy=.7), warmer=dict(warmth=.6), colder=dict(warmth=-.6), softer=dict(energy=-.3, contrast=-.5), harder=dict(energy=.4, contrast=.5), colourful=dict(colour=.6), monochrome=dict(colour=-1), dreamier=dict(energy=-.4, contrast=-.4, light=.2, glow=.6))


def feelings(w) -> dict:
    """"sadder, much darker" or numbers from -1 to 1, as one set of numbers."""
    if not w: return {}
    out: dict = {}
    if isinstance(w, str):
        for x in w.lower().replace(" and ", ",").split(","):
            q = x.split(); k = 1.5 if "much" in q or "very" in q else .5 if "slightly" in q or "bit" in q or "little" in q else 1.; n = next((m for m in q if m in MOODS), None)
            if q and not n: raise ValueError(f"unknown feeling '{x.strip()}'. Use {', '.join(MOODS)}, or numbers from -1 to 1 for light, colour, warmth, contrast, energy and glow")
            for a, v in MOODS.get(n, {}).items(): out[a] = out.get(a, 0) + k * v
    else:
        if bad := set(w) - {"light", "colour", "warmth", "contrast", "energy", "glow"}: raise ValueError(f"unknown feeling {sorted(bad)}. Use light, colour, warmth, contrast, energy or glow")
        out = {k: float(v) for k, v in w.items()}
    return {k: float(np.clip(v, -1, 1)) for k, v in out.items()}


def wish(plan: dict, w, song=None) -> dict:
    """The same edit with another feeling. Structure stays; only `energy` softens or sharpens cuts, accents and movement."""
    w = feelings(w); p = copy.deepcopy(plan); g = lambda k: w.get(k, 0.); e = g("energy")
    if not w: return p
    base = p.get("look"); base = {"preset": base} if isinstance(base, str) else dict(base or {})
    if g("glow"): base["bloom"] = round(float(base.get("bloom", .1)) + .7 * max(0, g("glow")), 3); base["halation"] = round(float(base.get("halation", 0)) + .3 * max(0, g("glow")), 3)
    x = np.linspace(0, 1, 8)[:, None]
    def bend(K):
        K = np.array(K, float); Y = K @ np.array([.299, .587, .114]); K = np.clip(K, 0, 1) ** (2 ** (-.75 * g("light"))); K = np.clip(.42 + (K - .42) * (1 + .4 * g("contrast")), 0, 1); m = (4 * x * (1 - x)) * .5 + .5 * x; K = K + g("warmth") * .11 * m * np.array([1., .12, -1.]); Y = K @ np.array([.299, .587, .114]); s = 1 + (g("colour") if g("colour") < 0 else 0); return np.round(np.clip(Y[:, None] + s * (K - Y[:, None]), 0, 1), 4).tolist()
    for c in p["clips"]:
        if not c.get("src"): continue
        l = c.get("look"); l = {"preset": l} if isinstance(l, str) else dict(l or {}); l["curve"] = bend(l.get("curve") or np.repeat(x, 3, 1)); l["sat"] = round(max(0., float(l.get("sat", base.get("sat", 1))) * (1 + (.6 * g("colour") if g("colour") > 0 else g("colour")))), 3); c["look"] = l
        k = (c.get("cut") or {}).get("type", "cut")
        if e < -.2:
            if k in ("flash", "negative", "glitch", "shake", "whip", "push", "pull", "spin", "roll", "drop"): c["cut"] = dict(type="dissolve", dur=round(max(.35, c["cut"].get("dur", .3)), 3))
            sp = c.get("speed", 1); q = 1 + .35 * e; c["speed"] = [[u, round(v * q, 3)] for u, v in sp] if isinstance(sp, list) else round(sp * q, 4)
    if e < -.2:
        p["hits"] = [h for h in p["hits"] if h["type"] in ("black", "dim")]; C = p["clips"]; keep = []       # hectic runs become fewer, longer shots
        for c in C:
            q = keep[-1] if keep else None
            if q and q.get("src") and c.get("src") and max(q["end"] - q["start"], c["end"] - c["start"]) < .55 * -e and c["end"] - q["start"] < 1.6: q["end"] = c["end"]; continue
            keep.append(c)
        p["clips"] = keep
    if e > .2:
        for h in p["hits"]: h["amount"] = round(h.get("amount", 1) * (1 + .4 * e), 2)
        T = {round(h["t"], 1) for h in p["hits"]}; last = -9.
        for i, c in enumerate(p["clips"][1:]):
            if c["start"] - last > .9 / e and round(c["start"], 1) not in T: p["hits"].append(dict(t=c["start"], type="punch" if i % 2 else "shake", amount=round(.5 * e, 2), dur=.3)); last = c["start"]
    p["look"] = base; return p
