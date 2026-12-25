"""Subject mattes (who is in front) with ISNet through onnxruntime. Weights download once, on first use."""
from __future__ import annotations
import os, subprocess, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from . import _core, ff, idle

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
    """Can figures be separated here? Fetches the model the first time. When it cannot, edits are drawn without that layer.
    The model is opened to be sure of it, once for every version of the runtime: a finished edit is often shown again without needing it at all."""
    if time.time() - _off.get(kind, (0, ""))[0] < 600: return False
    try:
        p = model_path(kind); import importlib.metadata; name = f"{kind} opens with {importlib.metadata.version('onnxruntime')} {p.stat().st_size}"
        if name not in _sure and not ff.memo(name): session(kind); ff.memo(name, True)
        _sure.add(name); return True
    except Exception as e: _off[kind] = (time.time(), str(e)); return False


_sure: set = set()


def why(kind="general") -> str: return _off.get(kind, (0, ""))[1]


def _dir() -> Path: return Path(os.environ.get("EISENCUT_MODELS") or Path.home() / ".cache" / "eisencut")


def face_model() -> Path: return _get(FACE, _dir() / "face_yunet.onnx")


def model_path(kind: str) -> Path: return _get(URL.format(MODELS[kind]), _dir() / (MODELS[kind] + ".onnx"))


SIZE = {"fast": 320}; _open: dict = {}; _help: dict = {}


def session(kind: str):
    """Something with onnxruntime's `run`: the model on the graphics card where that was found to work, otherwise on the processor. Let go after a while without use."""
    with _lock:
        s = _open.get(kind); card = _card(kind)
        if s is None or card and not isinstance(s, Card):
            try: s = Card(kind) if card else _session(kind)
            except RuntimeError:
                if not card: raise
                _cards[kind] = False; s = _session(kind)            # the card is busy or full: this time without it
            _open[kind] = s
    _keep(kind, _open); return s


def _keep(kind, where): idle.hold(("model", kind, id(where)), lambda: where.pop(kind, None) and None, 90. if kind == FAST else 15.)          # the large model takes a gigabyte with everything the driver keeps for it


def release():
    """Let go of the large models now. Whoever is asking one keeps it until the answer is there."""
    for where in (_open, _help): [where.pop(k, None) for k in list(where) if k != FAST]


