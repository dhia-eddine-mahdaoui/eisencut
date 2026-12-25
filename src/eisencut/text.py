"""Animated type: glyph sprites laid out in frame space, each with its own motion, blur and colour."""
from __future__ import annotations
import functools, math, re
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FD = Path(__file__).parent / "fonts"
# name: (file, variation axes)
FONTS = {"anton": ("Anton-Regular.ttf", None), "bebas": ("BebasNeue-Regular.ttf", None),
         "serif": ("PlayfairDisplay-VF.ttf", {"wght": 700}), "serif-italic": ("PlayfairDisplay-Italic-VF.ttf", {"wght": 700}),
         "serif-light": ("PlayfairDisplay-VF.ttf", {"wght": 400}), "wide": ("Archivo-VF.ttf", {"wdth": 125, "wght": 850}),
         "wide-italic": ("Archivo-Italic-VF.ttf", {"wdth": 125, "wght": 800}), "sans": ("Archivo-VF.ttf", {"wdth": 100, "wght": 600}),
         "heavy": ("Archivo-VF.ttf", {"wdth": 90, "wght": 860}), "light": ("Archivo-VF.ttf", {"wdth": 100, "wght": 340}),
         "narrow": ("Archivo-VF.ttf", {"wdth": 62, "wght": 800}), "roman": ("Cinzel-VF.ttf", {"wght": 600}), "blackletter": ("UnifrakturCook-Bold.ttf", None)}
CAPS = ("anton", "bebas", "wide", "narrow")                         # faces that are set in capitals unless told otherwise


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


@functools.lru_cache(256)
def cap(name: str, px: int = 400) -> tuple[float, float]:
    """Height of a capital as a share of the font size, and where its top lies in pixels."""
    b = font(name, px).getbbox("H"); return (b[3] - b[1]) / px, b[1]


