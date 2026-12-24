"""Export settings: one description of a finished file, used by the Studio, the command line and Claude alike."""
from __future__ import annotations
import copy, re, shutil, time
from pathlib import Path
from . import engine, ff, sound
from .polish import shape

FORMATS = {"h264": ".mp4", "h265": ".mp4", "prores": ".mov", "webm": ".webm", "gif": ".gif", "wav": ".wav", "mp3": ".mp3"}
SPEEDS = {"h264": dict(fast="superfast", balanced="veryfast", small="slow"), "h265": dict(fast="superfast", balanced="fast", small="medium"), "webm": dict(fast="8", balanced="5", small="2")}
DEFAULTS = {"format": "h264", "shapes": ["same"], "height": None, "fps": None, "rate": "quality", "quality": 85, "mbps": 20.0, "fit_mb": 25.0, "speed": "balanced",
            "from": 0.0, "to": None, "sound": True, "sound_kbps": 256, "loudness": None}


class Stopped(Exception): pass


def settings(given=None) -> dict:
    """Fill in what was left out, and refuse what makes no sense in words a person understands."""
    g = {k: v for k, v in (given or {}).items() if v is not None}; bad = set(g) - set(DEFAULTS)
    if bad: raise ValueError(f"unknown export setting {sorted(bad)}. Use {', '.join(DEFAULTS)}")
    s = {**DEFAULTS, **g}
    if s["format"] not in FORMATS: raise ValueError(f"unknown format '{s['format']}'. Use {', '.join(FORMATS)}")
    if s["rate"] not in ("quality", "mbps", "fit"): raise ValueError("rate is quality, mbps or fit")
    if s["speed"] not in ("fast", "balanced", "small"): raise ValueError("speed is fast, balanced or small")
    for k, a, b in (("height", 144, 4320), ("fps", 1, 120), ("quality", 1, 100), ("mbps", .1, 400), ("fit_mb", .5, 100000), ("sound_kbps", 32, 512), ("from", 0, 1e6), ("to", 0, 1e6), ("loudness", -40, -5)):
        if s[k] is None: continue
        try: s[k] = float(s[k])
        except (TypeError, ValueError): raise ValueError(f"{k} must be a number") from None
        if not a <= s[k] <= b: raise ValueError(f"{k} must be between {a:g} and {b:g}")
    if isinstance(s["shapes"], str): s["shapes"] = s["shapes"].split(",")
    s["shapes"] = list(dict.fromkeys(s["shapes"])) or ["same"]
    for x in s["shapes"]:
        if x != "same": shape(x)
    return s


def bitrate(s, dur) -> float:
    """Megabits a second for the picture when a file size was asked for."""
    return max(.08, s["fit_mb"] * 8 * .96 / max(.1, dur) - (s["sound_kbps"] / 1000 if s["sound"] else 0))