def _session(kind: str):
    try:
        import onnxruntime as ort
    except ImportError as e:
        raise RuntimeError("Subject layers need: pip install onnxruntime") from e
    o = ort.SessionOptions(); o.log_severity_level = 3; o.intra_op_num_threads = min(ff.cores(), 2 if kind == FAST else 3)       # several run side by side, and beyond three threads little is won
    o.enable_cpu_mem_arena = False; o.enable_mem_pattern = False; o.add_session_config_entry("session.intra_op.allow_spinning", "0")         # threads that wait must not burn a core while they do
    want = [p for p in ("CUDAExecutionProvider", "DmlExecutionProvider", "CoreMLExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()]
    return ort.InferenceSession(str(model_path(kind)), o, providers=want)


class Card:
    """A model on the graphics card, through what Windows brings along. Asked like an onnxruntime session."""

    def __init__(self, kind): self.kind = kind; self.n = SIZE.get(kind, 1024); self.net = _core.Net(str(model_path(kind)), self.n); self.turn = threading.Lock(); self.second = threading.Lock(); self.cpu = 2.5; self.away = 0.

    def get_inputs(self): return [type("Input", (), dict(name="x"))]

    def run(self, _, x):
        """The large model keeps the card busy for more than a second, so the processor takes a picture that would have to wait. It also goes first for a while after another program has kept the card from its work."""
        x = next(iter(x.values()))
        if time.monotonic() >= self.away and self.turn.acquire(blocking=False): return self._run(x)
        if self.kind != FAST and ff.cores() > 3 and self.second.acquire(blocking=False):
            try: s = _help.get(self.kind) or _help.setdefault(self.kind, _session(self.kind)); _keep(self.kind, _help); t = time.monotonic(); y = s.run(None, {s.get_inputs()[0].name: x}); self.cpu = time.monotonic() - t; return y
            finally: self.second.release()
        self.turn.acquire(); return self._run(x)

    def _run(self, x):
        t = time.monotonic()
        try:
            y = self.net.run(np.ascontiguousarray(x, np.float32).tobytes()); now = time.monotonic()
            if self.kind != FAST and now - t > 1.1 * self.cpu: self.away = now + 30
            return [np.frombuffer(y, np.float32).reshape(1, 1, self.n, self.n)]
        except RuntimeError:                                        # taken away by the driver, or out of memory: go on without it
            with _lock: _cards[self.kind] = False; s = _open.get(self.kind); s = _open[self.kind] = _session(self.kind) if s is None or isinstance(s, Card) else s
            return s.run(None, {s.get_inputs()[0].name: x})
        finally: self.turn.release()


_cards: dict = {}


def _card(kind) -> bool:
    """Whether the graphics card gives the same answers as the processor, and soon enough. Found out once per computer, in a process of its own because some drivers hang; until then the processor does it."""
    if os.name != "nt" or os.environ.get("EISENCUT_HARDWARE") == "0": return False
    if kind not in _cards:
        name = f"{kind} on the card, {model_path(kind).stat().st_size}"; _cards[kind] = got = ff.memo(name)
        if got is None:
            def find():
                try: ok = subprocess.run([sys.executable, "-c", f"import sys; from eisencut import matte; sys.exit(0 if matte._judge({kind!r}) else 1)"], timeout=45, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **ff.NOWIN).returncode == 0
                except (OSError, subprocess.SubprocessError): ok = False
                _cards[kind] = ff.memo(name, ok)
            threading.Thread(target=find, daemon=True).start()
    return bool(_cards[kind])


def _judge(kind) -> bool:
    n = SIZE.get(kind, 1024); yy, xx = np.mgrid[0:n, 0:n] / n; r = np.hypot(xx - .5, (yy - .55) * .6); x = np.stack([np.where(r < .22, .8 - .2 * k, .25 + .1 * k * yy) for k in range(3)])[None].astype(np.float32); T = []; c, s = Card(kind), _session(kind)
    for q in (c, c, s):
        t = time.time(); y = (q.net.run(x.tobytes()) if q is c else s.run(None, {s.get_inputs()[0].name: x})[0]); T.append((time.time() - t, y))
    return T[1][0] < 2.5 * T[2][0] and float(np.abs(np.frombuffer(T[1][1], np.float32) - T[2][1].ravel()).max()) < .004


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
        self.d = ff.cache_dir(root) / "matte" / f"{key}-{kind}-4"; self.d.mkdir(parents=True, exist_ok=True); self.kind = kind; self.raw = {}

    def get(self, i: int, im: np.ndarray) -> np.ndarray:
        p = self.d / f"{i:06d}.png"
        if p.exists():
            m = cv2.imdecode(np.fromfile(str(p), np.uint8), 0)
            if m is not None:
                return m
        m = refine(im, infer(im, self.kind)); self.put(i, m, 3)
        return m

    def put(self, i: int, m: np.ndarray, small=1):
        """Whole or not at all: someone may be waiting to read it."""
        t = self.d / f"{i:06d}.{threading.get_ident()}"; cv2.imencode(".png", m, [cv2.IMWRITE_PNG_COMPRESSION, small])[1].tofile(str(t)); p = self.d / f"{i:06d}.png"
        for n in range(60):
            try: t.replace(p); return
            except PermissionError: time.sleep(.01 + .01 * min(n, 9))           # Windows does not replace a file while somebody reads it
        t.unlink(missing_ok=True)
        if not p.exists(): raise OSError(f"cannot save {p}")


_carried: set = set()


def carry_over(info: dict, kind: str, root):
    """Take the masks that version 0.4 left behind. In some files its reader gave the first frame of a stretch twice, so there every later mask belongs to the frame before; those are made again."""
    old = ff.cache_dir(root) / "matte" / f"{info['key']}-{kind}-3"; k = str(old)
    with _lock:
        if k in _carried or not old.is_dir(): return
        _carried.add(k)
        if (old / "late").exists(): return
        if info["kind"] == "video" and _twice(info, root): (old / "late").touch(); return
        new = MatteCache(root, info["key"], kind).d
        for p in old.glob("*.png"):
            if not (new / p.name).exists(): p.replace(new / p.name)


def _twice(info, root) -> bool:
    """Does ffmpeg give the first frame twice after a jump into this footage, as the edit reads it?"""
    from . import segments
    f = next(iter(sorted(segments._dir(info, root).glob("*.mp4"))), info["path"]); fps = info["fps"] or 25; read = lambda i, *a: ff.run(["-threads", "1", "-ss", f"{(i - .5) / fps:.4f}", "-i", str(f), "-an", "-vf", "scale=64:36:flags=area", *a, "-frames:v", "2", "-pix_fmt", "gray", "-f", "rawvideo", "-"]).stdout
    return any(len(x := read(i)) == 4608 and x[:2304] == x[2304:] and x != read(i, "-fps_mode", "passthrough") for i in (5, 8, 11, 14))


STEP = 4                                      # the model runs on every fourth frame; the ones between follow the motion
CALM = .05                                    # and on every eighth where both neighbours, carried to the middle, agree this well


def same(a, b) -> bool:
    """Do two masks (0..1) of one frame agree? Measured against the size of the figure."""
    return float(np.abs(a - b).mean()) < CALM * max(.02, float(np.maximum(a, b).mean()))


def runs(info: dict, kind: str, frames, root) -> list[list[int]]:
    """The frames that have no mask yet, in stretches that are made in one go."""
    carry_over(info, kind, root); d = MatteCache(root, info["key"], kind).d; out = []
    for i in sorted(frames):
        if (d / f"{i:06d}.png").exists(): continue
        if out and i - out[-1][-1] <= STEP: out[-1].append(i)
        else: out.append([i])
    return out


def side_by_side(kind) -> int:
    """How many stretches to work on at once."""
    return max(1, min(5, ff.cores() // 2)) if kind == FAST else min(2, ff.cores())


def fill(info: dict, kind: str, frames, root):
    """Mattes for many frames of one file."""
    R = runs(info, kind, frames, root)
    if R:
        with ThreadPoolExecutor(side_by_side(kind)) as ex: list(ex.map(lambda r: make(info, kind, r, root), R))


def make(info: dict, kind: str, run: list[int], root):
    """The masks from the first to the last frame of a stretch. Only the few frames between two that the model sees are in memory."""
    from . import media, segments
    C = MatteCache(root, info["key"], kind); d = C.d; save = C.put; fps = info["fps"] or 25; w = min(960, info["width"]); h = round(w * info["height"] / info["width"] / 2) * 2; c = info["crop"]; a, b = run[0], run[-1]
    old = any((d / f"{i:06d}.png").exists() for i in {*range(a, b + 1)} - {*run})               # drawn anew with the others, so that they fit together
    vf = f"crop=iw*{1 - c[0] - c[2]:.4f}:ih*{1 - c[1] - c[3]:.4f}:iw*{c[0]:.4f}:ih*{c[1]:.4f}" if any(c) else None
    g = segments.find(info, a, b, root); rd = media.Reader(g[0], max(0, (a - g[1] - .5) / fps), w, h) if g else media.Reader(info["path"], max(0, (a - .5) / fps), w, h, vf=vf)
    gw, gh = 384, max(32, round(384 * h / w)); yy, xx = np.mgrid[0:h, 0:w].astype(np.float32); D = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    gray = lambda f: cv2.cvtColor(cv2.resize(f, (gw, gh)), cv2.COLOR_RGB2GRAY); look = lambda f: (f, cv2.resize(infer(f, kind), (w, h)), gray(f))
    def pull(q, k): u = cv2.resize(D.calc(q, k[2], None), (w, h)); return cv2.remap(k[1], xx + u[..., 0] * w / gw, yy + u[..., 1] * h / gh, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    try:
        f = rd.read(); p = look(f) if f is not None else None; i = a             # p: the last frame the model has seen, number i
        if p: save(i, refine(p[0], p[1]))
        while p and i < b:
            F = []
            while len(F) < min(2 * STEP, b - i) and (f := rd.read()) is not None: F.append(f)
            if not F: break
            q = look(F[-1]); parts = [(F, q)]
            if len(F) > STEP: m = len(F) // 2; y = gray(F[m - 1]); parts = parts if same(pull(y, p), pull(y, q)) else [(F[:m], look(F[m - 1])), (F[m:], q)]
            for F, q in parts:
                n = len(F)
                for k, f in enumerate(F[:-1], 1): y = gray(f); x = k / n; save(i + k, refine(f, pull(y, p) * (1 - x) + pull(y, q) * x))
                i += n; save(i, refine(q[0], q[1])); p = q
    finally: rd.close()
    if old: _core.renewed(str(d))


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
