"""Subject mattes (who is in front) with ISNet through onnxruntime. Weights download once, on first use."""
from __future__ import annotations
import functools, os, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from . import ff

URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/{}.onnx"
MODELS = {"general": "isnet-general-use", "anime": "isnet-anime", "fast": "u2netp"}
FAST = "fast"                                 # small model: good enough to find where someone is
_lock = threading.Lock(); _dl = threading.Lock()


FACE = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"


loading: dict = {}                            # what is being downloaded right now, for progress displays


def _get(url: str, p: Path) -> Path:
    with _dl:
        if p.exists(): return p
        p.parent.mkdir(parents=True, exist_ok=True); tmp = p.with_suffix(".part"); loading.update(name=p.stem, done=0, total=0)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "eisencut"}), timeout=20) as r, open(tmp, "wb") as f:
                n = int(r.headers.get("Content-Length") or 0); loading["total"] = n
                while b := r.read(1 << 18): f.write(b); loading["done"] += len(b)
            if n and tmp.stat().st_size != n: raise OSError(f"the download of {p.name} was cut short")
            tmp.replace(p)
        finally: loading.clear(); tmp.unlink(missing_ok=True)
    return p


_off: dict = {}


def ready(kind="general") -> bool:
    """Can figures be separated here? Fetches the model the first time. When it cannot, edits are drawn without that layer."""
    if time.time() - _off.get(kind, (0, ""))[0] < 600: return False
    try: session(kind); return True
    except Exception as e: _off[kind] = (time.time(), str(e)); return False


def why(kind="general") -> str: return _off.get(kind, (0, ""))[1]


def _dir() -> Path: return Path(os.environ.get("EISENCUT_MODELS") or Path.home() / ".cache" / "eisencut")


def face_model() -> Path: return _get(FACE, _dir() / "face_yunet.onnx")


def model_path(kind: str) -> Path: return _get(URL.format(MODELS[kind]), _dir() / (MODELS[kind] + ".onnx"))


def session(kind: str):
    with _lock: return _session(kind)


