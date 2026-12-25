"""Words on screen: when, which, and how they are set.

One edit has one hand: two faces that contrast, one colour for the word that matters, a few ways to arrive. Words are shown
because they are sung, said or asked for, at the moment that is true, and never two texts at once. Every line is a
composition: tight stacks of uneven rows, a small italic leading into one huge word, single words on the beat, a line that
comes into focus as it is sung, the hook running past in rows behind somebody.
"""
from __future__ import annotations
import colorsys, itertools, math, random, re
import numpy as np
from .natural import stems
from .text import CAPS, TextLayer, rgb

SMALL = set("a an the and or but of to in on at for from with by as is are was were be been am i you he she it we they me him her us them my your his its our their this that these those so if then than do does did not no oh ooh yeah la na uh just like got get can will would i'm it's don't can't i'll you're we're all up out".split())
LEAD = dict(focus=.26, sweep=.1, lift=.09, letters=.1, turn=.1, swing=.1, slam=.07, dive=.1, emerge=.1, stretch=.09, pop=.03, blur=.1)      # how long before its sound a word starts to arrive, so that it is there when it is heard
PAIRS = {"serif": "light", "serif-light": "serif-italic", "serif-italic": "light", "roman": "serif-italic", "blackletter": "serif-italic"}      # what stands next to the main face; heavy sans faces take the italic serif


def _strong(c):
    """The leading colour of the edit, bright enough to be read on film."""
    h, s, v = colorsys.rgb_to_hsv(*rgb(c)); s = min(s, .88); v = max(v, .92); need = .36
    for _ in range(8):                                              # blue and violet are dark by nature
        r = colorsys.hsv_to_rgb(h, s, v)
        if float(np.dot(r, (.3, .59, .11))) >= need: break
        s *= .86; v = 1.
    return "#%02x%02x%02x" % tuple(round(255 * x) for x in colorsys.hsv_to_rgb(h, s, v))


def system(st: dict, seed, size, given=None) -> dict:
    """The type of one edit, drawn once and kept. Also decides how title, giant words and lines move, unless the director did."""
    R = random.Random(f"{seed}|type|{st['font']}"); dv = st["drive"]; loud = dv > .5; por = size[1] > size[0]; g = given if isinstance(given, dict) else {}; head = st["font"]
    if not g.get("font") and loud and head not in ("serif", "roman", "blackletter") and R.random() < .4: head = "heavy"
    low = head == "heavy" or head == "sans" or head in CAPS[2:] and R.random() < .35; ty = dict(head=head, side=g.get("line") or PAIRS.get(head, "serif-italic"), upper=False if low else None, size=tuple(size), light=st["colours"]["light"], key=_strong(st["colours"]["main"]), por=por, drive=dv,
        calm=R.sample(["focus", "sweep", "lift", "letters", "turn"], 2), hot=R.sample(["pop", "slam", "dive", "stretch", "swing", "lift"], 3), glow=round(R.uniform(.18, .5), 2), lean=R.choice([-1, 1]), tilt=R.random() < .6, track=R.choice([0, 0, -.012]) if low else R.choice([0, .01]))
    ty["out"] = R.choice(["burn", "blur"]) if loud else R.choice(["blur", "sink", "blur"])
    if "in" not in (g.get("word") or {}): st["word"]["in"] = dict(type=R.choice(["slam", "dive", "stretch", "turn"]), dur=.42) if loud else dict(type=R.choice(["focus", "sweep", "lift", "turn"]), dur=1.)
    if "out" not in (g.get("word") or {}): st["word"]["out"] = dict(type=R.choice(["zoom", "burn", "cut"]), dur=.22) if loud else dict(type=R.choice(["blur", "blur", "sink"]), dur=.4)
    if "in" not in (g.get("text") or {}): st["text"]["in"] = dict(type=ty["calm"][0], dur=.7)
    if "out" not in (g.get("text") or {}): st["text"]["out"] = dict(type="blur", dur=.3)
    if not loud: st["word"].setdefault("spread", .05); st["word"].setdefault("sheen", .35)
    return ty


# ---------------------------------------------------------------- phrases

bare = lambda w: re.sub(r"[^\w']", "", str(w)).lower()


