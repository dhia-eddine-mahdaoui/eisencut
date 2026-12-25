"""Listen to the footage: spoken lines, sharp sounds (a blade, a door, a shot) and plain atmosphere, each with its exact source time.

Films bring their own music along, and two songs at once are noise. So everything here is measured against that:
sustained tones mark a stretch as scored, and only what stands clear of them is offered to an edit.
"""
from __future__ import annotations
import functools, json, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy import ndimage, signal
from . import ff

SR = 16000; HOP = 160; STUDY = 2                                     # raise STUDY when this learns something new
PART = 300.                                                         # long films are heard in parts, side by side
_busy: dict = {}


@functools.lru_cache(1)
def _voice():
    """Silero VAD, MIT licence, https://github.com/snakers4/silero-vad"""
    import onnxruntime as ort
    o = ort.SessionOptions(); o.log_severity_level = 4; o.intra_op_num_threads = 1; o.inter_op_num_threads = 1; return ort.InferenceSession(str(Path(__file__).parent / "voice.onnx"), o, providers=["CPUExecutionProvider"])


def speech(x: np.ndarray) -> np.ndarray:
    """How likely it is that someone speaks, for every 32 ms."""
    n = len(x) // 512
    if not n: return np.zeros(0, np.float32)
    X = x[:n * 512].reshape(-1, 512).astype(np.float32); X = np.c_[np.vstack([np.zeros((1, 64), np.float32), X[:-1, -64:]]), X]; h = c = np.zeros((1, 1, 128), np.float32); out = []
    for i in range(0, n, 4000): o, h, c = _voice().run(None, {"input": X[i:i + 4000], "h": h, "c": c}); out.append(o.reshape(-1))
    return np.concatenate(out)


db = lambda v: 20 * np.log10(np.maximum(v, 1e-6))


def _part(path, a, d):
    """Level every 10 ms, attacks, speech and steady tones every 32 ms, for one part."""
    x = ff.audio(path, SR, a, d); n = len(x) // HOP
    if n < 20: return None
    hi = signal.sosfilt(signal.butter(2, 150, "high", fs=SR, output="sos"), x).astype(np.float32); lv = np.sqrt((hi[:n * HOP].reshape(n, HOP) ** 2).mean(1)); f, _, Z = signal.stft(x, SR, nperseg=1024, noverlap=512, padded=False); S = np.abs(Z[5:260]).astype(np.float32)
    H = ndimage.median_filter(S, (1, 25)); W = ndimage.uniform_filter1d(S, 25, axis=1); peaks = H > 1.8 * ndimage.median_filter(H, (15, 1)); tone = (np.where(peaks, np.minimum(H, S), 0) ** 2).sum(0) / ((S ** 2).sum(0) + 1e-9); del W      # tones that stay for most of a second: music, not a voice
    B = np.log1p(200 * np.add.reduceat(S, [0, 4, 9, 18, 34, 60, 100, 160], axis=0)); fl = np.r_[0, np.maximum(0, np.diff(B, axis=1)).mean(0)]; return lv, speech(x), tone, fl


def _study(path) -> dict:
    dur = ff.probe(path)["duration"]; E = np.arange(0, max(.1, dur), PART)
    with ThreadPoolExecutor(4) as ex: G = list(ex.map(lambda a: _part(path, float(a), min(PART, dur - a) or None), E))
    n = int(dur * 100) + 2; m = int(dur * SR / 512) + 2; L = np.full(n, 1e-6); V, T, F = (np.zeros(m) for _ in range(3))
    for a, g in zip(E, G):
        if g is None: continue
        for O, q, r in ((L, g[0], 100), (V, g[1], SR / 512), (T, g[2], SR / 512), (F, g[3], SR / 512)): i = int(round(a * r)); k = min(len(q), len(O) - i); O[i:i + k] = q[:k]
    D = db(L); loud = float(np.percentile(D, 95)) if len(D) else -90
    if loud < -62: return dict(v=STUDY, lines=[], hits=[], air=[])
    r = SR / 512; at = lambda O, a, b, rr=r: O[max(0, int(a * rr)):max(int(a * rr) + 1, int(np.ceil(b * rr)))]

    # lines: from one pause to the next
    on = V > .5; R = []; i = 0
    while i < m:
        if not on[i]: i += 1; continue
        j = i
        while j < m and on[j]: j += 1
        if R and i / r - R[-1][1] < .38 and j / r - R[-1][0] < 5.2: R[-1][1] = j / r
        elif (j - i) / r > .12: R.append([i / r, j / r])
        i = j
    lines = []
    for k, (a, b) in enumerate(R):
        if not .55 <= b - a <= 5.6: continue
        pre, post = a - (R[k - 1][1] if k else 0), (R[k + 1][0] if k + 1 < len(R) else dur) - b; quiet = np.r_[at(D, max(0, a - min(pre, 1.6)), a - .06, 100), at(D, b + .12, min(dur, b + min(post, 1.6)), 100)]; me = float(np.percentile(at(D, a, b, 100), 80)); un = float(np.percentile(quiet, 60)) if len(quiet) > 8 else me - 6
        lines.append(dict(a=round(max(0, a - .06), 3), b=round(min(dur, b + .16), 3), clear=round(me - un, 1), db=round(me, 1), sure=round(float(at(V, a, b).mean()), 2), tone=round(float(np.median(at(T, a, b))), 2), gap=round(float(min(pre, post)), 2)))
    # hits: loud, sudden, and not a syllable
    hits = []; ref = max(loud, -40)
    if len(F) > 9:
        P, _ = signal.find_peaks(F, height=max(.16, 3.2 * float(np.median(F[F > 0])) if (F > 0).any() else 1), distance=int(.16 * r))
        for p in P:
            t = p / r; w = at(D, t - .06, t + .16, 100); u = at(D, max(0, t - .34), t - .05, 100)
            if len(w) < 6 or len(u) < 6: continue
            top = float(w.max()); rise = top - float(np.median(u)); s0 = max(0, int((t - .06) * 100)); jump = np.diff(D[s0:s0 + 24]) if len(D) > s0 + 4 else np.zeros(1); k = s0 + int(np.argmax(jump)) + 1
            if rise < 11 or top < ref - 12 or float(at(V, t - .05, t + .12).max()) > .45: continue
            tail = D[k:k + 160]; e = np.nonzero(tail < top - 22)[0]; q = float(np.clip((rise - 9) / 22, 0, 1)) * .6 + .4 * float(np.clip((top - ref + 14) / 18, 0, 1)); q *= 1 - .75 * float(np.clip((np.median(at(T, t - 1.2, t + 1.2)) - .1) / .3, 0, 1)); hits.append([round(k / 100, 2), round(q, 2), round(float(np.clip((e[e > 6][0] if (e > 6).any() else 160) / 100, .18, 1.6)), 2)])
    # atmosphere: seconds with neither voice nor music
    N = int(dur); air = [[k, round(float(np.median(at(D, k, k + 1, 100))), 1)] for k in range(N) if float(at(V, k, k + 1).max()) < .4 and float(np.median(at(T, k, k + 1))) < .16 and -56 < float(np.median(at(D, k, k + 1, 100))) < -14]
    return dict(v=STUDY, loud=round(loud, 1), music=round(float(np.mean(T > .3)), 2), lines=lines, hits=hits, air=air)


