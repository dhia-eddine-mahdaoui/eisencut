"""The shots an edit uses, copied once to files where every frame opens instantly.

Films keep keyframes many seconds apart, so jumping to a shot decodes hundreds of frames nobody sees. An edit jumps
hundreds of times. This cache makes that cost happen once.
"""
from __future__ import annotations
import threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import ff

LIMIT = 6e9                                 # bytes kept per project; the oldest go first
_lock = threading.Lock()


def _dir(info, root) -> Path: return ff.cache_dir(root) / "shots" / info["key"]


def find(info, a: int, b: int, root) -> tuple[str, int] | None:
    """A cached file that holds source frames a..b, and the source frame it starts at."""
    d = _dir(info, root)
    for p in d.glob("*.mp4") if d.exists() else []:
        x, y = (int(v) for v in p.stem.split("-"))
        if x <= a and b <= y: return str(p), x
    return None


def ensure(need: list[tuple[dict, int, int]], root) -> None:
    """Copy every missing range. Whole shots are taken when they are short, so small changes later cost nothing."""
    by = {}
    for info, a, b in need:
        if info["kind"] != "video": continue
        n = int(info["duration"] * info["fps"]); a, b = max(0, a), min(n - 1, b)
        if b < a or find(info, a, b, root): continue
        f = info["fps"]
        for s in info["shots"]:
            x, y = int(s["start"] * f) - 5, int(s["end"] * f) + 5
            if x <= (a + b) / 2 < y and y - x < (9 if min(info["width"], info["height"]) <= 1200 else 3) * f: a, b = max(0, min(a, x)), min(n - 1, max(b, y))
        by.setdefault(info["key"], (info, []))[1].append([a, b])
    jobs = []
    for info, R in by.values():
        R.sort(); m = [R[0]]
        for a, b in R[1:]:
            if a <= m[-1][1] + 12 and max(b, m[-1][1]) - m[-1][0] < 20 * info["fps"]: m[-1][1] = max(b, m[-1][1])
            else: m.append([a, b])
        jobs += [(info, a, b) for a, b in m]
    if not jobs: return
    with _lock:
        with ThreadPoolExecutor(5) as ex: list(ex.map(lambda j: _copy(*j, root), jobs))
        _trim(ff.cache_dir(root) / "shots")


def size(info) -> tuple[int, int]:
    """Picture size of cached shots."""
    w, h = info["width"], info["height"]; k = min(1, (1440 if info.get("work") else 2160) / min(w, h)); return int(w * k / 2) * 2, int(h * k / 2) * 2


def _copy(info, a, b, root):
    d = _dir(info, root); d.mkdir(parents=True, exist_ok=True); out = d / f"{a}-{b}.mp4"; f = info["fps"]
    if out.exists(): return
    c = info["crop"]; vf = [f"crop=iw*{1 - c[0] - c[2]:.5f}:ih*{1 - c[1] - c[3]:.5f}:iw*{c[0]:.5f}:ih*{c[1]:.5f}"] if any(c) else []; w, h = size(info)
    vf += [f"scale={w}:{h}:flags=area", f"setpts=N/({f}*TB)"]; tmp = d / f"{a}-{b}.part"
    ff.run([*(["-ss", f"{(a - .5) / f:.5f}"] if a else []), "-i", info["path"], "-an", "-sn", "-dn", "-frames:v", str(b - a + 1), "-vf", ",".join(vf), "-r", f"{f}", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", "-tune", "fastdecode", "-g", "1", "-crf", "11", "-f", "mp4", str(tmp)]); tmp.replace(out)


def slow(i) -> bool:
    """Files that take seconds to jump around in: modern web formats, and anything large that is not plain H.264."""
    return i.get("codec") in ("av1", "vp9", "hevc", "vp8") and min(i["width"], i["height"]) > 1000 and i["duration"] < 900 and i["fps"] > 0


def tee(key, i, crop, shots: Path) -> tuple[list[str], str, Path, Path]:
    """What to add to the study's own ffmpeg run so the same decoding also leaves a working copy that opens anywhere at once."""
    aw, ah = int(i["width"] * (1 - crop[0] - crop[2])), int(i["height"] * (1 - crop[1] - crop[3])); w, h = size(dict(width=aw, height=ah, work=True)); f = i["fps"]; out = shots / key / f"0-{int(i['duration'] * f) - 1}.mp4"; out.parent.mkdir(parents=True, exist_ok=True); tmp = out.with_suffix(".part")
    return ["-r", f"{f}", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", "-tune", "fastdecode", "-g", "6", "-crf", "13", "-f", "mp4", str(tmp)], f"scale={w}:{h}:flags=area,setpts=N/({f}*TB)", tmp, out


def still(info, got, n, w=640):
    """One small picture from the cache, without asking ffmpeg about the file first."""
    import numpy as np
    W, H = size(info); h = round(w * H / W / 2) * 2; p = ff.run(["-ss", f"{max(0, n - got[1] - .5) / info['fps']:.5f}", "-i", got[0], "-an", "-frames:v", "1", "-vf", f"scale={w}:{h}:flags=area", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]); return np.frombuffer(p.stdout, np.uint8).reshape(h, w, 3)


def _trim(d: Path):
    F = sorted(((p.stat().st_mtime, p.stat().st_size, p) for p in d.rglob("*.mp4")), reverse=True); n = 0
    for t, s, p in F:
        n += s
        if n > LIMIT and time.time() - t > 600: p.unlink(missing_ok=True)


def of_plan(plan, info: dict, root) -> None:
    """Everything a plan shows, with room for its transitions."""
    from .engine import Clip, windows
    asp = 1.78; C = [Clip(c, info.get(c.get("src")), asp) for c in plan["clips"]]; need = []
    def add(k, lo, hi):
        f = k.info["fps"] or 25; T = [k.src_t(lo + (hi - lo) * i / 12) for i in range(13)]; need.append((k.info, int(min(T) * f) - 2, int(max(T) * f) + 5))
    for i, c in enumerate(C):
        lo = min(c.t0, windows(plan, C, i)[2]); hi = max(c.t1, windows(plan, C, i + 1)[3]) if i + 1 < len(C) else c.t1
        if c.info and c.info["kind"] == "video": add(c, lo, hi)
        for x in c.c.get("panes") or []:
            q = info.get(x.get("src"))
            if q and q["kind"] == "video": k = Clip(dict(x, start=c.t0 + float(x.get("at", 0)), end=c.t1), q, asp); add(k, k.t0, hi)
    ensure(need, root)
