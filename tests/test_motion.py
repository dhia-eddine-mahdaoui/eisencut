"""Transitions made from what is in the pictures: what they need, what replaces them, and that they draw."""
import numpy as np
import pytest
from conftest import gl
from eisencut import director, engine, invent, library, suit

NEEDS = sorted(k for k, q in library.CUTS.items() if q.get("needs"))


def two(f, kind, root=None, **cut):
    p = dict(size=[640, 360], fps=24, song={}, clips=[dict(id="a", src=f, start=0, end=1.5, **{"in": .5}), dict(id="b", src=f, start=1.5, end=3, **{"in": 4.8}, cut=dict(type=kind, **cut))])
    return p


def measured(p):
    """As if suit.py had found everything the transition could want."""
    q = p["clips"][1]["cut"]; q.update(path=[[-.6, .4, .45, .03], [.6, .42, .45, .03]], a=[.45, .4, .5, 0], b=[.55, .45, .6, .05], seen=library.sight(p, 1)); return p


@pytest.mark.parametrize("kind", NEEDS)
def test_nothing_is_shown_half_done(kind):
    p = two("x.mp4", kind, dir="left"); q = library.settle(p)["clips"][1]["cut"]
    assert q["type"] != kind and not library.own(p, q["type"]).get("needs") and p["clips"][1]["cut"]["type"] == kind        # drawn as something plainer, still called what was asked for
    assert library.settle(measured(p))["clips"][1]["cut"]["type"] == kind
    p["clips"][1]["in"] = 5.5; assert library.settle(p)["clips"][1]["cut"]["type"] == q["type"]                              # another picture: the measurement no longer counts


def test_without_the_figure_model_nothing_asks_for_a_figure():
    for k in library.CUTS:
        p = measured(two("x.mp4", k)); p["clips"][0]["fx"] = ["outline", "tint"]; p["hits"] = [dict(t=.2, type="ghosts"), dict(t=.3, type="flash")]; q = library.settle(p, False)
        assert not any(library.wants_figure(q, i) for i in (0, 1)) and q["clips"][0]["fx"] == ["tint"] and [h["type"] for h in q["hits"]] == ["flash"]


def test_every_transition_has_a_family_and_a_description():
    for k in {*engine.CUTS, *library.CUTS} - {"cut"}: g, about = library.group(k); assert g != "More" and about, k


def test_the_automatic_choice_leaves_the_old_ones_alone(made):
    S = list(made.shots().values()); L = [invent.invent(made.song, S, seed=k) for k in range(30)]
    assert not {c for x in L for c in [*x["quick"], *x["slow"], *(q[1] for p in x["phrases"].values() for q in p)]} & library.DATED
    assert set(invent.CRAFT) == set(NEEDS) and len({tuple(sorted(x["craft"])) for x in L}) > 15               # and no two edits are made of the same few


@gl
@pytest.mark.parametrize("kind", NEEDS + ["zoom", "swoop", "breath"])
def test_transitions_draw_with_a_figure(media_dir, tmp_path_factory, monkeypatch, kind):
    from eisencut import matte
    def shape(im, kind="general"): h, w = im.shape[:2]; y, x = np.mgrid[0:h, 0:w]; return (((x / w - .5) / .18) ** 2 + ((y / h - .6) / .42) ** 2 < 1).astype(np.float32)
    monkeypatch.setattr(matte, "ready", lambda *a: True); monkeypatch.setattr(matte, "infer", shape); root = tmp_path_factory.getbasetemp() / "motion"; root.mkdir(exist_ok=True)
    p = measured(two(str(media_dir / "film.mp4"), kind)); r = engine.Renderer(p, root, 90, "draft")
    try: _, k, a, b = r.windows(1); F = np.array(r.frames(np.linspace(a - .05, b + .05, 7))).astype(int)
    finally: r.close()
    assert k == kind and all(f.std() > 1 for f in F[[0, -1]]) and np.abs(F[0] - F[-1]).mean() > 6 and np.abs(F[3] - F[0]).mean() > 2


