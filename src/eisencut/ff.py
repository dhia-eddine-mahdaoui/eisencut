"""Thin ffmpeg helpers. Uses ffmpeg on PATH, else the copy bundled with imageio-ffmpeg."""
from __future__ import annotations
import functools, json, os, re, shutil, subprocess
from pathlib import Path
import numpy as np

NOWIN = {"creationflags": 0x08000000} if os.name == "nt" else {}


@functools.lru_cache
def ffmpeg() -> str:
    exe = os.environ.get("EISENCUT_FFMPEG") or shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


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
