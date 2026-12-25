"""Listen to the footage: spoken lines and their words, things that are hit, fall or break, and plain atmosphere, each with its exact source time.

Films bring their own music along, and two songs at once are noise. So everything here is measured against that:
sustained tones mark a stretch as scored, and only what stands clear of them is offered to an edit.
"""
from __future__ import annotations
import functools, json, re, subprocess, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy import ndimage, signal
from . import events, ff
from .song import read_lyrics

SR = 16000; HOP = 160; STUDY = 3                                     # raise STUDY when this learns something new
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
    """Level every 10 ms, speech and steady tones every 32 ms, and every sudden sound, for one part."""
    x = ff.audio(path, SR, a, d); n = len(x) // HOP
    if n < 20: return None
    hi = signal.sosfilt(signal.butter(2, 150, "high", fs=SR, output="sos"), x).astype(np.float32); lv = np.sqrt((hi[:n * HOP].reshape(n, HOP) ** 2).mean(1)); f, _, Z = signal.stft(x, SR, nperseg=1024, noverlap=512, padded=False); S = np.abs(Z[5:260]).astype(np.float32)
    H = ndimage.median_filter(S, (1, 25)); W = ndimage.uniform_filter1d(S, 25, axis=1); peaks = H > 1.8 * ndimage.median_filter(H, (15, 1)); tone = (np.where(peaks, np.minimum(H, S), 0) ** 2).sum(0) / ((S ** 2).sum(0) + 1e-9); del W      # tones that stay for most of a second: music, not a voice
    V = speech(x); return lv, V, tone, *events.attacks(x, V)


def _study(path) -> dict:
    dur = ff.probe(path)["duration"]; E = np.arange(0, max(.1, dur), PART)
    with ThreadPoolExecutor(4) as ex: G = list(ex.map(lambda a: _part(path, float(a), min(PART, dur - a) or None), E))
    n = int(dur * 100) + 2; m = int(dur * SR / 512) + 2; L = np.full(n, 1e-6); V, T = np.zeros(m), np.zeros(m); H = []; top = []
    for a, g in zip(E, G):
        if g is None: continue
        H += [dict(c, t=c["t"] + float(a)) for c in g[3]]; top.append(g[4])
        for O, q, r in ((L, g[0], 100), (V, g[1], SR / 512), (T, g[2], SR / 512)): i = int(round(a * r)); k = min(len(q), len(O) - i); O[i:i + k] = q[:k]
    D = db(L); loud = float(np.percentile(D, 95)) if len(D) else -90
    if loud < -62: return dict(v=STUDY, lines=[], hits=[], air=[])
    r = SR / 512; at = lambda O, a, b, rr=r: O[max(0, int(a * rr)):max(int(a * rr) + 1, int(np.ceil(b * rr)))]

    # lines: what the subtitles say, or else from one pause to the next
    C = captions(path); on = V > .5; Q = np.interp(np.arange(m) / r, np.arange(n) / 100, ndimage.uniform_filter1d(D, 5)); R = _spoken(C, V > .35, Q > ndimage.percentile_filter(Q, 15, int(9 * r)) + 9, dur) if C else [(a, b, None) for a, b in _runs(on, .38, 5.2)]; lines = []
    for k, (a, b, t) in enumerate(R):
        if not .55 <= b - a <= 5.6: continue
        pre, post = a - (R[k - 1][1] if k else 0), (R[k + 1][0] if k + 1 < len(R) else dur) - b; quiet = np.r_[at(D, max(0, a - min(max(0, pre), 1.6)), a - .06, 100), at(D, b + .12, min(dur, b + min(max(0, post), 1.6)), 100)]; me = float(np.percentile(at(D, a, b, 100), 80)); un = float(np.percentile(quiet, 60)) if len(quiet) > 8 else me - 6
        while post > .1 and b < dur - .1 and D[int(b * 100) + 4] > un + 7 and post > 0: b += .04; post -= .04      # the last consonant
        lines.append(dict(a=round(max(0, a - .06), 3), b=round(min(dur, b + .16), 3), clear=round(me - un, 1), db=round(me, 1), sure=round(max(.82 if t else 0, float(at(V, a, b).mean())), 2), tone=round(float(np.median(at(T, a, b))), 2), gap=round(float(max(0, min(pre, post))), 2), **(dict(text=t, words=pace(t, a, b, V > .35)) if t else {})))
    hits = events.events(path, H, float(np.percentile(np.concatenate(top), 97))) if H else []
    # atmosphere: seconds with neither voice nor music
    N = int(dur); air = [[k, round(float(np.median(at(D, k, k + 1, 100))), 1)] for k in range(N) if float(at(V, k, k + 1).max()) < .4 and float(np.median(at(T, k, k + 1))) < .16 and -56 < float(np.median(at(D, k, k + 1, 100))) < -14]
    return dict(v=STUDY, loud=round(loud, 1), music=round(float(np.mean(T > .3)), 2), lines=lines, hits=hits, air=air)


def _runs(on, gap, most):
    """Stretches of speech in seconds; short pauses inside a sentence do not end it."""
    r = SR / 512; e = np.flatnonzero(np.diff(np.r_[0, on.astype(np.int8), 0])).reshape(-1, 2) / r; R = []
    for a, b in e:
        if R and a - R[-1][1] < gap and b - R[-1][0] < most: R[-1][1] = b
        elif b - a > .12: R.append([a, b])
    return R


# ---------------------------------------------------------------- what is said

