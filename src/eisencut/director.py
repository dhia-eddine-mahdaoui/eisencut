"""From an idea to a cut. A *treatment* (acts, moments, words) is compiled onto the music with designed phrases of cuts.

Whoever directs supplies meaning: which moments, in which order, which words. This file supplies craft: where the
cuts fall, how one shot becomes the next, where it breathes. With no treatment it writes its own.
"""
from __future__ import annotations
import math, random
import numpy as np
from . import lettering, natural
from .invent import invent, tell

# A phrase fills one bar (4 units) or two (8). Each slot: (units, how we get in, options).
#   ramp: race in, slow on the peak   same: stay on the previous shot, closer   panes: split screen of n shots
#   flat: the figure alone on a flat colour. Fast phrases are invented per edit in invent.py.
SLOW = {"one": [(4, None, {})], "two": [(2, None, {}), (2, "cut", {})], "wide": [(8, None, {})], "answer": [(4, None, {}), (2, "cut", {}), (2, "cut", {})]}
HOT = ("drop", "peak")

def window(song: dict, length: float | None, lead: float = 0, words=()) -> tuple[float, float]:
    """The best stretch of the song: quiet, then rising, with the strongest drop a bit before the middle. With `words`, the one where they are sung comes first."""
    D = song["duration"]; bars = song["bars"] or [0]
    if not length or length >= D - 1:
        return 0.0, D
    r = song["curves"]["rate"]; L = np.array(song["curves"]["level"]); lv = lambda a, b: float(L[int(max(0, a) * r):max(int(max(0, a) * r) + 1, int(b * r))].mean()) if b > a else 0
    best = (-9, 0)
    for a in [b for b in bars if b + length <= D + .5] or [0]:
        s = .4 * lv(a, a + length)
        for d in song["drops"]:
            x = (d["t"] - a) / length
            if 0 < x < 1 and d["t"] - a >= lead:
                s += d["strength"] * math.exp(-((x - .4) / .16) ** 2)
        s += .5 * max(0, lv(a + .55 * length, a + .9 * length) - lv(a, a + .2 * length))
        s += .15 * any(abs(q["start"] - a) < .3 for q in song["sections"])
        if words: s += 4 * min(1., sum(min(w["end"], a + length) - max(w["start"], a) for w in words if w["end"] > a and w["start"] < a + length) / (.4 * length))
        if s > best[0]:
            best = (s, a)
    a = best[1]; e = min(bars, key=lambda b: abs(b - a - length)); return float(a), float(min(D, max(e, a + length * .7)))


# ---------------------------------------------------------------- time

def _acts(tr, song, a, b, lead=0.):
    """Give every act its stretch of the song. The act marked on='drop' starts exactly on the drop."""
    acts = [dict(x) for x in tr.get("acts") or []]; S = song["sections"]; bars = np.array([t for t in song["bars"] if a <= t <= b] or [a]); drops = [d["t"] for d in song["drops"] if a + .5 < d["t"] < b - 1]
    if not acts:                                                    # follow the song's own sections
        for s in S:
            x, y = max(a, s["start"]), min(b, s["end"])
            if y - x < .4: continue
            if acts and y - x < 1.6: acts[-1]["t1"] = y; continue
            acts.append(dict(name=s["label"], t0=x, t1=y))
        acts[0]["t0"] = a; acts[-1]["t1"] = b
        for p, q in zip(acts, acts[1:]): q["t0"] = p["t1"]
        return acts, drops, None
    k = next((i for i, x in enumerate(acts) if x.get("on") == "drop"), None); ok = [d for d in song["drops"] if d["t"] in drops and d["t"] - a >= lead * .8]; dt = max(ok, key=lambda d: d["strength"])["t"] if ok else None; made = None; bl = float(np.median(np.diff(song["bars"]))) if len(song["bars"]) > 1 else 2.
    if k is not None and dt is None:                                # no measured drop: use the strongest rise in the window
        x0, x1 = a + max(lead, .2 * (b - a)), a + .62 * (b - a); ups = [s["start"] for p, s in zip(S, S[1:]) if x0 <= s["start"] <= x1 and s["energy"] > p["energy"] + .03]
        dt = ups[0] if ups else float(bars[np.argmin(np.abs(bars - max(a + .38 * (b - a), x0)))]); made = dt; drops = [d for d in drops if d - a >= lead or not k]     # the song has no drop here, so one is made by silence
    edges = np.array([s["start"] for s in S if a < s["start"] < b] or [-99.])

    def spread(L, x, y):
        w = np.array([float(q.get("bars") or max(1.5, len(q.get("shots") or []) or (8 if q.get("on") == "drop" else 3)) * (1.7 if q.get("pace") == "slow" else .8 if q.get("pace") == "fast" else 1)) for q in L]); c = x + (y - x) * np.r_[0, np.cumsum(w) / w.sum()]; bar = float(np.median(np.diff(song["bars"]))) if len(song["bars"]) > 1 else 2.
        for i in range(1, len(c) - 1):
            e = edges[np.argmin(np.abs(edges - c[i]))]; c[i] = e if abs(e - c[i]) < bar * 1.1 else bars[np.argmin(np.abs(bars - c[i]))]
        c = np.maximum.accumulate(c)
        for q, u, v in zip(L, c, c[1:]): q["t0"], q["t1"] = float(u), float(v)
    if k is None: spread(acts, a, b)
    elif k == 0: spread(acts, a, b)
    else: spread(acts[:k], a, dt); spread(acts[k:], dt, b)
    acts = [q for q in acts if q["t1"] - q["t0"] > .3]; return acts, sorted({*drops, *([dt] if k else [])}), made if k else None


def _drift(rnd, d):
    """A slow curved path instead of a straight push."""
    a = rnd.uniform(.012, .03); s = rnd.choice([-1, 1]); u = rnd.choice([-1, 1]); z = rnd.uniform(.05, .12) * min(1.6, .6 + d / 3); return dict(keys=[[0, round(-a * s, 3), round(a * .6 * u, 3), 1.05, round(-.5 * s, 2)], [.5, round(a * .2 * s, 3), round(-a * .5 * u, 3), round(1.05 + z * .45, 3), 0], [1, round(a * s, 3), round(a * .3 * u, 3), round(1.05 + z, 3), round(.6 * s, 2)]])


