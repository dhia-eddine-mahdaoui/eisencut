"""Thin ffmpeg helpers. Uses ffmpeg on PATH, else the copy bundled with imageio-ffmpeg."""
from __future__ import annotations
import contextlib, functools, json, os, re, shutil, subprocess, threading, time
from pathlib import Path
import numpy as np
from . import prefs

NOWIN = {"creationflags": 0x08004000} if os.name == "nt" else {}       # no console, and below normal priority: whatever the person does goes first


@functools.lru_cache
def ffmpeg() -> str:
    exe = os.environ.get("EISENCUT_FFMPEG") or shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


SHARE = dict(quiet=.25, balanced=.5, full=1.)


def cores() -> int:
    """How many threads heavy work may keep busy, as chosen in Settings. Half of them by default: the second half of a processor's threads adds little speed and makes everything else wait."""
    return max(1, round((os.cpu_count() or 4) * SHARE[prefs.load()["power"]]))


_calm = [0, 0]; _calm_lock = threading.Lock()


@contextlib.contextmanager
def calm():
    """While a long job runs inside this process, the whole process steps back behind the programs in use. Windows only: elsewhere a priority cannot be raised again."""
    if os.name != "nt": yield; return
    import ctypes
    k = ctypes.WinDLL("kernel32"); k.GetCurrentProcess.restype = ctypes.c_void_p; k.GetPriorityClass.argtypes = [ctypes.c_void_p]; k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint]; me = k.GetCurrentProcess()
    with _calm_lock:
        _calm[0] += 1
        if _calm[0] == 1:
            _calm[1] = k.GetPriorityClass(me)
            if _calm[1] == 0x20: k.SetPriorityClass(me, 0x4000)      # normal becomes below normal; anything else was somebody's choice
    try: yield
    finally:
        with _calm_lock:
            _calm[0] -= 1
            if not _calm[0] and _calm[1] == 0x20: k.SetPriorityClass(me, 0x20)


_memo_lock = threading.Lock()


def memo(name: str, value=None):
    """What was found out about this computer, kept between runs. None when it was never asked, or more than a month ago."""
    f = prefs.HOME / "hardware.json"
    with _memo_lock:
        try: d = json.loads(f.read_text("utf8")); d = d if isinstance(d, dict) else {}
        except (OSError, ValueError): d = {}
        if value is None: v = d.get(name); return v[1] if isinstance(v, list) and len(v) == 2 and time.time() - v[0] < 30 * 86400 else None
        d[name] = [time.time(), value]
        with contextlib.suppress(OSError): t = f.with_suffix(".part"); dump(d, t); t.replace(f)
        return value


HARD = {"h264": "libx264", "hevc": "libx265", "vp9": "libvpx-vp9"}      # what graphics chips decode, and how to make a sample of it
_hard_lock = threading.Lock()


_turns = [0.]; _turn = threading.Condition()


@contextlib.contextmanager
def turn(weight=2.):
    """Long decoding waits here until there is room for it, whoever asks and however many files are read at once. `weight`: how many threads it keeps busy."""
    with _turn:
        while _turns[0] and _turns[0] + weight > cores(): _turn.wait()
        _turns[0] += weight
    try: yield
    finally:
        with _turn: _turns[0] -= weight; _turn.notify_all()


