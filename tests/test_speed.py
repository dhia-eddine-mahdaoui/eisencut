"""Doing less must not change what comes out: remembered pictures, masks made in pieces, waiting instead of asking."""
import json, threading, time
import cv2
import numpy as np
import pytest
from eisencut import _core, engine, ff, idle, matte, media, prefs
from eisencut.studio import Studio
from conftest import gl


def test_unused_things_go_and_used_ones_stay():
    gone = []; idle.hold("a", lambda: gone.append("a"), .3); idle.hold("b", lambda: gone.append("b"), .3)
    for _ in range(5): time.sleep(.1); idle.hold("b", lambda: gone.append("b"), .3)
    assert gone == ["a"]
    time.sleep(.6); assert gone == ["a", "b"]


def test_what_is_still_in_use_is_asked_again():
    n = []; idle.hold("c", lambda: n.append(1) or len(n) > 1, .1); time.sleep(.6); assert len(n) == 2


def test_long_work_takes_turns(monkeypatch):
    monkeypatch.setattr(ff, "cores", lambda: 4); now = []; most = []
    def go():
        with ff.turn(2.): now.append(1); most.append(len(now)); time.sleep(.05); now.pop()
    T = [threading.Thread(target=go) for _ in range(8)]; [t.start() for t in T]; [t.join() for t in T]; assert len(most) == 8 and max(most) == 2


def test_the_share_of_the_computer_is_a_setting(monkeypatch, tmp_path):
    monkeypatch.setattr(prefs, "HOME", tmp_path); monkeypatch.setattr(ff.os, "cpu_count", lambda: 12); got = []
    for p in ("quiet", "balanced", "full"): prefs.save(dict(power=p)); got.append(ff.cores())
    assert got == [3, 6, 12]
    with pytest.raises(ValueError): prefs.save(dict(power="all"))


def test_findings_about_the_computer_are_kept(monkeypatch, tmp_path):
    monkeypatch.setattr(prefs, "HOME", tmp_path); assert ff.memo("x") is None; ff.memo("x", False); ff.memo("y", dict(a=1)); assert ff.memo("x") is False and ff.memo("y") == dict(a=1)
    (tmp_path / "hardware.json").write_text("[broken"); assert ff.memo("x") is None


def test_the_graphics_chip_decodes_the_same(media_dir):
    p = str(media_dir / "film.mp4"); how = ff.hard("h264"); assert ff.hard("av1") == []
    if not how: pytest.skip("no decoder for H.264 on a graphics chip here")
    see = lambda h: ff.run([*h, "-i", p, "-pix_fmt", "yuv420p", "-f", "md5", "-"]).stdout
    assert see(how) == see([])


def test_pictures_do_not_depend_on_how_they_are_asked_for(made):
    d = max(c["end"] for c in made.plan["clips"]); T = [d * i / 9 for i in range(9)] + [1., 1.04, 1.08]; r = engine.Renderer(made.plan, made.dir, 180, "draft")
    try:
        _core.forget(); a = r.frames(T); b = r.frames(T); _core.forget(); c = [r.frame(t) for t in reversed(T)][::-1]
    finally: r.close()
    assert all(np.array_equal(x, y) and np.array_equal(x, z) for x, y, z in zip(a, b, c))


def test_a_used_context_draws_like_a_new_one(made):
    """Shaders, textures and stills stay from one plan to the next; nothing of the last plan may show."""
    P = made.plan; other = dict(P, look="noir", clips=[dict(c, zoom=1.4, focus=[.2, .4]) for c in P["clips"]]); T = [1., 5., 9.]
    def see(p):
        r = engine.Renderer(p, made.dir, 180, "draft")
        try: return r.frames(T)
        finally: r.close()
    a = see(P); b = see(other); c = see(P); engine._rest(); d = see(P)
    assert all(np.array_equal(x, y) and np.array_equal(x, z) for x, y, z in zip(a, c, d)) and not np.array_equal(a[0], b[0])


@pytest.fixture
def figure(monkeypatch, media_dir, tmp_path):
    """A model that finds the bright half of the picture, and counts how often it is asked."""
    seen = []
    def infer(im, kind="general"): seen.append(1); return (cv2.resize(im[..., 1], (64, 64)) > 110).astype(np.float32)
    monkeypatch.setattr(matte, "infer", infer); return media.analyze(str(media_dir / "film.mp4"), tmp_path), tmp_path, seen


def test_masks_come_in_stretches(figure):
    info, root, seen = figure; matte.fill(info, "general", [3, 5, 7, 12, 13, 40], root); d = matte.MatteCache(root, info["key"], "general").d
    assert sorted(int(p.stem) for p in d.glob("*.png")) == [*range(3, 8), 12, 13, 40] and len(seen) == 2 + 2 + 1 and not [p for p in d.iterdir() if p.suffix != ".png"]
    n = len(seen); matte.fill(info, "general", [3, 4, 5], root); assert len(seen) == n


