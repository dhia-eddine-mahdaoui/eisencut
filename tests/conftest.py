"""Every test makes its own song and footage, so the repository carries no media."""
import subprocess
import sys
import wave
import numpy as np
import pytest
from eisencut import ff


def song(path, bpm=120, secs=32, drop=16, sr=22050):
    """A kick on every beat, a hat between, a pad; twice as full after the drop."""
    n = secs * sr; t = np.arange(n) / sr; x = np.zeros(n); per = 60 / bpm; rng = np.random.default_rng(1)
    def add(at, y):
        i = int(at * sr); y = y[:max(0, n - i)]; x[i:i + len(y)] += y
    k = np.arange(int(.22 * sr)) / sr; kick = np.sin(2 * np.pi * (50 * k + 14 * (1 - np.exp(-k * 32)))) * np.exp(-k * 16); hat = rng.standard_normal(int(.05 * sr)) * np.exp(-np.arange(int(.05 * sr)) / sr * 90)
    for b in range(int(secs / per)):
        at = b * per; hot = at >= drop - .01; bar = 1.25 if b % 4 == 0 else 1.
        add(at, kick * (.75 if hot else .3) * bar); add(at + per / 2, hat * (.28 if hot else .07))
        if hot and b % 2: add(at, rng.standard_normal(int(.12 * sr)) * np.exp(-np.arange(int(.12 * sr)) / sr * 28) * .4)
    for f, g in ((220, .05), (277.2, .04), (329.6, .04)): x += np.sin(2 * np.pi * f * t) * g * np.where(t >= drop, 1.8, 1)
    x = x / np.abs(x).max() * .8
    with wave.open(str(path), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((x * 32767).astype(np.int16).tobytes())
    return str(path)


def film(path, size="640x360", secs=4, shots=("testsrc2", "mandelbrot", "smptehdbars", "testsrc2")):
    """A few different moving pictures cut together."""
    args = []; F = []
    for i, s in enumerate(shots):
        args += ["-f", "lavfi", "-t", str(secs), "-i", f"{s}=size={size}:rate=24"]; F.append(f"[{i}:v]hue=h={i * 80}:s=1.2,format=yuv420p,setsar=1[v{i}]")
    g = ";".join(F) + ";" + "".join(f"[v{i}]" for i in range(len(shots))) + f"concat=n={len(shots)}:v=1[o]"
    subprocess.run([ff.ffmpeg(), "-y", "-v", "error", *args, "-filter_complex", g, "-map", "[o]", "-c:v", "libx264", "-preset", "ultrafast", str(path)], check=True)
    return str(path)


@pytest.fixture(scope="session")
def media_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("media"); song(d / "song.wav"); film(d / "film.mp4"); film(d / "tall.mp4", "360x640", 3, ("mandelbrot", "testsrc2"))
    from PIL import Image
    rng = np.random.default_rng(3)
    for i in range(3):
        a = np.kron(rng.integers(30, 230, (9, 16, 3), dtype=np.uint8), np.ones((60, 60, 1), np.uint8)); Image.fromarray(a).save(d / f"photo{i}.jpg")
    return d


@pytest.fixture(scope="session")
def heard(media_dir):
    from eisencut import song as s
    return s.analyze(str(media_dir / "song.wav"))


@pytest.fixture(scope="session")
def made(media_dir, tmp_path_factory):
    """One finished edit that the slower tests share."""
    from eisencut.project import Project
    if not has_gl(): pytest.skip("no OpenGL 3.3 here")
    P = Project(tmp_path_factory.mktemp("project")); P.set_song(str(media_dir / "song.wav")); P.add_assets([str(media_dir / "film.mp4"), *(str(media_dir / f"photo{i}.jpg") for i in range(3))])
    P.draft(length=12, size=(640, 360), fps=24, seed=3); return P


def has_gl():
    try:
        from eisencut.engine import core
        core(); return True
    except Exception: return False


gl = pytest.mark.skipif(not has_gl(), reason="no OpenGL 3.3 here")


def same(a, b, film=False):
    """The same picture to the last bit. Apple's graphics driver rounds now and then: there, a hair may differ, and
    in a finished film the encoder makes more of it (a missing mask would change the picture by 17 or more, a frame too late by 1.4)."""
    if np.array_equal(a, b): return True
    d = np.abs(np.asarray(a).astype(int) - np.asarray(b)); print(f"pictures differ: at most {d.max()}, {d.mean():.5f} on average, {(d > 0).mean():.2%} of the values"); return sys.platform == "darwin" and (d.mean() < 1 if film else d.max() <= 40 and d.mean() < .1)
