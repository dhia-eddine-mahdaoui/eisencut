"""Read a finished edit in seconds: every shot, how one becomes the next, what the camera, the light and the sound do.

The result is a blueprint: numbers for `remake.py`, and pictures for whoever has to understand the edit.
"""
from __future__ import annotations
import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from . import ff, media

READ = 1                                                            # raise when the reading learns something new
AREA = 9216                                                         # pixels of a working frame: enough to follow, small enough to hold a whole edit
_own = threading.local()


def _flow():
    if getattr(_own, "flow", None) is None: _own.flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_ULTRAFAST)
    return _own.flow


def flatten(g: np.ndarray) -> np.ndarray:
    """A picture without its lighting and grade: only where things are."""
    g = g.astype(np.float32); d = g - cv2.blur(g, (15, 15)); return d / np.sqrt(cv2.blur(d * d, (25, 25)) + 20)


def alike(a: np.ndarray, b: np.ndarray) -> float:
    a = a - a.mean(); b = b - b.mean(); return float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum() + 1e-6))


def _crop(area):
    """ffmpeg's words for one part of the picture: [left, top, width, height] as shares."""
    return "crop=iw*{2:.4f}:ih*{3:.4f}:iw*{0:.4f}:ih*{1:.4f}".format(*area) if area else None


class Frames:
    """All frames of a video at working size, and comparisons between any two of them."""

    def __init__(self, path, area=None):
        i = dict(ff.probe(str(path)))
        if area: i["width"], i["height"] = round(i["width"] * area[2]), round(i["height"] * area[3])
        a = i["width"] / i["height"]; h = max(8, round((AREA / a) ** .5 / 2) * 2); w = max(8, round(h * a / 2) * 2); self.fps = min(i["fps"] or 25, 60); self.info = i
        R = media.Reader(path, 0, w, h, fps=self.fps if (i["fps"] or 25) > 60.5 else None, vf=_crop(area)); self.rgb = np.stack(list(R)); R.close(); self.n = len(self.rgb); self.h, self.w = h, w
        with ThreadPoolExecutor(4) as ex: self.gray = list(ex.map(lambda f: cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), self.rgb)); self.flat = list(ex.map(flatten, self.gray))
        self.y, self.x = np.mgrid[0:h, 0:w].astype(np.float32)

    def compare(self, i: int, j: int) -> tuple[float, tuple]:
        """How far frame j is frame i a moment later (1 the same, 0 another picture), and the movement between them: x, y, zoom, turn."""
        f = _flow().calc(self.gray[j], self.gray[i], None); s = alike(cv2.remap(self.flat[i], self.x + f[..., 0], self.y + f[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), self.flat[j]); return s, self._move(f)

    def _move(self, f):
        q = -f[4::8, 4::8].reshape(-1, 2) / self.h; X = np.stack([self.x[4::8, 4::8].ravel() - self.w / 2, self.y[4::8, 4::8].ravel() - self.h / 2], 1) / self.h; keep = np.ones(len(X), bool)
        for _ in range(2):                                          # the camera is what most of the picture agrees on
            x, v = X[keep], q[keep]; m, c = v.mean(0), x.mean(0); d = x - c; r = (d * d).sum() + 1e-6; z = float((d * (v - m)).sum() / r); a = float((d[:, 0] * (v - m)[:, 1] - d[:, 1] * (v - m)[:, 0]).sum() / r); t = m - z * c - a * np.array([-c[1], c[0]])
            e = np.abs(q - (t + z * X + a * np.stack([-X[:, 1], X[:, 0]], 1))).sum(1); keep = e <= np.quantile(e, .6)
        return float(t[0]), float(t[1]), z, a

    def chain(self, gap=0):
        """Every frame against the one before (gap 0), or pairs around each boundary that lie further apart."""
        def one(k): return self.compare(k - 1 - gap, k + gap) if k - 1 - gap >= 0 and k + gap < self.n else (1., (0., 0., 0., 0.))
        with ThreadPoolExecutor(6) as ex: R = list(ex.map(one, range(self.n)))
        return np.array([r[0] for r in R]), np.array([r[1] for r in R])


def _bounds(S: Frames, near, wide, gap, V):
    """Where one shot ends and the next begins: [first frame of the change, first whole frame of the new shot]."""
    n = S.n; fps = S.fps; out = []; half = [cv2.calcHist([f], [0, 1, 2], None, [6, 6, 6], [0, 256] * 3).ravel() * 3 / f.size for f in S.rgb]; other = lambda i, j: .5 * float(np.abs(half[max(0, i)] - half[min(n - 1, j)]).sum())
    for k in range(1, n):
        if near[k] < .24 and near[k] == near[max(1, k - 1):k + 2].min(): out.append([k, k])
        elif near[k] < .85 and min(near[k - 1], near[min(n - 1, k + 1)]) > .85 or max(abs(V[k][:3])) > .06 and min(near[k - 1], near[min(n - 1, k + 1)]) > .6:      # the same picture, suddenly nearer
            z = V[k]; j = int(np.argmax(np.abs(z[:3]))); q = V[k + 1:k + 1 + round(.4 * fps), j]; stay = 1 - abs(z[j] + q.sum() - z[j]) / max(1e-4, abs(z[j])) if len(q) and q.sum() * z[j] < 0 else 1
            if abs(z[j]) > .045 and abs(z[j]) > 3.5 * max(np.median(np.abs(V[max(1, k - 5):k, j])) if k > 1 else 0, np.median(np.abs(q)) if len(q) else 0) and stay > .55: out.append([k, k])
    hard = {k for k, _ in out}; k = gap + 1; close = lambda k: any(x in hard for x in range(k - gap - 1, k + gap + 2))                  # slow changes: far apart it is another picture, step by step it is not
    while k < n - gap - 1:
        if wide[k] >= .36 or close(k): k += 1; continue
        j = k
        while j < n - gap - 1 and wide[j] < .36 and not close(j): j += 1
        a, b = max(0, k - 1), min(n - 1, j); c = max(other(x - gap - 1, x + gap) for x in range(a, b + 1)); m = near[max(1, a):b + 1].min()
        if c > .4 or c > .24 and m < .66 and other(a - gap, b + gap) > .24 or _blend(S, a, b):
            c = np.array([other(x - gap - 1, x + gap) for x in range(a, b + 1)]); w = np.flatnonzero(c > .5 * c.max()); a, b = a + int(w[0]), a + int(w[-1]) + 1; m = min(gap, (b - a) // 3); out.append([a + m, max(a + m + 1, b - m)])
        k = j + gap
    return _join(S, sorted(out), near)


def kin(S, i, j) -> float:
    """Is frame i the same picture as frame j, only inverted, cut to black and white, or drawn as outlines?"""
    s, _ = S.compare(j, i); g = S.gray[j].astype(np.float32); e = flatten(np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))); return max(s, -alike(S.flat[i], S.flat[j]), alike(e, S.flat[i]))