def test_masks_stop_where_the_film_ends(figure):
    info, root, _ = figure; n = int(info["duration"] * info["fps"]); matte.fill(info, "general", [*range(n - 6, n + 9)], root); assert (matte.MatteCache(root, info["key"], "general").d / f"{n - 1:06d}.png").exists()


@gl
def test_drawing_waits_for_masks_that_are_still_being_made(figure, monkeypatch):
    info, root, _ = figure; monkeypatch.setattr(matte, "ready", lambda *a: True); make = matte.make; cut = lambda k: dict(id=f"c{k}", src=info["path"], start=k * .5, end=k * .5 + .5, subject=dict(bg_blur=6), **{"in": 1. + k * 4})
    p = dict(size=[320, 180], fps=24, look="clean", clips=[cut(0), cut(1), cut(2)], pictures=[dict(src=info["path"], start=.4, end=1.3, size=.5, key="figure", **{"in": 14.})], text=[], hits=[])
    engine.render(p, root / "a.mp4", root, quality="final"); want = [f for f in media.Reader(root / "a.mp4")]
    import shutil
    shutil.rmtree(root / ".eisencut" / "matte"); monkeypatch.setattr(matte, "make", lambda *a: (time.sleep(.5), make(*a))); monkeypatch.setattr(matte, "side_by_side", lambda k: 1); engine.render(p, root / "b.mp4", root, quality="final"); got = [f for f in media.Reader(root / "b.mp4")]
    assert len(got) == len(want) == 36 and all(np.array_equal(a, b) for a, b in zip(got, want))


def test_the_window_waits_for_news(made):
    S = Studio(); S.P = made; S.mt = S._mtime(); r = S.rev(); t = time.time(); assert S.rev(r["seen"], .5)["seen"] == r["seen"] and .4 < time.time() - t < 1.6
    done = []; th = threading.Thread(target=lambda: done.append((S.rev(r["seen"], 20), time.time()))); th.start(); time.sleep(.3); t = time.time(); S.work("Something", lambda: time.sleep(.3)); th.join(5)
    assert done[0][0]["busy"] == "Something" and done[0][1] - t < .3 and json.dumps(done[0][0])