def _shape(song, acts, a, b, st, rnd):
    """Quiet islands for a song that never lets go. An edit that is loud all the time has no loud moment."""
    if any(x.get("pace") or x.get("rhythm") for x in acts) or st["drive"] < .32 or b - a < 9: return []
    S = [(max(a, s["start"]), min(b, s["end"]), s) for s in song["sections"] if s["end"] > a and s["start"] < b]; loud = sum(y - x for x, y, s in S if s["label"] in HOT or s["energy"] > .62)
    if loud < .86 * (b - a): return []
    bars = np.array([t for t in song["bars"] if a - .1 <= t <= b]); L = []
    if len(bars) < 6: return []
    for u, v in rnd.choice([[(0, .13), (.52, .64)], [(0, .2), (.66, .74)], [(.38, .52)], [(0, .1), (.4, .48), (.9, 1)], [(.26, .34), (.62, .74)]]):
        x = float(bars[np.argmin(np.abs(bars - a - u * (b - a)))]) if u else a; y = b if v >= 1 else float(bars[np.argmin(np.abs(bars - a - v * (b - a)))])
        if y - x > 1.2: L.append((x, y))
    return L


def _ration(sl, song, st, rnd):
    """Keep the transitions that mean something. On short shots most cuts are plain, so the others are felt."""
    HT = np.array([h["t"] for h in song["hits"]] or [-99.]); HS = np.array([h["s"] for h in song["hits"]] or [0.]); I = [i for i in range(1, len(sl)) if sl[i]["cut"] not in (None, "cut") and min(sl[i]["t1"] - sl[i]["t0"], sl[i - 1]["t1"] - sl[i - 1]["t0"]) < 1.4 and sl[i].get("phrase") != "own rhythm"]; room = lambda i: min(sl[i]["t1"] - sl[i]["t0"], sl[i - 1]["t1"] - sl[i - 1]["t0"])
    n = round(st["mix"] * sum(1 for g in sl if g["t1"] - g["t0"] < 1.4)); kept = {i for i in range(len(sl)) if sl[i]["cut"] not in (None, "cut") and i not in I}; W = {i: 1.1 * HS[np.abs(HT - sl[i]["t0"]) < .07].max(initial=0) + .8 * any(abs(sl[i]["t0"] - s["start"]) < .1 for s in song["sections"]) + .9 * min(1, room(i)) + .7 * sl[i]["first"] + .6 * rnd.random() for i in I}
    for _ in range(max(0, n)):
        L = [i for i in I if i not in kept and room(i) > .25]
        if not L: break
        kept.add(max(L, key=lambda i: W[i] - .8 * ((i - 1 in kept) + (i + 1 in kept)) - .25 * sum(sl[j]["cut"] == sl[i]["cut"] for j in kept)))
    for i in I:
        if i not in kept: sl[i]["cut"] = "cut"


def _thin(sl, P, song, drops, asked):
    """Ten shots cannot carry fifty cuts. With little footage, let go of the cuts the music needs least, so every return to a shot stays a choice."""
    cap = 1.5 * sum(1 + min(2.5, s["d"] / 5) if s["kind"] == "video" else 1.4 for s in P); n = lambda: sum(not g.get("same") for g in sl)
    if asked or n() <= cap: return
    HT = np.array([h["t"] for h in song["hits"]] or [-99.]); HS = np.array([h["s"] for h in song["hits"]] or [0.])
    def worth(i):                                                   # of the cut between slot i-1 and i
        p, q = sl[i - 1], sl[i]; t = q["t0"]
        if p["act"] != q["act"] or any(abs(t - d) < .1 for d in drops): return 99.
        return float(HS[np.abs(HT - t) < .07].max(initial=0)) + .5 * q["energy"] + (.6 if q["label"] != p["label"] else 0) - .16 * (q["t1"] - p["t0"] < 1) + .25 * (q["t1"] - p["t0"])
    while n() > cap and len(sl) > 3:
        i = min(range(1, len(sl)), key=worth)
        if worth(i) >= 99: break
        q = sl.pop(i); sl[i - 1]["t1"] = q["t1"]; sl[i - 1]["ramp"] = sl[i - 1].get("ramp") or q.get("ramp")


def _slots(song, acts, a, b, st, rnd, supply, drops=(), lulls=()):
    B = np.array(song["beats"] or [0.]); per = 60 / song["bpm"]; half = np.sort(np.r_[B, (B[1:] + B[:-1]) / 2]) if len(B) > 1 else B
    H = [(h["t"], h["s"]) for h in song["hits"] if h["s"] > .25]; HT = np.array([h[0] for h in H] or [-99.]); HS = np.array([h[1] for h in H] or [0.]); bars = [t for t in song["bars"]] or [a]
    def snap(t):
        i = np.argmin(np.abs(HT - t)); j = np.argmin(np.abs(half - t))
        return float(HT[i]) if abs(HT[i] - t) < .05 else float(half[j]) if abs(half[j] - t) < .13 else t
    sec = lambda t: next((s for s in song["sections"] if s["start"] - .06 <= t < s["end"] - .06), song["sections"][-1]); out = []; recent = []
    for ai, A in enumerate(acts):
        x, y = A["t0"], A["t1"]; g = [x] + [t for t in bars if x + .35 * per < t < y - .5 * per] + [y]; k = 0; n0 = len(out); left = supply[ai]
        while k < len(g) - 1:
            p, q = g[k], g[k + 1]; s = sec(p + .02); lab = s["label"]; pace = A.get("pace"); en = s["energy"]; rest = any(u - .05 <= p < v - .05 for u, v in lulls); lab, en, pace = ("verse", .4, "slow") if rest else (lab, en, pace); calm = st["drive"] < .32; hot = (lab in HOT or lab != "build" and en > .62) and not calm if pace is None else pace == "fast"; nb = 1; full = q - p > per * 1.4; beats = max(1, min(4, round((q - p) / per))) if q - p < 4.6 * per else 4; unit = (q - p) / beats; land = any(abs(p - d) < .1 for d in drops)
            if A.get("rhythm"):                                      # the director's own pattern, in beats, repeated
                ph = _rhythm(A, x, p, q, per, st); name = "own rhythm"; unit = per / 1.0
            elif lab == "build" and pace is None and not calm:
                rem = s["end"] - p; bar = max(per, q - p); ph = [(4, None, {})] if rem > 4.5 * bar else [(2, "cut", {}), (2, st["build"][0], {})] if rem > 2.2 * bar else [(1, "cut", {}), (1, st["build"][0], {}), (1, "cut", {}), (1, st["build"][1], {})] if rem > 1.2 * bar or unit < .3 else [(.5, "cut", {"same": 0 if i % 2 == 0 else 1}) for i in range(8)]; ph = _fit(ph, beats); name = "build"
            elif hot and full:
                W = dict(st["fast"]); want = left / max(1, len(g) - 1 - k) if left else None; best = (-99, next(iter(W)))
                for n, ph in st["phrases"].items():
                    u = np.cumsum([0, *[z[0] for z in ph[:-1]]]); on = p + u * unit; hs = float(np.mean([HS[np.abs(HT - t) < .07].max(initial=0) for t in on])); use = sum(1 for z in ph if not z[2].get("same")) + 2 * any(z[2].get("panes") for z in ph)
                    sc = math.log(W[n] + .01) * .5 + 1.4 * hs + rnd.random() * .9 - 1.6 * recent[-3:].count(n) - .7 * (st["pace"] > 1.3) * (len(ph) - 2) * .5
                    if min(z[0] for z in ph) * unit < .19: sc -= 9
                    if land: sc += 2.5 if ph[0][0] >= 2 and not ph[0][2].get("panes") else -4      # the drop lands on one strong, held image
                    if want: sc -= .55 * abs(use - want)
                    if first_of(out, n0) and (ph[0][0] < 1 or ph[0][2].get("panes")): sc -= 1.5
                    if sc > best[0]: best = (sc, n)
                name = best[1]; ph = _fit(st["phrases"][name], beats)
            else:
                can8 = k + 2 < len(g) and sec(g[k + 1] + .02)["label"] == lab and (g[k + 2] - p) < 7.5; want = left / max(1, len(g) - 1 - k) if left else (.5 if en < .3 or calm and q - p < 2.3 else 1)
                if left == 0 and lab == "verse" and not calm: want = 1.6 if en > .45 else 1
                opt = {"wide": .5, "one": 1., "answer": 1.5, "two": 2.}; opt = {n: v for n, v in opt.items() if (can8 or n not in ("wide", "answer")) and (full or n != "two") and (q - p > 1.3 or n == "wide" or not can8)}
                if supply[ai] and not left: want = .5
                name = min(opt, key=lambda n: abs(opt[n] - want) + .12 * (recent[-1:] == [n])); ph = SLOW[name] if name in ("wide", "answer") else _fit(SLOW[name], beats)
                if name in ("wide", "answer"): nb = 2; q = g[k + 2]; unit = (q - p) / 8
            recent.append(name); u = 0
            for i, (n, cut, o) in enumerate(ph):
                s0 = out[-1]["t1"] if out else a; u += n; e = q if i == len(ph) - 1 else snap(p + u * unit)
                if e - s0 < .16: continue
                if cut is None: cut = st["slow"][(len(out) + ai) % len(st["slow"])]
                out.append(dict(t0=s0, t1=e, cut=cut, act=ai, phrase=name, label=lab, energy=en, hot=hot, first=len(out) == n0, **{k_: v for k_, v in o.items()}))
                if left and not o.get("same"): left = max(0, left - 1)
            k += nb
    if out: out[-1]["t1"] = b
    return out


