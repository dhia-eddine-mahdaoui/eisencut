"""Pictures that float over the edit: placed, cut out, framed, grouped."""
import cv2
import numpy as np
import pytest
from conftest import gl
from eisencut import engine
from eisencut.project import Project, check


@pytest.fixture(scope="module")
def art(tmp_path_factory):
    d = tmp_path_factory.mktemp("art"); red = np.full((300, 400, 3), (30, 30, 230), np.uint8); cv2.imwrite(str(d / "red.png"), red); g = np.zeros((300, 300, 3), np.uint8); g[:] = (0, 255, 0); cv2.circle(g, (150, 150), 90, (240, 90, 20), -1); cv2.imwrite(str(d / "green.png"), g)
    k = np.zeros((300, 300, 3), np.uint8); cv2.circle(k, (150, 150), 60, (255, 255, 255), -1); cv2.imwrite(str(d / "light.png"), k); return {n: str(d / f"{n}.png") for n in ("red", "green", "light")}


def plan(*pics, **k): return dict(version=1, size=[640, 360], fps=24, look="clean", camera=dict(handheld=0), clips=[dict(id="a", src=None, color="#808080", start=0, end=4)], pictures=list(pics), text=[], hits=[], sfx=[], **k)


def draw(p, times, root):
    r = engine.Renderer(p, root, quality="draft")
    try: return [f.astype(int) for f in r.frames(times)]
    finally: r.close()


def red(f): return (f[..., 0] > 150) & (f[..., 1] < 110) & (f[..., 2] < 110)
def box(m): y, x = np.nonzero(m); return [x.min() / m.shape[1], y.min() / m.shape[0], (x.max() + 1) / m.shape[1], (y.max() + 1) / m.shape[0]] if len(x) else None


@gl
def test_a_picture_lies_where_the_plan_says(art, tmp_path):
    p = plan(dict(src=art["red"], start=1, end=3, pos=[.25, .5], size=.5)); assert not check(p); a, b, c = draw(p, [.5, 2, 3.5], tmp_path); assert box(red(a)) is None and box(red(c)) is None; assert np.allclose(box(red(b)), [.25 - .5 * 4 / 3 * 9 / 32, .25, .25 + .5 * 4 / 3 * 9 / 32, .75], atol=.012)


@gl
def test_a_group_moves_its_pictures_and_the_near_one_moves_more(art, tmp_path):
    q = lambda x, z: dict(src=art["red"], start=0, end=4, pos=[x, .5], size=.2, z=z, group="w"); G = dict(w=dict(keys=[dict(t=0, pos=[.5, .5]), dict(t=2, pos=[.6, .5], ease="linear")])); near, far = (draw(plan(q(.5, z), groups=G), [0, 2], tmp_path) for z in (-.5, 1.5)); go = lambda F: box(red(F[1]))[0] - box(red(F[0]))[0]
    assert go(near) > 1.7 * go(far) > .03


@gl
def test_backgrounds_drop_out(art, tmp_path):
    f, = draw(plan(dict(src=art["green"], start=0, end=4, size=.8, key="#00ff00")), [1], tmp_path); m = f[180, 320]; k = f[60, 200]; assert abs(k - 128).max() < 16 and abs(m - 128).max() > 60; assert not ((f[..., 1] > 200) & (f[..., 0] < 80)).any()
    f, = draw(plan(dict(src=art["light"], start=0, end=4, size=.8, key="black")), [1], tmp_path); assert f[180, 320].min() > 200 and abs(f[60, 200] - 128).max() < 16


@gl
def test_frames_shadows_and_words(art, tmp_path):
    f, = draw(plan(dict(src=art["red"], start=0, end=4, size=.4, frame=dict(type="gold", width=.2), shadow=.9)), [1], tmp_path); edge = f[180, int(320 + 360 * (.2 * 4 / 3 + .04))]; assert edge[0] > edge[2] + 25; under = f[int(180 + 360 * .30), 330]; assert under.max() < 115
    t = [dict(text="WORD", start=0, end=4, size=.3, pos=[.5, .5], fill="#ffffff", glow=0, shadow=0, **{"in": "cut", "out": "cut"})]; over, under = (draw(dict(plan(dict(src=art["red"], start=0, end=4, size=.9, layer=l)), text=t), [1], tmp_path)[0] for l in ("over", "under")); white = lambda f: (f.min(-1) > 200).sum(); assert white(over) == 0 < white(under)


def test_mistakes_are_named(art):
    say = " ".join(check(plan(dict(src=art["red"], start=0, end=2, group="x", enter="wobble", keys=[dict(size=.5, colour="red")], frame="glass", pos=[1])))); assert all(w in say for w in ("no group 'x'", "wobble", "needs t", "colour", "gold, wood", "pos is two numbers"))


def test_pictures_are_edited_like_everything_else(art, tmp_path):
    p = Project(tmp_path); p.commit(plan()); p.edit([dict(op="group", name="w", value=dict(size=.5)), dict(op="picture", value=dict(src=art["red"], start=0, end=2, group="w"))]); p.edit([dict(op="set_picture", index=0, values=dict(size=.7))]); assert p.plan["pictures"][0]["size"] == .7; p.edit([dict(op="remove", kind="picture", index=0)]); assert not p.plan["pictures"]


def test_only_bars_on_both_sides_are_cut(tmp_path):
    """A film with black bars loses them. A window that is dark and empty at the bottom stays whole."""
    import subprocess
    from eisencut import ff, media
    def make(name, y, h):
        p = tmp_path / name; subprocess.run([ff.ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-t", "2", "-i", "color=0x10151c:size=640x360:rate=24", "-vf", f"drawbox=y={y}:h={h}:c=white:t=fill", str(p)], check=True); return p
    l, t, r, b = media.bars(make("film.mp4", 48, 264)); assert l == r == 0 and .1 < t < .16 and .1 < b < .16
    assert media.bars(make("window.mp4", 0, 180)) == [0, 0, 0, 0]
