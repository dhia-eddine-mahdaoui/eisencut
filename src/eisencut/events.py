"""Things that happen in the footage and can be heard: a fall, a blow, something landing.

A loud noise is not enough. Films are full of cloth, breath, footsteps and music stabs, and one of those on a strong beat
sounds like a mistake. So a sound counts only when three things agree: it is one of the loud moments of its film, it starts and
dies like an impact (no voice, no held tone), and the picture jumps at that very instant.
"""
from __future__ import annotations
import csv, functools
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from scipy import ndimage, signal
from . import ff, matte

SR = 16000; HOP = 160; MOST = 90                                     # how many sounds of one film are looked at
BANDS = ((40, 150), (150, 500), (500, 1500), (1500, 4000), (4000, 7900))
KINDS = dict(shot="Shot", blade="Blade", blow="Blow", snap="Snap", boom="Boom", crash="Crash", glass="Glass", door="Door", horn="Horn", wave="Wave", thunder="Thunder")
# words in the class names of AudioSet, for a classifier that somebody adds
CLASSES = dict(shot=("gunshot", "machine gun", "artillery", "fusillade"), blade=("clang", "chop", "whip", "arrow", "sword", "ding", "ping"), blow=("slap", "smack", "thump", "thud", "whack", "thwack", "bang", "breaking", "smash"), boom=("explosion", "boom", "eruption"), crash=("crash", "crushing", "crumpling"), glass=("glass", "shatter"), door=("door", "slam", "knock"), horn=("honk", "car horn", "air horn", "foghorn", "train horn"), wave=("waves", "surf", "splash"), thunder=("thunder",))


def spectrum(x):
    """Magnitudes every 10 ms."""
    n = len(x) // HOP; X = np.pad(x, (256, 512)); w = np.hanning(512).astype(np.float32); out = np.empty((n, 257), np.float32); V = np.lib.stride_tricks.sliding_window_view(X, 512)
    for a in range(0, n, 4000): i = np.arange(a, min(n, a + 4000)) * HOP; out[a:a + len(i)] = np.abs(np.fft.rfft(V[i] * w, axis=1)) / 128
    return out


def attacks(x, V) -> tuple[list[dict], np.ndarray]:
    """Every sudden sound of one stretch with what it is made of, and the level of the stretch. `V`: speech, every 32 ms."""
    S = spectrum(x); f = np.fft.rfftfreq(512, 1 / SR); E = np.stack([(S[:, (f >= a) & (f < b)] ** 2).sum(1) for a, b in BANDS], 1); T = 10 * np.log10(E.sum(1) + 1e-9); out = []
    if len(T) < 120: return out, T
    D = 10 * np.log10(E + 1e-9); F = np.r_[0, 0, (D[2:] - D[:-2]).clip(0, 30).mean(1)]; hi = f > 900; says = lambda a, b: float(V[max(0, int(a * SR / 512)):int(b * SR / 512) + 1].max(initial=0))
    for k in signal.find_peaks(F, height=5, distance=12)[0]:
        if k < 6 or k > len(T) - 60: continue
        pk = k - 2 + int(np.argmax(T[k - 2:k + 8])); top = float(T[pk]); rise = top - float(np.median(T[max(0, k - 32):k - 4]) if k > 8 else T[0])
        if rise < 11: continue
        tail = T[pk:pk + 170]; e = np.nonzero(tail < top - 24)[0]; e = e[e > 8]; m = S[pk:pk + 4].mean(0) ** 2; p = E[pk:pk + 4].mean(0); tone = []
        for o in (320, 1280, 2240):                                 # a voice, a breath through the throat, a horn: they repeat themselves
            y = x[k * HOP + o:k * HOP + o + 800]
            if len(y) == 800: y = y - y.mean(); r = signal.fftconvolve(y, y[::-1])[799:]; tone.append(float(r[32:200].max() / (r[0] + 1e-9)))
        ts = S[pk + 8:pk + 25].mean(0); ring = float((np.where(ts > 3 * ndimage.median_filter(ts, 15), ts, 0)[hi] ** 2).sum() / ((ts[hi] ** 2).sum() + 1e-12)); far = lambda a, b: round(top - float(np.median(T[pk + a:pk + b])), 1)
        out.append(dict(t=k / 100, top=top, rise=rise, d15=far(12, 20), d40=far(35, 50), dur=round(float(np.clip((e[0] if len(e) else 170) / 100, .2, 1.7)), 2), voice=says(k / 100 - .12, k / 100 + .55), tone=float(np.mean(tone)) if tone else 1., cen=float((m * f).sum() / (m.sum() + 1e-12)), low=float(p[0] / (p.sum() + 1e-12)), body=float(p[:2].sum() / (p.sum() + 1e-12)), ring=ring))
    return out, T


def struck(c: dict, ref: float) -> bool:
    """Does it start and die like something that was hit? `ref`: how loud the loudest moments of the film are."""
    loud = c["top"] - ref; return loud > -6.5 and c["rise"] >= 12 and c["voice"] < .35 and (c["tone"] < .6 or c["low"] > .7 and c["d15"] > 15) and (c["d15"] >= 5 or loud > 4 and c["d40"] >= 4)