def _rhythm(A, x, p, q, per, st):
    """The part of an act's own beat pattern that falls between p and q, as slots measured in beats."""
    pat = [float(v) for v in A["rhythm"]]; tot = sum(pat) or 1; out = []; t = x; i = 0
    while t < q - .02 and i < 4000:
        n = pat[i % len(pat)]; e = t + n * per
        if e > p + .02 and t < q - .02: out.append(((min(e, q) - max(t, p)) / per, st["quick"][i % len(st["quick"])] if n >= 1 and i % 2 == 0 else "cut", {"ramp": 1} if n >= 2 else {}))
        t = e; i += 1
    return out or [((q - p) / per, "cut", {})]


def first_of(out, n0): return len(out) == n0


def _fit(ph, beats):
    """Shorten a four-beat phrase for a bar with fewer beats (3/4 time, or a bar cut by a section change)."""
    if beats >= 4: return ph
    out = []; u = 0
    for n, c, o in ph:
        if u >= beats - .01: break
        n = min(n, beats - u); out.append((n, c, o)); u += n
    return out


# ---------------------------------------------------------------- pictures

def pool(infos, tags):
    out = []
    for i in infos:
        for s in i["shots"]:
            g = tags.get(s["id"], {}); d = s["end"] - s["start"]
            if g.get("skip") or (not g and (s["light"] < .045 or s["contrast"] < .08 or (i["kind"] == "video" and d < .4))): continue
            out.append(dict(s, src=i["path"], kind=i["kind"], sa=i["width"] / i["height"], ph=i["height"], d=d, rate=float(g.get("rate", 3)), role=g.get("role"), focus=g.get("focus"), best=g.get("best")))
    return out


def _moments(s, taken):
    """Free moments of a shot, best first, so a reused shot always shows something new."""
    if s["kind"] != "video": return [0.]
    pk = s["best"] if s["best"] is not None else s["start"] + s["peak"]; c = [pk] + [s["start"] + s["d"] * f for f in (.25, .5, .75, .1, .9)]; T = taken.get(s["id"], [])
    return sorted(c, key=lambda t: (0 if not T else -min(3., min(abs(t - x) for x in T)) if min(abs(t - x) for x in T) > .5 else 9, abs(t - pk)))


