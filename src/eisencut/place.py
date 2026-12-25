"""Lay the footage over a finished edit: for every shot, the exact source moment, its speed, its framing and its grade."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from . import ff, media, reference, seek

W = 320                                                             # longer side of the frames that are compared


def _sim(M): k = float(np.hypot(M[0, 0], M[1, 0])); return k, float(np.arctan2(M[1, 0], M[0, 0])), float(M[0, 2]), float(M[1, 2])
def _mat(k, a, x, y): c, s = k * np.cos(a), k * np.sin(a); return np.array([[c, -s, x], [s, c, y]], np.float64)


class Source:
    """A short stretch of footage at comparing size."""

    def __init__(self, path, a, b, crop):
        i = ff.probe(str(path)); self.still = media.is_image(path); w, h = i["width"] * (1 - crop[0] - crop[2]), i["height"] * (1 - crop[1] - crop[3]); self.w, self.h = seek._size(w, h, W); self.fps = i["fps"] or 25
        if self.still: self.t0 = 0.; self.rgb = [cv2.resize(media.imread(path)[..., :3], (self.w, self.h), interpolation=cv2.INTER_AREA)]
        else:
            k = max(0, int(a * self.fps)); self.t0 = k / self.fps; R = media.Reader(path, max(0, (k - .5) / self.fps), self.w, self.h, dur=max(.2, b - self.t0), vf=seek.trim(crop)); self.rgb = list(R); R.close()
        self.gray = [cv2.cvtColor(f, cv2.COLOR_RGB2GRAY) for f in self.rgb]; self.flat = [reference.flatten(g) for g in self.gray]

    def time(self, k): return self.t0 + k / self.fps


def _warp(im, M, sh, w, h):
    A = np.asarray(M, np.float64).copy(); A[:, :2] *= h / sh; A[:, 2] *= h; return cv2.warpAffine(im, A, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _tune(g, s, M, sh, w, h):
    """Correct the framing by what still moves between the asked picture and the laid one."""
    a = _warp(s, M, sh, w, h); f = reference._flow().calc(g, a, None); y, x = np.mgrid[4:h:8, 4:w:8].astype(np.float32); p = np.stack([x.ravel(), y.ravel()], 1); q = p + f[4::8, 4::8].reshape(-1, 2)
    D, ok = cv2.estimateAffinePartial2D(q, p, method=cv2.RANSAC, ransacReprojThreshold=1.2, maxIters=300)
    if D is None or ok.mean() < .25: return M
    D = D.astype(np.float64); D[:, 2] /= h; N = np.vstack([D, [0, 0, 1]]) @ np.vstack([M, [0, 0, 1]]); return N[:2]


def _score(ref, S: Source, ks, M, w, h): return [reference.alike(_warp(S.flat[k], M, S.h, w, h), ref) for k in ks]


def _follow(R, S, J, start, w, h):
    """The source frame and framing for each asked frame, walking out from the one that is certain."""
    n = len(S.gray); got = {}; j0, k0, M0 = start
    def settle(j, ks, M):
        ks = [k for k in ks if 0 <= k < n]
        if not ks: return None
        for _ in range(2): v = _score(R[j][1], S, ks, M, w, h); k = ks[int(np.argmax(v))]; M2 = _tune(R[j][0], S.gray[k], M, S.h, w, h); M = M2 if _score(R[j][1], S, [k], M2, w, h)[0] > max(v) else M
        v = _score(R[j][1], S, ks, M, w, h); a = int(np.argmax(v)); d = 0.
        if 0 < a < len(ks) - 1 and ks[a + 1] - ks[a - 1] == 2: c = v[a - 1] - 2 * v[a] + v[a + 1]; d = float(np.clip(.5 * (v[a - 1] - v[a + 1]) / c, -.5, .5)) if c < -1e-6 else 0.
        return ks[a] + d, M, v[a]
    first = settle(j0, range(int(k0) - 14, int(k0) + 15), M0)
    if first is None: return {}
    got[j0] = first; i0 = J.index(j0)
    for side in (J[i0 + 1:], J[:i0][::-1]):
        k, M, last, v = first[0], first[1], j0, None
        for j in side:
            step = (j - last); g = k + (v if v is not None else 1.) * step; r = max(4, int(abs(step) * (1.2 if v is not None else 2.5)) + 2); x = settle(j, range(round(g) - r, round(g) + r + 1), M)
            if x is None or x[2] < .3: continue
            v = (x[0] - k) / step; got[j] = x; k, M, last = x[0], x[1], j
    return got


def curve(src, ref) -> tuple[dict, np.ndarray]:
    """The grade that turns one picture into the other: saturation, then a curve for each colour. Pixels must lie on each other.
    Also says how far off every pixel stays: letters and effects do not follow any grade, so they are left out of it."""
    s, r = (np.asarray(v, np.float32).reshape(-1, 3) / 255 for v in (src, ref)); Y = s @ np.array([.299, .587, .114], np.float32); n = 8; ok = np.ones(len(s), bool); D = np.diff(np.eye(n), 2, axis=0); D = D.T @ D
    def fit(sat, ok):
        c = np.clip(Y[:, None] + sat * (s - Y[:, None]), 0, 1); K = np.zeros((n, 3)); E = np.zeros(len(s), np.float32)
        for j in range(3):
            q = c[:, j] * (n - 1); i = np.minimum(q.astype(int), n - 2); f = q - i; o, p, t = i[ok], f[ok], r[ok, j]; B = lambda k, w: np.bincount(k, w, n)[:n]; m = B(o, p * (1 - p))[:n - 1]; k = np.linalg.solve(np.diag(B(o, (1 - p) ** 2) + B(o + 1, p * p)) + np.diag(m, 1) + np.diag(m, -1) + .004 * ok.sum() * D + 1e-6 * np.eye(n), B(o, (1 - p) * t) + B(o + 1, p * t)); k = np.clip(np.maximum.accumulate(k), 0, 1); K[:, j] = k; E += np.abs((1 - f) * k[i] + f * k[i + 1] - r[:, j])
        return E, K
    E, _ = fit(1., ok); ok = E <= max(np.quantile(E, .75), .06); best = None
    for sat in (0., .3, .6, .85, 1., 1.2, 1.5, 1.9):
        E, K = fit(sat, ok); e = float(E[ok].mean())
        if best is None or e < best[0] - 3e-4: best = (e, sat, K, E)
    return dict(sat=best[1], curve=np.round(best[2], 4).tolist(), off=round(best[0] / 3, 4)), best[3] / 3


def _still(G, Q, S, w, h, fps):
    """One framing for the whole shot at a plain speed, if that explains it: a slow pan in the footage is easily mistaken for one made in the edit. (frame at asked frame 0, speed, framing)"""
    J = sorted(G); A = np.array([_sim(G[j][1]) for j in J])
    if len(J) < 3 or S.still or np.ptp(A[:, 0]) > .04 or np.ptp(A[:, 1]) > .02 or np.ptp(A[:, 2:], axis=0).max() > .06: return None
    m = J[len(J) // 2]; k0, M0 = G[m][0], G[m][1]; r = S.fps / fps; free = float(np.mean([G[j][2] for j in J])); some = J[::max(1, len(J) // 7)]; best = None; n = len(S.gray); v0 = (G[J[-1]][0] - G[J[0]][0]) / (J[-1] - J[0]) / r
    for v in sorted({1., min((.25, .5, .75, 1., 1.5, 2.), key=lambda q: abs(q - v0))}, reverse=True):
        for d in range(-5, 6):
            k = round(k0) + d
            if not 0 <= k < n: continue
            M = _tune(Q[m][0], S.gray[k], M0, S.h, w, h); q = float(np.mean([_score(Q[j][1], S, [int(np.clip(round(k + v * r * (j - m)), 0, n - 1))], M, w, h)[0] for j in some]))
            if best is None or q > best[0] + 1e-4: best = (q, k - v * r * m, v, M)
    return best[1:] if best and best[0] > free - .012 else None


def _line(G, Q, S, w, h, fps):
    """One steady speed, if it explains the pictures as well as the frame-by-frame search does: (source frame at asked frame 0, frames per frame)."""
    J = sorted(G); K = [G[j][0] for j in J]
    if len(J) < 2 or S.still: return None
    lo, hi = int(max(0, min(K) - 5)), int(min(len(S.flat) - 1, max(K) + 5)); hi = min(hi, lo + 90); T = np.stack([_score(Q[j][1], S, range(lo, hi + 1), G[j][1], w, h) for j in J]); free = float(np.mean([G[j][2] for j in J])); j = np.array(J, float) - J[0]; x = np.arange(lo, hi + 1); r = S.fps / fps; best = None
    def mean(o, v): return float(np.mean([np.interp(o + v * q, x, T[i]) for i, q in enumerate(j)]))
    for v in (1., .9, .8, .75, .7, .6, .5, .4, .3, .25, .2, 1.1, 1.25, 1.5, 1.75, 2., 2.5, 3., -1., -.5, -2.):
        for o in np.arange(K[0] - 5, K[0] + 5.1, .5):
            m = mean(o, v * r) - (0 if v == 1 else .003 if v > 0 else .012)
            if best is None or m > best[0]: best = (m, o, v)
    m, o, v = best
    for d in (.04, .02, .01):                                       # then exactly
        for v2, o2 in ((v + d, o), (v - d, o), (v, o + .25), (v, o - .25), (v + d, o - d * r * j[-1] / 2), (v - d, o + d * r * j[-1] / 2)):
            q = mean(o2, v2 * r) - .003
            if q > m + 1e-3: m, o, v = q, o2, v2
    for v2, slack in ((1., .012), *((q, .006) for q in (.5, 2., .25, .75, 1.5))):            # where little moves, many speeds look alike: the plain one is meant
        if v != v2 and abs(v - v2) < .12 * v2 + .02:
            q, o2 = max((mean(x, v2 * r), x) for x in np.arange(o - 3, o + 3.1, .25))
            if q > m - slack: m, o, v = q, o2, v2; break
    return (o - v * r * J[0], v, m) if m > free - .035 else None


def _speed(J, K, a, b, fps, sfps):
    """Source second at the start of the shot and a changing speed over it. J asked frames, K source frames."""
    j, k = np.array(J, float), np.array(K, float) / sfps; tj = j / fps; d = (b - a) / fps
    if len(j) < 2: return k[0] - (tj[0] - a / fps), 1.
    back = k[-1] < k[0]; k = np.minimum.accumulate(k) if back else np.maximum.accumulate(k)
    if len(j) < 4: v = (k[-1] - k[0]) / (tj[-1] - tj[0]); return float(k[0] - v * (tj[0] - a / fps)), float(v)
    u = np.linspace(a / fps, b / fps, 7); q = np.interp(u, tj, k); q[0] = k[0] - (tj[0] - u[0]) * (k[1] - k[0]) / (tj[1] - tj[0]); q[-1] = k[-1] + (u[-1] - tj[-1]) * (k[-1] - k[-2]) / (tj[-1] - tj[-2]); v = np.diff(q) / np.diff(u); v = np.convolve(np.pad(v, 1, "edge"), [.2, .6, .2], "valid")          # speed in six even parts
    P = [[0., v[0]]] + [[(i + .5) / 6, x] for i, x in enumerate(v)] + [[1., v[-1]]]; x, y = np.array(P).T; whole = float(((y[1:] + y[:-1]) / 2 * np.diff(x)).sum()); f = (q[-1] - q[0]) / d / whole if abs(whole) > .02 else 1.
    return float(q[0]), [[round(float(s), 3), round(float(z * f), 3)] for s, z in P]


def _over(E, off, asp, mirror):
    """Where something lies on the picture that is not in the footage, most often words: [left, top, width, height] as shares."""
    m = np.median(E, 0) if len(E) > 2 else E.min(0); m = cv2.morphologyEx((m > max(.13, 3 * off)).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 9), np.uint8)); n, _, st, _ = cv2.connectedComponentsWithStats(m); H, W_ = m.shape; k = [s for s in st[1:] if s[4] > .0025 * H * W_]
    if not k or sum(s[4] for s in k) > .6 * H * W_: return None
    a, b = min(s[0] for s in k), min(s[1] for s in k); c, d = max(s[0] + s[2] for s in k), max(s[1] + s[3] for s in k); return [round(float(x), 3) for x in ((W_ - c if mirror else a) / W_, b / H, (c - a) / W_, (d - b) / H)]


def locate(b: dict, paths: list, root=None, tell=None) -> dict:
    """For every shot of the blueprint that is in the footage: `{n: {src, in, speed, reverse, path, look, sure}}`."""
    if not paths: return {}
    crop = {str(p): media.bars(p) for p in paths}; fps, last = b["fps"], int(b["duration"] * b["fps"]) - 1; w, h = seek._tall(b["width"], b["height"]); ask = {}
    for s in b["shots"]:
        a, z = round(s["clear"][0] * fps), max(round(s["clear"][0] * fps) + 1, round(s["clear"][1] * fps)); m = z - a; ask[s["n"]] = (a, z, sorted({min(last, a + int(m * u)) for u in ((.5,) if m < 5 else (.2, .5, .8) if m < 90 else (.1, .3, .5, .7, .9))}))
    F = {}; keep = {k for a, z, q in ask.values() for k in q} ; dense = {n: sorted(set(np.linspace(a, z - 1, min(z - a, 13 if z - a < 120 else 21)).round().astype(int).tolist()) | set(q)) for n, (a, z, q) in ask.items()}; need = {k for v in dense.values() for k in v}; R = media.Reader(b["path"], 0, w, h, vf=reference._crop(b.get("area")))
    for k, f in enumerate(R):
        if k in need: F[k] = f
    R.close(); gray = {k: cv2.cvtColor(F[k], cv2.COLOR_RGB2GRAY) for k in keep if k in F}; order = sorted(gray); found = dict(zip(order, seek.search([gray[k] for k in order], paths, root)))
    if miss := [n for n, (_, _, q) in ask.items() if not any(found.get(k) for k in q)]:                 # mirrored, perhaps
        q = [k for n in miss for k in ask[n][2] if k in gray]
        for k, x in zip(q, seek.search([gray[k][:, ::-1].copy() for k in q], paths, root)):
            for y in x: y["mirror"] = True
            found[k] = x
    ws, hs = seek._size(b["width"], b["height"], W)
    def one(n):
        a, z, q = ask[n]; C = [(k, y) for k in q for y in found.get(k, [])]
        if not C: return n, None
        def backing(k, y): return sum(max([x["agree"] for x in found.get(o, []) if x["src"] == y["src"] and bool(x.get("mirror")) == bool(y.get("mirror")) and abs(x["t"] - y["t"]) <= abs(o - k) / fps * 4 + .6], default=0) for o in q)
        C.sort(key=lambda c: (-backing(*c), -c[1]["agree"])); best = None
        T = []
        for c in C:                                                 # each place is searched for half a second around it: they may not lie further apart than that
            if len(T) < 5 and all(abs(c[1]["t"] - x[1]["t"]) > .5 or c[1]["src"] != x[1]["src"] for x in T): T.append(c)
        for i, (k0, y) in enumerate(T):
            o = 2.2 * (z - a) / fps + 1; o = min(o, 9.); t0 = y["t"]; S = Source(y["src"], t0 - o * (k0 - a + 8) / (z - a + 8) - .4, t0 + o * (z - k0 + 8) / (z - a + 8) + .4, crop[y["src"]]); mirror = bool(y.get("mirror"))
            if not S.gray: continue
            Q = {}
            for j in dense[n]:
                if j in F: f = cv2.resize(F[j], (ws, hs), interpolation=cv2.INTER_AREA); f = f[:, ::-1].copy() if mirror else f; g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY); Q[j] = (g, reference.flatten(g), f)
            J = sorted(Q); G = _follow(Q, S, J, (k0, 0 if S.still else (t0 - S.t0) * S.fps, y["M"]), ws, hs)
            if not G: continue
            sure = float(np.mean([v[2] for v in G.values()])) * (len(G) / len(J)) ** .5
            if best is None or sure > best[0]: best = (sure, y, S, G, Q, mirror)
            if best[0] > .62 and (i + 1 == len(T) or backing(*T[i + 1]) < .6 * backing(*T[0])): break          # a slow shot looks much the same seconds later: nearly equal places are all compared
        if best is None or best[0] < .3: return n, dict(sure=round(best[0], 3)) if best else None
        sure, y, S, G, Q, mirror = best; J = sorted(G); l = _still(G, Q, S, ws, hs, fps)
        if l: G = {j: (l[0] + l[1] * S.fps / fps * j, l[2], G[j][2]) for j in J}
        else: l = _line(G, Q, S, ws, hs, fps)
        t, v = (0., 1.) if S.still else (S.time(l[0]) + l[1] * a / fps, round(l[1], 3)) if l else _speed(J, [G[j][0] + S.t0 * S.fps for j in J], a, z, fps, S.fps); sf = (lambda j: G[j][0]) if not l else lambda j: l[0] + l[1] * S.fps / fps * j
        mean = np.mean([q for _, q in v]) if isinstance(v, list) else v; back = bool(mean < -.05)
        if tell: tell(n)
        e = max(1, hs // 60); px = [(cv2.blur(_warp(S.rgb[int(np.clip(round(sf(j)), 0, len(S.rgb) - 1))], G[j][1], S.h, ws, hs), (3, 3))[e:-e:3, e:-e:3], cv2.blur(Q[j][2], (3, 3))[e:-e:3, e:-e:3]) for j in J[:: max(1, len(J) // 5)]]; look, E = curve(np.stack([p[0] for p in px]), np.stack([p[1] for p in px])); E = E.reshape(len(px), *px[0][0].shape[:2]); over = _over(E, look["off"], ws / hs, mirror)
        out = dict(src=y["src"], still=S.still, first=round(float(t), 4), speed=v, reverse=back, mirror=mirror, sure=round(sure, 3), look=look, **({"over": over} if over else {}), path=[[round((j - a) / max(1, z - 1 - a), 4), *[round(q, 5) for q in _sim(G[j][1])]] for j in J], size=[S.w, S.h]); return n, out
    with ThreadPoolExecutor(4) as ex: return {n: x for n, x in ex.map(one, list(ask)) if x}