def seen(path: str, t: float) -> dict | None:
    """What the picture does at this instant. `kick`: movement that belongs to it alone; `flash`: light that does."""
    a = max(0., t - .55); W, H = 96, 54
    try: raw = ff.run(["-ss", f"{a:.3f}", "-i", path, "-t", "1.15", "-an", "-sn", "-vf", f"fps=24,scale={W}:{H}:flags=area,format=gray", "-f", "rawvideo", "-"]).stdout
    except RuntimeError: return None
    F = np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32) / 255; j = round((t - a) * 24); n = len(F) - 1
    if n < 8 or j >= n: return None
    d = np.abs(np.diff(F, axis=0)); g = d.mean((1, 2)); cut = [i for i in range(n) if g[i] > .05 and g[i] > 3.5 * max(float(np.median(g)), min(g[max(0, i - 1)] if i else 9, g[i + 1] if i + 1 < n else 9), .008)]
    c0 = max((i for i in cut if i < j - 1), default=-1); c1 = min((i for i in cut if i > j), default=n); keep = lambda u, v: [i for i in range(max(c0 + 1, u), min(c1, v)) if i not in cut]; pre, at, po = keep(j - 7, j - 2), keep(j - 2, j + 2), keep(j + 2, j + 8)
    if len(at) < 2 or not (pre or po): return None
    B = d.reshape(n, 9, 6, 16, 6).mean((2, 4)); A = B[at].max(0); kick = np.maximum.reduce([A - B[q].mean(0) for q in (pre, po) if q]); L = F.reshape(-1, 9, 6, 16, 6).mean((2, 4)); b = range(max(c0 + 1, j - 6), max(c0 + 2, j - 1)); up = L[max(0, j - 1):j + 4].max(0) - np.median(L[list(b)], 0); down = L[max(0, j - 1):j + 4].max(0) - L[min(len(L) - 1, j + 9)]
    return dict(kick=float(np.sort(kick.ravel())[-3:].mean()), flash=float(np.sort(np.minimum(up, down).ravel())[-6:].mean()), lit=float(np.median(np.minimum(up, down))), busy=float(np.median(g)), cut=bool(cut and min(abs(i - j) for i in cut) <= 2))


def kind(c: dict, e: dict) -> str:
    """The plainest true name. Only light makes a shot, only high partials that ring make a blade."""
    if e["flash"] > .22 and e["lit"] > .025 and c["cen"] > 650 and c["body"] < .8 and c["rise"] > 16: return "shot"
    if c["ring"] > .35 and c["cen"] > 1500: return "blade"
    if c["cen"] > 2500 and c["dur"] > .25: return "glass"
    if c["low"] > .6 and c["d15"] < 9 and c["dur"] > .7: return "boom"
    if c["body"] < .35: return "snap"                                # light and dry: a match, a twig, a latch
    return "crash" if c["cen"] > 550 and c["d15"] < 9 and c["dur"] > .5 else "blow"


# ---------------------------------------------------------------- a classifier, for whoever adds one

@functools.lru_cache(1)
def tagger():
    """`sounds.onnx` and `sounds.csv` in the models folder: 16 kHz mono in, one score per AudioSet class out (YAMNet has this form). None without them."""
    m, names = matte._dir() / "sounds.onnx", matte._dir() / "sounds.csv"
    if not (m.exists() and names.exists()): return None
    try:
        import onnxruntime as ort
        o = ort.SessionOptions(); o.log_severity_level = 4; o.intra_op_num_threads = 2; s = ort.InferenceSession(str(m), o, providers=["CPUExecutionProvider"]); rows = list(csv.reader(names.open(encoding="utf8")))
    except Exception: return None                                    # a damaged file: go on by ear and eye alone
    rows = [r[-1].lower() for r in rows if r and r[0].strip().isdigit()]; of = {k: [i for i, n in enumerate(rows) if any(w in n for w in q) and "music" not in n] for k, q in CLASSES.items()}; no = [i for i, n in enumerate(rows) if any(w in n for w in ("speech", "singing", "music", "laughter", "breathing", "gasp", "cough", "footsteps", "rustl"))]; q = s.get_inputs()[0]

    def hear(x):
        """(kind or None, how sure, how much of it is voice, music or rustling)"""
        x = np.pad(x, (0, max(0, SR - len(x)))).astype(np.float32); y = np.asarray(s.run(None, {q.name: x[None] if len(q.shape) == 2 else x})[0]); y = y.reshape(-1, y.shape[-1]).max(0)
        if len(y) != len(rows): return None, 0., 0.
        v = {k: float(y[i].max(initial=0)) for k, i in of.items()}; k = max(v, key=v.get); return k, v[k], float(y[no].max(initial=0))
    return hear


def events(path: str, A: list[dict], ref: float) -> list[list]:
    """The sounds worth hearing in an edit, as [second, quality 0-1, length, kind]. Often there are none."""
    T = tagger(); out = []; L = [c for c in A if struck(c, ref) or T and c["top"] - ref > -10 and c["voice"] < .6]; L = sorted(L, key=lambda c: -c["top"] - .3 * c["rise"])[:MOST]
    with ThreadPoolExecutor(3) as ex: E = list(ex.map(lambda c: seen(path, c["t"]), L))
    for c, e in zip(L, E):
        if not e or e["cut"]: continue                               # a stab of music on a cut looks like a blow, and is none
        q = min(1., .34 + .9 * min(.45, max(0., e["kick"] - .16)) + .012 * min(20., max(0., c["top"] - ref + 8)) + .004 * min(40., c["rise"])); k = kind(c, e); ok = struck(c, ref) and e["kick"] >= max(.2, 3. * e["busy"])
        if T:
            n, sure, no = T(ff.audio(path, SR, max(0., c["t"] - .1), 1.2))
            if sure > .25 and sure > no: k, q, ok = n, max(q, min(1., .4 + sure)), ok or e["kick"] >= .12 or e["flash"] > .2
            elif no > .5 and no > 2 * sure: ok = False
        if ok: out.append([round(c["t"], 2), round(q, 2), c["dur"], k])
    out.sort(); return [h for i, h in enumerate(out) if not i or h[0] - out[i - 1][0] > .12]