def study(info: dict, root=None) -> dict:
    """What can be heard in one file. Remembered next to the pictures."""
    if info["kind"] != "video": return dict(lines=[], hits=[], air=[])
    f = ff.cache_dir(root or Path(info["path"]).parent) / "media" / f"{info['key']}-sound.json"
    with _busy.setdefault(str(f), threading.Lock()):
        try:
            d = json.loads(f.read_text("utf8"))
            if d.get("v") == STUDY: return d
        except (OSError, ValueError): pass
        try: d = _study(info["path"]) if ff.probe(info["path"])["audio"] else dict(v=STUDY, lines=[], hits=[], air=[])
        except (RuntimeError, ImportError, ValueError): return dict(lines=[], hits=[], air=[])      # a broken sound track never stops an edit
        for n, l in enumerate(d["lines"]): l["id"] = f"{info['key'][:4]}~{n}"
        ff.dump(d, f); return d


def words(info: dict, d: dict, root) -> dict:
    """The words of every usable line, when faster-whisper is installed. Remembered with the rest."""
    L = [l for l in d["lines"] if "text" not in l and good(l) > -.4]
    if not L: return d
    try: from faster_whisper import WhisperModel
    except ImportError: return d
    try:
        m = WhisperModel("small", device="cpu", compute_type="int8")
        for l in L: l["text"] = " ".join(s.text.strip() for s in m.transcribe(ff.audio(info["path"], SR, max(0, l["a"] - .1), l["b"] - l["a"] + .2), beam_size=3, condition_on_previous_text=False)[0]).strip()
    except Exception: return d                                     # no model and no way to fetch one: lines keep their times
    ff.dump(d, ff.cache_dir(root) / "media" / f"{info['key']}-sound.json"); return d


def good(l: dict) -> float:
    """How well a line would stand on its own in an edit: clear, whole, not too long. Below zero: leave it."""
    d = l["b"] - l["a"]; return round(.055 * min(l["clear"], 24) + 1.1 * (l["sure"] - .8) + .35 * min(1, l["gap"] / .6) - 1.3 * max(0, l["tone"] - .12) - .3 * abs(d - 1.9) - .8 * (d < .85) - .85, 3)


def with_sounds(infos: list[dict], root) -> list[dict]:
    """Adds `lines`, `hits` and `air` to every shot, in source seconds."""
    with ThreadPoolExecutor(3) as ex: G = list(ex.map(lambda i: study(i, root), infos))
    out = []
    for i, g in zip(infos, G):
        S = []
        for s in i["shots"]:
            a, b = s["start"], s["end"]; L = [l for l in g["lines"] if a - .2 <= l["a"] < b - .3]; H = [h for h in g["hits"] if a + .04 < h[0] < b - .05]; A = [v for t, v in g["air"] if t + .7 >= a and t + .3 <= b]
            S.append(dict(s, **({"lines": L} if L else {}), **({"sounds": H} if H else {}), **({"air": round(float(np.median(A)), 1)} if A and len(A) >= .6 * max(1, int(b - a)) else {})))
        out.append(dict(i, shots=S))
    return out
