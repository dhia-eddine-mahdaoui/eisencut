"""Animated type: glyph sprites laid out in frame space, each with its own motion, blur and colour."""
from __future__ import annotations
import functools, math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FD = Path(__file__).parent / "fonts"
# name: (file, variation axes)
FONTS = {"anton": ("Anton-Regular.ttf", None), "bebas": ("BebasNeue-Regular.ttf", None),
         "serif": ("PlayfairDisplay-VF.ttf", {"wght": 700}), "serif-italic": ("PlayfairDisplay-Italic-VF.ttf", {"wght": 700}),
         "serif-light": ("PlayfairDisplay-VF.ttf", {"wght": 400}), "wide": ("Archivo-VF.ttf", {"wdth": 125, "wght": 850}),
         "wide-italic": ("Archivo-Italic-VF.ttf", {"wdth": 125, "wght": 800}), "sans": ("Archivo-VF.ttf", {"wdth": 100, "wght": 600}),
         "narrow": ("Archivo-VF.ttf", {"wdth": 62, "wght": 800}), "roman": ("Cinzel-VF.ttf", {"wght": 600}), "blackletter": ("UnifrakturCook-Bold.ttf", None)}


def rgb(c, default=(1, 1, 1)):
    if c is None:
        return tuple(default)
    if isinstance(c, str):
        c = c.lstrip("#"); c = "".join(x * 2 for x in c) if len(c) == 3 else c
        return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(float(v) for v in c[:3])


@functools.lru_cache(64)
def font(name: str, px: int):
    f, ax = FONTS.get(name, (name, None)); p = FD / f if (FD / f).exists() else Path(f)
    if not p.exists():
        raise ValueError(f"unknown font '{name}'. Use one of {', '.join(FONTS)} or a path to a .ttf/.otf file")
    F = ImageFont.truetype(str(p), px)
    if ax:
        order = [a["name"].decode() if isinstance(a["name"], bytes) else a["name"] for a in F.get_variation_axes()]
        d = {"Weight": "wght", "Width": "wdth"}
        F.set_variation_by_axes([ax.get(d.get(n, n), a["default"]) for n, a in zip(order, F.get_variation_axes())])
    return F