class TextLayer:
    def __init__(self, s: dict, W: int, H: int, seed=0):
        self.s, self.W, self.H, self.asp = s, W, H, W / H
        self.t0, self.t1 = float(s["start"]), float(s["end"]); self.behind = s.get("layer") == "behind"
        self.seed = seed; self._layout()

    def _layout(self):
        """Rows of words around one point. `styles` gives single words their own face, size or colour; with fit "block" every row is as wide as the others."""
        s, H, asp = self.s, self.H, self.asp; fn = s.get("font", "anton"); size = float(s.get("size", .12)); tr = float(s.get("tracking", 0)); up = s.get("upper"); own = {int(k): v for k, v in (s.get("styles") or {}).items()}; fit = s.get("fit"); m = float(s.get("margin", .04)); lines = str(s["text"]).split("\n")
        st = s.get("stretch", [1, 1]); st = [st, 1] if isinstance(st, (int, float)) else st; big = max(1, min(st[1], 2.2)); block = fit == "block"; R = []; w = 0; seen = 0
        for ln in lines:                                            # a row is runs of words that look alike
            row = []
            for tok in re.findall(r"\s+|\S+", ln):
                if tok.isspace():
                    if row: row[-1]["t"] += tok; w += 1; seen = 1
                    continue
                q = own.get(w) or {}; f = q.get("font", fn); u = q.get("upper", up if up is not None else f in CAPS); tok = tok.upper() if u else tok; look = (f, float(q.get("size", 1)), bool(q.get("hollow")), w if q.get("fill") else -1)
                if row and row[-1]["look"] == look: row[-1]["t"] += tok
                else: row.append(dict(look=look, t=tok, w=w))
                seen = 0
            if ln.strip() and not seen: w += 1
            seen = 0; R.append(row)
        self.nw = w

        def measure(run, k):
            """Letters of a run and its length in frame heights, `k` times the size of the text."""
            f, z, hollow, _ = run["look"]; c = cap(f)[0]; px = int(np.clip(size * z * k * H / c * big, 24, 900)); F = font(f, px); u = size * z * k / c / px; out = []; w = run["w"]; t = run["t"]
            for i, ch in enumerate(t):
                if ch.isspace(): w += bool(i and not t[i - 1].isspace()); continue
                out.append(dict(ch=ch, x=(F.getlength(t[:i + 1]) - F.getlength(ch) + i * tr * px) * u, w=w, f=f, px=px, u=u, cap=size * z * k, hollow=hollow))
            return out, (F.getlength(t) + len(t) * tr * px) * u, (F.getlength(t.rstrip()) + max(0, len(t.rstrip()) - 1) * tr * px) * u

        def row(runs, k):
            G = []; x = end = 0.
            for r in runs: L, adv, wid = measure(r, k); [g.update(x=g["x"] + x) for g in L]; G += L; end = x + wid; x += adv
            return G, end, max((r["look"][1] for r in runs), default=1.) * size * k
        M = [row(r, 1.) for r in R]
        if block:                                                   # every row fills the block, but a short word does not become a wall
            por = asp < 1; bw = float(s.get("width") or (.8 if por else .5)) * asp; top = float(s.get("row", .2 if por else .34)); K = [min(bw / max(1e-6, wd), top / max(1e-6, c)) for _, wd, c in M]; low = s.get("upper") is False or fn not in CAPS and not s.get("upper"); gap = lambda a, b: (.30 if low else .13) * (a + b) / 2; hs = [c * k for (_, _, c), k in zip(M, K)]; tall = sum(hs) + sum(gap(a, b) for a, b in zip(hs, hs[1:])); z = min(1., float(s.get("height") or .74) / max(1e-6, tall)); M = [row(r, k * z) for r, k in zip(R, K)]
        else: gap = lambda a, b: (float(s.get("leading", 1.12)) - 1) * size
        foot = []; y = 0.
        for i, (_, _, c) in enumerate(M): y += c + (gap(M[i - 1][2], c) if i else 0); foot.append(y)
        th = y; mw = max(r[1] for r in M) or 1e-6; sx, sy = st; self.over = mw * sx / (asp - 2 * m)      # above 1: too long for the frame, so it is squeezed
        if fit in ("width", "frame"):
            sx = (asp - 2 * m) / mw
            if s.get("stretch") is None and fit == "width": sy = sx
        if fit == "frame": sy = (1 - 2 * max(m, .06)) / th
        elif mw * sx > asp - 2 * m and not s.get("travel"): k = (asp - 2 * m) / (mw * sx); sx *= k; sy *= k      # never run off the frame
        px_, py = [.5, .78] if s.get("pos") == "auto" else s.get("pos", [.5, .5]); al = s.get("align", "center"); X = (px_ - .5) * asp; Y = py - .5
        if fit in ("width", "frame"): X = 0; al = "center"
        th *= sy
        if fit == "width":                                          # wide but never taller than the frame
            if th > .8: k = .8 / th; sx *= k; sy *= k; th = .8
            Y = min(max(Y, -.45 + th / 2), .45 - th / 2)
        if block:                                                   # `pos` is the middle of the block, whichever side its rows are set to
            X += {"left": -mw * sx / 2, "right": mw * sx / 2}.get(al, 0)
            if not s.get("travel"): e = mw * sx / 2; mid = X + {"left": e, "right": -e}.get(al, 0); X += min(max(mid, -asp / 2 + .03 + e), asp / 2 - .03 - e) - mid; Y = min(max(Y, -.46 + th / 2), .46 - th / 2)
        self.tall = sy / sx                                         # above 3 or so, letters turn into stripes
        G = []
        for li, (L, wd, _) in enumerate(M):
            x0 = X - (wd / 2 if al == "center" else wd if al == "right" else 0) * sx
            for g in L: g.update(row=li, x=x0 + g["x"] * sx, foot=Y - th / 2 + foot[li] * sy); G.append(g)
        # atlas
        ims = {}
        for g in G:
            k = g["k"] = (g["f"], g["px"], g["ch"])
            if k not in ims:
                F = font(g["f"], g["px"]); b = F.getbbox(g["ch"]); pad = max(6, int(g["px"] * .22)); im = Image.new("L", (b[2] - b[0] + 2 * pad, b[3] - b[1] + 2 * pad), 0)
                ImageDraw.Draw(im).text((pad - b[0], pad - b[1]), g["ch"], font=F, fill=255); ims[k] = (im, b, pad)
        AW = int(min(8192, max(max(q[0].width for q in ims.values()) if ims else 8, math.sqrt(sum(q[0].width * q[0].height for q in ims.values()) + 1) * 1.25)))
        x = y = rh = 0; place = {}
        for c, (im, *_) in sorted(ims.items(), key=lambda q: -q[1][0].height):
            if x + im.width > AW:
                x, y, rh = 0, y + rh, 0
            place[c] = (x, y); x += im.width; rh = max(rh, im.height)
        AH = max(8, y + rh); A = Image.new("L", (AW, AH), 0)
        for c, (im, *_) in ims.items():
            A.paste(im, place[c])
        self.atlas = np.array(A); self.AW, self.AH = AW, AH
        for g in G:
            im, b, pad = ims[g["k"]]; u = g["u"]; c = g["cap"] * sy; x0 = g["x"] + (b[0] - pad) * u * sx; y0 = g["foot"] - c + (b[1] - font(g["f"], g["px"]).getbbox("H")[1] - pad) * u * sy
            g["r"] = (x0, y0, x0 + im.width * u * sx, y0 + im.height * u * sy); a, d = place[g["k"]]
            g["uv"] = (a / AW, d / AH, (a + im.width) / AW, (d + im.height) / AH); g["cy"] = (g["foot"] - c, g["foot"])
        self.G = G; self.center = (X if al == "center" else X + (mw * sx / 2) * (1 if al == "left" else -1), Y); self.th = th; self.wid = mw * sx; self.fills = {str(k): v["fill"] for k, v in own.items() if v.get("fill")}
        self.box = [round(self.center[0] / self.asp + .5 - self.wid / self.asp / 2, 3), round(Y + .5 - th / 2, 3), round(self.center[0] / self.asp + .5 + self.wid / self.asp / 2, 3), round(Y + .5 + th / 2, 3)]

    def layout(self) -> dict:
        """What the renderer needs: where each letter sits, how it is drawn, and where it is in the atlas."""
        return dict(glyphs=[dict(r=list(map(float, g["r"])), uv=list(map(float, g["uv"])), cy=list(map(float, g["cy"])), w=g["w"], row=g["row"], hollow=g["hollow"]) for g in self.G], center=list(map(float, self.center)), fills=self.fills, atlas=[self.AW, self.AH] if self.G else [0, 0])