def test_small_pictures_asked_for_together_are_not_mixed_up(media_dir, tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from eisencut import segments
    i = media.analyze(str(media_dir / "film.mp4"), tmp_path); n = int(i["duration"] * i["fps"]); segments.ensure([(i, 0, n - 1)], tmp_path); F = [*range(3, n - 1, 9)]; g = lambda k: segments.find(i, k, k, tmp_path)
    one = [segments._read([segments._Ask(g(k)[0], max(0, k - g(k)[1] - .5) / i["fps"], 320, 180)])[0] for k in F]
    with ThreadPoolExecutor(12) as ex: many = list(ex.map(lambda k: segments.still(i, g(k), k, 320), F))
    assert all(np.array_equal(a, b) for a, b in zip(one, many)) and segments._readers == 0 and not segments._asks


def test_a_jump_gives_every_frame_once(media_dir, tmp_path):
    """ffmpeg filled the half frame before the first picture by showing it twice, and everything after came one frame late."""
    p = str(media_dir / "film.mp4"); see = lambda s: media.Reader(p, s, 160, 90); r = see(0); F = [r.read() for _ in range(16)]; r.close(); r = see(9.5 / 24); G = [r.read() for _ in range(6)]; r.close()
    assert all(np.array_equal(a, b) for a, b in zip(F[10:], G)) and not np.array_equal(G[0], G[1])


@gl
def test_a_moving_shot_shows_each_frame_once(media_dir, tmp_path):
    """The same in a finished video: at the film's own rate, frame k of the shot is frame k of the film."""
    p = str(media_dir / "film.mp4"); plan = dict(size=[640, 360], fps=24, look="clean", clips=[dict(id="a", src=p, start=0, end=1., **{"in": 1.}), dict(id="b", src=p, start=1., end=2., **{"in": 9.})], text=[], hits=[])
    r = engine.Renderer(plan, tmp_path, 180, "draft")
    try: each = [r.frame((k + .5) / 24) for k in range(4, 12)]
    finally: r.close()
    engine.render(plan, tmp_path / "a.mp4", tmp_path, 180, "draft"); V = [f for f in media.Reader(tmp_path / "a.mp4")][4:12]
    d = np.array([[np.abs(a.astype(int) - b).mean() for b in V] for a in each]); assert (d.argmin(1) == np.arange(8)).all()


def test_masks_of_the_last_version_are_carried_over(figure):
    info, root, seen = figure; old = root / ".eisencut" / "matte" / f"{info['key']}-general-3"; old.mkdir(parents=True)
    for i in (4, 5): cv2.imwrite(str(old / f"{i:06d}.png"), np.full((36, 64), 77, np.uint8))
    late = matte._twice(info, root); matte._carried.clear(); matte.fill(info, "general", [4, 5], root); m = matte.MatteCache(root, info["key"], "general").get(4, None)
    assert (m == 77).all() != late and bool(seen) == late and (old / "late").exists() == late          # those that sit one frame late are made again


@gl
def test_many_photographs_need_little_memory(tmp_path):
    from PIL import Image
    made = []; F = []
    for i in range(12): Image.fromarray(np.full((900, 1600, 3), 20 * i + 10, np.uint8)).save(tmp_path / f"p{i}.png"); F.append(str(tmp_path / f"p{i}.png"))
    p = dict(size=[1920, 1080], fps=24, look="clean", clips=[dict(id=f"c{i}", src=f, start=i * .5, end=i * .5 + .5, zoom=2) for i, f in enumerate(F)], text=[], hits=[]); image = engine._image
    def count(name, *a): made.append(name); return image(name, *a)
    engine._image = count; _core.forget(); r = engine.Renderer(p, tmp_path, 1080, "draft")
    try: assert not made; r.frame(.2); assert 1 <= len(set(made)) <= 3; a = r.frames([.2, 5.7]); b = r.frames([5.7, .2]); assert np.array_equal(a[0], b[1]) and np.array_equal(a[1], b[0]) and a[1].mean() > a[0].mean() + 100
    finally: engine._image = image; r.close()


def test_the_processor_helps_when_the_card_is_busy(monkeypatch):
    who = []
    class Net:
        def __init__(self, *a): pass
        def run(self, b): who.append("card"); time.sleep(.4); return b[:4 * 1024 * 1024]
    class Cpu:
        def get_inputs(self): return [type("I", (), dict(name="x"))]
        def run(self, _, x): who.append("cpu"); time.sleep(.4); return [x["x"][:, :1]]
    monkeypatch.setattr(matte, "_help", {}); monkeypatch.setattr(matte, "_session", lambda k: Cpu()); monkeypatch.setattr(matte, "model_path", lambda k: "x"); monkeypatch.setattr(matte._core, "Net", Net); monkeypatch.setattr(ff, "cores", lambda: 6)
    c = matte.Card("general"); x = np.random.default_rng(1).random((1, 3, 1024, 1024)).astype(np.float32); out = []
    T = [threading.Thread(target=lambda: out.append(c.run(None, dict(x=x))[0])) for _ in range(3)]; [(t.start(), time.sleep(.05)) for t in T]; [t.join() for t in T]
    assert who == ["card", "cpu", "card"] and all(np.array_equal(o, x[:, :1]) for o in out) and not c.turn.locked() and not c.second.locked()


def test_a_film_is_read_by_everyone_at_once(monkeypatch):
    big = dict(codec="h264", plain=True, width=1280, height=720); small = dict(big, width=640, height=360); monkeypatch.setattr(ff, "hard", lambda c: ["-hwaccel", "x"]); weights = {}
    for n in (3, 6, 12): monkeypatch.setattr(ff, "cores", lambda: n); weights[n] = [w for _, w in ff.lanes(big)]; assert sum(weights[n]) <= n
    assert weights == {3: [1.5, 1.5], 6: [1.5, 1.5, 3.], 12: [1.5, 1.5, 3., 3., 3.]} and all("-hwaccel" not in h for h, _ in ff.lanes(small))


def test_a_card_that_others_use_is_left_alone_for_a_while(monkeypatch):
    who = []; clock = [0.]
    class Net:
        def __init__(self, *a): pass
        def run(self, b): who.append("card"); clock[0] += 9; return b[:4 * 1024 * 1024]
    class Cpu:
        def get_inputs(self): return [type("I", (), dict(name="x"))]
        def run(self, _, x): who.append("cpu"); clock[0] += 2; return [x["x"][:, :1]]
    monkeypatch.setattr(matte, "_help", {}); monkeypatch.setattr(matte, "_session", lambda k: Cpu()); monkeypatch.setattr(matte, "model_path", lambda k: "x"); monkeypatch.setattr(matte._core, "Net", Net); monkeypatch.setattr(ff, "cores", lambda: 6); monkeypatch.setattr(matte.time, "monotonic", lambda: clock[0])
    c = matte.Card("general"); x = np.zeros((1, 3, 1024, 1024), np.float32); [c.run(None, dict(x=x)) for _ in range(3)]; clock[0] += 30; c.run(None, dict(x=x)); assert who == ["card", "cpu", "cpu", "card"]


def test_a_mask_can_be_saved_while_somebody_reads_the_old_one(tmp_path):
    import threading, time
    import numpy as np
    from eisencut import matte
    C = matte.MatteCache(tmp_path, "k", "general"); C.put(3, np.zeros((8, 8), np.uint8)); f = open(C.d / "000003.png", "rb"); threading.Timer(.15, f.close).start(); C.put(3, np.full((8, 8), 255, np.uint8))
    import cv2
    assert cv2.imread(str(C.d / "000003.png"), 0).min() == 255 and len(list(C.d.iterdir())) == 1
