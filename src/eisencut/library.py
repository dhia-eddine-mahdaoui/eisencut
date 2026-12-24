"""Transitions and effects written as small shaders. Everything here can be replaced or extended by an edit's own."""
from __future__ import annotations
import re
from pathlib import Path

D = Path(__file__).parent / "shaders"


def _read(kind):
    out = {}
    for f in sorted((D / kind).glob("*.glsl")):
        s = f.read_text("utf8"); h = s.split("\n"); m = dict(re.findall(r"(\w+)=([\d.]+)", h[1])) if kind == "cuts" else {}
        out[f.stem] = dict(glsl=s, about=h[0].lstrip("/ "), **{k: float(v) for k, v in m.items()})
    return out


CUTS, FX = _read("cuts"), _read("fx")


def transitions(plan) -> dict:
    """The transition shaders this plan can use: its own first, then the library's."""
    own = {k: v if isinstance(v, dict) else {"glsl": v} for k, v in (plan.get("transitions") or {}).items()}; use = {(c.get("cut") or {}).get("type") for c in plan.get("clips", [])}
    return {**{k: v for k, v in CUTS.items() if k in use}, **own}


def effects(plan) -> dict:
    own = {k: v if isinstance(v, dict) else {"glsl": v} for k, v in (plan.get("effects") or {}).items()}; use = {h.get("type") for h in plan.get("hits", [])}
    for c in plan.get("clips", []): use |= {n for n, _ in names(c.get("fx"))}
    return {**{k: v for k, v in FX.items() if k in use}, **own}


def names(fx) -> list[tuple[str, float]]:
    """A clip's `fx` in any of its short forms, as (name, amount)."""
    if not fx: return []
    return [(x, 1.) if isinstance(x, str) else (x.get("type", ""), float(x.get("amount", 1))) for x in (fx if isinstance(fx, list) else [fx])]