def lanes(i: dict) -> list[tuple[list[str], float]]:
    """How to read a whole film in stretches side by side: a `decoding` for everyone who takes part. The graphics chip is busy with two; the processor's share takes the others."""
    how = decoding(i, 300000)
    return [how] * 2 + [(["-threads", "3"], 3.)] * ((cores() - 3) // 3) if "-hwaccel" in how[0] else [how] * 6


def decoding(i: dict, small=800000) -> tuple[list[str], float]:
    """How to read a file that `probe` described: what goes before `-i`, and the weight for `turn`. Small pictures are not worth the way to the graphics chip and back, or only when there are thousands."""
    h = hard(i.get("codec")) if i.get("plain") and i["width"] * i["height"] > small else []
    if h: return [*h, "-threads", "1"], 1.5
    n = cores() if min(i["width"], i["height"]) > 1000 and i.get("codec") not in ("h264", "mjpeg", "prores") else 2; return ["-threads", str(n)], float(n)          # new formats in 4K need everything there is


def hard(codec) -> list[str]:
    """What to tell ffmpeg so that the graphics chip decodes this kind of video, or nothing when it cannot. The pictures are the same to the last bit:
    every device is tried on a small sample once, and only kept when its pictures match the processor's. Should it fail later, ffmpeg goes on without it."""
    if os.name != "nt" or codec not in HARD or os.environ.get("EISENCUT_HARDWARE") == "0": return []
    with _hard_lock: d = _hard_devices().get(codec)
    return [] if d is None else ["-hwaccel", "d3d11va", "-hwaccel_device", str(d)]


@functools.lru_cache(1)
def _hard_devices() -> dict:
    exe = ffmpeg(); name = f"decoding with {exe} {Path(exe).stat().st_size}"; out = memo(name)
    if out is not None: return out
    out = {}; prefs.HOME.mkdir(parents=True, exist_ok=True); x = lambda *a: subprocess.run([exe, "-v", "error", "-nostdin", "-y", *a], capture_output=True, timeout=60, **NOWIN)
    for codec, enc in HARD.items():
        t = prefs.HOME / f"sample-{codec}-{os.getpid()}.mkv"; see = ["-i", str(t), "-pix_fmt", "yuv420p", "-f", "md5", "-"]
        try:
            if x("-f", "lavfi", "-i", "testsrc2=s=1280x720:r=24", "-frames:v", "12", "-pix_fmt", "yuv420p", "-c:v", enc, *(["-deadline", "realtime", "-cpu-used", "8"] if codec == "vp9" else ["-preset", "ultrafast"]), str(t)).returncode: continue
            want = x(*see).stdout
            for n in range(4):
                r = x("-hwaccel", "d3d11va", "-hwaccel_device", str(n), *see)
                if want and r.stdout == want and not r.stderr: out[codec] = n; break
        except (OSError, subprocess.SubprocessError): pass
        finally: t.unlink(missing_ok=True)
    return memo(name, out)


def run(args: list[str], **kw) -> subprocess.CompletedProcess:
    p = subprocess.run([ffmpeg(), "-hide_banner", "-y", *args], capture_output=True, **NOWIN, **kw)
    if p.returncode:
        raise RuntimeError("ffmpeg failed: " + p.stderr.decode("utf8", "replace")[-1500:])
    return p


@functools.lru_cache(maxsize=512)
def probe(path: str) -> dict:
    """Duration, size, fps and stream presence, read from ffmpeg's banner (no ffprobe needed)."""
    p = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, **NOWIN)
    t = p.stderr.decode("utf8", "replace")
    out = {"path": str(path), "duration": 0.0, "width": 0, "height": 0, "fps": 0.0,
           "audio": "Audio:" in t, "video": False}
    if m := re.search(r"Duration: (\d+):(\d+):([\d.]+)", t):
        out["duration"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    for line in t.splitlines():
        if "Video:" in line and "attached pic" not in line:
            out["codec"] = (re.search(r"Video: (\w+)", line) or [0, ""])[1]
            if m := re.search(r"\b(\d{2,5})x(\d{2,5})\b", line):
                out.update(video=True, width=int(m[1]), height=int(m[2]))
            out["full"] = "yuvj" in line or "(pc" in line; out["bt709"] = "bt709" in line or ("bt470" not in line and "smpte170m" not in line and out["height"] >= 720)
            out["plain"] = bool(re.search(r"yuvj?420p\b", line))         # eight bits, the kind every graphics chip decodes
            if m := re.search(r"([\d.]+) fps", line):
                out["fps"] = float(m[1])
            if re.search(r"rotation of -?90", t):
                out["width"], out["height"] = out["height"], out["width"]
            break
    if not out["video"] and not out["audio"]:
        raise ValueError(f"not readable as media: {path}")
    return out


def audio(path: str, sr: int = 22050, start: float = 0, dur: float | None = None, ch: int = 1) -> np.ndarray:
    a = ["-ss", f"{start}"] if start else []
    a += ["-i", str(path)]
    if dur:
        a += ["-t", f"{dur}"]
    raw = run([*a, "-vn", "-ac", str(ch), "-ar", str(sr), "-f", "f32le", "-"]).stdout
    x = np.frombuffer(raw, np.float32)
    return x.reshape(-1, ch) if ch > 1 else x


def cache_dir(near: str | Path) -> Path:
    d = Path(os.environ.get("EISENCUT_CACHE") or Path(near) / ".eisencut")
    d.mkdir(parents=True, exist_ok=True)
    return d


def dump(obj, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf8")