def compile(tr: dict, song: dict, infos: list[dict], tags=None, size=(1920, 1080), fps=None, seed=7, stage=None) -> dict:
    """Treatment -> plan. See guide.md for the treatment language. `stage` judges how well a title could stand behind the figure of a shot."""
    rnd = random.Random(seed); tags = tags or {}; P = pool(infos, tags); every = {s["id"]: dict(s, src=i["path"], kind=i["kind"], sa=i["width"] / i["height"], ph=i["height"], d=s["end"] - s["start"], rate=3., role=None, focus=tags.get(s["id"], {}).get("focus"), best=tags.get(s["id"], {}).get("best")) for i in infos for s in i["shots"]}
    if not P: raise ValueError("no usable shots: every shot is too short, too dark or marked skip")
    XA = tr.get("acts") or []; kd = next((i for i, x in enumerate(XA) if x.get("on") == "drop"), 0); ln = lambda x: 1 if isinstance(x.get("lines"), str) else len(x.get("lines") or [])
    lead = sum(max(2.4 * ln(x), 1.1 * len(x.get("shots") or [])) for x in XA[:kd]) + (1.2 if kd else 0); lead = min(lead, .5 * float(tr.get("length") or 1e9)); a, b = window(song, tr.get("length", 30), lead, (tr["words"] if tr.get("words") is not None else song.get("words") or []) if tr.get("lyrics") in (True, "video") else ())
    if tr.get("start") is not None:
        a = min(song["bars"] or [0], key=lambda t: abs(t - float(tr["start"]))); b = min(song["duration"], a + float(tr.get("length") or 30))
    st = invent(song, P, seed, tr.get("style"), a, b, size); style = st["name"]; fps = fps or rate(infos); ty = lettering.system(st, seed, size, tr.get("style"))
    acts, drops, made = _acts(tr, song, a, b, lead); LK = {k: tr.get("look") or v for k, v in st["looks"].items()} if tr.get("look") else st["looks"]; notes = []

    def spec(x):                                                    # a shot the director asked for
        x = {"shot": x} if isinstance(x, str) else dict(x)
        if x.get("shot") in every: s = every[x["shot"]]
        elif x.get("src") or x.get("at") is not None:
            f = [s for s in every.values() if (not x.get("src") or str(x["src"]).replace("\\", "/").split("/")[-1] == s["src"].replace("\\", "/").split("/")[-1])]
            s = next((s for s in f if s["kind"] == "image" or s["start"] <= float(x.get("at", s["start"])) < s["end"]), None)
        else: s = None
        if s is None: raise ValueError(f"the treatment names a shot that does not exist: {x.get('shot') or x}")
        return dict(x, s=s)
    asked = [[spec(x) for x in A.get("shots") or []] for A in acts]; lulls = _shape(song, acts, a, b, st, rnd); drops = sorted({*drops, *(v for u, v in lulls if u > a and v < b - 1)}); sl = _slots(song, acts, a, b, st, rnd, [len(q) for q in asked], drops, lulls); taken = {}; used = {}; clips = []; hits = []; sfx = []; text = []; prev = None; per = 60 / song["bpm"]
    vids = [s for s in P if s["kind"] == "video"]; vac = np.array([s["action"] for s in vids] or [0.]); rank = lambda s: float((vac <= s["action"]).mean()) if s["kind"] == "video" else .5; N = len(sl); warm = {}; ptr = [0] * len(acts); shown = {}; fl = [0]; back = [0] * len(acts); base = LK["hot"]; flip = [1]

    def total(gi):                                                  # a slot plus the closer steps that follow it
        e = gi + 1
        while e < len(sl) and sl[e].get("same"): e += 1
        return sl[e - 1]["t1"] - sl[gi]["t0"]

    def fresh(g, L, avoid):
        """More of the same scene: unused shots near the ones that were asked for."""
        ids = {x["s"]["id"] for q in asked for x in q}; best = (-9, None)
        for s in P:
            if s["id"] in ids or used.get(s["id"]) or s["id"] in avoid or s["kind"] != "video" or s["d"] < .5 or s["contrast"] < .3: continue
            near = min((max(0, x["s"]["start"] - s["end"], s["start"] - x["s"]["end"]) for x in L if x["s"]["src"] == s["src"]), default=99)
            if near > 12: continue
            sc = -.08 * near + .8 * rank(s) * (1 if g["hot"] else -.5) + .6 * s["sharp"] + .5 * min(1., s["contrast"]) - .6 * abs(s["warm"] - np.mean([x["s"]["warm"] for x in L])) - 1.2 * (s["light"] < .06)
            if sc > best[0]: best = (sc, s)
        return best[1]

    # every edit has a taste of its own: a colour, a brightness and a part of the film it leans to
    T0 = {k: float(np.mean([s[k] for s in P])) for k in ("warm", "light", "sat")}; ends_ = {i["path"]: max(1., i["duration"] or 1.) for i in infos}; taste = dict(warm=rnd.uniform(-1.5, 1.5), light=rnd.uniform(-1.6, .4), sat=rnd.uniform(-.6, .8), part=rnd.random(), im={s["id"]: rnd.random() * .5 for s in P})

    def pick(g, gi, avoid=()):
        L = asked[g["act"]]; cast = []
        if L:
            n = len(L); tail = 1                                    # the act's last image stays last, together with words that belong to it
            while tail < n and L[n - tail].get("words") and L[n - tail - 1].get("words"): tail += 1
            i = ptr[g["act"]]; rem = sum(1 for q in sl[gi:] if q["act"] == g["act"] and not q.get("same"))
            if i < n - tail and rem > 0 and not avoid or i < n and rem <= n - i: ptr[g["act"]] = i + 1; return L[i]["s"], L[i]
            f = fresh(g, L, avoid)
            if f: return f, {}
            back[g["act"]] += 1; x = L[(back[g["act"]] - 1) % max(1, n - 1)]; return x["s"], dict({k: v for k, v in x.items() if k in ("look", "focus")}, again=1)
        en = g["energy"]; want = .15 + .85 * en if g["hot"] or g["label"] == "build" else .5 * en; d = total(gi); best = (-99, None); quiet = not g["hot"]; mw = warm.get(g["act"]); isd = any(abs(g["t0"] - x) < .1 for x in drops); lib = P if acts[g["act"]].get("shots") is None else P
        for s in lib:
            if s["id"] in avoid and len(lib) > len(avoid): continue
            if s["kind"] == "video" and s["d"] < max(min(d * .4, .5), d * .95 if gi + 1 < len(sl) and sl[gi + 1].get("same") else 0): continue
            sc = -1.6 * abs(rank(s) - (.92 if isd else want)) + .4 * (s["rate"] - 3) + .35 * s["sharp"] + .3 * min(1., s["contrast"]) - 1.6 * used.get(s["id"], 0) - 1.3 * max(0, .32 - s["contrast"]) / .32
            sc -= .8 * max(0, .12 - s["light"]) / .12; sc += (.75 if size[1] > size[0] else .5) * min(1., s.get("face", 0) / .3)          # people look at people, most of all on a phone
            if g["hot"] and st["natural"]["hits"] and s.get("sounds"): sc += .3 * st["natural"]["hits"] * max(h[1] for h in s["sounds"])          # something that can be heard to happen
            if g.get("star"): f = s.get("face", 0); wide = max(1., s["sa"] * size[1] / size[0]) ** .8; sc += 1.6 * (.03 < f < .42 / wide) - 2.2 * (f > .5 / wide) + .5 * (s["kind"] == "video" and s["d"] > d + .3) - (s["kind"] == "video" and s["d"] < d) - .5 * rank(s) + .4 * min(1, s["light"] / .25)      # someone to stand in front of the title, with room around them
            if gi == N - 1: sc += 1.2 * min(1., s.get("face", 0) / .25) + .4 * min(1., s["contrast"]) - .8 * bool(s.get("empty")) - .8 * (s["kind"] == "video" and s["d"] < d)          # and it is worth holding
            if isd: sc += 1.3 * rank(s) + .8 * min(1., s["contrast"]) + .5 * s["sharp"] - 1.1 * (s["light"] < .10) - (s["d"] < 1.2 and s["kind"] == "video")
            if mw is not None: sc -= .8 * min(1, abs(s["warm"] - mw[0]) * 1.5 + abs(s["light"] - mw[1]))
            if prev:
                sc -= 2.5 * (s["id"] == prev["id"]) + .9 * (s["src"] == prev["src"] and s["kind"] == "video" and abs(s["start"] - prev["start"]) < 4)
                if s["flow"][0] * prev["flow"][0] > .05: sc += .25
            if tr.get("order") == "story" and s["kind"] == "video": sc -= 3. * abs(s["start"] / max(1, max(q["end"] for q in P if q["src"] == s["src"])) - gi / N)
            if s["role"]: sc += .9 * ((s["role"] in ("action", "impact") and g["hot"]) or (s["role"] in ("quiet", "wide", "detail") and quiet) or (s["role"] == "hero" and (isd or g["first"])))
            sc += rnd.random() * .35 + sum(v * (s[k] - T0[k]) for k, v in taste.items() if k in T0) + (.5 * math.exp(-((s["start"] / ends_[s["src"]] - taste["part"]) / .2) ** 2) if s["kind"] == "video" else taste["im"][s["id"]])
            if g.get("star"): cast.append((sc, s))
            if sc > best[0]: best = (sc, s)
        if stage and cast:
            L = sorted(cast, key=lambda q: -q[0])[:12]; n = max(range(len(L)), key=lambda n: L[n][0] + 2.4 * V[n][0]) if (V := stage([s for _, s in L])) else 0; return L[n][1], ({"at": V[n][1]} if L[n][1]["kind"] == "video" else {})
        return best[1] or P[0], {}

    _thin(sl, P, song, drops, any(asked))
    while len(sl) > 3 and sl[-1]["t1"] - sl[-1]["t0"] < max(1.1, 2 * per) and sl[-1]["act"] == sl[-2]["act"] and not sl[-1].get("words") and not any(abs(sl[-1]["t0"] - x) < .1 for x in drops):
        sl[-2]["t1"] = sl[-1]["t1"]; sl.pop()                       # the last image holds
    if tr.get("title"): _star(sl, a, b, drops)
    N = len(sl)
    # the breath: a full beat of black before the drop, eating the last short slots if it must
    if st["breath"] != "none":
        for d in drops:
            i = next((k for k, g in enumerate(sl) if abs(g["t1"] - d) < .1), None)
            if i is None or i + 1 >= N or any(0 < e - d < 4 for e in drops): continue      # two silences in a row take the power out of both
            hole = min(max(per, .42), .8)
            while i > 0 and sl[i]["t1"] - sl[i]["t0"] < hole + .2 and sl[i - 1]["t1"] > sl[0]["t0"] and sl[i - 1]["act"] == sl[i]["act"]:
                sl[i - 1]["t1"] = sl[i]["t1"]; sl.pop(i); i -= 1
            sl[i]["hole"] = min(hole, (sl[i]["t1"] - sl[i]["t0"]) * .6)
        N = len(sl)
    _ration(sl, song, st, rnd)
    how, lyr = _lyrics(tr, song, a, b, seed); sung = [(q[0]["start"] - .3, q[-1]["end"] + .3) for q in lettering.phrases(lyr)] if how == "video" else []; about = " ".join(str(tr.get(k) or "") for k in ("idea", "title", "big_words")); talk = natural.choose(sl, P, st["natural"]["lines"], drops, sung, a, rnd, about) if (not any(asked) and how != "video") or "natural" in (tr.get("style") if isinstance(tr.get("style"), dict) else {}) else {}
    for gi, g in enumerate(sl):
        t0, t1 = g["t0"] - a, g["t1"] - a; A = acts[g["act"]]; isd = any(abs(g["t0"] - x) < .1 for x in drops); black = None; quiet = not g["hot"] and g["label"] != "build"
        if g.get("hole"):
            hole = g["hole"]
            if st["breath"] == "still": hits.append(dict(t=round(t1 - hole, 3), type="dim", amount=1.1, dur=round(hole * 2, 3)))
            else: black = dict(id="", src=None, color=st["colours"]["light"] if st["breath"] == "white" else "#000000", start=round(t1 - hole, 4), end=round(t1, 4), why="breath before the drop")
            t1 -= hole if black else 0
        if t1 - t0 > .05:
            d = t1 - t0; same = g.get("same") and clips and clips[-1].get("shot") and prev is not None and clips[-1]["end"] > t0 - .01
            if same: s, x = prev, {}
            elif gi in talk and talk[gi][2] and not asked[g["act"]]: s, x = talk[gi][1], dict(line=talk[gi][0])      # who speaks is seen
            else: s, x = pick(g, gi)
            c = dict(id="", src=s["src"], shot=s["id"], start=round(t0, 4), end=round(t1, 4)); ramp = g.get("ramp") and d > .55 and s["kind"] == "video"
            if same:                                                # a step closer on every hit
                p0 = clips[-1]; c["zoom"] = round(float(p0.get("zoom", 1)) * 1.2, 3); c["focus"] = p0.get("focus") or [.5, .45]
                if s["kind"] == "video": c["in"] = round(p0["in"] + (p0["end"] - p0["start"]) * (p0["speed"] if not isinstance(p0["speed"], list) else 1), 3); c["speed"] = p0["speed"] if not isinstance(p0["speed"], list) else 1.
            elif s["kind"] == "video" and x.get("line"):
                c["speed"] = 1.; c["in"] = round(max(s["start"] + .05, min(x["line"]["a"] - .18, s["end"] - .06 - d)), 3); taken.setdefault(s["id"], []).append(x["line"]["a"])
            elif s["kind"] == "video":
                key = float(x["at"]) if x.get("at") is not None else _moments(s, taken)[0]; taken.setdefault(s["id"], []).append(key)
                if x.get("speed") is not None: sp = x["speed"]
                elif ramp: sp = _velocity(song, t0 + a, t1 + a) if st["velocity"] else [[0, 1.9], [.2, 1.7], [.4, .45], [1, .6]]
                elif g["hot"]: sp = 1. if s["action"] > .35 else 1.25
                elif quiet: sp = .6 if s["action"] > .15 else .75
                else: sp = .9
                lead = (.62 if ramp else .4 * (sp if not isinstance(sp, list) else 1)) * d; c["speed"] = sp; L_ = total(gi) * (sp if not isinstance(sp, list) else 1); c["in"] = round(max(s["start"] + .05, min(key - lead, s["end"] - .08 - L_) if L_ > d + .05 else key - lead), 3)
                if x.get("at") is None and g["hot"] and st["natural"]["hits"] and d > .3: _strike(c, s, taken[s["id"]], song, a)
            else:
                n = shown.get(s["id"], 0); shown[s["id"]] = n + 1; dt = s.get("details") or [[.5, .45]]; big = min(2.6, max(1.25, s.get("ph", 1080) / size[1] * 1.7))
                if not n or d > 2.6 or gi == N - 1: c["depth"] = .6 if quiet else .8
                elif not x.get("focus"): c["focus"] = dt[(n - 1) % len(dt)]; c["zoom"] = round(1 + (big - 1) * (.9, .55, .75)[n % 3], 2)      # seen before: go closer, to a new detail
            z = s["camera"]; M = st["moves"]; mv = {"push in": "push", "pull out": "pull"}.get(z) or rnd.choices(list(M), list(M.values()))[0]
            if s["kind"] == "video" and mv in ("left", "right") and d < .6: mv = "push"
            c["move"] = x.get("move") or _drift(rnd, d) if mv == "drift" and not x.get("move") else x.get("move") or dict(type=mv, amount=round((.05 + .07 * g["energy"]) if s["kind"] == "video" else min(.24, .06 + .05 * d), 3))
            if x.get("focus") or s.get("focus") and "focus" not in c: c["focus"] = x.get("focus") or s["focus"]
            if x.get("zoom"): c["zoom"] = x["zoom"]
            if gi in talk: c["_line"] = dict(talk[gi][0], src=talk[gi][1]["src"])
            if x.get("hear"):                                       # the director wants to hear this shot
                l = min(s.get("lines") or [], key=lambda l: abs(l["a"] - float(x.get("at") or l["a"])), default=None)
                if l: c["_line"] = dict(l, src=s["src"]); c["speed"] = 1.; c["in"] = round(max(s["start"] + .05, l["a"] - .18), 3)
                else: c["sound"] = .8
            if quiet: c["_quiet"] = True
            if g.get("star"): c["_star"] = True
            if x.get("again"): c["repeat_ok"] = True; c["zoom"] = max(1.3, float(c.get("zoom", 1)))
            lk = x.get("look") or A.get("look") or LK["quiet" if quiet else "end" if g["act"] == len(acts) - 1 and not g["hot"] and len(acts) > 1 else "hot"]
            part = "quiet" if quiet else "end" if g["act"] == len(acts) - 1 and not g["hot"] and len(acts) > 1 else "hot"; fx = x.get("fx") or A.get("fx") or st["fx"].get(part) or st["fx"].get("all") or (st["fx"].get("accent") if g.get("flat") or g["hot"] and d > .3 and not same and rnd.random() < .16 else None)
            if fx: c["fx"] = fx
            if lk != (tr.get("look") or base): c["look"] = {"preset": lk} if isinstance(lk, str) else lk
            if x.get("subject"): c["subject"] = x["subject"]
            elif g.get("flat") and st.get("flat"): c["subject"] = dict(bg=st["flat"][fl[0] % len(st["flat"])], rim=.5); fl[0] += 1; [c.pop(k, None) for k in ("depth", "zoom", "focus")]
            if clips and clips[-1].get("src"):
                k = "cut" if same else (A.get("cut") if g["first"] and A.get("cut") else None) or x.get("cut") or g["cut"]; cut = dict(k) if isinstance(k, dict) else {"type": k}
                if isd and not x.get("cut"): cut = {"type": "cut"}
                if t1 - t0 < .3 and cut["type"] not in ("cut", "negative", "glitch") and not x.get("cut"): cut = {"type": "cut"}
                if (cut["type"] in ("stripes", "scan", "wipe") or cut["type"] in (tr.get("transitions") or {})) and "color" not in cut: cut["color"] = st["colours"]["main"]
                if cut["type"] in ("whip", "roll", "spin", "wipe", "stripes", "blinds", "scan", "swoop") and "dir" not in cut:
                    fx, fy = prev["flow"] if prev else (0, 0); u = "right" if fx > .1 else "left" if fx < -.1 else "left" if flip[0] > 0 else "right"
                    if cut["type"] == "whip" and abs(fy) > 1.3 * abs(fx) and abs(fy) > .25: u = "down" if fy > 0 else "up"
                    elif clips[-1].get("cut", {}).get("type") == "whip" and clips[-1]["cut"].get("dir") and cut["type"] == "whip": u = clips[-1]["cut"]["dir"]
                    else: flip[0] *= -1
                    cut["dir"] = u
                if cut["type"] != "cut": c["cut"] = cut
                if g["first"] and A.get("cut") or x.get("cut"): c["_own"] = True      # asked for: nobody changes it
                if cut["type"] in ("whip", "push", "roll", "spin", "zoom", "swoop") and st["hits"] > .5: sfx.append(dict(t=round(t0, 3), type="whoosh", gain=.09 if g["hot"] else .13, dur=.45))
            if g.get("panes") and s["kind"]:
                av = [s["id"]]; ps = []; n = int(g["panes"]); por = size[1] > size[0]
                for i in range(n):
                    q, qx = (s, x) if i == 0 else pick(g, gi, av); av.append(q["id"]); used[q["id"]] = used.get(q["id"], 0) + .7
                    r = [0, i / n, 1, 1 / n] if por else [i / n, 0, 1 / n, 1]; pn = dict(src=q["src"], rect=[round(v, 4) for v in r], at=round(d * i / n, 3), **{"from": ("left", "right")[i % 2] if por else ("up", "down")[i % 2]})
                    if q["kind"] == "video": pn["in"] = round(max(q["start"] + .05, min((qx.get("at") if qx.get("at") is not None else _moments(q, taken)[0]) - .2, q["end"] - d - .1)), 3); taken.setdefault(q["id"], []).append(pn["in"] + .2)
                    if q.get("focus"): pn["focus"] = q["focus"]
                    ps.append(pn)
                c.update(src=None, color="#000000", panes=ps); [c.pop(k, None) for k in ("in", "speed", "shot", "move", "zoom", "depth", "focus")]
            c["why"] = f"{A.get('name') or g['label']}: {g['phrase']}, energy {g['energy']:.2f}" + (f"; {x['note']}" if x.get("note") else ""); clips.append(c)
            if not same: used[s["id"]] = used.get(s["id"], 0) + 1; m = warm.get(g["act"]); v = np.array([s["warm"], s["light"]]); warm[g["act"]] = v if m is None else .6 * m + .4 * v
            prev = s
            if x.get("words"):
                w = x["words"]; w = {"text": w} if isinstance(w, str) else dict(w); q = {"start": round(t0 + .02, 3), "end": round(t1, 3), "font": st["font"], "glow": .3, "follow": 1, **st["word"], **w}; q["in"] = dict(q["in"], dur=min(q["in"].get("dur", .28), d * .4)) if isinstance(q["in"], dict) else q["in"]; q["out"] = "cut" if d < .8 and "out" not in w else q["out"]; text.append(q)
        if black: clips.append(black); sfx.append(dict(t=black["start"], type="riser", gain=.16, dur=round(min(2.4, max(.8, black["start"])), 2)))
        if isd:
            h = max(.35, st["hits"]); D_ = dict(flash=(.8, .35), punch=(1.6, .5), shake=(1., .55), rgb=(.8, .4), radial=(1., .4), dim=(-.4, .5), flare=(1.6, .8), negative=(1, .085), ink=(1, .125), edge=(1, .085)); hits += [dict(t=round(g["t0"] - a, 3), type=k, amount=round(D_.get(k, (1, .4))[0] * (1 if k in ("negative", "ink", "edge") else min(1, .5 + .5 * h)), 2), dur=D_.get(k, (1, .4))[1]) for k in st["drop"]]; sfx.append(dict(t=round(g["t0"] - a, 3), type="boom", gain=.42))
    for ai, L in enumerate(asked):
        if len(L) > ptr[ai] > 0 or (L and not ptr[ai]): notes.append(f"act {ai + 1} had room for {ptr[ai]} of its {len(L)} shots; the rest were left out")
        elif L and back[ai] > 1: notes.append(f"act {ai + 1} was too short of shots and came back to {back[ai]} of them; name more if you want others")
    # drums move the camera
    lt = -9
    for h in song["hits"]:
        t = h["t"] - a
        if not 0 <= t < b - a: continue
        s = next((s for s in song["sections"] if s["start"] <= h["t"] < s["end"]), song["sections"][-1])
        if s["label"] in HOT and h["s"] > .5 and t - lt > per * .9:
            if h["kind"] == "kick": hits.append(dict(t=round(t, 3), type="punch", amount=round(.3 * st["hits"] * h["s"], 2), dur=.22)); lt = t
            elif h["kind"] == "snare" and h["s"] > .75: hits.append(dict(t=round(t, 3), type="shake", amount=round(.3 * st["hits"], 2), dur=.2)); lt = t
    if st["accent"] != "none":
        for d in drops:
            t = min((x["t0"] for x in sl), key=lambda v: abs(v - d - per * 8)) - a; hits.append(dict(t=round(t, 3), type=st["accent"], amount=1, dur=.1 if st["accent"] in ("ink", "negative", "edge") else .35))
    # lines spoken by the edit
    for ai, A in enumerate(acts):
        L = A.get("lines") or []; L = [L] if isinstance(L, str) else L
        if not L: continue
        x, y = A["t0"] - a + (.5 if ai == 0 else .15), A["t1"] - a - (.6 if any(abs(A["t1"] - q) < .1 for q in drops) else .15)
        for i, w in enumerate(L):
            w = {"text": w} if isinstance(w, str) else dict(w); u = x + (y - x) * i / len(L); n = len(str(w["text"]).split()); v = min(x + (y - x) * (i + 1) / len(L) - .12, u + max(1.3, .7 + .34 * n)); q = [k["start"] for k in clips if abs(k["start"] + .12 - u) < .5]
            u = min(q, key=lambda z: abs(z - u)) + .12 if q and i else u; text.append({"start": round(u, 3), "end": round(v, 3), "font": st["line"], "size": round((.06 if n > 3 else .085) * (1 if size[0] >= size[1] else .55) * st["text"].get("_k", 1), 4), "pos": "auto", "glow": .1, "shadow": .6, **{k: q_ for k, q_ in st["text"].items() if k != "_k"}, **({} if A["t1"] - A["t0"] > 2 else {"in": {"type": "blur", "dur": .25}}), **w})
    for A in acts:                                                  # voices over the pictures of an act
        u = A["t0"] - a + .35
        for v in ([A["voice"]] if isinstance(A.get("voice"), (str, dict)) else A.get("voice") or []):
            l = _spoken(v, infos); c = next((c for c in clips if c["start"] <= u < c["end"] and not c.get("_line")), None)
            if not c: notes.append("a voice found no free place in its act"); continue
            c["_line"] = dict(l, t=round(u, 3)); u += l["b"] - l["a"] + .5
    huge = lambda w, lo, hi, want=None, hard=False: {"text": w, "start": lo, "end": lo + 1, "font": st["font"], "glow": .25, "follow": 1, **st["word"], "layer": "behind", "_stage": [lo, hi, want], **({"_hard": True} if hard else {})}
    d0 = next((d - a for d in drops if d - a > 2), None)
    if tr.get("title"): e = (b - a) * .45; text.append(huge(str(tr["title"]), 0, max(e, 4.) if not d0 else max(d0 + 1.6, 4.), d0 if d0 and st["drive"] > .5 and d0 < e else 1.))
    W = tr.get("big_words") or []; W = [w.strip() for w in W.replace("\n", ",").split(",") if w.strip()] if isinstance(W, str) else [str(w) for w in W]
    if W:                                                           # giant words, each on the moment that shows it
        for w, u, v in lettering.moments(W, clips, every, song, a, [d - a for d in drops], d0 if d0 and d0 < .7 * (b - a) else .15 * (b - a)):
            c = next(c for c in clips if c["start"] == u); fits = lettering.suits(w, every.get(c.get("shot")) or {}) > .3; text.append(huge(w, u, v, u, True)); notes.append(f"'{w}' at {u:.1f}s, " + ("over a picture that shows it" if fits else "on a strong moment of the music"))
    if how == "few":                                                # the hook, or the words before the drop, where nothing else is said
        own = [(t["start"], t["end"]) for t in text if "_stage" not in t] + [(t["_stage"][0], t["_stage"][0] + 1.4) for t in text if t.get("_hard")] + [(t["_stage"][2] - .5, t["_stage"][2] + 4.4) for t in text if "_stage" in t and not t.get("_hard")] + [(c["start"], c["start"] + .3 + c["_line"]["b"] - c["_line"]["a"]) for c in clips if c.get("_line")]; text += lettering.sprinkle(lettering.few(lyr, song, a, b, own, drops, seed, about, notes=notes), song, a, b, ty, seed, size)
    elif how == "video": text += lettering.video(lyr, song, a, b, ty, seed, size)
    if how == "video":                                              # the song's words are the words of this edit; the title waits for a silence
        S = [(t["start"], t["end"]) for t in text if t.get("_lyric")]; free = [(u, v) for u, v in zip([0., *[y for _, y in S]], [*[x for x, _ in S], b - a]) if v - u > 1.9]
        for t in [t for t in text if "_stage" in t]:
            if t.get("_hard") or not free: text.remove(t); notes.append(f"'{t['text']}' was left out: the lyrics are on screen")
            else: u, v = free[0]; t["_stage"] = [u, v, u + .3]
    if tr.get("text") is False: text.clear()
    for i, c in enumerate(clips): c["id"] = f"c{i + 1}"
    plan = dict(version=1, title=tr.get("title") or tr.get("idea") or "Untitled", size=list(size), fps=fps, song=dict(path=song["path"], start=round(a, 3), end=round(b, 3), fade_in=.05 if a < .5 else .5, fade_out=1.2), style=style, light_max=st["light_max"], look=tr.get("look") or base, camera=st["camera"], shutter=st["shutter"], clips=clips, text=text, hits=sorted(hits, key=lambda h: h["t"]), sfx=sfx)
    plan["_drops"] = [d - a for d in drops]; plan["_type"] = None if tr.get("text") is False else ty
    if made: plan["song"]["mute"] = [[round(max(0, made - a - per), 3), round(made - a, 3)]]; notes.append(f"the song has no drop where the story needs one, so a beat of silence makes one at {made - a:.1f}s")
    if st["bars"] and size[0] > size[1]:
        dr = [d - a for d in drops][:1]; plan["bars"] = [[0, st["bars"]], [round(dr[0], 3) - .02, st["bars"]], [round(dr[0], 3), 0], [1e4, 0]] if dr and st["hits"] > .5 else [[0, st["bars"]], [1e4, st["bars"]]]
    for k in ("transitions", "effects"):
        if tr.get(k): plan[k] = tr[k]
    ends(plan); plan["notes"] = notes; plan["made_style"] = tell(st); return plan


