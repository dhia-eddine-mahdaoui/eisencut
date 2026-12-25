"""Transitions and effects written as small shaders. Everything here can be replaced or extended by an edit's own.

The first line of a shader says what it does, the second what it needs:
    dur, before      its length in seconds and the share of it before the cut
    family           what it belongs with
    figure, clean    which figures it wants cut out (1 the leaving shot, 2 the arriving, 3 both) and which worlds without theirs
    needs            what suit.py must find in the pictures first: eye, eye_in, pair, figure, figure_in, figures (one takes the place of the other), two (both move out of the picture), door (a figure the next shot stands out in)
    without          the transition used instead when that is missing
"""
from __future__ import annotations
import hashlib, json, re
from pathlib import Path

D = Path(__file__).parent / "shaders"


def _value(v):
    try: return float(v)
    except ValueError: return v


def _read(kind):
    out = {}
    for f in sorted((D / kind).glob("*.glsl")):
        s = f.read_text("utf8"); h = s.split("\n"); tags = re.findall(r"(\w+)=([\w.]+)", h[1]) if h[1].startswith("//") else []
        out[f.stem] = dict(glsl=s, about=h[0].lstrip("/ "), **{k: _value(v) for k, v in tags})
    return out


CUTS, FX = _read("cuts"), _read("fx")
# Older transitions that give an edit the look of a slide show. They stay available by name, for old projects and for whoever wants one.
DATED = {"blinds", "tiles", "stripes", "wipe", "slices", "scan", "mosaic", "strip", "mirror", "halftone", "tear", "swirl", "liquid", "iris", "portal", "glitch", "shatter", "ink", "luma", "echo", "subject", "spin", "drop", "shake"}
FAMILIES = {"through": "Through", "figure": "People", "match": "Match", "camera": "Camera", "light": "Light"}
BUILT_IN = dict(whip=("Camera", "Fast blurred pan"), push=("Camera", "Rush forward into the next shot"), pull=("Camera", "Rush back out of the shot"), roll=("Camera", "The camera rolls over"),
                dissolve=("Light", "Cross dissolve"), flash=("Light", "White flash"), dip=("Light", "Through black"), defocus=("Light", "Out of focus and back"), burn=("Light", "Film burns through"), leak=("Light", "Warm light floods in"), negative=("Light", "Two negative frames"),
                spin=("Classic", "Full rotation"), drop=("Classic", "Falls into place"), shake=("Classic", "Camera shake"), subject=("Classic", "The next figure lands as a white shape"), luma=("Classic", "Bright parts arrive first"), ink=("Classic", "Ink runs down"), portal=("Classic", "Through an opening on the subject"), iris=("Classic", "Opening circle"), slices=("Classic", "Sliding panels"), wipe=("Classic", "Edge wipe"), glitch=("Classic", "Signal breaks"))


def group(name) -> tuple[str, str]:
    """Where the window lists a transition, and what it says about it."""
    if name in BUILT_IN: return BUILT_IN[name]
    q = CUTS.get(name, {}); return ("Classic" if name in DATED else FAMILIES.get(q.get("family"), "More")), q.get("about", "")


def own(plan, name) -> dict:
    """What the first lines of a transition say, for an edit's own ones as well."""
    v = (plan.get("transitions") or {}).get(name); return (v if isinstance(v, dict) else {}) if v is not None else CUTS.get(name, {})


def _own_fx(plan, name) -> dict:
    v = (plan.get("effects") or {}).get(name); return (v if isinstance(v, dict) else {}) if v is not None else FX.get(name, {})


def _type(c): return (c.get("cut") or {}).get("type", "cut")


def sight(plan, i) -> str:
    """What a measurement for the cut into clip i was made on. When any of it changes, it has to be made again."""
    C = plan["clips"]; keys = ("src", "start", "end", "in", "speed", "zoom", "focus", "move", "rotate", "reverse", "fit", "hold", "depth")
    return hashlib.md5(json.dumps([plan.get("size"), _type(C[i]), *([Path(str(c.get(k))).name if k == "src" else c.get(k) for k in keys] for c in C[max(0, i - 1):i + 1])], default=str).encode()).hexdigest()[:8]


def around(plan, i) -> bool:
    """Does an effect on clip i work round its figure?"""
    c = plan["clips"][i]; return any(_own_fx(plan, n).get("figure") for n, _ in names(c.get("fx"))) or any(_own_fx(plan, h.get("type")).get("figure") and h["t"] < c["end"] and h["t"] + h.get("dur", .3) > c["start"] for h in plan.get("hits") or [])


def wants_figure(plan, i) -> bool:
    """Must the figure of clip i be cut out for a transition beside it or an effect on it?"""
    C = plan["clips"]; bits = lambda j: int(own(plan, _type(C[j])).get("figure", 0)) if 0 < j < len(C) else 0
    return bool(bits(i) & 2 or bits(i + 1) & 1) or around(plan, i)


def settle(plan, figures=True) -> dict:
    """The plan with every transition that cannot be shown replaced by its stand-in. `figures`: can figures be cut out on this computer?"""
    out = []; same = True
    for i, c in enumerate(plan["clips"]):
        k = _type(c); q = own(plan, k); n = c
        if i and q.get("needs") and (c["cut"].get("fits") is False or c["cut"].get("seen") != sight(plan, i)) or q.get("figure") and not figures: n = dict(c, cut=instead(plan, c["cut"]))
        elif q.get("dir") and "dir" not in c["cut"]: n = dict(c, cut=dict(c["cut"], dir=q["dir"]))
        if not figures and any(_own_fx(plan, x).get("figure") for x, _ in names(c.get("fx"))): n = {**n, "fx": [x for x in (c["fx"] if isinstance(c["fx"], list) else [c["fx"]]) if not _own_fx(plan, names(x)[0][0]).get("figure")]}
        out.append(n); same &= n is c
    H = plan.get("hits") or []; keep = H if figures else [h for h in H if not _own_fx(plan, h.get("type")).get("figure")]
    return plan if same and len(keep) == len(H) else dict(plan, clips=out, hits=keep)


def instead(plan, cut) -> dict:
    """The plainer transition that stands in for one that found nothing to work with."""
    k = own(plan, cut.get("type")).get("without", "cut"); seen = set()
    while own(plan, k).get("needs") and k not in seen: seen.add(k); k = own(plan, k).get("without", "cut")
    return {"type": k, **{x: cut[x] for x in ("dir", "amount") if x in cut}}


def transitions(plan) -> dict:
    """The transition shaders this plan can use: its own first, then the library's."""
    mine = {k: v if isinstance(v, dict) else {"glsl": v} for k, v in (plan.get("transitions") or {}).items()}; use = {_type(c) for c in plan.get("clips", [])}
    return {**{k: v for k, v in CUTS.items() if k in use}, **mine}


def effects(plan) -> dict:
    mine = {k: v if isinstance(v, dict) else {"glsl": v} for k, v in (plan.get("effects") or {}).items()}; use = {h.get("type") for h in plan.get("hits", [])}
    for c in plan.get("clips", []): use |= {n for n, _ in names(c.get("fx"))}
    return {**{k: v for k, v in FX.items() if k in use}, **mine}


def names(fx) -> list[tuple[str, float]]:
    """A clip's `fx` in any of its short forms, as (name, amount)."""
    if not fx: return []
    return [(x, 1.) if isinstance(x, str) else (x.get("type", ""), float(x.get("amount", 1))) for x in (fx if isinstance(fx, list) else [fx])]