@gl
@pytest.mark.parametrize("move", ["dolly", "orbit", "layers"])
def test_depth_moves_draw(media_dir, made, move):
    p = dict(size=[640, 360], fps=24, song={}, clips=[dict(id="a", src=str(media_dir / "film.mp4"), start=0, end=1.5, depth=.01, move=dict(type=move, amount=.12), **{"in": .5})]); r = engine.Renderer(p, made.dir, 90, "draft")
    try: a, b = r.frames([.05, 1.4]); assert a.std() > 8 and b.std() > 8
    finally: r.close()


def test_a_dark_round_thing_is_found():
    y, x = np.mgrid[0:360, 0:640]; g = np.full((360, 640), 205.); g[np.hypot(x - 250, y - 170) < 40] = 25; im = np.repeat(g[..., None], 3, 2).astype(np.uint8); d = suit.disc(im)
    assert d and abs(d["at"][0] - 250 / 640) < .01 and abs(d["at"][1] - 170 / 360) < .02 and abs(d["r"] - 40 / 360) < .02
    assert suit.disc(np.full((360, 640, 3), 120, np.uint8)) is None


def test_the_iris_is_found_beside_a_rough_guess():
    y, x = np.mgrid[0:200, 0:300]; g = np.full((200, 300), .8, np.float32); g[np.hypot(x - 150, y - 100) < 11] = .1; s, u, v, r = suit._disc(g, 154, 97, 7, 16)
    assert s > .3 and np.hypot(u - 150, v - 100) < 2.5 and 8 < r < 14


def test_a_figure_cut_off_by_the_frame_may_not_shrink_away_from_it():
    m = np.zeros((90, 160), np.float32); m[30:, 60:100] = 1
    assert suit.covers(m, [.5, .4, .3, 0], [.5, .4, .45, 0], 1.78) == 1 and suit.covers(m, [.5, .4, .3, 0], [.5, .4, .15, 0], 1.78) < .1


def test_outlines_are_compared_where_they_lie_on_each_other():
    y, x = np.mgrid[0:90, 0:160]; round_ = lambda u, v, r: (np.hypot(x - u, y - v) < r).astype(np.float32); bar = np.zeros((90, 160), np.float32); bar[40:50, 20:140] = 1
    a, b = [50 / 160, .5, 40 / 90, 0], [110 / 160, .5, 60 / 90, 0]; assert suit.same_shape(round_(50, 45, 20), round_(110, 45, 30), a, b) > .9 > .5 > suit.same_shape(round_(50, 45, 20), bar, a, [.5, .5, 10 / 90, 0])


def test_a_figure_cut_off_by_the_picture_is_not_made_smaller():
    y, x = np.mgrid[0:90, 0:160]; m = ((np.abs(x - 80) < 25) & (y > 20)).astype(np.float32); a = [.5, .35, .3, 0]         # a bust that goes on below the picture
    assert suit.covers(m, a, a, 16 / 9) == 1 and suit.covers(m, a, [.5, .35, .45, 0], 16 / 9) == 1 and suit.covers(m, a, [.5, .35, .15, 0], 16 / 9) < .5


def test_speed_breathes_with_the_beat():
    s = dict(bpm=100, beats=[i * .6 for i in range(20)]); v = director._velocity(s, 1.8, 4.); x = [q[0] for q in v]
    assert x[0] == 0 and x[-1] == 1 and all(b > a for a, b in zip(x, x[1:])) and min(q[1] for q in v) < .5 < 2 < max(q[1] for q in v)


def test_a_match_never_shows_past_the_edge_of_a_picture():
    from eisencut import suit
    a = [.5138, .2877, .9044, .0985]; assert suit.uncovered(a, a, 16 / 9) < 1e-9 and suit.uncovered(a, [.52, .30, .92, .09], 16 / 9) < suit.BARE
    assert suit.uncovered(a, [.4948, .384, .6217, -.3198], 16 / 9) > suit.BARE and suit.uncovered([.5, .5, .3, 0], [.5, .5, .6, 0], 1.) < 1e-9 < suit.uncovered([.5, .5, .6, 0], [.5, .5, .3, 0], 1.)
