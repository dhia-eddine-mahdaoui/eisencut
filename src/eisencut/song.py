"""Listen to a song: beats, bars, sections, drops, breaths, drum hits, key, mood and lyric timing.

Only numpy and scipy. Every result is in seconds from the start of the file.
"""
from __future__ import annotations
import re
from pathlib import Path
import numpy as np
from scipy import signal
from scipy.ndimage import gaussian_filter1d, maximum_filter1d, median_filter
from . import ff

SR, HOP, N = 22050, 256, 2048
FPS = SR / HOP
KEYS = "C C# D D# E F F# G G# A A# B".split()
MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def _mel(n=64, lo=30, hi=10500):
    m = lambda f: 2595 * np.log10(1 + f / 700)
    e = 700 * (10 ** (np.linspace(m(lo), m(hi), n + 2) / 2595) - 1)
    f = np.fft.rfftfreq(N, 1 / SR)
    fb = np.maximum(0, np.minimum((f - e[:-2, None]) / (e[1:-1] - e[:-2])[:, None],
                                  (e[2:, None] - f) / (e[2:] - e[1:-1])[:, None]))
    return fb / (fb.sum(1, keepdims=True) + 1e-9)


def _norm(x):
    return x / (np.percentile(x, 99.5) + 1e-9)


VERSION = 2                                 # raise it when the study changes; old projects then listen again