@functools.lru_cache(4)
def _session(kind: str):
    try:
        import onnxruntime as ort
    except ImportError as e:
        raise RuntimeError("Subject layers need: pip install onnxruntime") from e
    o = ort.SessionOptions(); o.log_severity_level = 3
    if kind == FAST: o.intra_op_num_threads = 2           # several run side by side
    want = [p for p in ("CUDAExecutionProvider", "DmlExecutionProvider", "CoreMLExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()]
    return ort.InferenceSession(str(model_path(kind)), o, providers=want)


def infer(im: np.ndarray, kind="general") -> np.ndarray:
    s = session(kind); n = 320 if kind == "fast" else 1024; x = cv2.resize(im[..., :3], (n, n), interpolation=cv2.INTER_AREA).astype(np.float32) / max(1, im.max())
    g = float(np.clip(np.log(.45) / np.log(max(.02, min(.98, float(x.mean()) + .02))), .38, 1.2)); x = x ** g       # dark scenes hide faces from the model
    x = (x - (np.array([.485, .456, .406], np.float32) if kind != "general" else .5)) / (np.array([.229, .224, .225], np.float32) if kind == "fast" else 1); x = x.astype(np.float32).transpose(2, 0, 1)[None]
    y = s.run(None, {s.get_inputs()[0].name: x})[0][0, 0]               # sessions may be shared between threads
    lo, hi = float(y.min()), float(y.max()); y = (y - lo) / max(hi - lo, 1e-6) if hi > .3 else y * 0
    return y


def refine(im: np.ndarray, m: np.ndarray, w=960) -> np.ndarray:
    """Guided filter: pull the matte edge onto the picture's own edges."""
    h = round(w * im.shape[0] / im.shape[1]); g = cv2.cvtColor(cv2.resize(im[..., :3], (w, h), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
    m = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32); r = (9, 9); b = lambda v: cv2.blur(v, r)
    mg, mm = b(g), b(m); a = (b(g * m) - mg * mm) / (b(g * g) - mg * mg + 4e-4); q = b(a) * g + b(mm - a * mg)
    return fill_holes((np.clip((q - .06) / .88, 0, 1) * 255).astype(np.uint8))


def fill_holes(m: np.ndarray, limit=.035) -> np.ndarray:
    """Close small gaps inside the subject (a shadowed face, a dark belt) so nothing shows through."""
    b = (m < 150).astype(np.uint8); n, lab, st, _ = cv2.connectedComponentsWithStats(b, connectivity=4); H, W = m.shape; o = m.copy()
    for k in range(1, n):
        x, y, w, h, a = st[k]
        if a < limit * H * W and x > 0 and y > 0 and x + w < W and y + h < H:
            o[cv2.dilate((lab == k).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0] = 255
    return cv2.GaussianBlur(o, (3, 3), 0)


class MatteCache:
    """One small PNG per source frame, so a second render costs nothing."""

    def __init__(self, root, key: str, kind: str):
        self.d = ff.cache_dir(root) / "matte" / f"{key}-{kind}-3"; self.d.mkdir(parents=True, exist_ok=True); self.kind = kind; self.raw = {}

    def get(self, i: int, im: np.ndarray) -> np.ndarray:
        p = self.d / f"{i:06d}.png"
        if p.exists():
            m = cv2.imdecode(np.fromfile(str(p), np.uint8), 0)
            if m is not None:
                return m
        m = refine(im, infer(im, self.kind)); ok, b = cv2.imencode(".png", m, [cv2.IMWRITE_PNG_COMPRESSION, 3]); b.tofile(str(p))
        return m


def fill(info: dict, kind: str, frames: list[int], root, step=4):
    """Mattes for many frames of one file. The model runs on every fourth frame; the ones between follow the motion."""
    from . import media, segments
    C = MatteCache(root, info["key"], kind); need = [i for i in frames if not (C.d / f"{i:06d}.png").exists()]
    if not need: return
    fps = info["fps"] or 25; w = min(960, info["width"]); h = round(w * info["height"] / info["width"] / 2) * 2; runs = [[need[0]]]; c = info["crop"]
    for i in need[1:]:
        if i - runs[-1][-1] <= step: runs[-1].append(i)
        else: runs.append([i])
    vf = f"crop=iw*{1 - c[0] - c[2]:.4f}:ih*{1 - c[1] - c[3]:.4f}:iw*{c[0]:.4f}:ih*{c[1]:.4f}" if any(c) else None
    def save(i, m): cv2.imencode(".png", m, [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tofile(str(C.d / f"{i:06d}.png"))
    def one(run):
        a, b = run[0], run[-1]; g = segments.find(info, a, b, root); rd = media.Reader(g[0], max(0, (a - g[1] - .5) / fps), w, h) if g else media.Reader(info["path"], max(0, (a - .5) / fps), w, h, vf=vf); F = []
        while len(F) <= b - a:
            f = rd.read()
            if f is None: break
            F.append(f)
        rd.close()
        if not F: return
        n = len(F); K = sorted({*range(0, n, step), n - 1}); M = {k: cv2.resize(infer(F[k], kind), (w, h)) for k in K}; g = [cv2.cvtColor(cv2.resize(f, (384, max(32, round(384 * h / w)))), cv2.COLOR_RGB2GRAY) for f in F]; gh, gw = g[0].shape
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32); D = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
        def pull(i, k): u = cv2.resize(D.calc(g[i], g[k], None), (w, h)); return cv2.remap(M[k], xx + u[..., 0] * w / gw, yy + u[..., 1] * h / gh, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        for i in range(n):
            if i in M: m = M[i]
            else: p = max(k for k in K if k < i); q = min(k for k in K if k > i); x = (i - p) / (q - p); m = pull(i, p) * (1 - x) + pull(i, q) * x
            save(a + i, refine(F[i], m))
    with ThreadPoolExecutor(5 if kind == FAST else 2) as ex: list(ex.map(one, runs))


def subject_box(m: np.ndarray) -> dict | None:
    """Centre and extent of the main subject in 0..1 of the frame, or None when nothing stands out."""
    b = (m > (.5 if m.dtype.kind == "f" else 128)).astype(np.uint8); n, lab, st, cen = cv2.connectedComponentsWithStats(b)
    if n < 2:
        return None
    k = 1 + int(np.argmax(st[1:, 4])); H, Wd = m.shape; area = st[k, 4] / (H * Wd)
    if area < .012 or area > .92:
        return None
    x, y, w, h = st[k, :4]
    return dict(center=[round(float(cen[k][0] / Wd), 3), round(float(cen[k][1] / H), 3)], box=[round(float(v), 3) for v in (x / Wd, y / H, (x + w) / Wd, (y + h) / H)], area=round(float(area), 3))