def encoder(s, w, h, fps, dur) -> list[str]:
    """The ffmpeg output settings for one file."""
    f = s["format"]; q = s["quality"]; big = max(1., w * h / 2073600) * max(1., fps / 30); a = []
    col = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]; M = s["mbps"] if s["rate"] == "mbps" else min(bitrate(s, dur), max(1., w * h * fps * .45 / 1e6)); br = ["-b:v", f"{M:.3f}M", "-maxrate", f"{M * (1.5 if s['rate'] == 'mbps' else 1.15):.3f}M", "-bufsize", f"{M * 2:.3f}M"]; kb = f"{s['sound_kbps']:.0f}k"
    if f == "gif": return ["-filter_complex", f"[0:v]split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale={4 if q > 60 else 5}:diff_mode=rectangle", "-loop", "0"]
    if f == "prores": k = 0 if q < 40 else 1 if q < 65 else 2 if q < 85 else 3; a = ["-c:v", "prores_ks", "-profile:v", str(k), "-vendor", "apl0", "-pix_fmt", "yuv422p10le", *col]; snd = ["-c:a", "pcm_s16le"]
    elif f == "webm": a = ["-c:v", "libvpx-vp9", "-row-mt", "1", "-tile-columns", "2", "-deadline", "good", "-cpu-used", SPEEDS[f][s["speed"]], *(["-b:v", "0", "-crf", f"{52 - q * .33:.0f}"] if s["rate"] == "quality" else br), "-pix_fmt", "yuv420p", *col]; snd = ["-c:a", "libopus", "-b:a", kb]
    else:
        crf = 32.5 - q * .175 - (.6 if f == "h265" else 0); lib = "libx265" if f == "h265" else "libx264"
        a = ["-c:v", lib, "-preset", SPEEDS[f][s["speed"]], *(["-crf", f"{crf:.1f}", "-maxrate", f"{60 * big:.0f}M", "-bufsize", f"{120 * big:.0f}M"] if s["rate"] == "quality" else br), "-pix_fmt", "yuv420p", *col, "-movflags", "+faststart", *(["-tag:v", "hvc1", "-x265-params", "log-level=error"] if f == "h265" else [])]; snd = ["-c:a", "aac", "-b:a", kb]
    return [*a, *(snd if s["sound"] else [])]


def plan_for(P, s, x) -> dict:
    p = P.plan if x == "same" else P.reshape(x, keep=False)
    if s["fps"] and s["fps"] != p["fps"]: p = {**p, "fps": int(s["fps"]) if s["fps"] == int(s["fps"]) else s["fps"]}
    return p


def run(P, out, given=None, progress=None) -> list[Path]:
    """Write every file the settings ask for. `progress(done, total, part, parts)` may return False to stop."""
    s = settings(given); base = P.plan; dur = max(c["end"] for c in base["clips"]); a = min(s["from"], dur); b = min(s["to"] or dur, dur); ext = FORMATS[s["format"]]
    if b - a < .05: raise ValueError("the part to export is empty: check the start and end")
    out = Path(out); out = out if out.suffix.lower() == ext else out.with_name((out.stem if out.suffix.lower() in {*FORMATS.values(), ".mkv", ".m4v"} else out.name) + ext); out.parent.mkdir(parents=True, exist_ok=True)
    tmp = P.dir / ".eisencut" / f"export-{time.time_ns()}.wav"; made = []; audio = s["format"] in ("wav", "mp3"); O = s["shapes"]
    try:
        if s["sound"] and s["format"] != "gif" or audio:
            q = copy.deepcopy(base) if s["loudness"] is not None else base
            if s["loudness"] is not None: q["loudness"] = s["loudness"]
            sound.mix(q, tmp, dur)
        if audio: ff.run(["-ss", f"{a:.4f}", "-t", f"{b - a:.4f}", "-i", str(tmp), *(["-c:a", "pcm_s16le"] if ext == ".wav" else ["-c:a", "libmp3lame", "-b:a", f"{min(320, s['sound_kbps']):.0f}k"]), str(out)]); return [out]
        for k, x in enumerate(O):
            p = plan_for(P, s, x); w, h = p["size"]; short = min(base["size"]) * (s["height"] or base["size"][1]) / base["size"][1]; H = round(short * h / min(w, h) / 2) * 2; W = round(H * w / h / 2) * 2
            o = out if len(O) == 1 else out.with_stem(f"{out.stem}-{'original' if x == 'same' else re.sub(chr(92) + 'W+', 'x', x)}"); part = o.with_name(o.stem + ".part" + ext)
            try: engine.render(p, part, P.dir, H, "final", a, b, str(tmp) if s["sound"] and ext != ".gif" else None, (lambda i, n: progress(i, n, k + 1, len(O))) if progress else None, enc=encoder(s, W, H, p["fps"], b - a))
            except BaseException: part.unlink(missing_ok=True); raise
            part.replace(o); made.append(o)
        return made
    finally: tmp.unlink(missing_ok=True)