def features(x: np.ndarray) -> dict:
    x = np.pad(x, N // 2)
    fr = np.lib.stride_tricks.sliding_window_view(x, N)[::HOP]
    win = np.hanning(N).astype(np.float32)
    S = np.concatenate([np.abs(np.fft.rfft(fr[i:i + 2000] * win)).astype(np.float32)
                        for i in range(0, len(fr), 2000)])
    f = np.fft.rfftfreq(N, 1 / SR)
    M = np.log1p(50 * S @ _mel().T.astype(np.float32))
    ref = maximum_filter1d(M, 3, axis=1)
    d = np.maximum(0, M[2:] - ref[:-2])
    d = np.vstack([np.zeros((2, d.shape[1])), d])
    c = 700 * (10 ** (np.linspace(2595 * np.log10(1 + 30 / 700), 2595 * np.log10(1 + 10500 / 700), 66)[1:-1] / 2595) - 1)
    band = {"low": d[:, c < 160].mean(1), "mid": d[:, (c > 180) & (c < 3000)].mean(1), "high": d[:, c > 5500].mean(1)}
    rms = np.sqrt((S ** 2).mean(1))
    low = np.sqrt((S[:, f < 160] ** 2).mean(1))
    cent = (S * f).sum(1) / (S.sum(1) + 1e-6)
    keep = (f > 65) & (f < 2100)
    pc = np.round(12 * np.log2(f[keep] / 440)).astype(int) + 9
    C = np.zeros((len(S), 12), np.float32)
    for k in range(12):
        C[:, k] = (S[:, keep][:, pc % 12 == k] ** 1.0).sum(1)
    onset = _norm(d.mean(1) + 0.6 * band["low"])
    return dict(M=M, C=C, onset=onset, rms=rms, low=low, cent=cent, **{"b_" + k: _norm(v) for k, v in band.items()})


def tempo(on: np.ndarray) -> float:
    o = on - gaussian_filter1d(on, FPS * 0.5)
    o = np.maximum(o, 0)
    n = len(o)
    ac = signal.fftconvolve(o, o[::-1])[n - 1:]
    lag = np.arange(len(ac))
    lo, hi = int(FPS * 60 / 215), min(int(FPS * 60 / 55), len(ac) // 4 - 2)
    if hi <= lo:
        return 120.0
    at = lambda q: np.interp(q, lag, ac)
    L = np.arange(lo, hi, 0.1)
    comb = at(L) + 0.6 * at(2 * L) + 0.35 * at(3 * L) + 0.5 * at(4 * L) - 0.3 * at(1.5 * L)
    bpm = 60 * FPS / L
    sc = comb * np.exp(-0.5 * (np.log2(bpm / 125) / 0.75) ** 2)
    return float(bpm[np.argmax(sc)])


def track_beats(on: np.ndarray, bpm: float, tight: float = 420) -> np.ndarray:
    p = 60 * FPS / bpm
    e = gaussian_filter1d(on, p / 28)
    e = e / (e.std() + 1e-9)
    n = len(e); D = e.copy(); B = np.full(n, -1)
    offs = np.arange(-int(2 * p), -int(p / 2) + 1)
    pen = -tight * np.log(-offs / p) ** 2
    for t in range(int(2 * p), n):
        s = D[t + offs] + pen
        k = int(np.argmax(s))
        D[t] += s[k]; B[t] = t + offs[k]
    t = n - int(p) + int(np.argmax(D[n - int(p):])) if n > p else 0
    out = []
    while t >= 0:
        out.append(t); t = B[t]
    b = np.array(out[::-1], float)
    # extrapolate backwards to the first beat of the file
    while len(b) and b[0] - p > 0:
        b = np.insert(b, 0, b[0] - p)
    # sub-frame, snapped to the local onset peak
    q = []
    for v in b:
        a, z = int(max(0, v - 3)), int(min(n, v + 4))
        w = on[a:z]
        q.append((np.arange(a, z) * w).sum() / w.sum() if w.sum() > 0.3 else v)
    return np.array(q) / FPS


def _downbeat(beats, F, meter=4):
    if len(beats) < 8:
        return 0
    i = np.clip((beats * FPS).astype(int), 0, len(F["onset"]) - 1)
    low = np.array([F["b_low"][max(0, k - 3):k + 4].max() for k in i])
    ch = np.array([F["C"][a:b].mean(0) if b > a else F["C"][a] for a, b in zip(i, np.append(i[1:], len(F["C"])))])
    ch /= np.linalg.norm(ch, axis=1, keepdims=True) + 1e-9
    jump = np.append(0, 1 - (ch[1:] * ch[:-1]).sum(1))
    snare = np.array([F["b_mid"][max(0, k - 3):k + 4].max() for k in i])
    e = np.array([F["rms"][k:k + int(FPS * .4)].mean() for k in i])
    rise = np.maximum(0, np.append(0, np.diff(np.log(e + 1e-3))))
    z = lambda v: (v - v.mean()) / (v.std() + 1e-9)
    s = z(low) * .8 + z(jump) * 1.2 + z(rise) * .8 - z(snare) * .3
    return int(np.argmax([s[p::meter].mean() for p in range(meter)]))


def hits(F, thr=0.16) -> list[dict]:
    on = F["onset"]
    loc = maximum_filter1d(on, 7)
    base = median_filter(on, 43)
    k = np.where((on == loc) & (on > base + thr))[0]
    out = []
    for i in k:
        if out and i / FPS - out[-1]["t"] < 0.06:
            continue
        v = {b: float(F["b_" + b][max(0, i - 2):i + 3].max()) for b in ("low", "mid", "high")}
        kind = "kick" if v["low"] > .45 and v["low"] >= v["mid"] * .75 else "snare" if v["mid"] > .4 else "hat" if v["high"] > .35 else "note"
        out.append({"t": round(i / FPS, 3), "s": round(float(min(1, on[i])), 3), "kind": kind})
    return out


def sections(beats, down, F, dur) -> tuple[list[dict], list[dict], list[float]]:
    bars = beats[down::4]
    if len(bars) < 4:
        return [dict(start=0, end=round(dur, 3), label="verse", energy=0.5)], [], [round(float(b), 3) for b in bars]
    edges = np.append(bars, min(dur, bars[-1] + (bars[-1] - bars[-2])))
    if edges[0] > 0.6:
        edges = np.insert(edges, 0, 0.0)
    ix = np.clip((edges * FPS).astype(int), 0, len(F["rms"]))
    seg = [slice(a, max(a + 1, b)) for a, b in zip(ix[:-1], ix[1:])]
    db = lambda v: 20 * np.log10(v + 1e-3)
    E = np.array([db(F["rms"][s].mean()) for s in seg]); Lw = np.array([db(F["low"][s].mean()) for s in seg])
    On = np.array([F["onset"][s].mean() for s in seg])
    M = np.array([F["M"][s].mean(0) for s in seg]); C = np.array([F["C"][s].mean(0) for s in seg])
    M = (M - M.mean(0)) / (M.std(0) + .1); C /= np.linalg.norm(C, axis=1, keepdims=True) + 1e-9
    live = E > np.percentile(E, 90) - 22          # ignore silent bars when scaling
    sd = lambda v: (v - v[live].mean()) / (v[live].std() + .6)
    X = np.hstack([1.2 * M / np.sqrt(M.shape[1]), 1.1 * C, .8 * sd(E)[:, None], .8 * sd(Lw)[:, None], .5 * ((On - On.mean()) / (On.std() + .02))[:, None]])
    X = np.clip(X, -3, 3)
    n = len(X); nov = np.zeros(n); bar = float(np.median(np.diff(edges)))
    gap = 2 if n < 24 else 4 if bar < 2.4 else 3
    for w in ((1, 2, 4) if n < 24 else (2, 4, 8)):
        for i in range(1, n):
            a, b = X[max(0, i - w):i], X[i:i + w]
            nov[i] += np.linalg.norm(a.mean(0) - b.mean(0)) * np.sqrt(min(len(a), len(b)) / w)
    want = max(2, int(round(dur / 13))); peaks = []
    for i in sorted(range(1, n), key=lambda i: -nov[i]):
        if len(peaks) >= want or nov[i] < .8 * np.median(nov[1:]):
            break
        if all(abs(i - q) >= gap for q in peaks) and n - i >= 1:
            peaks.append(i)
    cuts = [0, *sorted(peaks), n]
    hi = np.percentile(E, 97); lo = max(np.percentile(E[live], 3) - 3, hi - 20)
    onn = On / (np.percentile(On, 97) + 1e-9)
    lh = np.percentile(Lw, 95); ll = max(np.percentile(Lw[live], 3), lh - 24)
    lown = np.clip((Lw - ll) / (lh - ll + 4) + .1, 0, 1)
    en = np.clip(.5 * np.clip((E - lo) / (hi - lo + 3), 0, 1) + .2 * np.clip(onn, 0, 1) + .3 * lown, 0, 1)
    S = [dict(start=float(edges[a]), end=float(edges[b]), energy=float(en[a:b].mean()), slope=float(en[max(a, b - 2):b].mean() - en[a:a + 2].mean()),
              low=float(lown[a:b].mean())) for a, b in zip(cuts[:-1], cuts[1:])]
    drops = []
    es = [s["energy"] for s in S]; top = float(np.percentile(np.repeat(es, [max(1, int(s["end"] - s["start"])) for s in S]), 80))
    for i, s in enumerate(S):
        prev = S[i - 1] if i else None
        nxt = S[i + 1] if i + 1 < len(S) else None
        up = s["energy"] - prev["energy"] if prev else 0; lowup = s["low"] - prev["low"] if prev else 0
        if prev and s["energy"] > top - .14 and s["energy"] > .5 and (up > .13 or (up > .04 and lowup > .25)):
            s["label"] = "drop"; drops.append(dict(t=s["start"], strength=round(min(1, .4 + 1.5 * up + max(0, lowup)), 2)))
        elif i == 0 and s["energy"] < top - .1:
            s["label"] = "intro"
        elif nxt is None and prev and s["energy"] < prev["energy"] - .1:
            s["label"] = "outro"
        elif nxt and nxt["energy"] - s["energy"] > .1 and nxt["energy"] > top - .14:
            s["label"] = "build"
        elif s["energy"] < top - .24:
            s["label"] = "breakdown"
        else:
            s["label"] = "peak" if s["energy"] > top - .05 else "verse"
    # snap each drop to the exact transient, which is what the eye checks
    for d in drops:
        # the bar line is an estimate: take the nearby attack after which the sound really gets bigger
        per = float(np.median(np.diff(beats))); a, z = int(max(0, (d["t"] - .3) * FPS)), int((d["t"] + 1.6 * per) * FPS); on = F["onset"]; best = None
        for i in range(a, min(z, len(on) - 1)):
            if on[i] > .3 and on[i] == on[max(0, i - 4):i + 5].max():
                g = F["rms"][i + 2:i + int(.6 * FPS)].mean() / (F["rms"][max(0, i - int(.4 * FPS)):max(1, i - 2)].mean() + 1e-4); v = np.log(g + 1e-3) + .35 * on[i] - .25 * abs(i / FPS - d["t"]) / per
                if best is None or v > best[0]: best = (v, i)
        if best:
            t = best[1] / FPS
            for s in S:
                for k in ("start", "end"):
                    if abs(s[k] - d["t"]) < 1e-6:
                        s[k] = t
            d["t"] = round(t, 3)
    S[-1]["end"] = dur; S[0]["start"] = 0.0
    for s in S:
        for k in ("start", "end", "energy"):
            s[k] = round(s[k], 3)
        s.pop("slope"); s["low"] = round(s["low"], 2)
    return S, drops, [round(float(b), 3) for b in bars]


def breaths(F, dur) -> list[dict]:
    """Short holes in the sound: where an edit should go black or freeze."""
    r = gaussian_filter1d(F["rms"], 3); ref = np.percentile(r, 85)
    q = r < .12 * ref
    out = []; i = 0
    while i < len(q):
        if q[i]:
            j = i
            while j < len(q) and q[j]:
                j += 1
            if .12 < (j - i) / FPS < 3 and i / FPS > .5 and j / FPS < dur - .5:
                out.append(dict(start=round(i / FPS, 3), end=round(j / FPS, 3)))
            i = j
        i += 1
    return out


def mood(F, bpm, S, key) -> dict:
    """How hard and how bright a song is. Weights were fitted to 56 tracks whose composer described their feel, and
    checked on tracks left out of the fit (0.69 for intensity, 0.60 for brightness of mood)."""
    act = F["rms"] > .1 * np.percentile(F["rms"], 90)
    if not act.any(): act[:] = True
    o = F["onset"] - F["onset"].mean(); n = len(o); ac = np.fft.irfft(np.abs(np.fft.rfft(o, 2 * n)) ** 2)[:n]; pulse = float((ac / max(ac[0], 1e-9))[int(FPS * .27):int(FPS * 1.1)].max(initial=0))
    M = F["M"]; full = float(M[act].mean()); d = np.maximum(0, M[2:] - M[:-2]).mean(1); snap = float(np.percentile(d, 92) / (full + 1e-6)); bass = float(F["low"][act].mean() / (F["rms"][act].mean() + 1e-9)) / 3
    ar = float(np.clip(.51 + 1.5 * (.233 * full + .0873 * bass - .425 - .51), 0, 1)); va = float(np.clip(.46 + 1.55 * (.324 * pulse + .22 * key.endswith("major") + .796 * snap + .0856 - .46), 0, 1))
    bright = float(np.clip((np.median(F["cent"][act]) - 700) / 2600, 0, 1)); perc = float(np.clip(np.percentile(F["b_low"][act], 90) * 1.2, 0, 1)); en = [s["energy"] for s in S if s["energy"] > .12] or [0]; dyn = float(max(en) - min(en))
    word = ("aggressive" if va < .42 else "driving" if va < .62 else "euphoric") if ar > .64 else ("dark" if va < .38 else "moving" if va < .58 else "uplifting") if ar > .36 else ("melancholic" if va < .4 else "calm" if va < .6 else "tender")
    tags = [word] + (["cinematic", "dynamic"] if dyn > .5 else []) + (["bright"] if bright > .6 else ["warm"] if bright < .25 else []) + (["punchy"] if perc > .6 else [])
    return dict(word=word, tags=tags, arousal=round(ar, 2), valence=round(va, 2), brightness=round(bright, 2), dynamics=round(dyn, 2))


def read_lyrics(path: str, text: str | None = None) -> list[dict]:
    """Timed words from .lrc (line or word level) or .srt/.vtt. Where only the line has a time, its words are marked `guess`."""
    t = Path(path).read_text(encoding="utf-8-sig", errors="replace") if text is None else text; t = t.replace("\r\n", "\n"); L = []
    if path.lower().endswith(".lrc"):
        rows = []; clock = r"\d+:\d+(?:[.:]\d+)?"; sec = lambda v: (lambda q: int(q[0]) * 60 + int(q[1]) + (float("0." + q[2]) if len(q) > 2 else 0))(re.split("[:.]", v)); late = re.search(r"\[offset:\s*([+-]?\d+)\s*\]", t); late = int(late[1]) / 1000 if late else 0.
        for ln in t.splitlines():
            m = re.match(rf"\s*((?:\[{clock}\]\s*)+)(.*)", ln)
            if m: rows += [(max(0., sec(v) - late), m[2], late) for v in re.findall(clock, m[1])]      # a repeated line carries all its times
        rows.sort(key=lambda r: r[0])
        for i, (s, body, late) in enumerate(rows):
            e = rows[i + 1][0] if i + 1 < len(rows) else s + 4; w = [(max(0., sec(a) - late), c.strip()) for a, c in re.findall(rf"<({clock})>([^<]*)", body)]
            L.append((s, w[-1][0] if len(w) > 1 and not w[-1][1] else e, [q for q in w if q[1]] or re.sub(r"<[^>]*>", "", body).split()))
    else:
        ts = r"(?:(\d+):)?(\d+):(\d+)[.,](\d+)"
        for m in re.finditer(ts + r"\s*-->\s*" + ts + r"[^\n]*\n(.+?)(?:\n\s*\n|\Z)", t, re.S):
            g = m.groups(); f = lambda a: int(a[0] or 0) * 3600 + int(a[1]) * 60 + int(a[2]) + float("0." + a[3])
            L.append((f(g[0:4]), f(g[4:8]), re.sub(r"<[^>]+>", "", g[8]).split()))
    out = []
    for li, (s, e, ws) in enumerate(L):
        if not ws:
            continue
        if isinstance(ws[0], tuple):
            for k, (a, w) in enumerate(ws):
                b = ws[k + 1][0] if k + 1 < len(ws) else e
                out.append(dict(w=w, start=round(a, 3), end=round(b, 3), line=li))
        else:
            e = min(e, s + .55 * len(ws) + .6); wt = np.cumsum([0] + [len(w) + 2 for w in ws]); wt = s + (e - s) * wt / wt[-1]
            out += [dict(w=w, start=round(float(a), 3), end=round(float(b), 3), line=li, guess=True) for w, a, b in zip(ws, wt, wt[1:])]
    return out


def transcribe(path: str, model="small") -> list[dict]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise RuntimeError("Lyric transcription needs: pip install faster-whisper. Or pass a .lrc or .srt file.") from e
    x = ff.audio(path, 16000)
    segs, _ = WhisperModel(model, device="cpu", compute_type="int8").transcribe(x, word_timestamps=True, vad_filter=False, condition_on_previous_text=False)
    return [dict(w=w.word.strip(), start=round(w.start, 3), end=round(w.end, 3), line=i, p=round(w.probability, 2)) for i, s in enumerate(segs) for w in s.words or []]


def analyze(path: str, lyrics: str | None = None) -> dict:
    x = ff.audio(path)
    if len(x) < SR:
        raise ValueError("song is shorter than one second")
    dur = len(x) / SR
    from .sound import loudness
    x = (x * 10 ** ((-14 - max(loudness(x[:, None].repeat(2, 1), SR), -50)) / 20)).astype(np.float32)      # a quiet master is not a calm song
    F = features(x); bpm0 = tempo(F["onset"]); beats = track_beats(F["onset"], bpm0)
    beats = beats[beats < dur]
    bpm = 60 / float(np.median(np.diff(beats))) if len(beats) > 3 else bpm0
    # trust measure: how much louder the onset curve is on beats than between them
    bi = np.clip((beats * FPS).astype(int), 0, len(F["onset"]) - 1); on = maximum_filter1d(F["onset"], 5)
    mid = np.clip(((beats[:-1] + beats[1:]) / 2 * FPS).astype(int), 0, len(on) - 1)
    conf = float(np.clip((on[bi].mean() - on[mid].mean()) / (on[bi].mean() + 1e-6) * 1.4, 0, 1)) if len(mid) else 0
    down = _downbeat(beats, F); S, drops, bars = sections(beats, down, F, dur)
    c = F["C"].sum(0); c = c / c.sum()
    r = [(np.corrcoef(np.roll(p, k), c)[0, 1], f"{KEYS[k]} {n}") for k in range(12) for p, n in ((MAJ, "major"), (MIN, "minor"))]
    key = max(r)[1]
    H = hits(F)
    step = int(FPS / 10); m = len(F["rms"]) // step
    ds = lambda v: np.round(np.clip(v[:m * step].reshape(m, step).max(1), 0, 1.5), 2).tolist()
    words = (transcribe(path) if lyrics == "auto" else read_lyrics(*(("lyrics.lrc" if "[" in lyrics[:4000] else "lyrics.srt", lyrics) if "\n" in lyrics else (lyrics,)))) if lyrics else []
    return dict(v=VERSION, path=str(Path(path).resolve()), duration=round(dur, 3), bpm=round(bpm, 2), beat_confidence=round(conf, 2), key=key,
                mood=mood(F, bpm, S, key), sections=S, drops=drops, breaths=breaths(F, dur), bars=bars,
                beats=[round(float(b), 3) for b in beats], hits=H, words=words,
                curves=dict(rate=round(FPS / step, 4), level=ds(_norm(F["rms"])), bass=ds(_norm(F["low"])), kick=ds(F["b_low"])))