def _star(sl, a, b, drops):
    """The title needs one shot long enough to be read: the first good one, or two short ones joined."""
    E = [i for i, g in enumerate(sl) if g["t0"] - a < max(6., .5 * (b - a)) and not g.get("panes") and not g.get("same")]; ok = [i for i in E if sl[i]["t1"] - sl[i]["t0"] >= 1.7 and not (i + 1 < len(sl) and sl[i + 1].get("same"))]
    if ok: sl[min(ok, key=lambda i: abs(sl[i]["t0"] - a - 2.5))]["star"] = True; return
    for i in sorted(E, key=lambda i: abs(sl[i]["t0"] - a - 2.5)):
        j = i + 1
        while j < len(sl) and sl[j]["t1"] - sl[i]["t0"] < 3.4 and sl[j]["act"] == sl[i]["act"] and not sl[j].get("panes") and not any(abs(sl[j]["t0"] - d) < .1 for d in drops):
            j += 1
            if sl[j - 1]["t1"] - sl[i]["t0"] >= 1.7 and not (j < len(sl) and sl[j].get("same")): sl[i]["t1"] = sl[j - 1]["t1"]; sl[i]["star"] = True; del sl[i + 1:j]; return


def _velocity(song, x, y):
    """Speed that breathes with the beat: the shot races towards every beat and hangs on it."""
    per = 60 / song["bpm"]; B = [t for t in song["beats"] if x + .3 * per < t < y - .22]; B = B[::2] if per < .42 else B; d = y - x
    if not B: return [[0, 1.9], [.2, 1.7], [.4, .45], [1, .6]]
    out = [[0, .55 if x in song["beats"] else 1.6]]; q = .13 * per
    for t in B: out += [[(t - 1.6 * q - x) / d, 2.3], [(t + .3 * q - x) / d, .4]]
    out += [[1, .75]]; P = [out[0]]
    for u, v in out[1:]:
        if u > P[-1][0] + .01: P.append([round(min(u, 1.), 3), v])
    return P


