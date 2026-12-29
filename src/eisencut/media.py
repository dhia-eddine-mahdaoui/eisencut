"""Look at footage and images: shots, motion, action peaks, colour, and where the subject is."""
from __future__ import annotations
import hashlib, json, queue, subprocess, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from . import _core, ff

IMG = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
VID = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpg", ".mpeg", ".gif"}
W = 192                                     # everything is measured on pictures this wide
WIDE = 640                                  # printed words and thumbnails need more

_large = threading.BoundedSemaphore(3)      # a photograph from a good camera is 75 MB once it is open


def is_image(p) -> bool:
    return Path(p).suffix.lower() in IMG


def imread(p) -> np.ndarray:
    """RGB or RGBA uint8; works with non-ASCII Windows paths and EXIF rotation."""
    from PIL import Image, ImageOps
    with _large:
        im = ImageOps.exif_transpose(Image.open(p)); mode = "RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB"
        return np.array(im if im.mode == mode else im.convert(mode))


class Reader:
    """Sequential RGB frames through an ffmpeg pipe."""

    def __init__(self, path, start=0.0, w=0, h=0, fps=None, dur=None, vf=None, gray=False, how=("-threads", "2")):
        i = ff.probe(str(path))
        self.w, self.h = w or i["width"], h or i["height"]
        self.fps = fps or i["fps"] or 25; self.ch = 1 if gray else 3
        f = [*(["setpts=PTS-STARTPTS"] if start > 0 else []), *([vf] if vf else [])]          # a jump lands between two frames, and ffmpeg would fill the gap by giving the first one twice
        if fps:
            f.append(f"fps={fps}")
        f.append(f"scale={self.w}:{self.h}:flags=area" if self.w < i["width"] else f"scale={self.w}:{self.h}:flags=bicubic")
        a = [ff.ffmpeg(), "-v", "error", *how, *(["-ss", f"{max(0, start):.4f}"] if start > 0 else []), "-i", str(path),
             *(["-t", f"{dur:.4f}"] if dur else []), "-an", "-sn", "-vf", ",".join(f), "-f", "rawvideo", "-pix_fmt", "gray" if gray else "rgb24", "-"]
        self.p = subprocess.Popen(a, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=self.w * self.h * self.ch * 2, **ff.NOWIN)

    def ahead(self, k=4):
        """Decode in the background, a few frames ahead of the renderer."""
        import queue, threading
        self.q = queue.Queue(k); self.stop = False
        def job():
            while not self.stop:
                try: f = self._read()
                except (ValueError, OSError): f = None
                while not self.stop:
                    try: self.q.put(f, timeout=.2); break
                    except queue.Full: pass
                if f is None: return
        threading.Thread(target=job, daemon=True).start(); return self

    def read(self):
        if getattr(self, "q", None) is None: return self._read()
        if getattr(self, "over", False): return None
        f = self.q.get(); self.over = f is None; return f

    def _read(self):
        n = self.w * self.h * self.ch; b = self.p.stdout.read(n)
        if len(b) < n:
            return None
        return np.frombuffer(b, np.uint8).reshape((self.h, self.w, 3) if self.ch == 3 else (self.h, self.w))

    def __iter__(self):
        while (f := self.read()) is not None:
            yield f

    def close(self):
        self.stop = True
        try:
            self.p.kill(); self.p.wait(2); self.p.stdout.close()
        except Exception:
            pass


def frame(path, t=0.0, w=0, crop=None) -> np.ndarray:
    if is_image(path):
        im = imread(path)[..., :3]
        return cv2.resize(im, (w, max(1, round(im.shape[0] * w / im.shape[1]))), interpolation=cv2.INTER_AREA) if w else im
    i = ff.probe(str(path)); w = w or i["width"]; c = crop or [0, 0, 0, 0]; vf = f"crop=iw*{1 - c[0] - c[2]:.4f}:ih*{1 - c[1] - c[3]:.4f}:iw*{c[0]:.4f}:ih*{c[1]:.4f}" if any(c) else None; h = int(round(w * i["height"] * (1 - c[1] - c[3]) / (i["width"] * (1 - c[0] - c[2])) / 2) * 2)
    how, weight = ff.decoding(i)                                    # an exact jump into a film decodes everything since the last keyframe
    for back in (0, .1, .5, 1.5):
        with ff.turn(weight): r = Reader(path, max(0, min(t, i["duration"] - .02) - back), w, h, vf=vf, how=how); f = r.read(); r.close()
        if f is not None:
            return f
    raise ValueError(f"no frame at {t}s in {path}")


