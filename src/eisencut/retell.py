"""What a finished edit says and sounds like: its words measured on the picture, and the sounds laid over its song."""
from __future__ import annotations
import cv2
import numpy as np
from . import ff, media, reference

KEEP = {"from", "to", "box", "color", "lines"}


# ---------------------------------------------------------------- words
def _rows(text, box):
    """Boxes of the single words, shared out by the length of what stands in them."""
    x, y, w, h = box; L = [l.split() for l in text.split("\n")]; out = []; widest = max(sum(len(q) for q in l) + .55 * (len(l) - 1) for l in L)
    for i, l in enumerate(L):
        n = sum(len(q) for q in l) + .55 * (len(l) - 1); k = w / widest; a = x + (w - n * k) / 2
        for q in l: out.append([a, y + h * i / len(L), len(q) * k, h / len(L)]); a += (len(q) + .55) * k
    return out


def _ink(F, box, color=None):
    """The letters' own pixels inside a box and their colour: what stays the same while the picture moves, and stands out from it."""
    h, w = F.shape[1:3]; x0, y0 = int(max(0, box[0]) * w), int(max(0, box[1]) * h); x1, y1 = max(x0 + 2, int(min(1, box[0] + box[2]) * w)), max(y0 + 2, int(min(1, box[1] + box[3]) * h)); P = F[:, y0:y1, x0:x1].astype(np.float32); m = np.median(P, 0); q = m.reshape(-1, 3); s = np.abs(P - m).mean((0, 3)).ravel()
    if color is None:                                               # two groups of colour; letters are the one that touches the border less
        _, lab, C = cv2.kmeans(q, 2, None, (3, 20, 1.), 2, cv2.KMEANS_PP_CENTERS); lab = lab.reshape(m.shape[:2]); edge = np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]]; k = int(edge.mean() < .5); score = [s[(lab.ravel() == j)].mean() if (lab == j).any() else 99 for j in (0, 1)]
        if score[1 - k] + 6 < score[k]: k = 1 - k
        c = q[(lab.ravel() == k) & (s <= np.median(s[lab.ravel() == k]))].mean(0) if (lab == k).any() else C[k]
    else: c = np.array([int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)], np.float32)
    return (slice(y0, y1), slice(x0, x1)), np.abs(m - c).sum(2) < 110, c


def words(b: dict, W: list[dict], size) -> list[dict]:
    """Text settings for words somebody read off the reference: `{text, from, to, box: [left, top, width, height]}` in seconds and shares
    of the picture, with any text setting beside them. Times are measured to the frame, word by word; size, stretch and colour from the box."""
    from .text import TextLayer
    out = []; asp = b["width"] / b["height"]; H = 216; Wd = max(2, round(H * asp / 2) * 2); fps = b["fps"]
    for q in W:
        if not str(q.get("text", "")).strip(): raise ValueError("every entry of `words` needs a text")
        text = str(q["text"]); a, z = float(q.get("from", 0)), float(q.get("to", b["duration"])); given = {k: v for k, v in q.items() if k not in KEEP}
        if z <= a: raise ValueError(f"'{text[:20]}': `to` must be after `from`")
        t = dict(text=text, start=round(a, 3), end=round(z, 3)); box = q.get("box"); R = None
        if box:
            lo = max(0., a - .5); R = media.Reader(b["path"], lo, Wd, H, dur=min(b["duration"], z + .5) - lo, vf=reference._crop(b.get("area"))); F = np.stack(list(R)); R.close(); n = len(F); i0, i1 = int((a - lo) * fps), max(int((a - lo) * fps) + 1, int((z - lo) * fps)); mid = F[i0 + int(.45 * (i1 - i0)):max(i0 + int(.45 * (i1 - i0)) + 1, i0 + int(.9 * (i1 - i0)))]; seen = []
            col = None
            for wb in _rows(text, box):
                at, ink, c = _ink(mid, wb, q.get("color")); col = c if col is None else col
                if ink.sum() < 6: seen.append((None, None)); continue
                on = (np.abs(F[(slice(None), *at)][:, ink].astype(np.float32) - c).sum(2) < 140).mean(1); on = on > .55 * max(on[i0:i1].max(), .3); k = i0 + int(.7 * (i1 - i0)); k = min(k, n - 1)
                if not on[k]: k = next((j for j in range(i0, min(i1, n)) if on[j]), None)
                if k is None: seen.append((None, None)); continue
                s = k
                while s > 0 and on[s - 1]: s -= 1
                e = k
                while e < n - 1 and on[e + 1]: e += 1
                seen.append((lo + s / fps, lo + (e + 1) / fps))
            S = [s if s is not None else a for s, _ in seen]; E = [e for _, e in seen if e is not None]; t["start"] = round(max(0., min(S)), 3); t["end"] = round(max(E), 3) if E and max(E) > min(S) + .1 else round(z, 3)
            if len(S) > 1 and max(S) - min(S) > .07: t["words"] = [round(max(x, y), 3) for x, y in zip(S, np.maximum.accumulate(S))]
            if q.get("color") is None and "fill" not in q: t["fill"] = "#%02x%02x%02x" % tuple(int(v) for v in np.clip(col, 0, 255))
            n = text.count("\n") + 1; lead = float(q.get("leading", 1.12)); cap = box[3] / (1 + (n - 1) * lead); t.update(size=round(cap, 4), pos=[round(box[0] + box[2] / 2, 4), round(box[1] + box[3] / 2, 4)], margin=0)
            l = TextLayer({**t, **{k: v for k, v in given.items() if k in ("font", "upper", "tracking", "leading")}}, *size); k = box[2] * size[0] / size[1] / max(1e-3, l.over * size[0] / size[1])
            if not .93 < k < 1.07: t["stretch"] = [round(float(np.clip(k, .3, 4)), 3), 1]
        if q.get("color"): t["fill"] = q["color"]
        out.append({**t, **{k: v for k, v in given.items() if k != "text"}})
    return out