def weight(w) -> float:
    """How much a word says by itself."""
    q = bare(w); return .1 if q in SMALL else .5 + .08 * min(8, len(q))


def phrases(words, most=26, count=7) -> list[list[dict]]:
    """Sung lines as they are breathed: split where the voice pauses, and where a line is too long to be shown large."""
    L = {}
    for w in words: L.setdefault(w.get("line", 0), []).append(w)
    out = []

    def cut(q):
        n = len(" ".join(w["w"] for w in q))
        if len(q) > 1 and (n > most or len(q) > count or max(b["start"] - a["end"] for a, b in zip(q, q[1:])) > .9):
            k = max(range(1, len(q)), key=lambda i: (q[i]["start"] - q[i - 1]["end"]) * 1.6 - abs(i / len(q) - .5) - .35 * (bare(q[i - 1]["w"]) in SMALL) + .2 * str(q[i - 1]["w"]).endswith((",", ".", "!", "?"))); cut(q[:k]); cut(q[k:])
        else: out.append(q)
    for q in L.values(): cut(sorted(q, key=lambda w: w["start"]))
    return sorted(out, key=lambda q: q[0]["start"])


def key_of(P) -> int:
    """The word a line is about: it says something, it is held, it is often the last."""
    d = np.array([max(.05, w["end"] - w["start"]) for w in P]); return int(np.argmax([weight(w["w"]) * (1 + .5 * min(2., x / d.mean())) + .12 * (i == len(P) - 1) for i, (w, x) in enumerate(zip(P, d))]))


def _section(song, t): return next((s for s in song["sections"] if s["start"] <= t + .02 < s["end"]), song["sections"][-1])


def few(words, song, a, b, busy, drops, seed, about="", n=None, notes=None) -> list[list[dict]]:
    """The handful of sung phrases an edit is better with: the hook, a line that comes back, the last words before the drop. Whole phrases, well apart, or none. `notes` is told why."""
    R = random.Random(f"{seed}|few"); n = n or max(1, min(4, round((b - a) / 9))); every = phrases(words, 46, 9); said = lambda q: " ".join(bare(w["w"]) for w in q); often = {}; A = stems(about); C = []
    for q in every: often[said(q)] = often.get(said(q), 0) + 1
    for q in every:
        x, y = q[0]["start"], q[-1]["end"]; m = sum(weight(w["w"]) for w in q)
        if x < a + .4 or y > b - .3 or m < .5 or y - x < .3 or any(u < y - a + .2 and v > x - a - .2 for u, v in busy) or any(x < d < y - .15 for d in drops): continue
        near = min((d - y for d in drops if d >= y - .05), default=99); fits = bool(A & stems(said(q))); why = ", ".join(w for w, ok in (("it comes back", often[said(q)] > 1), ("the last words before the drop", near < 2.6), ("it speaks of the idea", fits)) if ok) or "a whole line with room around it"; C.append((.5 * min(3, often[said(q)] - 1) + 1.1 * (near < 2.6) + .4 * min(1.6, m) - .12 * max(0, len(q) - 5) + .8 * fits + .25 * (_section(song, x)["energy"] < .5) + .4 * R.random(), x, y, q, why))
    out = []
    for sc, x, y, q, why in sorted(C, key=lambda c: -c[0]):
        if len(out) >= n or sc < .9: break
        if all(x > v + 2.8 or y < u - 2.8 for _, u, v, *_ in out) and all(said(q) != said(o[3]) for o in out): out.append((sc, x, y, q, why))
    out.sort(key=lambda c: c[1])
    if notes is not None: notes += [f"sung words at {x - a:.1f}s, {why}: {' '.join(str(w['w']) for w in q)}" for _, x, _, q, why in out]
    return [q for _, _, _, q, _ in out]


# ---------------------------------------------------------------- compositions