def bars(path) -> list[float]:
    """Baked-in black bars as [left, top, right, bottom] fractions to crop."""
    if is_image(path):
        return [0, 0, 0, 0]
    i = ff.probe(str(path)); d = i["duration"]
    from . import segments
    heavy = segments.slow(i); h = max(2, round(320 * i["height"] / max(1, i["width"]) / 2) * 2)
    def near(t):                                                    # the closest keyframe will do, and costs a hundredth of an exact jump
        q = subprocess.run([ff.ffmpeg(), "-v", "error", "-nostdin", "-threads", "1", "-noaccurate_seek", "-skip_frame", "nokey", "-ss", f"{t:.3f}", "-i", str(path), "-an", "-frames:v", "1", "-vf", f"scale=320:{h}:flags=area", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True, **ff.NOWIN).stdout
        return np.frombuffer(q, np.uint8).reshape(h, 320, 3).max(2).astype(int) if len(q) == h * 960 else None
    with ThreadPoolExecutor(5) as ex: got = [g for g in ex.map(near, np.linspace(.12, .88, 4 if heavy else 9) * d) if g is not None]
    if len({g.tobytes() for g in got}) < 3:                         # one long group of pictures: ask for a few exact ones
        for t in np.linspace(.2, .8, 1 if heavy else 3) * d:
            try: got.append(frame(path, t, 320).max(2).astype(int))
            except ValueError: pass
    got = [g for g in got if got and g.shape == got[0].shape]; acc = np.maximum.reduce(got) if got else None
    if acc is None:
        return [0, 0, 0, 0]
    r, c = acc.max(1) > 26, acc.max(0) > 26
    if r.sum() < 40 or c.sum() < 40:
        return [0, 0, 0, 0]
    top, bot, le, ri = np.argmax(r), np.argmax(r[::-1]), np.argmax(c), np.argmax(c[::-1])
    f = lambda v, n: round(float(v + 1) / n, 4) if v > 2 else 0
    L, T, R, B = f(le, len(c)), f(top, len(r)), f(ri, len(c)), f(bot, len(r))
    # Bars come in pairs. Dark on one side only is part of the picture: the empty end of a dark window, a night street.
    return [L if R else 0, T if B else 0, R if L else 0, B if T else 0]


def palette(px: np.ndarray, k=4) -> list[str]:
    px = px.reshape(-1, 3).astype(np.float32)
    px = px[np.linspace(0, len(px) - 1, min(len(px), 3000)).astype(int)]
    cv2.setRNGSeed(1)
    _, lab, cen = cv2.kmeans(px, k, None, (3, 12, 1.0), 1, cv2.KMEANS_PP_CENTERS)
    n = np.bincount(lab.ravel(), minlength=k)
    return ["#%02x%02x%02x" % tuple(int(v) for v in cen[j]) for j in np.argsort(-n)]


def _shot_stats(F, fl, fps):
    """F: small RGB frames of one shot; fl: flow summary rows (mag, dx, dy, zoom)."""
    F = [f for f in F if f is not None]
    A = np.stack(F[:: max(1, len(F) // 12)]); g = A.mean(3)
    hsv = cv2.cvtColor(A[len(A) // 2], cv2.COLOR_RGB2HSV)
    fl = np.array(fl) if len(fl) else np.zeros((1, 4))
    m = fl[:, 0]; ms = np.convolve(m, np.ones(5) / 5, "same") if len(m) > 5 else m
    ms = ms.copy(); e = min(3, len(ms) // 4); ms[:e] = 0; ms[len(ms) - e:] = 0
    pk = int(np.argmax(ms)) + 1 if len(ms) else 0
    dx, dy, z = np.median(fl[:, 1]), np.median(fl[:, 2]), np.median(fl[:, 3])
    cam = "still"
    if abs(z) > .0025 and abs(z) * 60 > max(abs(dx), abs(dy)) * .5:
        cam = "push in" if z > 0 else "pull out"
    elif max(abs(dx), abs(dy)) > .22:
        cam = ("pan right" if dx < 0 else "pan left") if abs(dx) > abs(dy) else ("tilt down" if dy < 0 else "tilt up")
    return dict(motion=round(float(np.clip(m.mean() / 4, 0, 1)), 3), action=round(float(np.clip(np.percentile(m, 92) / 7, 0, 1)), 3),
                peak=round(pk / fps, 3), flow=[round(float(dx), 2), round(float(dy), 2)], camera=cam,
                light=round(float(g.mean() / 255), 3), contrast=round(float(g[len(g) // 2].std() / 90), 3),
                sat=round(float(hsv[..., 1].mean() / 255), 3), warm=round(float((A[..., 0].mean() - A[..., 2].mean()) / 128), 3),
                sharp=round(float(np.clip(cv2.Laplacian(g[len(g) // 2].astype(np.float32), cv2.CV_32F).std() / 40, 0, 1)), 3), palette=palette(A[len(A) // 2]))


def empty(im) -> bool:
    """Fog, a wall, plain snow: nothing in the picture to look at."""
    g = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(im[..., :3], (192, 108), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).astype(np.float32), (0, 0), 2.4); return float(g.std()) < 27 and float((np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0)) + np.abs(cv2.Sobel(g, cv2.CV_32F, 0, 1))).mean()) < 11.5


def _empties(F, fps, every=4) -> list[list[float]]:
    """Stretches of a shot with nothing in them, in seconds from its start."""
    out = []; step = every / fps
    for i, f in enumerate(F):
        if f is None or not empty(f): continue
        t = i / fps
        if out and t - out[-1][1] < step * .6: out[-1][1] = round(t + step, 2)
        else: out.append([round(t, 2), round(t + step, 2)])
    return out


def _scan(path, t0, n, fps, h, crop, src_fps, tmp, tick=None, also=None, keep=4, look=12, how=()):
    """Frames, differences and flow for one stretch of the file. ffmpeg does the shrinking: tiny frames come through the pipe,
    and every `look`-th one is also written larger, for thumbnails and for reading printed words."""
    f = ["setpts=PTS-STARTPTS"] if t0 > 0 and src_fps <= fps + .5 else []                    # as in `Reader`: every frame once
    if any(crop):
        l, t, r, b = crop; f.append(f"crop=iw*{1 - l - r:.4f}:ih*{1 - t - b:.4f}:iw*{l:.4f}:ih*{t:.4f}")
    if src_fps > fps + .5 and not also: f.append(f"fps={fps}")
    rate = f"fps={fps}," if src_fps > fps + .5 and also else ""; BH = int(round(WIDE * h / W / 2) * 2); head = ",".join([*f, "split=3[a][c][b]" if also else "split[a][c]"]); step = f"{rate}select='not(mod(n,{look}))',"
    a = [ff.ffmpeg(), "-y", "-v", "error", "-nostdin", *how, *(["-ss", f"{t0:.4f}"] if t0 > 0 else []), "-i", str(path), "-filter_complex", f"[0:v]{head};[a]{rate}scale={W}:{h}:flags=area[s];[c]{step}scale={WIDE}:{BH}:flags=area,format=yuvj420p[t]" + (f";[b]{also[1]}[w]" if also else ""),
         "-map", "[s]", "-an", *(["-frames:v", str(n)] if not also else []), "-pix_fmt", "rgb24", "-f", "rawvideo", "-", "-map", "[t]", "-an", *(["-frames:v", str(n // look + 1)] if not also else []), "-fps_mode", "passthrough", "-c:v", "mjpeg", "-q:v", "3", "-f", "mjpeg", str(tmp), *(["-map", "[w]", "-an", *also[0]] if also else [])]
    n, kept, D, FL, ok = _core.scan(a[0], a[1:], W, h, fps, keep, tick); K = np.frombuffer(kept, np.uint8).reshape(-1, h, W, 3)
    F = [K[i // keep] if i % keep == 0 else None for i in range(n)]; D = np.array(D).reshape(-1, 2); FL = np.array(FL).reshape(-1, 4).tolist(); X = {}
    if also: also[2].replace(also[3]) if ok else also[2].unlink(missing_ok=True)
    if tmp.exists():
        for q, b in enumerate(tmp.read_bytes().split(b"\xff\xd8\xff")[1:]):
            j = np.frombuffer(b"\xff\xd8\xff" + b, np.uint8); im = cv2.imdecode(j, cv2.IMREAD_GRAYSCALE)
            if im is not None: X[q * look] = (_core.letters(im.tobytes(), im.shape[1], im.shape[0]), j)
        tmp.unlink(missing_ok=True)
    return F, D, FL, X


_eyes = threading.local()                                          # opening the detector takes longer than using it; one per thread, as it is not made to be shared


def faces(im: np.ndarray) -> list[list[float]]:
    """Face boxes [x0, y0, x1, y1] in 0..1, largest first. Empty when the small detector cannot be loaded."""
    from .matte import face_model
    try: p = face_model()
    except OSError: return []
    if hasattr(cv2, "utils"): cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
    w = 640; h = max(32, round(w * im.shape[0] / im.shape[1])); s = cv2.cvtColor(cv2.resize(im[..., :3], (w, h), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2BGR)
    try:
        if getattr(_eyes, "model", None) != str(p): _eyes.net = cv2.FaceDetectorYN.create(str(p), "", (w, h), .55); _eyes.model = str(p)
        _eyes.net.setInputSize((w, h)); _, F = _eyes.net.detect(s)
    except (cv2.error, AttributeError): return []
    out = [[round(float(v), 3) for v in (f[0] / w, f[1] / h, (f[0] + f[2]) / w, (f[1] + f[3]) / h)] for f in (F if F is not None else [])]
    return sorted(out, key=lambda b: -(b[2] - b[0]))[:4]


def with_faces(infos: list[dict], root) -> list[dict]:
    """Adds `face` to every shot: how tall the largest whole face is in its best picture, 0..1. Read from the thumbnails, once per file."""
    from concurrent.futures import ThreadPoolExecutor
    out = []
    for i in infos:
        f = ff.cache_dir(root) / "media" / f"{i['key']}-faces.json"
        try: F = json.loads(f.read_text("utf8"))
        except (OSError, ValueError): F = None
        if not isinstance(F, list) or len(F) != len(i["shots"]):
            def one(n):
                p = Path(i["path"]) if i["kind"] == "image" else ff.cache_dir(root) / "thumbs" / f"{i['key']}-s{n}.jpg"
                if not p.exists(): return 0.
                return max((round(b[3] - b[1], 3) for b in faces(imread(str(p))) if b[1] > -.04 and b[0] > -.06 and b[2] < 1.06), default=0.)
            with ThreadPoolExecutor(6) as X: F = list(X.map(one, range(len(i["shots"]))))
            ff.dump(F, f)
        out.append(dict(i, shots=[dict(s, face=v) for s, v in zip(i["shots"], F)]))
    return out


def details(im: np.ndarray, n=5) -> list[list[float]]:
    """The places in a picture worth a close-up, best first, as [x, y] in 0..1."""
    w = 160; h = max(16, round(w * im.shape[0] / im.shape[1])); s = cv2.resize(im[..., :3], (w, h), interpolation=cv2.INTER_AREA); lab = cv2.cvtColor(s, cv2.COLOR_RGB2LAB).astype(np.float32)
    ed = np.abs(cv2.Laplacian(cv2.GaussianBlur(lab[..., 0], (0, 0), 1), cv2.CV_32F)); far = np.linalg.norm(lab - cv2.GaussianBlur(lab, (0, 0), w / 6), axis=2); g = lambda v: cv2.GaussianBlur(v, (0, 0), w / 22)
    m = g(ed) / (g(ed).max() + 1e-6) * .5 + g(far) / (g(far).max() + 1e-6); yy, xx = np.mgrid[0:h, 0:w]; m *= np.clip(1.25 - ((xx / w - .5) ** 2 + (yy / h - .5) ** 2) * 1.6, 0, 1); F = [[round((b[0] + b[2]) / 2, 3), round((b[1] + b[3]) / 2, 3)] for b in faces(im)]; out = F[:2]
    for fx, fy in F: m *= 1 - np.exp(-((xx / w - fx) ** 2 + (yy / h - fy) ** 2) / (2 * .16 ** 2))     # never crop a face in half: go to it or stay away
    for _ in range(max(1, n - len(out))):
        y, x = np.unravel_index(int(np.argmax(m)), m.shape); out.append([round(float((x + .5) / w), 3), round(float((y + .5) / h), 3)]); m = m * (1 - np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * (w / 7) ** 2)))
    return out


def find_cuts(D: np.ndarray, fps: float, min_len=.25) -> list[int]:
    if len(D) < 4:
        return []
    s = D[:, 0] / 40 + D[:, 1] * 1.1
    out = []
    for i in range(1, len(s)):
        w = np.r_[s[max(0, i - 7):i], s[i + 1:i + 8]]
        if s[i] > .38 and s[i] > 2.4 * np.median(w) + .12 and s[i] == s[max(0, i - 2):i + 3].max():
            if not out or i - out[-1] >= min_len * fps:
                out.append(i)
    return out


PROGRESS: dict[str, float] = {}                                      # files being studied right now, 0..1
_BUSY: dict[str, threading.Lock] = {}


STUDY, OLDER = 8, (6,)                                               # raise the first when the study learns something new, and list the old one


def _entry(path, root, max_seconds=None) -> tuple[Path, str, Path]:
    """The first four letters name the shots and never change; the rest changes when the study learns something new.
    A file studied by an older version keeps that study, so an update never makes anyone wait for work already done."""
    p = Path(path).resolve(); st = p.stat(); h = lambda v: hashlib.sha1(f"{p}|{st.st_size}|{int(st.st_mtime)}|{max_seconds}|{v}".encode()).hexdigest(); d = ff.cache_dir(root or p.parent) / "media"
    keys = [h(7)[:12]] if is_image(p) else [h(4)[:4] + h(v)[:8] for v in (STUDY, *OLDER)]; key = next((k for k in keys if (d / f"{k}.json").exists()), keys[0])
    return p, key, d / f"{key}.json"


def known(path, root=None) -> bool:
    """True when this file has been studied before, so asking about it costs nothing."""
    try: return _entry(path, root)[2].exists()
    except OSError: return False


def analyze(path, root=None, max_seconds: float | None = None) -> dict:
    """Index one file. Cached next to the project, keyed by path, size and date."""
    p, key, cf = _entry(path, root, max_seconds)
    if cf.exists(): return json.loads(cf.read_text("utf8"))
    with _BUSY.setdefault(key, threading.Lock()):                    # two askers never study the same file twice
        if cf.exists(): return json.loads(cf.read_text("utf8"))
        PROGRESS[str(p)] = 0.
        try: return _study(p, key, cf, max_seconds)
        finally: PROGRESS.pop(str(p), None)


def _study(p, key, cf, max_seconds) -> dict:
    if is_image(p):
        im = imread(p); h = round(W * im.shape[0] / im.shape[1]); s = cv2.resize(im[..., :3], (W, h), interpolation=cv2.INTER_AREA)
        shot = dict(id=f"{key[:4]}.0", start=0.0, end=0.0, **_shot_stats([s], [], 24), details=details(im))
        out = dict(path=str(p), key=key, kind="image", width=im.shape[1], height=im.shape[0], alpha=im.shape[2] == 4, duration=0, fps=0, crop=[0, 0, 0, 0], shots=[shot])
        ff.dump(out, cf); return out
    i = ff.probe(str(p)); crop = bars(p); dur = min(i["duration"], max_seconds or 1e9)
    aw, ah = i["width"] * (1 - crop[0] - crop[2]), i["height"] * (1 - crop[1] - crop[3])
    h = int(round(W * ah / aw / 2) * 2); fps = min(i["fps"] or 25, 30)
    from . import segments
    also = segments.tee(key, i, crop, cf.parent.parent / "shots") if segments.slow(i) and not max_seconds else None
    # long files are scanned in parallel stretches; the joins are re-checked by overlapping one second
    n = 1 if also else min(max(1, int(dur // 45)), 24); ed = np.round(np.linspace(0, dur, n + 1) * fps).astype(int); lap = int(round(fps))
    keep, look = (8, 24) if dur > 1200 else (4, 12)                 # an hour of film needs fewer samples to be known as well
    cf.parent.mkdir(parents=True, exist_ok=True)
    def tick(k): PROGRESS[str(p)] = min(.99, PROGRESS.get(str(p), 0.) + k / max(1, dur * fps))
    L = [ff.decoding(i)] if n == 1 else ff.lanes(i); free = queue.SimpleQueue(); [free.put(q) for q in L]
    with ThreadPoolExecutor(len(L)) as ex:
        def job(k):                                    # whole frames only, so times stay exact however long the file is
            a, b = int(ed[k]), int(ed[k + 1]); sk = min(a, lap)
            how, weight = lane = free.get()
            try:
                with ff.turn(weight): F, D, FL, X = _scan(p, max(0, (a - sk - .5) / fps), b - a + sk, fps, h, crop, i["fps"] or 25, cf.with_suffix(f".{k}.part"), tick, also, keep, look, how)
            finally: free.put(lane)
            cuts = [c - sk for c in find_cuts(D, fps) if c >= sk]
            F, FL = F[sk:], FL[sk:]; m = b - a - len(F)
            if m > 0 and k < n - 1: F += [None] * m; FL += [(0, 0, 0, 0)] * m
            return a, F, FL, cuts, {k + a - sk: v for k, v in X.items() if k >= sk}
        parts = list(ex.map(job, range(n)))
    F = []; FL = []; cuts = [0]; X = {}
    for a, f, fl, c, x in parts:
        X.update(x)
        cuts += [len(F) + x for x in c if len(F) + x - cuts[-1] > .2 * fps]; F += f; FL += fl
    cuts.append(len(F)); shots = []
    for a, b in zip(cuts, cuts[1:]):
        if b - a < max(5, .3 * fps):
            continue
        s = _shot_stats(F[a:b], FL[a + 1:b], fps)
        got = [f for f in F[a:b] if f is not None]; pk = F[a:b][: max(1, int(min(s["peak"], .8 * (b - a) / fps) * fps) + 1)]; pic = next((f for f in reversed(pk) if f is not None), got[len(got) // 2] if got else None)
        k = [x for x in X if a + 2 <= x < b - 2]; at = a + min(s["peak"], .8 * (b - a) / fps) * fps; text = [[round(max(0, x - a - e) / fps, 2), round((min(x + e, b) - a + look) / fps, 2)] for x in k if X[x][0] >= 10 for e in [fps if X[x][0] >= 100 else 0]]          # wide titles fade in letter by letter
        if pic is not None: (cf.parent.parent / "thumbs").mkdir(parents=True, exist_ok=True); (X[min(k, key=lambda x: abs(x - at))][1] if k else cv2.imencode(".jpg", cv2.cvtColor(pic, cv2.COLOR_RGB2BGR), [1, 85])[1]).tofile(str(cf.parent.parent / "thumbs" / f"{key}-s{len(shots)}.jpg"))      # the library shows it at once
        shots.append(dict(id=f"{key[:4]}.{len(shots)}", start=round(a / fps, 3), end=round(b / fps, 3), **s, **({"empty": e} if (e := _empties(F[a:b], fps, keep)) else {}), **({"text": text} if text else {})))
    for x, y in zip(shots[-2::-1], shots[:0:-1]):                    # a title that is there from the first frame has been fading in just before
        if y.get("text") and y["text"][0][0] < .2 and x["end"] - x["start"] < 1.2 and y["start"] - x["end"] < .1: x["text"] = [[0., round(x["end"] - x["start"], 2)]]
    out = dict(path=str(p), key=key, kind="video", width=int(aw), height=int(ah), alpha=False, duration=round(dur, 3), fps=i["fps"], crop=crop, shots=shots, **({"work": True} if also else {}))
    ff.dump(out, cf)
    return out


def letters(im: np.ndarray) -> int:
    """How many letters stand in the longest line of printed text. Ten or more means a title or a credit; ordinary pictures stay below. 100 is a title set wide apart."""
    g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY); return _core.letters(g.tobytes(), g.shape[1], g.shape[0])


def collect(paths) -> list[str]:
    out = []
    for p in [paths] if isinstance(paths, (str, Path)) else paths:
        p = Path(p)
        if p.is_dir():
            out += sorted(str(q) for q in p.rglob("*") if q.suffix.lower() in IMG | VID and ".eisencut" not in q.parts)
        elif p.exists():
            out.append(str(p))
        else:
            raise FileNotFoundError(p)
    return out


def sheet(items, cols=6, w=300, title=None) -> np.ndarray:
    """Grid of (image, label) pairs as one RGB image."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(str(Path(__file__).parent / "fonts" / "Archivo-VF.ttf"), max(11, w // 22))
    hs = [round(w * im.shape[0] / im.shape[1]) for im, _ in items]; h = max(hs) if hs else 10
    pad = 6; bar = max(16, w // 14)
    rows = (len(items) + cols - 1) // cols
    S = Image.new("RGB", (cols * (w + pad) + pad, rows * (h + bar + pad) + pad), (16, 16, 18)); d = ImageDraw.Draw(S)
    for k, (im, lab) in enumerate(items):
        x = pad + (k % cols) * (w + pad); y = pad + (k // cols) * (h + bar + pad)
        S.paste(Image.fromarray(im).resize((w, hs[k]), Image.LANCZOS), (x, y + bar)); d.text((x + 2, y + 1), lab, fill=(235, 235, 235), font=font)
    return np.array(S)