def _strike(c, s, T, song, a):
    """Let the blow in this shot land on the beat, so that it can be heard there."""
    from .engine import Clip
    H = [h for h in s.get("sounds") or [] if h[1] > .55 and all(abs(h[0] - t) > .6 for t in T[:-1])]
    if not H: return
    k = Clip(c, None, 1.78); d = c["end"] - c["start"]; B = np.array(song["beats"] or [0.]) - a; B = np.sort(np.r_[B, (B[1:] + B[:-1]) / 2]) if len(B) > 1 else B; L = [t for t in B if c["start"] + .02 < t < c["start"] + .72 * d] or [c["start"] + .3 * d]; best = None
    for x, q, *_ in H:
        for t in L:
            i = c["in"] + x - k.src_t(t); lo = s["start"] + .04; hi = s["end"] - .06 - (k.src_t(k.t1) - k.a0)
            if lo <= i <= hi and (best is None or q - .3 * abs(t - c["start"] - .35 * d) > best[0]): best = (q - .3 * abs(t - c["start"] - .35 * d), i, x)
    if best: c["in"] = round(best[1], 3); T[-1] = best[2]


def _spoken(v, infos) -> dict:
    """A line the director named: its id, or a file with from and to."""
    if isinstance(v, str):
        for i in infos:
            for s in i["shots"]:
                for l in s.get("lines") or []:
                    if l["id"] == v: return dict(l, src=i["path"])
        raise ValueError(f"no spoken line '{v}'. See listen_to_footage")
    f = next((i for i in infos if str(v.get("src", "")).replace("\\", "/").split("/")[-1] == i["path"].replace("\\", "/").split("/")[-1]), None) if v.get("src") else next((i for i in infos if i["kind"] == "video"), None)
    if not f or not float(v.get("to", 0)) > float(v.get("from", 0)): raise ValueError("a voice needs a line id, or src, from and to in source seconds")
    return dict(a=float(v["from"]), b=float(v["to"]), src=f["path"], id="")


