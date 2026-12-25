"""Sounds of the footage itself in the edit: a line before the drop, a blow that lands on the beat, wind under a quiet opening.

`choose` picks the lines while the shots are being chosen, so the person speaking can be on screen. `speak` gives them their
exact place and their words. `lay` places everything else once every cut has its final place, so sound and picture stay
together to the frame. The rule for all of it: a sound must be recognised, seen, and wanted by the music there. Otherwise none.
"""
from __future__ import annotations
import math, re
import numpy as np
from . import engine, hear

LEVEL = dict(voice=dict(gain=1., duck=.26, echo=.22), hit=dict(gain=.6, duck=.8), air=dict(gain=.24, duck=1.))
WISH = dict(off=0., fit=.5, more=1.)


def amounts(v, R, drive) -> dict:
    """What an edit may use: number of spoken lines, how freely blows are heard, share of quiet shots that are. All of it only where it fits."""
    if v is None: return dict(lines=int(R.random() < .6), hits=R.choice([0., .5, .5, .5]), air=R.choice([0., 0., .5]))
    if isinstance(v, dict):
        bad = set(v) - {"lines", "hits", "air"}
        if bad: raise ValueError(f"unknown setting in `natural`: {sorted(bad)}. Use lines (how many), hits 0-1 and air 0-1")
        return dict(lines=int(v.get("lines", 0)), hits=float(v.get("hits", 0)), air=float(v.get("air", 0)))
    if isinstance(v, str):
        if v not in WISH: raise ValueError(f"`natural` is {', '.join(WISH)}, a number from 0 to 1, or lines, hits and air")
        v = WISH[v]
    v = min(1., max(0., float(v))); return dict(lines=0 if v < .2 else 1 if v < .75 else 3, hits=v, air=v * .8)


def stems(text) -> set:
    """The words of a text that carry meaning, cut short so that "burning" meets "burn"."""
    return {w[:5] for w in re.findall(r"[^\W\d_]{4,}", str(text).lower())} - {"this", "that", "with", "from", "have", "your", "what", "they", "them", "then", "when", "will", "were", "been", "into", "just", "about", "there", "their", "would", "could", "where", "which"}


def choose(sl, pool, n, drops, sung, a, rnd, about="") -> dict:
    """Lines for quiet places, as {slot number: (line, shot, seen)}. The best place for a line ends just before the drop. `about`: what the edit is about."""
    if n < 1: return {}
    A = stems(about); L = sorted(((hear.good(l) + .5 * bool(A & stems(l.get("text", ""))), l, s) for s in pool for l in s.get("lines") or []), key=lambda q: -q[0]); L = [q for q in L if q[0] > .1][:40]; out = {}; busy = []; taste = {l["id"]: rnd.random() for _, l, _ in L}      # every edit has its own ear among the good ones
    if not L: return {}
    ends = [g["t0"] for g in sl if g["hot"]]; B = []
    for gi, g in enumerate(sl):
        if g["hot"] or g.get("same") or g["t0"] - a < .3: continue
        stop = min([e for e in ends if e > g["t0"]], default=sl[-1]["t1"] - 1.); near = min((d for d in drops if d > g["t0"]), default=None)
        for q, l, s in L:
            d = l["b"] - l["a"]; t0 = g["t0"] + .18; t1 = t0 + d
            if t1 > stop - .04 or any(x < t1 and y > t0 for x, y in sung): continue      # two voices at once are none
            w = g["t1"] - g["t0"]; left = s["end"] - max(s["start"], l["a"] - .18); seen = left > min(w, d) - .05 and l["a"] >= s["start"] - .02
            sc = 1.4 * q + (1.1 * math.exp(-(near - t1) / 1.1) if near else 0) + (.7 * min(1., w / d) + .7 * min(1., s.get("face", 0) / .25) if seen else 0) + taste[l["id"]] * .8; B.append((sc, gi, l, s, seen, t0, t1))
    for sc, gi, l, s, seen, t0, t1 in sorted(B, key=lambda q: -q[0]):
        if len(out) >= n or sc < .7: break
        if gi in out or any(x < t1 + 2 and y > t0 - 2 for x, y in busy) or any(l["id"] == o[0]["id"] for o in out.values()): continue
        out[gi] = (l, s, seen); busy.append((t0, t1))
    return out


def speak(p: dict, infos: dict, style=None) -> list[tuple]:
    """Give every chosen line its exact time, and show its words as they are spoken when they are known. Returns when somebody speaks."""
    end = max(c["end"] for c in p["clips"]); said = []; T = p.setdefault("text", [])
    for c in p["clips"]:
        l = c.get("_line")
        if not l: continue
        k = engine.Clip(c, infos[c["src"]], 1.78) if c.get("src") == l["src"] and c["src"] in infos else None; t = l.get("t") or c["start"] + .18
        if k and not l.get("t") and k.src_t(k.t0) - .4 < l["a"] < k.src_t(k.t1): t = _when(k, l["a"])                                   # the lips decide
        l["t"] = round(t, 3); d = min(l["b"] - l["a"], end - t - .1); a, b = t - .1, t + d + .1; said.append((a, b))
        if l.get("text") and style is not None and not any(u.get("_said") is None and "_stage" not in u and u["start"] < b and u["end"] > a for u in T):
            from . import lettering
            T += lettering.speech(l, t, min(b + .25, end), style, p["size"])
    return said