def captions(path) -> list[tuple]:
    """(from, to, text) from subtitles beside the film or inside it, in the language that is spoken when that is known."""
    p = Path(path); near = [q for q in (*(p.with_suffix(e) for e in (".srt", ".vtt")), *sorted(p.parent.glob(glob_safe(p.stem) + ".*.srt")), *sorted(p.parent.glob(glob_safe(p.stem) + ".*.vtt"))) if q.exists()]; t = None
    if near: t = near[0]
    else:
        b = subprocess.run([ff.ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, **ff.NOWIN).stderr.decode("utf8", "replace"); S = re.findall(r"Stream #0:(\d+)(?:\[\w+\])?(?:\((\w+)\))?: Subtitle: (subrip|ass|ssa|mov_text|webvtt|text)", b); A = re.findall(r"Stream #0:\d+(?:\[\w+\])?\((\w+)\): Audio", b)
        if not S: return []
        k = next((s for s in S if A and A[0] != "und" and s[1] == A[0]), None) or next((s for s in S if s[1] == "eng"), S[0])
        try: t = ff.run(["-i", str(path), "-map", f"0:{k[0]}", "-f", "srt", "-"]).stdout.decode("utf8", "replace")
        except RuntimeError: return []
    out = {}
    for w in read_lyrics(str(t)) if isinstance(t, Path) else read_lyrics("film.srt", t): out.setdefault(w["line"], []).append(w)
    return [(q[0]["start"], q[-1]["end"], " ".join(w["w"] for w in q)) for q in out.values()]


glob_safe = lambda s: re.sub(r"([\[\]*?])", r"[\1]", s)


def _spoken(C, voice, loud, dur):
    """Whole sentences with the times at which they are really spoken. A caption is only roughly in time, the voice is exact.
    `voice`: the detector is sure. `loud`: it stands out; that counts where the detector does not know a voice this hoarse, because the caption does."""
    S = []
    for a, b, t in C:
        t = re.sub(r"\[[^\]]*\]|\([^)]*\)|[♪♫#][^♪♫#]*[♪♫#]?|\{[^}]*\}", " ", t); t = re.sub(r"^\s*(?:-\s*)?(?:[A-Z][A-Z .']{1,20}:)?\s*", "", t); t = " ".join(t.split())
        if not t or re.search(r"\s-\s?[A-Z]", t): continue        # two people in one caption
        if S and not re.search(r"[.!?…\"”]$", S[-1][2]) and a - S[-1][1] < .8 and b - S[-1][0] < 6: S[-1] = (S[-1][0], b, S[-1][2] + " " + t)
        else: S.append((a, b, t))
    r = SR / 512; out = []; last = 0.
    for i, (a, b, t) in enumerate(S):
        lo = max(last, a - .4); hi = min(b + .45, S[i + 1][0] if i + 1 < len(S) else dur); i0, i1 = int(lo * r), int(hi * r) + 1; on = voice if voice[i0:i1].sum() > .25 * r else loud; R = _runs(on[i0:i1], .7, 9)
        if not R: continue
        q = [part for part in re.split(r"(?<=[.!?…])\s+", t) if part]; x, y = lo + R[0][0], lo + R[-1][1]; last = y
        P = _runs(on[int(x * r):int(y * r) + 1], .16, 9); u = 0; n = sum(map(len, q))
        if len(q) > 1 and len(P) > 1:                                # two sentences: apart where the voice rests
            z = x; at = 0
            for j, w in enumerate(q[:-1]):
                at += len(w); want = x + (y - x) * at / n; g = min(range(len(P) - 1), key=lambda k: abs(x + P[k][1] - want))
                if abs(x + P[g][1] - want) < .7 and x + P[g][1] > z + .3: out.append((z, x + P[g][1], " ".join(q[u:j + 1]))); z = x + P[g + 1][0]; u = j + 1
            out.append((z, y, " ".join(q[u:])))
        else: out.append((x, y, t))
    return out


def pace(text, a, b, on) -> list[float]:
    """When each word begins: letters shared out over the moments at which there is a voice."""
    r = SR / 512; W = text.split(); T = np.arange(int(a * r), max(int(a * r) + 2, int(b * r) + 1)); v = np.cumsum(np.where(on[np.minimum(T, len(on) - 1)], 1., .04)); at = np.cumsum([0, *[len(w) + 1.5 for w in W]]); return [round(max(a, float(np.interp(q / at[-1] * v[-1], v, T / r))), 3) for q in at[:-1]]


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
        for l in L:
            o = max(0, l["a"] - .1); W = [w for s in m.transcribe(ff.audio(info["path"], SR, o, l["b"] - l["a"] + .2), beam_size=3, condition_on_previous_text=False, word_timestamps=True)[0] for w in s.words or []]; l["text"] = " ".join(w.word.strip() for w in W); l["words"] = [round(o + w.start, 3) for w in W]
    except Exception: return d                                     # no model and no way to fetch one: lines keep their times
    ff.dump(d, ff.cache_dir(root) / "media" / f"{info['key']}-sound.json"); return d


def good(l: dict) -> float:
    """How well a line would stand on its own in an edit: clear, whole, short, and worth saying. Below zero: leave it."""
    d = l["b"] - l["a"]; v = .055 * min(l["clear"], 24) + 1.1 * (l["sure"] - .8) + .35 * min(1, l["gap"] / .6) - 1.3 * max(0, l["tone"] - .12) - .3 * abs(d - 1.9) - .8 * (d < .85) - .85
    if t := l.get("text"):
        n = len(t.split()); v += .3 * (3 <= n <= 9) - .12 * max(0, n - 10) - .5 * (n < 2) - .7 * (not re.search(r"[.!?…\"”]$", t)) - .5 * bool(re.match(r"(?:and|but|so|because|or|then|which|well|uh|um|hmm?|oh)\b", t, re.I)) - .7 * t[:1].islower() + .12 * t.endswith(("!", "?"))
    elif l["gap"] < .45: v -= .8                                      # without its words, only a clear pause on both sides shows that it is whole
    return round(v, 3)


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
