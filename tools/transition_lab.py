"""Runs every transition over difficult pairs of pictures and measures what goes wrong.

    python tools/transition_lab.py footage.mp4 out_folder t1,t2,... [cut types]

For each transition it reports: blank frames in a row, the lowest picture contrast on the way (a grey veil),
and pops (a sudden jump where the transition starts or ends).
"""
import itertools, json, sys
from pathlib import Path
import cv2
import numpy as np
from eisencut import engine, media, review, suit

src, out = sys.argv[1], Path(sys.argv[2]); T = [float(x) for x in sys.argv[3].split(",")]; kinds = sys.argv[4].split(",") if len(sys.argv) > 4 else [k for k in engine.CUTS if k != "cut"]
out.mkdir(parents=True, exist_ok=True); rows = []; sheet = []
pairs = [(0, 1), (1, 0), (2, 3), (3, 1)][: max(1, len(T) - 1)]
for k in kinds:
    res = []; used = set()                                           # a transition that does not suit the pictures shows its stand-in: say which
    for pi, (a, b) in enumerate(pairs):
        d = 1.2; p = dict(size=[1920, 1080], fps=30, look="cinema", camera={"handheld": 0}, song={}, clips=[dict(id="a", src=src, start=0, end=d, **{"in": T[a]}, speed=.8), dict(id="b", src=src, start=d, end=2 * d, **{"in": T[b]}, speed=.8, cut={"type": k})])
        suit.fill(p, out); r = engine.Renderer(p, out, 180, "draft"); _, shown, x, y = r.windows(1); used.add(shown); n0, n1 = int(x * 30) - 3, int(np.ceil(y * 30)) + 3; F = [r.frame(j / 30) for j in range(max(0, n0), n1)]
        G = np.stack([cv2.cvtColor(f, cv2.COLOR_RGB2GRAY) for f in F]).astype(np.float32) / 255; st = G.std((1, 2)); L = G.mean((1, 2)); base = min(st[:2].mean(), st[-2:].mean()); D = np.abs(np.diff(G, axis=0)).mean((1, 2))
        blank = [bool(s < .02 and (l > .9 or l < .03)) for s, l in zip(st, L)]; run = max((len(list(g)) for v, g in itertools.groupby(blank) if v), default=0); veil = min((s / base for s, l in zip(st, L) if .12 < l < .85), default=1)
        q = 3 if n0 >= 0 else 1; ends = [D[max(0, q - 1)], D[-3]]; pop = max(ends) / (np.median(D) + .01); res.append(dict(blank=run, veil=round(float(veil), 2), pop=round(float(pop), 1), peak=round(float(L.max()), 2)))
        if pi in (0, 1): sheet += [(F[i], f"{k} {pi} {i}") for i in np.linspace(0, len(F) - 1, 8).astype(int)]
        r.close()
    w = dict(cut=k, shown=sorted(used), blank=max(x["blank"] for x in res), veil=min(x["veil"] for x in res), pop=max(x["pop"] for x in res)); rows.append(w); bad = [n for n, v in (("blank", w["blank"] > 2), ("veil", w["veil"] < .35), ("pop", w["pop"] > 3)) if v]; print(f"{k:10s} shown as {', '.join(w['shown']):20s} blank {w['blank']}  veil {w['veil']:.2f}  pop {w['pop']:.1f}  {'  <-- ' + ', '.join(bad) if bad else ''}", flush=True)
(out / "lab.json").write_text(json.dumps(rows, indent=1)); cv2.imwrite(str(out / "lab.jpg"), media.sheet(sheet, 8, 200)[..., ::-1])