def _rows(W, k, por, most=4) -> list[int]:
    """Where to break a stack so that its rows differ in size and the key word gets one of its own."""
    n = len(W); L = [len(w) for w in W]; best = (1e9, [])
    for m in range(1, min(most, n) + 1):
        for c in itertools.combinations(range(1, n), m - 1):
            e = [0, *c, n]; q = [sum(L[x:y]) + (y - x - 1) for x, y in zip(e, e[1:])]; tall = sum(1 / max(2.2, v) for v in q); own = any(x == k and y == k + 1 for x, y in zip(e, e[1:])); lone = sum(v < 3 for v in q)
            sc = abs(tall * (1.15 if por else 1.) - (.62 if por else .44)) * 3 + .9 * lone - .5 * (own and L[k] > 2) + .12 * (m == 1 and n > 2) + .1 * sum(bare(W[y - 1]) in SMALL for y in e[1:-1]) + .8 * sum(all(bare(w) in SMALL for w in W[x:y]) for x, y in zip(e, e[1:]) if n > 2)
            if sc < best[0]: best = (sc, list(c))
    return best[1]


def _join(W, breaks): return "\n".join(" ".join(W[x:y]) for x, y in zip([0, *breaks], [*breaks, len(W)]))


def _times(P) -> list[float]:
    """When each word arrives. Where only the line has a time, its words come together as one gesture instead of pretending to know."""
    return [P[0]["start"] + .07 * i if w.get("guess") else w["start"] for i, w in enumerate(P)]


