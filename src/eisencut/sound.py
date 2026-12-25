"""The final mix: the song, sounds from the footage itself, and synthesised whooshes, impacts and risers. No samples needed."""
from __future__ import annotations
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy import signal
from . import ff

SR = 44100
KINDS = ["whoosh", "impact", "boom", "riser", "reverse", "tick", "heartbeat", "drone", "shutter", "glitch"]
SOURCE = "source"                                                   # a sound cut out of the footage


def _sweep(n, f0, f1, q=1.2, seed=0):
    """Noise through a moving band-pass: the body of every whoosh."""
    x = np.random.default_rng(seed).standard_normal(n); f, t, Z = signal.stft(x, SR, nperseg=1024, noverlap=768)
    c = np.exp(np.linspace(np.log(f0), np.log(f1), Z.shape[1])); Z *= np.exp(-.5 * (np.log2((f[:, None] + 1) / c) / (.55 * q)) ** 2)
    y = signal.istft(Z, SR, nperseg=1024, noverlap=768)[1][:n]; y = np.pad(y, (0, n - len(y))); return y / (np.abs(y).max() + 1e-9)


def sfx(kind: str, dur: float | None = None, seed=0) -> tuple[np.ndarray, float]:
    """(stereo sound, seconds from its start to the moment it should land on)."""
    D = dict(whoosh=.55, impact=1.4, boom=2.6, riser=2.0, reverse=1.2, tick=.08, heartbeat=.7, drone=4., shutter=.12, glitch=.25)
    if kind not in D:
        raise ValueError(f"unknown sound '{kind}'. Use one of {', '.join(KINDS)}")
    d = dur or D[kind]; n = int(d * SR); t = np.arange(n) / SR; r = np.random.default_rng(seed + 5); land = 0.; pan = None
    if kind == "whoosh":
        e = np.where(t < d * .55, (t / (d * .55)) ** 2.4, ((d - t) / (d * .45)).clip(0) ** 1.8); h = n // 2; x = np.r_[_sweep(h, 250, 2600, seed=seed), _sweep(n - h, 2600, 380, seed=seed + 1)] * e; land = d * .55; pan = np.linspace(-.7, .7, n) * (1 if seed % 2 else -1)
    elif kind in ("impact", "boom"):
        lo = 34 if kind == "boom" else 44; ph = 2 * np.pi * np.cumsum(lo + (120 if kind == "impact" else 70) * np.exp(-t * 22)) / SR
        x = np.sin(ph) * np.exp(-t * (3.4 if kind == "impact" else 1.7)); x = np.tanh(1.8 * x)
        b, a = signal.butter(2, [900 / (SR / 2), 7000 / (SR / 2)], "band"); x += .42 * signal.lfilter(b, a, r.standard_normal(n)) * np.exp(-t * 26) + .10 * _sweep(n, 1400, 160, 2, seed) * np.exp(-t * 3)
    elif kind == "riser":
        x = _sweep(n, 220, 6500, 1.0, seed) * (t / d) ** 2.2 + .28 * np.sin(2 * np.pi * np.cumsum(110 * 2 ** (2 * (t / d) ** 1.5)) / SR) * (t / d) ** 3; x *= np.minimum(1, (d - t) / .012); land = d
    elif kind == "reverse":
        x = (_sweep(n, 6000, 5000, 2.6, seed) * np.exp(-t * 4.5 / d))[::-1] * np.minimum(1, (d - t) / .008); land = d
    elif kind == "tick":
        x = np.sin(2 * np.pi * 2300 * t) * np.exp(-t * 90)
    elif kind == "heartbeat":
        g = lambda s, a: a * np.sin(2 * np.pi * 48 * (t - s)) * np.exp(-((t - s).clip(0)) * 16) * (t >= s); x = g(0, 1) + g(.24, .7)
    elif kind == "drone":
        x = sum(np.sin(2 * np.pi * f * t + p) for f, p in ((55, 0), (55.4, 1), (82.5, 2), (110.3, .5))) / 4 * np.sin(np.pi * t / d) ** .7
    elif kind == "shutter":
        x = r.standard_normal(n) * (np.exp(-t * 160) + .7 * np.exp(-((t - .05).clip(0)) * 190) * (t > .05))
    else:
        x = np.sign(np.sin(2 * np.pi * np.repeat(r.uniform(80, 1800, n // 900 + 1), 900)[:n] * t)) * np.repeat(r.random(n // 1300 + 1) > .4, 1300)[:n] * .5
    x = x / (np.abs(x).max() + 1e-9)
    if pan is None:
        w = np.roll(x, 90); st = np.c_[x, .8 * x + .2 * w]
    else:
        st = np.c_[x * np.sqrt((1 - pan) / 2), x * np.sqrt((1 + pan) / 2)] * 1.3
    return st.astype(np.float32), land


def loudness(x: np.ndarray, sr=SR) -> float:
    """Integrated loudness in LUFS (ITU-R BS.1770, with both gates)."""
    if len(x) < .4 * sr: return -70.
    def shelf(f0, g, q):
        a = 10 ** (g / 40); w = 2 * np.pi * f0 / sr; c, al = np.cos(w), np.sin(w) / 2 / q; r = 2 * np.sqrt(a) * al
        b = np.array([a * (a + 1 + (a - 1) * c + r), -2 * a * (a - 1 + (a + 1) * c), a * (a + 1 + (a - 1) * c - r)]); d = np.array([a + 1 - (a - 1) * c + r, 2 * (a - 1 - (a + 1) * c), a + 1 - (a - 1) * c - r]); return b / d[0], d / d[0]
    w = 2 * np.pi * 38.135 / sr; al = np.sin(w) / 2 / .5003; y = signal.lfilter(*shelf(1681.97, 3.99984, .7072), x, axis=0); y = signal.lfilter(np.array([1, -2, 1]), np.array([1 + al, -2 * np.cos(w), 1 - al]) / (1 + al), y, axis=0)
    c = np.cumsum(np.r_[0, (y.astype(np.float64) ** 2).sum(1)]); n = int(.4 * sr); k = np.arange(0, len(x) - n + 1, int(.1 * sr)); e = (c[k + n] - c[k]) / n; lu = lambda v: -.691 + 10 * np.log10(np.maximum(v, 1e-12))
    e = e[lu(e) > -70]
    if not len(e): return -70.
    e = e[lu(e) > lu(e.mean()) - 10]; return float(lu(e.mean()))


def master(Y: np.ndarray, target=-14., ceiling=-1.5) -> np.ndarray:
    """The level every platform expects, whatever the song came in at, and no peak that clips once it is encoded."""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    top = 10 ** (ceiling / 20); now = loudness(Y)
    if target is not None and now > -60: Y = Y * np.float32(10 ** (min(float(target) - now, 14) / 20))
    n = len(Y); up = np.abs(signal.resample_poly(Y, 4, 1, axis=0)).max(1)[:4 * n].reshape(n, 4).max(1); pk = np.maximum(up, np.abs(Y).max(1))      # peaks between the samples count too
    w = 2 * int(.008 * SR) + 1; g = uniform_filter1d(minimum_filter1d(np.minimum(1, top / np.maximum(pk, 1e-6)), w), w); return np.clip(Y * g[:, None], -top, top).astype(np.float32)


def _level(x, q=80, win=.05):
    """How loud the loud moments of a sound are."""
    m = np.abs(x).max(1) if x.ndim > 1 else np.abs(x); k = max(1, int(win * SR)); n = len(m) // k
    return float(np.percentile(np.sqrt((x[:n * k].reshape(n, -1) ** 2).mean(1)), q)) if n else float(np.sqrt((x ** 2).mean())) if len(x) else 0.


def _strike(x):
    """Take out tones that hold on, so a film's own music does not come along with the blow. The blow keeps its whole tail."""
    from scipy.ndimage import median_filter
    m = x.mean(1); _, _, Z = signal.stft(m, SR, nperseg=2048, noverlap=1536); S = np.abs(Z).astype(np.float32); H = median_filter(S, (1, 31)); k = 1 - .92 * np.clip(H / (median_filter(H, (25, 1)) + 1e-9) / 2 - .9, 0, 1)
    out = []
    for c in range(x.shape[1]): y = signal.istft(signal.stft(x[:, c], SR, nperseg=2048, noverlap=1536)[2] * k, SR, nperseg=2048, noverlap=1536)[1][:len(x)]; out.append(np.pad(y, (0, len(x) - len(y))))
    return np.stack(out, 1).astype(np.float32)


def _room(x, k):
    """A tail that rings on after the last word."""
    n = int(2.2 * SR); r = np.random.default_rng(3); t = np.arange(n) / SR; h = r.standard_normal((n, 2)) * np.exp(-t * 3.1)[:, None] * np.clip(t / .03, 0, 1)[:, None]; h = signal.sosfilt(signal.butter(2, [260, 3600], "band", fs=SR, output="sos"), h, axis=0); h /= np.sqrt((h ** 2).sum(0))
    y = np.pad(x, ((0, n), (0, 0))); return (y + k * signal.fftconvolve(y, h, axes=0)[:len(y)]).astype(np.float32)


def source(e: dict, ref=.12) -> np.ndarray:
    """A sound from the footage, cleaned for its purpose. `gain` 1 is as loud as the song."""
    d = max(.05, float(e.get("dur") or 1)); kind = e.get("as", "sound"); x = ff.audio(e["src"], SR, max(0, float(e.get("in", 0))), d, 2).copy()
    if len(x) < 64: return np.zeros((1, 2), np.float32)
    x = signal.sosfiltfilt(signal.butter(2, 95 if kind == "voice" else 45, "high", fs=SR, output="sos"), x, axis=0).astype(np.float32)
    if kind == "hit": x = _strike(x)
    lv = _level(x, 97 if kind == "hit" else 80); x *= float(e.get("gain", .8)) * min(ref / max(lv, 1e-5), 24)       # a whisper is raised, silence is not
    if kind == "voice": x = np.tanh(x / (3.2 * ref)) * 3.2 * ref                                                    # even out a shout
    fi, fo = float(e.get("fade_in", .008 if kind == "hit" else .04)), float(e.get("fade_out", min(.5, d * .5) if kind == "hit" else .12)); t = np.arange(len(x)) / SR; x *= (np.clip(t / max(fi, 1e-3), 0, 1) * np.clip((len(x) / SR - t) / max(fo, 1e-3), 0, 1))[:, None].astype(np.float32)
    return _room(x, float(e["echo"])) if e.get("echo") else x


def follow(c: dict, d: float) -> np.ndarray:
    """A clip's own sound, slowed, raced and reversed together with its picture."""
    from .engine import Clip
    k = Clip(c, None, 1.78); n = int(d * SR); T = np.linspace(0, d, max(2, int(d * 200))) + k.t0; S = np.array([k.src_t(v) for v in T]); lo, hi = max(0., float(S.min())), float(S.max())
    if hi - lo < .01: return np.zeros((n, 2), np.float32)
    x = ff.audio(c["src"], SR, lo, hi - lo + .05, 2); s = np.interp(np.arange(n) / SR + k.t0, T, S) - lo; i = np.arange(len(x)) / SR
    return np.stack([np.interp(s, i, x[:, ch], right=0) for ch in (0, 1)], 1).astype(np.float32) if len(x) > 1 else np.zeros((n, 2), np.float32)


def mix(plan: dict, out: str | Path, dur: float) -> str:
    n = int(dur * SR) + 1; M = np.zeros((n, 2), np.float32); duck = np.ones(n, np.float32); V = np.zeros_like(M); X = np.zeros_like(M)

    def put(B, x, t):
        i = int(round(t * SR)); a = max(0, -i); b = min(len(x), n - i)
        if b > a:
            B[i + a:i + b] += x[a:b]
    def under(a, b, k): duck[max(0, int(a * SR)):max(0, int(b * SR))] = np.minimum(duck[max(0, int(a * SR)):max(0, int(b * SR))], k)
    s = plan.get("song") or {}
    if s.get("path"):
        x = ff.audio(s["path"], SR, float(s.get("start", 0)), dur, 2).copy() * float(s.get("gain", 1)); put(M, x, 0)
    fi, fo = float(s.get("fade_in", .02)), float(s.get("fade_out", .8)); t = np.arange(n) / SR
    env = np.clip(t / max(fi, 1e-3), 0, 1) * np.clip((dur - t) / max(fo, 1e-3), 0, 1) ** 1.4
    for a, b in s.get("mute", []):                                 # holes for silence before a drop
        env *= 1 - np.clip(np.minimum((t - a) / .02, (b - t) / .004), 0, 1)
    C = [c for c in plan["clips"] if float(c.get("sound") or 0) and c.get("src") and ff.probe(c["src"])["audio"]]; E = [e for e in plan.get("sfx", []) if e["type"] == SOURCE and ff.probe(e["src"])["audio"]]; ref = _level(M) if s.get("path") else 0; ref = ref if ref > .01 else .12
    with ThreadPoolExecutor(6) as ex: CX = list(ex.map(lambda c: follow(c, c["end"] - c["start"]), C)); EX = list(ex.map(lambda e: source(e, ref), E))
    for c, x in zip(C, CX):
        x = x * float(c["sound"]); k = min(len(x) // 2, int(.04 * SR)); r = np.linspace(0, 1, k)[:, None]; x[:k] *= r; x[len(x) - k:] *= r[::-1]; put(V, x, c["start"]); under(c["start"], c["end"], float(c.get("duck", .35)))
    for e, x in zip(E, EX):
        put(V, x, float(e["t"])); under(float(e["t"]) - .1, float(e["t"]) + float(e.get("dur") or 1) + .05, float(e.get("duck", 1)))
    if duck.min() < 1:
        k = int(.12 * SR); duck = signal.fftconvolve(np.pad(duck, k, "edge"), np.hanning(2 * k + 1) / np.hanning(2 * k + 1).sum(), "valid")[:n].astype(np.float32)
    for k, e in enumerate(plan.get("sfx", [])):
        if e["type"] == SOURCE: continue
        x, land = sfx(e["type"], e.get("dur"), k); put(X, x * float(e.get("gain", .35)), float(e["t"]) - land)
    Y = M * (env * duck)[:, None].astype(np.float32) + V * np.clip((dur - t) / .15, 0, 1)[:, None].astype(np.float32) + X * np.clip((dur - t) / .3, 0, 1)[:, None].astype(np.float32)
    Y = master(Y, plan.get("loudness", -14)); Path(out).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(SR); f.writeframes((Y * 32767).astype("<i2").tobytes())
    return str(out)