class TextLayer:
    def __init__(self, s: dict, W: int, H: int, seed=0):
        self.s, self.W, self.H, self.asp = s, W, H, W / H
        self.t0, self.t1 = float(s["start"]), float(s["end"]); self.behind = s.get("layer") == "behind"
        self.seed = seed; self._layout()

    def _layout(self):
        s, H = self.s, self.H; txt = str(s["text"]); fn = s.get("font", "anton")
        if s.get("upper", fn in ("anton", "bebas", "wide", "narrow")):
            txt = txt.upper()
        lines = txt.split("\n"); size = float(s.get("size", .12)); tr = float(s.get("tracking", 0)); lead = float(s.get("leading", 1.12))
        ref = font(fn, 400); bb = ref.getbbox("H"); cap = (bb[3] - bb[1]) / 400
        st = s.get("stretch", [1, 1]); st = [st, 1] if isinstance(st, (int, float)) else st
        px = int(np.clip(size * H / cap * max(1, min(st[1], 2.2)), 24, 900)); u = size / cap / px  # frame units per font pixel at stretch 1
        F = font(fn, px); capx = cap * px; asc = F.getbbox("H")[1]
        G = []; w = 0; rows = []
        for li, ln in enumerate(lines):
            wx = []; k0 = len(G)
            for i, ch in enumerate(ln):
                if ch == " ":
                    if i and ln[i - 1] != " ":
                        w += 1
                    continue
                x = F.getlength(ln[:i + 1]) - F.getlength(ch) + i * tr * px; G.append(dict(ch=ch, x=x, li=li, w=w)); wx.append(x)
            if ln.strip():
                w += 1
            rows.append((k0, len(G), F.getlength(ln.rstrip()) + max(0, len(ln.rstrip()) - 1) * tr * px))
        self.nw = w; mw = max(r[2] for r in rows) or 1
        sx, sy = st
        fit = s.get("fit"); m = float(s.get("margin", .04)); self.over = mw * u * sx / (self.asp - 2 * m)      # above 1: too long for the frame, so it is squeezed
        if fit in ("width", "frame"):
            sx = (self.asp - 2 * m) / (mw * u)
            if s.get("stretch") is None and fit == "width":
                sy = sx
        if fit == "frame":
            sy = (1 - 2 * max(m, .06)) / ((capx + (len(lines) - 1) * capx * lead) * u)
        elif mw * u * sx > self.asp - 2 * m:                      # never run off the frame
            k = (self.asp - 2 * m) / (mw * u * sx); sx *= k; sy *= k
        px_, py = [.5, .78] if s.get("pos") == "auto" else s.get("pos", [.5, .5]); al = s.get("align", "center"); X = (px_ - .5) * self.asp; Y = py - .5
        if fit in ("width", "frame"):
            X = 0; al = "center"
        th = (capx + (len(lines) - 1) * capx * lead) * u * sy
        if fit == "width":                                          # wide but never taller than the frame
            if th > .8: k = .8 / th; sx *= k; sy *= k; th = .8
            Y = min(max(Y, -.45 + th / 2), .45 - th / 2)
        self.tall = sy / sx                                         # above 3 or so, letters turn into stripes
        # atlas
        pad = max(6, int(px * .22)); ims = {}
        for g in G:
            if g["ch"] not in ims:
                b = F.getbbox(g["ch"]); im = Image.new("L", (b[2] - b[0] + 2 * pad, b[3] - b[1] + 2 * pad), 0)
                ImageDraw.Draw(im).text((pad - b[0], pad - b[1]), g["ch"], font=F, fill=255); ims[g["ch"]] = (im, b)
        AW = int(min(8192, max(max(i.width for i, _ in ims.values()) if ims else 8, math.sqrt(sum(i.width * i.height for i, _ in ims.values()) + 1) * 1.25)))
        x = y = rh = 0; place = {}
        for c, (im, b) in sorted(ims.items(), key=lambda q: -q[1][0].height):
            if x + im.width > AW:
                x, y, rh = 0, y + rh, 0
            place[c] = (x, y); x += im.width; rh = max(rh, im.height)
        AH = max(8, y + rh); A = Image.new("L", (AW, AH), 0)
        for c, (im, b) in ims.items():
            A.paste(im, place[c])
        self.atlas = np.array(A); self.AW, self.AH = AW, AH
        for g in G:
            k0, k1, lw = rows[g["li"]]; im, b = ims[g["ch"]]
            ox = X - (lw / 2 if al == "center" else lw if al == "right" else 0) * u * sx
            x0 = ox + (g["x"] + b[0] - pad) * u * sx; yb = Y - th / 2 + (g["li"] * capx * lead) * u * sy
            y0 = yb + (b[1] - asc - pad) * u * sy
            g["r"] = (x0, y0, x0 + im.width * u * sx, y0 + im.height * u * sy); a, c = place[g["ch"]]
            g["uv"] = (a / AW, c / AH, (a + im.width) / AW, (c + im.height) / AH); g["cy"] = (yb, yb + capx * u * sy)
        self.G = G; self.u2 = (1 / (u * sx * AW), 1 / (u * sy * AH)) if G else (1, 1)
        self.center = (X if al == "center" else X + (mw * u * sx / 2) * (1 if al == "left" else -1), Y); self.th = th; self.wid = mw * u * sx
        self.box = [round(self.center[0] / self.asp + .5 - self.wid / self.asp / 2, 3), round(Y + .5 - th / 2, 3), round(self.center[0] / self.asp + .5 + self.wid / self.asp / 2, 3), round(Y + .5 + th / 2, 3)]
        f = s.get("fill", "#ffffff")
        cols = f if isinstance(f, list) else [f, f]
        self.top, self.bot = rgb(cols[0]), rgb(cols[-1])
        ac = s.get("accent") or {}; self.accent = {int(k): rgb(v) for k, v in ac.items()} if isinstance(ac, dict) else {}
        wt = s.get("words")
        self.wt = [float(v) for v in wt] if wt else None

    def layout(self) -> dict:
        """What the renderer needs: where each letter sits and where it is in the atlas."""
        return dict(glyphs=[dict(r=list(map(float, g["r"])), uv=list(map(float, g["uv"])), cy=list(map(float, g["cy"])), w=g["w"]) for g in self.G], center=list(map(float, self.center)), u2=list(map(float, self.u2)), atlas=[self.AW, self.AH] if self.G else [0, 0])