def compose(way: str, W: list[str], T: list[float], end: float, ty: dict, R, energy=.5, pulse=(), move=None) -> list[dict]:
    """One line of words with their times, set in one of the ways this edit knows. Mostly one layer; "one" gives every word its own."""
    por = ty["por"]; k = key_of([dict(w=w, start=t, end=u) for w, t, u in zip(W, T, [*T[1:], max(T[-1] + .3, end - .2)])]); hot = energy > .55; move = move or R.choice(ty["hot"] if hot else ty["calm"]); lead = LEAD.get(move, .06); head = dict(font=ty["head"], **({"upper": ty["upper"]} if ty["upper"] is not None else {})); at = [round(max(0, t - lead), 3) for t in T]; dur = dict(focus=.75, sweep=.6, lift=.5, letters=.5, turn=.6, swing=.5, slam=.34, dive=.34, emerge=.4, stretch=.34, pop=.22).get(move, .4)
    room = end - T[-1]; out = dict(type="cut") if room < .5 else dict(type=ty["out"], dur=round(min(.4, room * .4), 2)); base = dict(start=at[0], end=round(end, 3), words=at, fill=ty["light"], glow=ty["glow"], shadow=.55, drift=.05, pos="auto", out=out, **{"in": dict(type=move, dur=dur)}, _lyric=True); tilt = [round(R.uniform(-7, 7), 1), round(ty["lean"] * R.uniform(6, 17), 1), round(-ty["lean"] * R.uniform(.5, 4), 1)] if ty["tilt"] and hot else None
    if pulse: base.update(pulse=[round(p, 3) for p in pulse], kick=round(.03 + .05 * energy, 3))
    if tilt and way in ("stack", "mixed", "solid"): base.update(tilt=tilt, sway=.5)
    full = " ".join(W); n = len(W)
    if way == "one":                                                # one word at a time, each as large as it can be
        L = []
        for i, w in enumerate(W):
            e = at[i + 1] if i + 1 < n else end; minor = weight(w) < .5 and i != k; face = dict(font=ty["side"], upper=False) if minor else head      # the words in between step back
            L.append(_within(dict(base, text=w, start=at[i], end=round(e, 3), size=(.075 if por else .13) if minor else (.17 if por else .3) * (1.1 if i == k else .9), pos=[.5, .5], fill=ty["key"] if i == k else ty["light"], out=out if i == n - 1 else dict(type="cut"), _spot=f"{at[0]:.2f}", **face), ty)); L[-1].pop("words"); L[-1]["in"] = dict(type="focus" if minor and move not in ("pop", "lift") else move, dur=min(dur, max(.12, (e - at[i]) * .7)))
        return [t for t in L if t["end"] - t["start"] > .07]
    if way == "stack": return [dict(base, text=_join(W, _rows(W, k, por)), fit="block", width=.8 if por else round(R.uniform(.4, .5), 2), align=R.choice(["center", "left"]), tracking=ty["track"], styles={str(k): dict(fill=ty["key"])}, **head)]
    if way == "mixed":                                              # small words of the other face lead into one that fills the row
        side = dict(font=ty["side"], upper=False); small = .36 if por else .3; styles = {str(i): dict(side, size=small) for i in range(n) if i != k}; styles[str(k)] = dict(fill=ty["key"]); breaks = sorted({k, k + 1} - {0, n}); z = min(.2 if por else .27, (.84 if por else .6) * (1 if por else 1.78) * .56 / max(3, len(W[k])) * 1.55); longest = max((len(" ".join(q)) for q in (W[:k], W[k + 1:])), default=1)
        if z * small * longest * .56 > (.5 if por else 1.1): return compose("stack", W, T, end, ty, R, energy, pulse, move)
        return [_within(dict(base, text=_join(W, breaks), size=round(z, 3), leading=1.16 if ty["upper"] is None and ty["head"] in CAPS else 1.42, styles=styles, align=R.choice(["center", "left"]), **head), ty)]
    if way == "solid": return [dict(base, text=_join(W, _rows(W, k, por, 3)), fit="block", width=.78 if por else .46, solid=round(R.uniform(.05, .09), 3), side=_dark(ty["key"]), tilt=[round(R.uniform(-12, -4), 1), round(ty["lean"] * R.uniform(16, 26), 1), round(-ty["lean"] * R.uniform(1, 4), 1)], sway=.7, styles={str(k): dict(fill=ty["key"])}, glow=.15, **head)]
    if way == "echo": return [_within(dict(base, text=full, size=.12 if por else .19, echo=2, echo_gap=1.32 if ty["upper"] is None else 1.5, pos=[.5, .5], fill=ty["key"], _spot=f"{at[0]:.2f}", **head), ty)]
    if way == "rows":                                               # the hook runs past behind whoever is there
        m = max(2, math.ceil((2.2 if por else 4.6) / max(1, .09 * len(full)))); line = "   ".join([full] * m); return [dict({q: v for q, v in base.items() if q not in ("words", "tilt", "sway")}, text="\n".join([line] * (5 if por else 3)), size=.105 if por else .2, leading=1.36, travel=round(ty["lean"] * (.10 if por else .16), 3), pos=[.5, .5], layer="behind", fill=ty["key"], styles={str(i): dict(hollow=True) for i in range(n * m, 2 * n * m)}, **{"in": dict(type="fade", dur=.12)}, _wall=True, _else=compose("stack", W, T, end, ty, R, energy, pulse, move)[0], **head)]
    if way == "behind": return [dict(_within(dict(base, text=full, size=.14 if por else .24, **head), ty), layer="auto", _big=dict(fit="width", follow=1, layer="behind", fill=ty["key"]))]
    side = ty["side"] if energy < .45 or R.random() < .4 else ty["head"]; two = len(full) > (15 if por else 26); return [_within(dict(base, text=_join(W, [max(1, n // 2)]) if two and n > 1 else full, font=side, upper=False if side not in CAPS else ty["upper"], size=round((.052 if por else .078) * (1.15 if len(full) < 14 else 1) * (1 if side == ty["side"] else 1.3 if side not in ("wide", "wide-italic", "roman") else 1.), 3), leading=1.6, tracking=round(R.choice([0, .02, .05]), 3), spread=.05, past=.62 if n > 3 else 1., styles={str(k): dict(fill=ty["key"])} if hot else {}, **({"jitter": .5} if hot and side == ty["side"] else {})), ty)]


def _within(t, ty):
    """No wider than the picture can carry."""
    b = TextLayer(dict(t, pos=[.5, .5]), *ty["size"]).box; o = (b[2] - b[0]) / (.88 if ty["por"] else .74) if b else 1
    return dict(t, size=round(t["size"] / max(1, o), 3))


def _dark(c): r = rgb(c); return "#%02x%02x%02x" % tuple(round(255 * v * .3) for v in r)


def ways(P, energy, again, gap, ty, por) -> dict:
    """Which compositions suit this line, and how well."""
    n = len(P); W = [w["w"] for w in P]; c = len(" ".join(W)); d = max(.1, P[-1]["start"] - P[0]["start"]); pace = d / max(1, n - 1) if n > 1 else 9; hot = energy > .55; long = max(map(len, W)); w = dict(line=1.5 * (energy < .5) + .12)
    if n > 1: w["stack"] = .5 + 1.1 * hot + .3 * (n > 3); w["mixed"] = (.9 + .3 * (not hot)) * (max(weight(x) for x in W) > .6) * (long <= (9 if por else 12))
    if 1 < n < 6 and pace > .2 and long < 11 and not P[0].get("guess"): w["one"] = 1.3 * hot + .12 + .5 * (pace > .45)
    if c < 13 and n < 4: w["solid"] = .9 * hot; w["behind"] = 1.7
    if c < 12 and n < 3: w["echo"] = .35 + .6 * hot + .5 * again
    if again and c < 22 and energy > .5 and gap > 1.1: w["rows"] = 1.1
    return w


def video(words, song, a, b, ty, seed, size) -> list[dict]:
    """The whole song in words. Every line is on time; how lines are set changes with the sections and the energy of the song."""
    por = size[1] > size[0]; R = random.Random(f"{seed}|lyrics"); L = phrases(words, 22 if por else 27, 7); out = []; seen = {}; recent = []; H = [h["t"] for h in song["hits"] if h["s"] > .55 and h["kind"] in ("kick", "snare")]; sec = None; taste = {}
    for i, P in enumerate(L):
        x = P[0]["start"]; nx = L[i + 1][0]["start"] if i + 1 < len(L) else b; end = min(b - .04, max(P[-1]["end"] + .12, min(nx - .1, P[-1]["end"] + 1.1)), nx - .1 if nx - .1 > P[-1]["start"] + .12 else nx); s = _section(song, x); e = float(s["energy"]); said = " ".join(bare(w["w"]) for w in P); again = said in seen; seen[said] = 1
        if s is not sec: sec = s; taste = {k: R.uniform(.35, 1.6) for k in ("line", "stack", "mixed", "one", "solid", "behind", "echo", "rows")}      # a new part of the song looks different
        O = ways(P, e, again, end - x, ty, por); O = {k: v * taste[k] * .28 ** (recent[-1:] == [k]) * .6 ** recent[-3:-1].count(k) for k, v in O.items() if v > 0}; way = R.choices(list(O), list(O.values()))[0]; recent.append(way)
        out += compose(way, [str(w["w"]) for w in P], [t - a for t in _times(P)], end - a, ty, R, e, [t - a for t in H if x < t < end and all(abs(t - w["start"]) > .12 for w in P)] if e > .5 else ())
    return out


def sprinkle(L, song, a, b, ty, seed, size) -> list[dict]:
    """The chosen few, set in no more than two ways so that they belong together."""
    por = size[1] > size[0]; R = random.Random(f"{seed}|sprinkle"); keep = {}; out = []
    for P in L:
        e = float(_section(song, P[0]["start"])["energy"]); hot = e > .55; O = {k: v for k, v in ways(P, e, False, 1, ty, por).items() if k not in ("one", "echo", "rows") and v > 0}; way = keep.get(hot); way = way if way in O else R.choices(list(O), list(O.values()))[0]; keep.setdefault(hot, way)
        out += compose(way, [str(w["w"]) for w in P], [t - a for t in _times(P)], min(b - .1, P[-1]["end"] + .7) - a, ty, R, e)
    return out


def speech(l, t, end, ty, size) -> list[dict]:
    """What somebody says, word by word next to them: small, tight, the word that matters in colour, burnt out at the end."""
    W = l["text"].split(); T = [t + max(0, x - l["a"]) for x in l["words"]] if len(l.get("words") or []) == len(W) else [t + (end - t) * .8 * i / len(W) for i in range(len(W))]; por = size[1] > size[0]; R = random.Random(l["text"]); k = key_of([dict(w=w, start=x, end=y) for w, x, y in zip(W, T, [*T[1:], end])]); n = len(W); rows = _rows(W, k, por, 3 if n < 6 else 4) if n > 2 else []; quiet = ty["drive"] < .5
    base = dict(text=_join(W, rows), start=round(max(0, T[0] - .06), 3), end=round(end, 3), words=[round(max(0, x - .05), 3) for x in T], pos="auto", fill=ty["light"], shadow=.7, glow=.35, drift=.04, out=dict(type="burn", dur=.3), styles={str(k): dict(fill=ty["key"])}, _said=True)
    if quiet: return [dict(base, font=ty["side"], upper=False, size=.036 if por else .062, leading=1.55, **{"in": dict(type="focus", dur=.4)})]
    return [dict(base, font=ty["head"] if ty["head"] != "blackletter" else "bebas", fit="block", width=.52 if por else .25, row=.1 if por else .15, align="left", tilt=[0, 0, -2 * ty["lean"]], **({"upper": ty["upper"]} if ty["upper"] is not None else {}), **{"in": dict(type="pop", dur=.2)})]


# ---------------------------------------------------------------- the user's giant words

FEEL = dict(move="run running go fast faster move chase race speed escape rush fly jump follow", clash="fight war battle burn fire break rage kill strike hit crash fall destroy power strong storm blood revenge attack rise", light="wake light sun dawn see shine day gold alive awake star stars hope", dark="dark night alone cold silence gone lost fear end dead death shadow sleep never nothing forget ghost", face="love you me her him eyes face remember friend brother sister hero smile heart feel together us", wide="sky free ocean world home space sea far away earth dream mountain land forever infinite")
MEANS = {w: k for k, L in FEEL.items() for w in L.split()}


def suits(word, s) -> float:
    """How well a shot shows what a word means, 0 when nothing is known about the word."""
    k = next((MEANS[q] for q in map(bare, str(word).split()) if q in MEANS), None); v = lambda n, d=0.: float(s.get(n, d) or 0)
    if not k or not s: return 0.
    fl = math.hypot(*(s.get("flow") or (0, 0))); return dict(move=1.6 * min(1, fl * 1.5) + .6 * v("action") - .5, clash=1.2 * v("action") + .6 * v("warm") - .4, light=1.6 * v("light", .4) + .4 * v("warm") - .5, dark=.7 - 1.8 * v("light", .4) - .3 * v("action"), face=1.3 * min(1, v("face") / .25) - .3, wide=.6 - 1.2 * min(1, v("face") / .15) + .5 * v("light", .4) - .2 * v("action"))[k]


def moments(W, clips, shots, song, a, drops, lo) -> list[tuple]:
    """Where each giant word belongs, in the order they were given: on a strong moment of the music, over a picture that shows it. (word, from, until)."""
    C = [c for c in clips if c.get("src") and not c.get("panes") and c["start"] >= lo - .05 and c["end"] - c["start"] >= min(.55, .3 + .05 * min(map(len, W), default=0))]
    if not C or not W: return []
    HT = np.array([h["t"] - a for h in song["hits"]] or [-99.]); HS = np.array([h["s"] for h in song["hits"]] or [0.]); bars = np.array([t - a for t in song["bars"]] or [-99.]); starts = [s["start"] - a for s in song["sections"]]
    def music(c): t = c["start"]; return float(HS[np.abs(HT - t) < .07].max(initial=0)) + .5 * (np.abs(bars - t).min() < .08) + 1.1 * any(abs(t - d) < .1 for d in drops) + .8 * any(abs(t - s) < .15 for s in starts) + .6 * min(1.5, c["end"] - t)
    M = [music(c) for c in C]; n, m = len(C), len(W); S = np.array([[M[j] + 1.2 * suits(w, shots.get(C[j].get("shot")) or {}) for j in range(n)] for w in W]); gap = min(2.2, .55 * (C[-1]["end"] - C[0]["start"]) / m); B = np.full((m, n), -1e9); F = np.zeros((m, n), int)
    for i in range(m):
        for j in range(n):
            if i == 0: B[i, j] = S[i, j]; continue
            Q = [q for q in range(j) if C[j]["start"] - C[q]["start"] >= gap]
            if Q: q = max(Q, key=lambda q: B[i - 1, q]); B[i, j] = B[i - 1, q] + S[i, j]; F[i, j] = q
    if B[-1].max() < -1e8: return [(w, C[min(n - 1, i)]["start"], C[min(n - 1, i)]["start"] + .1) for i, w in enumerate(W)]
    j = int(np.argmax(B[-1])); out = []
    for i in range(m - 1, -1, -1): out.append((W[i], C[j]["start"], C[j]["start"] + .1)); j = F[i, j]
    return out[::-1]
