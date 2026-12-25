"""A style for every edit, invented from the song, the footage and a seed, not picked from a list.

A style here is rhythm patterns, a small vocabulary of cuts, colours, type, texture and how hard the picture reacts.
Each part is drawn from what the material suggests, then kept for the whole edit so it feels like one hand made it.
Anything the director states wins over what is drawn.
"""
from __future__ import annotations
import colorsys, random
import numpy as np
from . import library, natural

FAMILIES = {                                                        # what cuts have in common; `quick` ones survive half a second
    "motion": dict(quick=["whip", "push", "pull", "roll", "zoom"], slow=["swoop", "zoom", "push", "pull"]),
    "light": dict(quick=["flash", "breath"], slow=["dissolve", "defocus", "dip", "breath", "burn", "leak"]),
    "graphic": dict(quick=["wipe", "stripes", "blinds"], slow=["slices", "tiles", "halftone", "stripes", "blinds"]),
    "organic": dict(quick=["ink", "tear"], slow=["ink", "liquid", "tear", "swirl"]),
    "digital": dict(quick=["glitch", "mosaic", "scan"], slow=["scan", "mosaic", "glitch"]),
    "violent": dict(quick=["zoom", "whip", "push", "negative"], slow=["zoom", "swoop", "burn"]),
    "plain": dict(quick=["cut"], slow=["cut", "dissolve", "dip"]),
}
MODERN = ("motion", "light", "violent", "plain")                      # what an edit may choose by itself; the others only when somebody asks for them (library.DATED)
# transitions made from what is in the pictures: how much each is wanted when the song is soft (0) and when it is hard (1)
CRAFT = dict(eye=(.9, 1.2), eyeout=(.5, .7), match=(1.5, .9), become=(.9, .7), stay=(.8, 1.1), carry=(.4, 1.3), through=(.7, .8), layers=(.7, .8), burnout=(.5, 1.), **{"pass": (.2, 1.)})
HINTS = {                                                           # names are only a push in one direction
    "hard": dict(drive=.95, families=["motion", "violent"]), "cinematic": dict(drive=.42, families=["light", "plain"], bars=True, fx={}), "dreamy": dict(drive=.16, families=["light", "plain"]),
    "collage": dict(drive=.6, families=["graphic", "organic"], flat=True), "night": dict(drive=.85, families=["motion", "light"]), "clean": dict(drive=.5, families=["plain", "motion"], colour="natural", fx={}, dirt=0.),
}
CELLS = [((1, 1, 1, 1), .75), ((2, 1, 1), .6), ((1, 1, 2), .6), ((.5, .5, 1, 2), .85), ((2, 2), .35), ((4,), .1), ((3, 1), .4), ((1, .5, .5, 2), .8), ((.5, .5, .5, .5, 2), 1.), ((2, .5, .5, 1), .8), ((1, 2, 1), .5), ((.5, 1, .5, 2), .85), ((1.5, .5, 2), .55), ((.5, .5, 1, .5, .5, 1), 1.), ((1.5, 1.5, 1), .6)]
LOUD = ["anton", "bebas", "narrow", "wide", "wide-italic"]; SOFT = ["serif", "serif-italic", "serif-light", "roman", "wide"]; QUIET = ["serif-italic", "serif", "serif-light", "sans", "roman", "wide", "narrow"]
KEYS = {"base", "drive", "dark", "families", "cuts", "slow", "phrases", "weights", "pace", "hits", "colour", "palette", "looks", "font", "line", "word", "text", "bars", "flat", "fx", "drop", "accent", "craft", "velocity", "breath", "moves", "light", "camera", "shutter", "dirt", "build", "mix", "natural"}


def hexa(h, s, v): return "#%02x%02x%02x" % tuple(int(round(255 * min(1, max(0, c)))) for c in colorsys.hsv_to_rgb(h % 1, min(1, max(0, s)), min(1, max(0, v))))


def hsv(c): c = c.lstrip("#"); return colorsys.rgb_to_hsv(*(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)))