def lay(p: dict, infos: dict, root, want: dict, rnd, song=None) -> list[str]:
    """Put the sounds in place. `infos`: every file by its path. `song`: with it, a blow is heard only on the beat or where the music leaves room."""
    C = [c for c in p["clips"]]; voices = [c for c in C if c.get("_line")]; F = {s: infos[s] for s in {c["src"] for c in C if c.get("src")} | {c["_line"]["src"] for c in voices} if s in infos and infos[s]["kind"] == "video"}; notes = []
    if not F or not (voices or want["hits"] or want["air"]):
        for c in voices: c.pop("_line")
        return notes
    H = {s: hear.study(i, root) for s, i in F.items()}; end = max(c["end"] for c in C); S = p.setdefault("sfx", []); said = []
    new = lambda kind, src, t, a, d, **k: S.append(dict(type="source", **{"as": kind}, src=src, t=round(max(0, t), 3), **{"in": round(max(0, a - min(0, t)), 3)}, dur=round(d, 3), **{**LEVEL[kind], **k}))
    if any("t" not in c["_line"] for c in voices): speak(p, infos)
    for c in voices:
        l = c.pop("_line"); t = l["t"]; d = min(l["b"] - l["a"], end - t - .1); quick = any(abs(t + d - x) < .9 for x in p.get("_drops", [])); new("voice", l["src"], t, l["a"], d, **({} if quick else {"echo": .12}), **({"says": l["text"]} if l.get("text") else {})); said.append((t - .1, t + d + .1)); notes.append(f"a line from the footage is heard at {t:.1f}s" + (f": {l['text']}" if l.get("text") else ""))
    free = lambda t, d: not any(x < t + d and y > t for x, y in said)
    # blows that can be seen
    a0 = float((p.get("song") or {}).get("start", 0)); beats = np.array([b - a0 for b in (song or {}).get("beats") or []]); beats = np.sort(np.r_[beats, (beats[1:] + beats[:-1]) / 2]) if len(beats) > 1 else beats; cv = (song or {}).get("curves"); B = []
    def room(t):                                                    # how much the music leaves for it, 0 to 1
        if not cv: return 1.
        i = int((t + a0) * cv["rate"]); L = cv["level"]; return 1 - float(np.mean(L[max(0, i - 2):i + 6] or [0]))
    for c in C:
        if not c.get("src") or not H.get(c["src"]) or float(c.get("sound") or 0) or c.get("reverse"): continue
        k = engine.Clip(c, infos[c["src"]], 1.78); x0, x1 = k.src_t(k.t0), k.src_t(k.t1)
        for x, q, d, name in H[c["src"]]["hits"]:
            if not x0 + .02 < x < x1: continue
            t = _when(k, x)
            if not c["start"] + .05 <= t <= c["end"] - .14: continue      # it must be seen to happen, and seen to have happened
            on = float(np.abs(beats - t).min()) < .075 if len(beats) else not song; quiet = room(t)
            if on or quiet > .55: B.append((q + .3 * on + .3 * quiet + .3 * any(abs(t - x) < .12 for x in p.get("_drops", [])) + .06 * rnd.random(), t, x, d, name, q, c))
    top = math.ceil(want["hits"] * end / 7.) if want["hits"] else 0; at = []; least = .98 - .22 * want["hits"]
    for sc, t, x, d, name, q, c in sorted(B, key=lambda b: -b[0]):
        if len(at) >= top or sc < least: break
        if any(abs(t - u) < 1.6 - .8 * want["hits"] for u, _ in at) or not free(t, .2): continue
        at.append((t, name)); new("hit", c["src"], t - .03, x - .03, min(d + .35, 1.9, end - t), gain=round(.42 + .4 * min(1, q), 2), what=name)
    if at: notes.append("heard where it is seen: " + ", ".join(f"{n} at {t:.1f}s" for t, n in sorted(at)))
    # the place itself, where the song leaves room
    n = 0
    for c in C:
        i = infos.get(c.get("src")); d = c["end"] - c["start"]
        if n >= 2 or not i or not H.get(c["src"]) or d < 1.5 or not c.get("_quiet") or rnd.random() > want["air"] or float(c.get("sound") or 0) or not free(c["start"], d) or room(c["start"] + d / 2) < .5: continue
        k = engine.Clip(c, i, 1.78); a = float(k.src_t(k.t0)); A = {t: v for t, v in H[c["src"]]["air"]}; g = [A[t] for t in range(int(a), int(a + d) + 1) if t in A]
        if len(g) < .7 * (int(a + d) - int(a) + 1) or max(g) - min(g) > 14 or np.median(g) < H[c["src"]].get("loud", -20) - 26: continue      # hiss is no place
        new("air", c["src"], c["start"] - .2, a - .2, d + .4, fade_in=.35, fade_out=.35); n += 1
    if n: notes.append(f"{n} quiet shots keep the sound of their place")
    S.sort(key=lambda e: e["t"]); return notes


def _when(k, x):
    """The moment in the edit when a clip shows this source second."""
    T = np.linspace(k.t0, k.t1, 240); return float(np.interp(x, [k.src_t(t) for t in T], T))


def clean(p):
    p.pop("_drops", None); p.pop("_type", None)
    for c in p["clips"]: c.pop("_line", None); c.pop("_quiet", None); c.pop("_star", None); c.pop("_own", None)
    for t in p.get("text", []): [t.pop(k) for k in [k for k in t if k.startswith("_")]]