def rate(infos) -> int:
    """Frames per second that suit the footage: its own, so nothing has to be invented without a reason."""
    F = [i["fps"] for i in infos if i["kind"] == "video"]
    return min((24, 25, 30), key=lambda v: abs(v - (np.median(F) if np.median(F) < 40 else np.median(F) / 2))) if F else 30


def ends(plan):
    """A clean ending: last picture eases to black with the song."""
    c = plan["clips"][-1]; d = c["end"] - c["start"]
    if c.get("src") and d > .8:
        k = min(1.2, d * .6); e = c["end"]; c["end"] = round(e - k * .5, 4); plan["clips"].append(dict(id=f"c{len(plan['clips']) + 1}", src=None, color="#000000", start=c["end"], end=e, cut=dict(type="dissolve", dur=round(k, 3)), why="ending"))


def _lyrics(tr, song, a, b, seed):
    """How the song's words are used, "few", "video" or not at all, and the timed words of this stretch."""
    how = tr.get("lyrics")
    if how is True: how = "video"
    if how is None: how = "few" if random.Random(f"{seed}|sung").random() < .7 else "off"      # sometimes an edit is better without
    if how not in (False, "off", "few", "video"): raise ValueError("lyrics is off, few or video")
    if not how or how == "off": return "off", []
    lines = {}
    for w in tr["words"] if tr.get("words") is not None else song.get("words") or []: lines.setdefault(w.get("line", 0), []).append(w)
    long = [q for L in lines.values() for q in ([L] if L[-1]["end"] - L[0]["start"] < 7 else lettering.phrases(L))]; W = [w for q in long if q[0]["start"] > a - .02 and q[-1]["start"] < b - .35 for w in q]      # half a line at either end means nothing
    if not W and tr.get("lyrics") in (True, "video"): raise ValueError("a lyric video needs the song's timed words, and there are none in this part of the song: give the song a .lrc or .srt file, or choose another part")
    return (how, sorted(W, key=lambda w: w["start"])) if W else ("off", [])