def traits(song, shots, a=0., b=1e9) -> dict:
    """What the material is like, each 0..1."""
    S = [s for s in song["sections"] if s["end"] > a and s["start"] < b] or song["sections"]; w = np.array([min(b, s["end"]) - max(a, s["start"]) for s in S]).clip(.01); en = float(np.average([s["energy"] for s in S], weights=w)); beats = max(1, (min(b, song["duration"]) - a) * song["bpm"] / 60)
    dr = sum(h["s"] for h in song["hits"] if a <= h["t"] < b and h["kind"] in ("kick", "snare")) / beats; m = song["mood"]; act = float(np.mean([s["action"] for s in shots])) if shots else .3
    f = lambda k, d: float(np.mean([s[k] for s in shots])) if shots else d
    return dict(drive=float(np.clip(.8 * m["arousal"] + .3 * (en - .5) + .1 * (min(1, dr) - .5) + .15 * (act - .3) + .08, .03, 1)), dark=float(np.clip(1 - m["valence"], 0, 1)), stills=float(np.mean([s["kind"] != "video" for s in shots])) if shots else 0., light=f("light", .4), sat=f("sat", .4), warm=f("warm", 0.), bright=float(m.get("brightness", .4)))


def invent(song, shots, seed=7, given=None, a=0., b=1e9, size=(1920, 1080)) -> dict:
    """A complete style. `given` is a name, or settings that must be kept; the rest is invented around them."""
    g = dict(base=given) if isinstance(given, str) else dict(given or {}); base = g.get("base") or "auto"
    if base != "auto" and base not in HINTS: raise ValueError(f"unknown style '{base}'. Describe one with settings instead, or use {', '.join(['auto', *HINTS])} as a starting point")
    bad = set(g) - KEYS
    if bad: raise ValueError(f"unknown style setting {sorted(bad)}. Settings: {', '.join(sorted(KEYS))}")
    g = {**HINTS.get(base, {}), **{k: v for k, v in g.items() if v is not None}}; R = random.Random(f"{seed}|{song.get('path', '')[-24:]}|{base}|{len(shots)}"); T = traits(song, shots, a, b)
    dv = float(g.get("drive", T["drive"])); dv = min(1, max(0, dv + R.uniform(-.06, .06))); dk = float(g.get("dark", T["dark"])); pick = lambda d: R.choices(list(d), [max(.001, v) for v in d.values()])[0]

    # the cuts: one main family and one that contradicts it, never the whole toolbox
    fam = g.get("families")
    if not fam:
        w = dict(motion=.08 + 1.9 * dv * dv, light=1.7 * (1 - dv) + .15, violent=1.9 * dv * dv * dk, plain=.5 + .4 * (1 - dv)); f0 = pick(w); w[f0] = 0; fam = [f0, pick(w)]
    bad = [f for f in fam if f not in FAMILIES]
    if bad: raise ValueError(f"unknown family {bad}. Use {', '.join(FAMILIES)}")
    some = lambda L, n: R.sample(L, min(n, len(L)))
    if g.get("cuts"): quick = [c for c in g["cuts"]]; slow = g.get("slow") or quick
    else:
        quick = some(FAMILIES[fam[0]]["quick"], R.choice([2, 3, 3, 4])) + [c for f in fam[1:] for c in some(FAMILIES[f]["quick"], R.choice([1, 1, 2]))]; long = some(FAMILIES[fam[0]]["slow"], 3) + [c for f in fam[1:] for c in some(FAMILIES[f]["slow"], 1)]
        slow = g.get("slow") or (long if dv < .5 else some(FAMILIES["light"]["slow"], 2) + long[:2])
        quick = list(dict.fromkeys(quick)); slow = list(dict.fromkeys(slow))
    # rhythm: a few patterns that belong together
    ph = {}; W = {}
    if g.get("phrases"):
        for n, p in g["phrases"].items(): ph[n] = [(float(x[0]), x[1] if len(x) > 1 else "cut", dict(x[2]) if len(x) > 2 else {}) for x in p]; W[n] = float((g.get("weights") or {}).get(n, 1))
    else:
        cl = [(c, max(.02, 1.2 - 2.2 * abs(k - dv))) for c, k in CELLS]; plain = R.uniform(.25, .6) if fam[0] != "plain" else .9; flat = g.get("flat"); panes = "graphic" in fam or R.random() < .16; heavy = [c for c in slow if c in ("swoop", "zoom", "burn", "slices", "shatter", "liquid", "tiles", "strip", "tear", "echo", "swirl", "scan", "halftone")]
        for n in range(R.choice([6, 7, 8, 9])):
            c = R.choices([x[0] for x in cl], [x[1] for x in cl])[0]; p = []; step = R.random() < .3 + .25 * dv; run = 0; big = max(c)
            for i, u in enumerate(c):
                o = {}; k = "cut"
                if u >= 2 and R.random() < .75: o["ramp"] = 1
                if i == 0 or u >= 1 and R.random() > plain: k = R.choice(quick)
                if u >= 2 and heavy and R.random() < .3: k = R.choice(heavy)
                if u <= .5: k = "cut"; run += 1; o.update(same=min(3, run - 1)) if step and run > 1 else None
                else: run = 0
                p.append((u, k, {q: v for q, v in o.items() if v}))
            nm = "-".join(f"{u:g}" for u in c) + " " + "/".join(dict.fromkeys(x[1] for x in p if x[1] != "cut"))
            ph[nm.strip()] = p; W[nm.strip()] = R.uniform(.7, 2.4)
        if panes: ph["split"] = [(3, "cut", {"panes": R.choice([2, 3, 3, 4])}), (1, R.choice(quick), {})]; W["split"] = R.uniform(.5, 1.6)
        if flat or (flat is None and (T["stills"] > .5 or "graphic" in fam) and R.random() < .6): n = R.choice([1, 2]); ph["cutout"] = [(1, "cut", {"flat": 1})] * n + [(4 - n, R.choice(quick), {"ramp": 1})]; W["cutout"] = R.uniform(.8, 2.)
    lk, cols, scheme = colours(R, T, dv, dk, g)
    # type
    font = g.get("font") or R.choice(LOUD if dv > .55 else SOFT if dv < .35 else LOUD + SOFT)
    if not g.get("font") and dk > .65 and dv > .6 and R.random() < .12: font = "blackletter"
    line = g.get("line") or R.choice([f for f in QUIET if f != font]); por = size[1] > size[0]
    anim = lambda L: R.choice(L); out = lambda: dict(type=anim(["zoom", "whip", "blur", "flicker"] if dv > .5 else ["blur", "fade", "track"]), dur=.18)
    word = dict(fill=[cols["light"], cols["main"]], **R.choice([dict(fit="frame", layer="behind"), dict(fit="frame", layer="behind"), dict(fit="width", layer="behind"), dict(fit="width", layer="behind", stretch=[1, R.choice([1.3, 1.7])]), dict(fit="width", layer="front", blend=R.choice(["glass", "difference"]), pos=[.5, R.choice([.5, .72, .28])], glow=0), dict(size=.2 if not por else .11, layer="behind", tracking=R.choice([0, .08]), pos=[R.choice([.3, .7]), .5])]))
    word["in"] = dict(type=anim(["slam", "slam", "whip", "flicker", "scatter", "drop"] if dv > .5 else ["track", "rise", "blur", "letters"]), dur=.28 if dv > .5 else .6); word["out"] = out()
    text = dict(**R.choice([{}, {}, dict(upper=True, tracking=.16, _k=.62), dict(tracking=.04), dict(upper=False)])); text["in"] = anim([dict(type="letters", dur=.5, stagger=.02), dict(type="rise", dur=.5, stagger=.015), dict(type="track", dur=.7), dict(type="blur", dur=.4), dict(type="fade", dur=.5), dict(type="type", dur=.12, stagger=.035)]); text["out"] = anim(["blur", "fade", "track"])
    # texture and impact
    fx = g.get("fx")
    if fx is None:
        fx = {}
        if R.random() < .08 + .3 * ("graphic" in fam or "digital" in fam):
            k = R.choice(["print", "halftone", "poster", "sketch", "tint"] if "graphic" in fam or "organic" in fam else ["vhs", "crt", "tint", "thermal"] if "digital" in fam else ["tint", "trail"]); fx[R.choice(["accent", "accent", "end" if k in ("sketch", "tint", "print") else "accent"])] = dict(type=k, amount=1., color=cols["main"])
    elif isinstance(fx, str) or "type" in fx: fx = {"all": fx}
    drop = g.get("drop") or R.choice([["flash", "punch", "shake"], ["negative", "punch", "shake"], ["radial", "punch"], ["ink", "shake", "punch"], ["flash", "radial"], ["edge", "punch"], ["punch", "shake"]] if dv > .45 else [["flash"], ["flare", "punch"], ["punch"], ["dim"]])
    hv = g.get("hits", round(max(0., dv * 1.25 - .15) * R.uniform(.85, 1.15), 2)); mv = {k: R.uniform(.2, 1) for k in ("push", "pull", "left", "right", "drift", "tilt")}; mv["push"] += .8
    # three or four transitions of its own craft, and one way light answers round a figure
    craft = g.get("craft")
    if craft is None:
        w = {k: a + (b - a) * dv for k, (a, b) in CRAFT.items()}; craft = {}
        for _ in range(R.choice([3, 4, 4])): k = pick(w); craft[k] = round(R.uniform(.7, 1.3), 2); w.pop(k)
    elif not isinstance(craft, dict): craft = {k: 1. for k in ([craft] if isinstance(craft, str) else craft or [])}
    glow = R.choice(["outline", "backlight", "ghosts", "cutout", None]) if dv > .35 else R.choice(["backlight", None, None])
    heard = natural.amounts(g.get("natural"), random.Random(f"{seed}|sound|{len(shots)}"), dv)
    return dict(name=base, natural=heard, drive=dv, traits=T, pace=float(g.get("pace", 1.95 - 1.1 * dv)), hits=float(hv), phrases=ph, fast=W, families=fam, quick=quick, slow=slow, looks=lk, colours=cols, scheme=scheme, font=font, line=line, word={**word, **(g.get("word") or {})}, text={**text, **(g.get("text") or {})}, fx=fx, drop=drop, mix=float(g.get("mix", .5 if g.get("cuts") else round(R.choice([.1, .16, .22, .28, .36, .45]) * (.4 if fam[0] == "plain" else 1), 2))),
                craft=craft, craft_amount=0. if fam == ["plain"] and not g.get("craft") else round(R.uniform(.55, 1.), 2), glow=[glow, cols["main"]] if glow else None, velocity=bool(g.get("velocity", dv > .4 and R.random() < .55)),
                accent=g.get("accent", R.choice(["ink", "negative", "edge", "flash", "radial", "none"]) if dv > .5 else "none"), light_max=round(float(g.get("light", .47 - .13 * dk * (.5 + .5 * dv) + (.06 if T["stills"] > .5 else 0))), 3), breath=g.get("breath", R.choice(["black", "black", "black", "white" if T["light"] > .45 else "black", "still"]) if dv > .25 else "none"), moves=g.get("moves") or mv,
                build=g.get("build") or [c if c in ("whip", "push", "pull", "roll", "zoom", "wipe", "glitch", "drop") else "cut" for c in (quick * 2)[:2]], flat=(g["flat"] if isinstance(g.get("flat"), list) else [cols["main"], cols["dark"], cols["light"], cols["second"]]), camera=g.get("camera") or dict(handheld=round(R.uniform(.05, .5), 2)), shutter=float(g.get("shutter", round(R.uniform(.5, .95), 2))),
                bars=((0. if size[0] > 2 * size[1] else R.choice([.08, .115, .13])) if g["bars"] is True else float(g["bars"] or 0)) if "bars" in g else (R.choice([.08, .115]) if dv < .5 and size[1] < size[0] < 2 * size[1] and R.random() < .45 else 0.))