def _join(S, B, near):
    """Two changes with no real shot between them are one; an impact frame belongs to the cut it follows."""
    out = []; S.marks = getattr(S, "marks", [])
    for a, b in B:
        if out:
            p = out[-1]; gap = a - p[1]
            if gap <= .21 * S.fps and p[1] < S.n:
                if gap >= 1 and b < S.n and kin(S, (p[1] + a - 1) // 2, min(S.n - 1, b + 1)) > .33: S.marks.append((p[1], a)); continue
                if gap <= 1 or gap < .17 * S.fps and np.mean(near[p[1] + 1:a]) < .5: p[1] = max(b, p[1]); continue
        out.append([a, b])
    return out


def _blend(S, a, b) -> bool:
    """Is everything between frames a and b a mixture of the two?"""
    if b - a < 3: return False
    A, B = (S.rgb[k].astype(np.float32).ravel() for k in (a, b)); d = B - A; q = float(d @ d); share = []
    if q / len(d) < 60: return False
    for k in np.linspace(a, b, 5).round().astype(int)[1:-1]:
        x = S.rgb[k].astype(np.float32).ravel() - A; s = float(x @ d / q); share.append(s)
        if float(np.mean((x - s * d) ** 2)) > .22 * q / len(d) * max(.15, s * (1 - s) * 4): return False
    return share[0] < share[1] < share[2] and share[0] > .02 and share[2] < .98


def _accents(S, near, B):
    """A picture that comes back after one to four strange frames was never cut: it was hit."""
    keep = []; hits = []; k = 0
    while k < len(B):
        for j in (k + 1, k + 2):
            if j < len(B) and B[j][1] - B[k][0] <= max(2, .17 * S.fps) and B[k][0] > 0 and S.compare(B[k][0] - 1, min(S.n - 1, B[j][1]))[0] > .38: hits.append((B[k][0], B[j][1])); k = j + 1; break
        else: keep.append(B[k]); k += 1
    return keep, hits


def _hit(S, a, b) -> str:
    f, p = S.rgb[(a + b - 1) // 2].astype(np.float32), S.rgb[max(0, a - 1)].astype(np.float32); L = f.mean() / 255
    if L > .8: return "flash"
    if L < .05: return "black"
    if np.corrcoef(f.mean(2).ravel(), p.mean(2).ravel())[0, 1] < -.25: return "negative"
    return "ink" if f.std() > 95 else "glitch"


def _kind(S, a, b, near, V) -> dict:
    """What a change looks like. a: last frame of the old shot is a - 1, b: first whole frame of the new one."""
    fps = S.fps; L = S.rgb.reshape(S.n, -1).mean(1) if not hasattr(S, "light") else S.light; S.light = L; e = max(2, round(.17 * fps)); pre, post = V[max(1, a - e):max(2, a)], V[min(S.n - 1, b + 1):b + 1 + e]; m = lambda v, j: float(np.median(v[:, j])) if len(v) else 0.
    out = {}; around = L[max(0, a - e):b + e + 1]
    if len(around) and around.max() > 190 and around.max() - max(L[max(0, a - 2 * e)], L[min(S.n - 1, b + 2 * e)]) > 45: return dict(type="flash", dur=round(max(3, (around > 170).sum()) / fps, 3))
    dark = (around < 9).sum()
    if dark >= 2 and min(L[max(0, a - 2 * e)], L[min(S.n - 1, b + 2 * e)]) > 12: return dict(type="dip", dur=round((dark + 4) / fps, 3), black=round(dark / fps, 3))
    x, y, z, r = [(m(pre, j), m(post, j)) for j in range(4)]; fast = lambda v, t: abs(v[0]) > t and abs(v[1]) > t * .6 and v[0] * v[1] > 0; u = 24 / fps       # movement that runs through the cut
    if fast(r, .03 * u): out = dict(type="roll", amount=round(abs(r[0] + r[1]) / 2 / u, 3))
    elif fast(z, .035 * u): out = dict(type="push" if z[0] > 0 else "pull", amount=round(abs(z[0] + z[1]) / 2 / u, 3))
    elif fast(x, .05 * u) and abs(x[0]) >= abs(y[0]): out = dict(type="whip", dir="right" if x[0] > 0 else "left", amount=round(abs(x[0] + x[1]) / 2 / u, 3))
    elif fast(y, .05 * u): out = dict(type="whip", dir="down" if y[0] > 0 else "up", amount=round(abs(y[0] + y[1]) / 2 / u, 3))
    if out: out["dur"] = round(max(.2, (b - a + 2 * e) / fps), 3); return out
    if b - a < 2: return dict(type="cut")
    d = round((b - a) / fps, 3)
    if _blend(S, max(0, a - 1), min(S.n - 1, b)): return dict(type="dissolve", dur=d)
    A, B, M = (S.rgb[k].astype(np.float32) for k in (max(0, a - 1), min(S.n - 1, b), (a + b) // 2)); g = cv2.blur((np.abs(M - B).sum(2) < np.abs(M - A).sum(2)).astype(np.float32), (7, 7)); g = g > .5; c = float(g.mean())
    if .08 < c < .92:                                               # part old, part new: where the border runs says which it is
        cols, rows = g.mean(0), g.mean(1); ring = g[S.h // 3:2 * S.h // 3, S.w // 3:2 * S.w // 3].mean() - np.r_[g[:3].ravel(), g[-3:].ravel(), g[:, :3].ravel(), g[:, -3:].ravel()].mean()
        if ring > .65: return dict(type="portal", dur=d)
        for v, names in ((cols, ("right", "left")), (rows, ("down", "up"))):
            q = v[:len(v) // 4].mean() - v[-(len(v) // 4):].mean()
            if abs(q) > .75: return dict(type="wipe", dur=d, dir=names[0 if q > 0 else 1])
        return dict(type="mask", dur=d)
    return dict(type="complex", dur=d)


def colour(px: np.ndarray) -> dict:
    """Light, contrast and the tint of shadows, middles and highlights: what a grade leaves behind, whatever is in the picture."""
    p = px.reshape(-1, 3).astype(np.float32) / 255; Y = p @ np.array([.299, .587, .114], np.float32); q = np.quantile(Y, [.02, .1, .25, .5, .75, .9, .98]); C = p - Y[:, None]; out = []
    o = np.argsort(Y); n = len(o)
    for a, b in ((0, .33), (.33, .66), (.66, 1)): out.append(np.round(C[o[int(a * n):max(int(b * n), int(a * n) + 1)]].mean(0), 4).tolist())
    return dict(light=np.round(q, 4).tolist(), tint=out, sat=round(float(np.abs(C).max(1).mean()), 4), chroma=np.round(np.sqrt((C ** 2).mean(0)), 4).tolist())


def _path(V, a, b, fps):
    """The camera through one shot in a few words: speed of each movement for a second, its unrest, and how the pace changes."""
    v = V[a + 1:b]
    if len(v) < 2: return dict(pan=0., tilt=0., zoom=0., turn=0., shake=0.)
    s = np.median(v, 0) * fps; k = min(len(v) // 2 * 2 - 1, 7); sm = np.stack([np.convolve(np.pad(v[:, j], k // 2, "edge"), np.ones(k) / k, "valid") for j in range(4)], 1) if k > 1 else v; d = dict(zip(("pan", "tilt", "zoom", "turn"), (round(float(x), 4) for x in s))); d["shake"] = round(float(np.abs(v[:, :2] - sm[:len(v), :2]).mean()) * 24 / fps * 24, 4)
    return d


def bars(S) -> tuple[float, float]:
    """Black borders that are part of the edit: height above and below, width left and right, as a share of the frame."""
    top = np.max([cv2.max(g[:, :], 0).max(1) for g in S.gray[:: max(1, S.n // 90)]], 0) if S.n else np.zeros(1); side = np.max([g.max(0) for g in S.gray[:: max(1, S.n // 90)]], 0)
    def edge(v): n = len(v); a = next((k for k in range(n // 2) if v[k] > 26), 0); b = next((k for k in range(n // 2) if v[n - 1 - k] > 26), 0); return round(min(a, b) / n, 4) if min(a, b) > 1 else 0.
    return edge(top), edge(side)


def read(path, root=None, sound=True, area=None) -> dict:
    """The blueprint of a finished edit. Remembered, so asking twice costs nothing."""
    p = Path(path).resolve()
    if not p.is_file(): raise ValueError(f"there is no video at '{path}'")
    st = p.stat(); key = hashlib.sha1(f"{p}|{st.st_size}|{int(st.st_mtime)}|{READ}|{area}".encode()).hexdigest()[:12]; f = ff.cache_dir(root or p.parent) / "reference" / f"{key}.json"
    try: return json.loads(f.read_text("utf8"))
    except (OSError, ValueError): pass
    from . import song as songs
    with ThreadPoolExecutor(1) as ex:
        ear = ex.submit(songs.analyze, str(p)) if sound and ff.probe(str(p))["audio"] else None; b = _read(p, area); song = ear.result() if ear else None
    b.update(key=key, song=song); f.parent.mkdir(parents=True, exist_ok=True); ff.dump(b, f); return b


def _read(p, area=None) -> dict:
    S = Frames(p, area); n, fps = S.n, S.fps; gap = max(2, round(.12 * fps)); near, V = S.chain(); wide, _ = S.chain(gap); B, hits = _accents(S, near, _bounds(S, near, wide, gap, V)); hits = sorted(hits + S.marks); shots = []; a = 0; cut = None
    for x, y in [*B, [n, n]]:
        if x - a >= 2 or not shots: shots.append(dict(a=a, b=x, cut=cut)); a = y; cut = (x, y)
        elif x >= n: shots[-1]["b"] = n
        else: a = y; cut = (cut[0] if cut else x, y)                # two changes with nothing between them are one
    out = []
    for k, s in enumerate(shots):
        a, b = s["a"], s["b"]; mid = S.rgb[min(n - 1, (a + b) // 2)]; c = s["cut"]; t0 = (c[0] + c[1]) / 2 if c else 0; t1 = (shots[k + 1]["cut"][0] + shots[k + 1]["cut"][1]) / 2 if k + 1 < len(shots) else n
        d = dict(n=k + 1, start=round(t0 / fps, 4), end=round(t1 / fps, 4), clear=[round(a / fps, 4), round(b / fps, 4)], camera=_path(V, a, b, fps), colour=colour(S.rgb[np.linspace(a, max(a, b - 1), 4).round().astype(int)]), action=round(float(np.mean([np.abs(S.flat[j] - S.flat[j - 1]).mean() for j in range(a + 1, b, max(1, (b - a) // 6))] or [0])), 3))
        if c: d["cut"] = _kind(S, c[0], c[1], near, V)
        out.append(d)
    for i, x in enumerate(out):                                     # a scene that comes back
        for y in out[max(0, i - 40):i]:
            if S.compare((shots[y["n"] - 1]["a"] + shots[y["n"] - 1]["b"]) // 2, (shots[i]["a"] + shots[i]["b"]) // 2)[0] > .5: x["like"] = y["n"]
    L = S.rgb.reshape(n, -1).mean(1); tb, sb = bars(S)
    return dict(v=READ, path=str(p), area=area, width=S.info["width"], height=S.info["height"], fps=round(S.info["fps"] or fps, 3), duration=round(n / fps, 3), bars=[tb, sb], shots=out, hits=[dict(t=round(a / fps, 3), dur=round(max(1, b - a) / fps, 3), type=_hit(S, a, b)) for a, b in hits],
                light=np.round(L[:: max(1, round(fps / 10))] / 255, 3).tolist())


# ---- pictures for whoever has to understand it
def _label(im, s, w):
    h = im.shape[0]; o = np.zeros((h + 15, w, 3), np.uint8); o[15:15 + h, :im.shape[1]] = im; cv2.putText(o, s, (2, 11), cv2.FONT_HERSHEY_SIMPLEX, .36, (255, 214, 90), 1, cv2.LINE_AA); return o


def _grid(cells, cols):
    h, w = cells[0].shape[:2]; cells = cells + [np.zeros_like(cells[0])] * (-len(cells) % cols); return np.vstack([np.hstack(cells[k:k + cols]) for k in range(0, len(cells), cols)])


def _pick(path, frames, w, h, vf=None) -> dict:
    """Many single frames in one pass."""
    want = {int(k) for k in frames}; R = media.Reader(path, 0, w, h, vf=vf); out = {}
    for k, f in enumerate(R):
        if k in want: out[k] = f
        if len(out) == len(want): break
    R.close(); return out


def sheets(b: dict, page=0) -> tuple[np.ndarray, np.ndarray | None]:
    """Every shot once, numbered as in the blueprint; and the changes that are more than a cut, step by step."""
    P = b["shots"][page * 72:(page + 1) * 72]; fps = b["fps"]; a = b["width"] / b["height"]; cols = 9 if a > 1 else 14; w = 184 if a > 1 else 118; h = max(2, round(w / a / 2) * 2); last = int(b["duration"] * fps) - 1; at = lambda s, u: min(last, int((s["clear"][0] + (s["clear"][1] - s["clear"][0]) * u) * fps)); T = [s for s in P if s.get("cut") and s["cut"]["type"] != "cut"][:14]
    steps = {s["n"]: [min(last, max(0, round((s["start"] + (k - 3) / 6 * 1.3 * s["cut"].get("dur", .2)) * fps))) for k in range(7)] for s in T}; F = _pick(b["path"], [at(s, .55) for s in P] + [k for v in steps.values() for k in v], w, h, _crop(b.get("area"))); blank = np.zeros((h, w, 3), np.uint8); f = lambda k: F.get(k, blank)
    one = _grid([_label(f(at(s, .55)), f"{s['n']}  {s['start']:.1f}s {'' if not s.get('cut') or s['cut']['type'] == 'cut' else s['cut']['type']}", w + 3) for s in P], cols)
    return one, _grid([_label(f(k), f"{s['n']} {s['cut']['type']} {k / fps:.2f}s", w + 3) for s in T for k in steps[s["n"]]], 7 if a > 1 else 14) if T else None