# ---------------------------------------------------------------- sounds
def sounds(path, song, start, dur) -> list[dict]:
    """The whooshes, hits and risers somebody laid over the song: what is in the edit's sound and not in the song's."""
    from . import song as S
    a = S.features(ff.audio(str(path), S.SR)[: int(dur * S.SR)]); k = int(max(0, start) * S.SR); y = ff.audio(str(song), S.SR)[k:k + int(dur * S.SR)]; y = np.pad(y, (int(max(0, -start) * S.SR), 0)); b = S.features(y); n = min(len(a["M"]), len(b["M"])); X, Y = (np.expm1(v["M"][:n]) for v in (a, b)); best = max(range(-4, 5), key=lambda d: float((a["onset"][:n] * np.roll(b["onset"][:n], d)).sum())); Y = np.roll(Y, best, 0)
    g = np.array([np.median(X[:, j][Y[:, j] > np.quantile(Y[:, j], .6)] / Y[:, j][Y[:, j] > np.quantile(Y[:, j], .6)]) if Y[:, j].any() else 1 for j in range(X.shape[1])]); Y = np.maximum(np.maximum(Y, np.roll(Y, 1, 0)), np.roll(Y, -1, 0)) * g; R = np.maximum(0, X - 1.7 * Y); T = X.sum(1); level = np.median(T) + 1e-6; e = R.sum(1) / level; e = np.convolve(e, np.ones(3) / 3, "same"); out = []; i = 0; f = S.FPS
    while i < n:
        if e[i] < .3: i += 1; continue
        j = i
        while j < n and e[j:j + 5].max() > .12: j += 1
        p = i + int(np.argmax(e[i:j])); d = (j - i) / f; band = R[i:j].sum(0); band = band / (band.sum() + 1e-9); low, high = float(band[:12].sum()), float(band[40:].sum()); rise = (p - i) / max(1, j - i)
        if e[p] > .45 and d > .03: kind = "riser" if d > .7 and rise > .7 else "boom" if low > .5 and d > .8 else "impact" if low > .35 and rise < .5 else "whoosh" if d > .16 else "tick"; out.append(dict(t=round(p / f, 3), type=kind, gain=round(float(np.clip(.16 * e[p] ** .5, .1, .45)), 2), **({"dur": round(min(d, 4), 2)} if kind in ("riser", "whoosh") else {})))
        i = max(j, i + 1)
    return out
