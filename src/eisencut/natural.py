"""Sounds of the footage itself in the edit: a line before the drop, the blade that is heard when it lands, wind under a quiet opening.

`choose` picks the line while the shots are being chosen, so the person speaking can be on screen. `lay` places everything
once every cut has its final place, so sound and picture stay together to the frame.
"""
from __future__ import annotations
import math
import numpy as np
from . import engine, hear, media

LEVEL = dict(voice=dict(gain=1., duck=.26, echo=.22), hit=dict(gain=.6, duck=.8), air=dict(gain=.24, duck=1.))


def amounts(v, R, drive) -> dict:
    """What an edit uses: number of lines, share of sharp sounds, share of quiet shots that are heard."""
    if v is None: return dict(lines=int(R.random() < .7), hits=R.choice([0, .35, .6, .9]), air=R.choice([0, .5, 1.]))
    if isinstance(v, dict):
        bad = set(v) - {"lines", "hits", "air"}
        if bad: raise ValueError(f"unknown setting in `natural`: {sorted(bad)}. Use lines (how many), hits 0-1 and air 0-1")
        return dict(lines=int(v.get("lines", 0)), hits=float(v.get("hits", 0)), air=float(v.get("air", 0)))
    v = min(1., max(0., float(v))); return dict(lines=0 if v < .2 else 1 if v < .75 else 2, hits=v, air=v)


def choose(sl, pool, n, drops, sung, a, rnd) -> dict:
    """Lines for quiet places, as {slot number: (line, shot, seen)}. The best place for a line ends just before the drop."""
    if n < 1: return {}
    L = sorted(((hear.good(l), l, s) for s in pool for l in s.get("lines") or []), key=lambda q: -q[0]); L = [q for q in L if q[0] > 0][:40]; out = {}; busy = []
    if not L: return {}
    ends = [g["t0"] for g in sl if g["hot"]]; B = []
    for gi, g in enumerate(sl):
        if g["hot"] or g.get("same") or g["t0"] - a < .3: continue
        stop = min([e for e in ends if e > g["t0"]], default=sl[-1]["t1"] - 1.); near = min((d for d in drops if d > g["t0"]), default=None)
        for q, l, s in L:
            d = l["b"] - l["a"]; t0 = g["t0"] + .18; t1 = t0 + d
            if t1 > stop - .04: continue
            w = g["t1"] - g["t0"]; left = s["end"] - max(s["start"], l["a"] - .18); seen = left > min(w, d) - .05 and l["a"] >= s["start"] - .02
            sc = 1.4 * q + (1.1 * math.exp(-(near - t1) / 1.1) if near else 0) + (.7 * min(1., w / d) + .7 * min(1., s.get("face", 0) / .25) if seen else 0) - 2.5 * any(x < t1 and y > t0 for x, y in sung) + rnd.random() * .45; B.append((sc, gi, l, s, seen, t0, t1))
    for sc, gi, l, s, seen, t0, t1 in sorted(B, key=lambda q: -q[0]):
        if len(out) >= n or sc < .5: break
        if gi in out or any(x < t1 + 2 and y > t0 - 2 for x, y in busy) or any(l["id"] == o[0]["id"] for o in out.values()): continue
        out[gi] = (l, s, seen); busy.append((t0, t1))
    return out


def lay(p: dict, infos: dict, root, want: dict, rnd) -> list[str]:
    """Put the sounds in place. `infos`: every file by its path."""
    C = [c for c in p["clips"]]; voices = [c for c in C if c.get("_line")]; F = {s: infos[s] for s in {c["src"] for c in C if c.get("src")} | {c["_line"]["src"] for c in voices} if s in infos and infos[s]["kind"] == "video"}; notes = []
    if not F or not (voices or want["hits"] or want["air"]):
        for c in voices: c.pop("_line")
        return notes
    H = {s: hear.study(i, root) for s, i in F.items()}; end = max(c["end"] for c in C); S = p.setdefault("sfx", []); said = []
    new = lambda kind, src, t, a, d, **k: S.append(dict(type="source", **{"as": kind}, src=src, t=round(max(0, t), 3), **{"in": round(max(0, a - min(0, t)), 3)}, dur=round(d, 3), **{**LEVEL[kind], **k}))
    for c in voices:
        l = c.pop("_line"); k = engine.Clip(c, infos[c["src"]], 1.78) if c.get("src") == l["src"] else None; t = l.get("t") or c["start"] + .18
        if k and not l.get("t") and k.src_t(k.t0) - .4 < l["a"] < k.src_t(k.t1): t = _when(k, l["a"])                                   # the lips decide
        d = min(l["b"] - l["a"], end - t - .1); quick = any(abs(t + d - x) < .9 for x in p.get("_drops", [])); new("voice", l["src"], t, l["a"], d, **({} if quick else {"echo": .12}), **({"says": l["text"]} if l.get("text") else {})); said.append((t - .1, t + d + .1)); notes.append(f"a line from the footage is heard at {t:.1f}s")
    free = lambda t, d: not any(x < t + d and y > t for x, y in said)
    # blows that can be seen
    B = []
    for c in C:
        if not c.get("src") or not H.get(c["src"]) or float(c.get("sound") or 0) or c.get("reverse"): continue
        k = engine.Clip(c, infos[c["src"]], 1.78); x0, x1 = k.src_t(k.t0), k.src_t(k.t1)
        for x, q, d in H[c["src"]]["hits"]:
            if q > .42 and x0 + .02 < x < x1 - .05: t = _when(k, x); B.append((q + .12 * rnd.random(), t, x, d, c))
    top = round(want["hits"] * end / 2.1); at = []
    for q, t, x, d, c in sorted(B, key=lambda b: -b[0]):
        if len(at) >= top: break
        if any(abs(t - u) < .55 for u in at) or not free(t, .2): continue
        at.append(t); new("hit", c["src"], t - .03, x - .03, min(d + .25, 1.5, end - t), gain=round(.38 + .34 * min(1, q), 2))
    if at: notes.append(f"{len(at)} sounds from the footage are heard where they are seen")
    # the place itself, where the song leaves room
    n = 0
    for c in C:
        i = infos.get(c.get("src")); d = c["end"] - c["start"]
        if not i or not H.get(c["src"]) or d < .9 or not c.get("_quiet") or rnd.random() > want["air"] or float(c.get("sound") or 0) or not free(c["start"], d): continue
        k = engine.Clip(c, i, 1.78); a = float(k.src_t(k.t0)); A = {t: v for t, v in H[c["src"]]["air"]}; g = [A[t] for t in range(int(a), int(a + d) + 1) if t in A]
        if len(g) < .7 * (int(a + d) - int(a) + 1) or max(g) - min(g) > 14: continue
        new("air", c["src"], c["start"] - .2, a - .2, d + .4, fade_in=.35, fade_out=.35); n += 1
    if n: notes.append(f"{n} quiet shots keep the sound of their place")
    S.sort(key=lambda e: e["t"]); return notes


def _when(k, x):
    """The moment in the edit when a clip shows this source second."""
    T = np.linspace(k.t0, k.t1, 240); return float(np.interp(x, [k.src_t(t) for t in T], T))


def clean(p):
    p.pop("_drops", None)
    for c in p["clips"]: c.pop("_line", None); c.pop("_quiet", None); c.pop("_star", None); c.pop("_own", None)