def colours(R, T, dv, dk, g):
    """Three connected looks (quiet, hot, end) from one small palette."""
    pal = g.get("palette")
    if pal: H = [hsv(c) for c in pal if hsv(c)[1] > .25 and hsv(c)[2] > .3] or [hsv(pal[0])]; h0 = H[0][0]; h1 = H[1][0] if len(H) > 1 else (h0 + .08) % 1; scheme = "given"     # the first strong colour leads, the second answers
    else:
        warm = R.random() < (.25 + .5 * (T["warm"] > .05) + .2 * (1 - dk)); h0 = R.choice([.0, .02, .05, .08, .11, .13] if warm else [.33, .45, .5, .55, .58, .62, .72, .83, .93]); h0 = (h0 + R.uniform(-.02, .02)) % 1; scheme = R.choice(["opposite", "neighbours", "one colour", "split"]); h1 = (h0 + dict(opposite=.5, neighbours=R.choice([-.09, .09]), split=R.choice([.42, .58])).get(scheme, .0)) % 1
    if pal: c = sorted(pal, key=lambda c: hsv(c)[2] * (1 - .4 * hsv(c)[1])); strong = [q for q in pal if hsv(q)[1] > .25 and hsv(q)[2] > .3] or pal; cols = dict(main=strong[0], second=strong[1] if len(strong) > 1 else c[len(c) // 2], dark=c[0] if hsv(c[0])[2] < .35 else hexa(h0, .5, .06), light=c[-1] if hsv(c[-1])[2] > .75 else hexa(h1, .08, .97))
    else: cols = dict(main=hexa(h0, R.uniform(.62, .95), R.uniform(.72, .95)), second=hexa(h1, R.uniform(.35, .8), R.uniform(.5, .85)), dark=hexa(h1, .55, .055), light=hexa(h0, R.uniform(.03, .16), .98))
    dirt = float(g.get("dirt", R.choice([.3, .6, 1., 1.3]))); wm = lambda h: 1. if h < .17 or h > .92 else -1. if .42 < h < .72 else 0.
    def make(kind, h, k):
        L = dict(con=R.uniform(.14, .40) + .06 * dv, bloom=R.uniform(.25, .7), halation=R.uniform(.05, .45), halC=hexa(h, .8, 1), grain=round(dirt * R.uniform(.2, .55), 2), vignette=R.uniform(.15, .5), ca=round(R.choice([0, .08, .2, .5 if dv > .7 else .1]), 2), dust=round(max(0, dirt * R.uniform(-.2, .4)), 2), partC=hexa(h, .3, 1))
        veil = lambda a, b: dict(duo=R.uniform(a, b), d0=hexa(h + R.choice([0, .5]), .8, .04), d1=hexa(h, R.uniform(.45, .75), R.uniform(.45, .6)), d2=hexa(h, .12, 1))
        if kind == "natural": L.update(con=R.uniform(.08, .2), sat=R.uniform(1.0, 1.14), bloom=.2, halation=.05)
        elif kind == "wash": L.update(sat=R.uniform(.7, 1.), temp=.3 * wm(h), **veil(.2, .42), shA=hexa(h + .5, .9, .10), hiA=hexa(h, .8, .12), split=1.)
        elif kind == "duo": o = h1 if h == h0 else h0; L.update(sat=.7, duo=R.uniform(.45, .75), d0=hexa(h if scheme == "one colour" else o, .85, .07), d1=hexa(h, R.uniform(.65, .9), R.uniform(.5, .7)), d2=hexa(o if scheme in ("given", "opposite", "split") else h, .22, 1))
        elif kind == "mono": L.update(sat=0., con=R.uniform(.35, .6), crisp=.45, shA=hexa(h, .8, .05), split=.6)
        elif kind == "faded": L.update(con=R.uniform(.02, .12), sat=R.uniform(.6, .85), lift=R.uniform(.05, .1), temp=.2 * wm(h), leak=R.choice([0, 0, .25]), shA=hexa(h, .8, .06), split=.8)
        elif kind == "rich": L.update(con=R.uniform(.28, .4), sat=R.uniform(1.02, 1.25), **veil(.08, .3), shA=hexa(h + .5, .9, .09), hiA=hexa(h, .7, .08), split=1., embers=round(R.choice([0, 0, 0, .5]) if wm(h) > 0 and dv > .6 else 0, 2))
        return {q: round(v, 3) if isinstance(v, float) else v for q, v in L.items()}
    mode = g.get("colour")
    if mode not in (None, "natural", "wash", "duo", "mono", "faded", "rich"): raise ValueError("colour is natural, wash, duo, mono, faded or rich")
    q = mode or R.choices(["wash", "duo", "faded", "mono", "natural"], [1.2, 1. if T["light"] < .6 else .5, 1.1 if dv < .7 else .4, .5, .6])[0]; h = mode or R.choices(["rich", "wash", "duo", "natural", "mono"], [1.4, 1.1, .8 * (dv > .4), .5 + .4 * (T["stills"] > .5), .35])[0]
    if q == h == "mono" and not mode: h = "duo"
    e = mode or R.choice([q, q, h, "mono"]); own = g.get("looks") or {}
    lk = dict(quiet=make(q, h1, 0), hot=make(h, h0, 1), end=make(e, R.choice([h0, h1]), 2)); return {**lk, **own}, cols, scheme


def tell(st) -> dict:
    """The invented style in words, so whoever directs can keep it or change one thing."""
    kind = lambda L: L if isinstance(L, str) else L.get("preset") or ("one colour" if L.get("duo", 0) > .43 else "black and white" if L.get("sat") == 0 else "natural colour" if not L.get("split") else "tinted shadows and lights" if not L.get("lift") else "faded film")
    return dict(craft=st["craft"], craft_amount=st["craft_amount"], glow=st["glow"], velocity=st["velocity"], natural=st["natural"], based_on=st["name"], drive=round(st["drive"], 2), cut_families=st["families"], fast_cuts=st["quick"], slow_cuts=st["slow"], rhythms=list(st["phrases"]), palette=list(st["colours"].values()), looks={k: kind(v) for k, v in st["looks"].items()}, fonts=[st["font"], st["line"]], fx=st["fx"], drop=st["drop"], breath=st["breath"])
