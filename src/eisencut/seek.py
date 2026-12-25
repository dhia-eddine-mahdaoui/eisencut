"""Find pictures again in the footage: which file, which moment, and how it was framed.

Every file gets a small index of local features, made once and kept. A frame of a finished edit is then found
however it was cropped, graded or written over, and its place, speed and framing are measured against the source.
"""
from __future__ import annotations
import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from . import _core, ff, media

INDEX, TALL, EACH = 2, 208, 150                                     # version; working height; features per square of picture


def _tall(w, h): return max(16, round(w * TALL / h / 2) * 2), TALL     # by height: an upright crop then shows things as large as the film it came from
def _size(w, h, long): k = long / max(w, h); return max(16, round(w * k / 2) * 2), max(16, round(h * k / 2) * 2)


def trim(c): return f"crop=iw*{1 - c[0] - c[2]:.4f}:ih*{1 - c[1] - c[3]:.4f}:iw*{c[0]:.4f}:ih*{c[1]:.4f}" if any(c) else None


def features(g: np.ndarray, n=0) -> tuple[np.ndarray, np.ndarray]:
    """Places (x, y) and 32-byte descriptions, spread over the picture so no single texture takes them all."""
    h, w = g.shape; n = n or int(np.clip(EACH * w / h, 130, 380)); nx = max(2, round(5 * w / h)); g = cv2.createCLAHE(2.5, (nx, 5)).apply(g); o = cv2.ORB_create(n * 3, 1.25, 6, 12, fastThreshold=7); K = o.detect(g, None)
    if not K: return np.zeros((0, 2), np.float32), np.zeros((0, 32), np.uint8)
    seen: dict = {}; pick = []
    for k in sorted(K, key=lambda k: -k.response):
        c = (int(k.pt[0] * nx / w), int(k.pt[1] * 5 / h)); seen[c] = seen.get(c, 0) + 1
        if seen[c] <= 2 * n // (nx * 5): pick.append(k)
        if len(pick) == n: break
    K, D = o.compute(g, pick); return (np.array([k.pt for k in K], np.float32), D) if D is not None else (np.zeros((0, 2), np.float32), np.zeros((0, 32), np.uint8))


def index(path, root=None) -> dict:
    """times, ends (where each picture's features end), xy, feats of one file. Long films are sampled a little more sparsely."""
    p = Path(path).resolve(); st = p.stat(); f = ff.cache_dir(root or p.parent) / "index" / (hashlib.sha1(f"{p}|{st.st_size}|{int(st.st_mtime)}|{INDEX}".encode()).hexdigest()[:12] + ".npz")
    if f.exists():
        try: z = np.load(f); return {k: z[k] for k in z.files}
        except (OSError, ValueError, KeyError): pass
    if media.is_image(p): im = media.imread(p)[..., :3]; w, h = _tall(im.shape[1], im.shape[0]); G = [cv2.cvtColor(cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)]; T = [0.]
    else:
        i = ff.probe(str(p)); c = media.bars(p); vf = trim(c); w, h = _tall(i["width"] * (1 - c[0] - c[2]), i["height"] * (1 - c[1] - c[3])); d = i["duration"]; rate = 4 if d < 1500 else 2; n = min(6, max(1, int(d // 40))); ed = np.linspace(0, d, n + 1); G, T = [], []
        def part(k): R = media.Reader(p, float(ed[k]), w, h, fps=rate, dur=float(ed[k + 1] - ed[k]), gray=True, vf=vf); out = [features(g) for g in R]; R.close(); return out
        with ThreadPoolExecutor(3) as ex: parts = list(ex.map(part, range(n)))
        X = [(ed[k] + j / rate, x) for k, q in enumerate(parts) for j, x in enumerate(q)]; T = [t for t, _ in X]; X = [x for _, x in X]
    if media.is_image(p): X = [features(g) for g in G]
    out = dict(times=np.array(T, np.float32), ends=np.cumsum([len(x[0]) for x in X]).astype(np.uint32), xy=np.concatenate([x[0] for x in X]), feats=np.concatenate([x[1] for x in X]), size=np.array([w, h])); f.parent.mkdir(parents=True, exist_ok=True); q = f.with_suffix(".part.npz"); np.savez(q, **out); q.replace(f); return out


def _part(z, j): a = int(z["ends"][j - 1]) if j else 0; return z["xy"][a:int(z["ends"][j])], z["feats"][a:int(z["ends"][j])]


def _fit(qx, qd, sx, sd):
    """The similarity that lays the source picture over the asked one, and how many features agree with it."""
    if len(qd) < 6 or len(sd) < 6: return None, 0
    m = [x[0] for x in cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(qd, sd, 2) if x and x[0].distance < 60 and (len(x) < 2 or x[0].distance < .85 * x[1].distance)]
    if len(m) < 5: return None, 0
    M, ok = cv2.estimateAffinePartial2D(np.float32([sx[x.trainIdx] for x in m]), np.float32([qx[x.queryIdx] for x in m]), method=cv2.RANSAC, ransacReprojThreshold=4., maxIters=1500, confidence=.995)
    if M is None: return None, 0
    k = float(np.hypot(M[0, 0], M[1, 0])); return (M, int(ok.sum())) if .3 < k < 9 else (None, 0)


def search(pictures: list[np.ndarray], paths: list, root=None, best=4) -> list[list[dict]]:
    """For each grey picture (TALL high): the likeliest places, `{src, t, M, agree}`, best first. M maps source to picture in heights of each."""
    Z = [index(p, root) for p in paths]; Q = [features(g, 0) for g in pictures]
    if not Q or not Z: return [[] for _ in Q]
    qd = np.concatenate([q[1] for q in Q]).tobytes(); qe = np.cumsum([len(q[1]) for q in Q]).tolist(); found = [[] for _ in Q]
    for p, z in zip(paths, Z):
        N = np.frombuffer(_core.find(qd, qe, z["feats"].tobytes(), z["ends"].tolist()), "<u2").reshape(len(Q), -1).astype(np.float32); base = N.mean(0, keepdims=True) + 1; hs = float(z["size"][1])
        for i, (qx, qdd) in enumerate(Q):
            s = N[i] / np.sqrt(base[0]); taken = []
            for j in np.argsort(-s)[:40]:                           # neighbours in time show the same picture: try others too
                if len(taken) == best + 2: break
                if any(abs(j - x) < 3 for x in taken): continue
                taken.append(j); sx, sd = _part(z, j); M, n = _fit(qx, qdd, sx, sd)
                if n >= 7: H = pictures[i].shape[0]; M = M.copy(); M[:, :2] *= hs / H; M[:, 2] /= H; found[i].append(dict(src=str(p), t=float(z["times"][j]), M=M, agree=n))
    return [sorted(f, key=lambda x: -x["agree"])[:best] for f in found]
