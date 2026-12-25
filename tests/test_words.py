"""Words on screen: which lines are chosen, how they are set, and that they are on time and alone."""
import random
import numpy as np
import pytest
from conftest import gl
from eisencut import lettering, song as songs
from eisencut.project import Project, check
from eisencut.text import TextLayer

SONG = dict(sections=[dict(label="verse", start=0, end=16, energy=.3), dict(label="drop", start=16, end=32, energy=.8)], hits=[dict(t=x / 2, s=.8, kind="kick") for x in range(64)], bars=[x * 2. for x in range(16)], drops=[dict(t=16.)])
LINES = [(2, "every light we left behind"), (6, "is still burning"), (10, "say my name"), (13.4, "and never let it go"), (18, "burning burning"), (22, "say my name"), (26, "until the morning comes for you and me again")]


def sung(lines=LINES, step=.4): return [dict(w=w, start=t + i * step, end=t + i * step + step * .9, line=n) for n, (t, l) in enumerate(lines) for i, w in enumerate(l.split())]
def style(drive=.8): return dict(font="anton", drive=drive, colours=dict(main="#2030c0", light="#f2ece0"), word={}, text={})
def kind(size=(1920, 1080), seed=1, drive=.8): return lettering.system(style(drive), seed, size)


# ---------------------------------------------------------------- reading lyrics

def test_a_repeated_line_keeps_all_its_times():
    W = songs.read_lyrics("a.lrc", "[ar:nobody]\n[00:12.50][01:02.50]hello there\n[00:15.00]next\n"); assert [w["w"] for w in W] == ["hello", "there", "next", "hello", "there"] and W[3]["start"] == 62.5 and all(w["guess"] for w in W)


def test_word_times_and_the_end_of_the_last_word():
    W = songs.read_lyrics("a.lrc", "[00:15.00]<00:15.00> two <00:15.40> words <00:16.00>\n[00:30.00]later"); assert W[1]["w"] == "words" and W[1]["end"] == 16. and "guess" not in W[1]


# ---------------------------------------------------------------- phrases and choice

def test_phrases_are_short_and_lose_nothing():
    P = lettering.phrases(sung(), 22, 7); assert [w["w"] for q in P for w in q] == [w["w"] for w in sung()] and all(len(" ".join(w["w"] for w in q)) <= 22 for q in P)


def test_a_few_are_whole_apart_and_away_from_other_words():
    for seed in range(12):
        L = lettering.few(sung(), SONG, 0, 32, [(9, 12.)], [16.], seed); T = [(q[0]["start"], q[-1]["end"]) for q in L]
        assert 1 <= len(L) <= 4 and all(b[0] - a[1] > 2.7 for a, b in zip(T, T[1:])) and not any(x < 12 and y > 9 for x, y in T)


def test_what_comes_back_or_leads_to_the_drop_is_preferred():
    n = {}
    for seed in range(30):
        for q in lettering.few(sung(), SONG, 0, 32, [], [16.], seed, n=1): s = " ".join(w["w"] for w in q); n[s] = n.get(s, 0) + 1
    assert n.get("say my name", 0) + n.get("and never let it go", 0) >= 25


def test_nothing_is_forced(): assert lettering.few(sung([(4, "oh oh")]), SONG, 0, 32, [], [], 1) == [] and lettering.few(sung(), SONG, 0, 32, [(0, 32)], [], 1) == []


def test_the_word_that_matters():
    q = sung([(1, "every light we left behind")]); assert q[lettering.key_of(q)]["w"] not in ("we",) and lettering.weight("the") < lettering.weight("ocean")


# ---------------------------------------------------------------- compositions

@pytest.mark.parametrize("size", [(1920, 1080), (1080, 1920)])
@pytest.mark.parametrize("seed", range(4))
def test_a_lyric_video_is_on_time_complete_and_one_at_a_time(size, seed):
    T = lettering.video(sung(), SONG, 0, 32, kind(size, seed), seed, size); T.sort(key=lambda t: t["start"]); said = " ".join(" ".join(t["text"].split()[:9] if t.get("_wall") else t["text"].split()) for t in T)
    assert all(w in said for w in ("light", "burning", "name", "morning")) and all(a["end"] <= b["start"] + .021 for a, b in zip(T, T[1:]))
    W = {round(w["start"], 2) for w in sung()}
    for t in T:
        for x in t.get("words", [t["start"]]) if not t.get("_wall") else []: assert min(x_ - x for x_ in W if x_ >= x - .02) < .3          # a word may start to arrive just before it is sung, never after
        if t.get("words"): assert len(t["words"]) == len(t["text"].split())


def test_layouts_change_with_the_song_and_the_seed():
    of = lambda s: tuple((t.get("fit"), t.get("echo"), t.get("solid"), t.get("travel"), t["font"], t["in"]["type"]) for t in lettering.video(sung(), SONG, 0, 32, kind(seed=s), s, (1920, 1080)))
    assert len({of(s) for s in range(6)}) >= 5 and all(len(set(of(s))) >= 3 for s in range(6))


@pytest.mark.parametrize("size", [(1920, 1080), (1080, 1920)])
@pytest.mark.parametrize("way", ["one", "stack", "mixed", "solid", "echo", "line"])
def test_every_composition_fits_the_picture_and_is_accepted(way, size):
    for text in ("stay", "say my name", "every light we left behind")[:2 if way == "echo" else 3]:         # copies are for short words
        W = text.split()
        for t in lettering.compose(way, W, [1 + .4 * i for i in range(len(W))], 1.5 + .4 * len(W), kind(size), random.Random(3), .8):
            q = {k: v for k, v in t.items() if not k.startswith("_")}; q.update(tilt=[0, 0, 0], sway=0, echo=0, pos=[.5, .5]); b = TextLayer(q, *size).box; assert b and b[0] > -.03 and b[2] < 1.03 and b[3] - b[1] > (.02 if way == "line" else .05), (way, text, b)


def test_only_a_line_has_a_time_then_it_comes_as_one():
    P = [dict(w=w, start=2 + i, end=3 + i, line=0, guess=True) for i, w in enumerate("four slow words here".split())]; T = lettering._times(P); assert T[0] == 2 and T[-1] < 2.4


def test_what_is_said_stands_with_its_sound():
    l = dict(a=10., b=12., text="I have failed.", words=[10., 10.4, 10.9]); t = lettering.speech(l, 3., 5.2, kind(), (1920, 1080))[0]; assert np.allclose(t["words"], [2.95, 3.35, 3.85]) and len(t["text"].split()) == 3


# ---------------------------------------------------------------- giant words

def test_giant_words_go_where_they_are_shown_and_heard():
    C = [dict(src="f", shot=f"s{i}", start=i * 2., end=i * 2 + 2.) for i in range(10)]; S = {f"s{i}": dict(action=.1, light=.4, warm=0., face=0., flow=(0, 0)) for i in range(10)}; S["s6"].update(flow=(1.2, 0), action=.9); S["s9"].update(light=.95, warm=.3)
    M = lettering.moments(["run", "light"], C, S, dict(SONG, hits=[], sections=SONG["sections"][:1], bars=[]), 0, [], 2.); assert [(w, t) for w, t, _ in M] == [("run", 12.), ("light", 18.)]


def test_giant_words_keep_their_order():
    C = [dict(src="f", shot="s", start=i * 1., end=i + 1.) for i in range(12)]; M = lettering.moments(["one", "two", "three"], C, {}, SONG, 0, [6.], 0); assert [m[0] for m in M] == ["one", "two", "three"] and M[0][1] < M[1][1] < M[2][1]


# ---------------------------------------------------------------- whole edits

@pytest.fixture(scope="module")
def singing(media_dir, tmp_path_factory):
    P = Project(tmp_path_factory.mktemp("sing")); P.set_song(str(media_dir / "song.wav"), "[00:03.00]every light we left behind\n[00:06.00]say my name\n[00:09.00]stay\n[00:11.00]say my name\n[00:14.00]and never let it go\n"); P.add_assets([str(media_dir / "film.mp4")]); return P


@gl
@pytest.mark.parametrize("size", [(640, 360), (360, 640)])
def test_a_whole_lyric_video(singing, size):
    p = singing.direct({"length": 14, "start": 2, "lyrics": "video", "title": "TITLE", "big_words": "run"}, size, 24, 4); T = sorted(p["text"], key=lambda t: t["start"]); assert not check(p) and "stay" in " ".join(t["text"] for t in T).lower()
    assert all(a["end"] <= b["start"] + .03 for a, b in zip(T, T[1:])) and not any(k.startswith("_") for t in T for k in t)


@gl
def test_no_words_means_none(singing): assert singing.direct({"length": 10, "text": False, "title": "NO"}, (640, 360), 24, 4)["text"] == []


@gl
def test_an_unknown_wish_is_explained(singing):
    with pytest.raises(ValueError, match="off, few or video"): singing.direct({"length": 10, "lyrics": "karaoke"}, (640, 360), 24, 4)


def test_a_lyric_video_goes_where_the_words_are():
    from eisencut import director
    song = dict(duration=90., bars=[2. * k for k in range(45)], curves=dict(rate=10, level=[.2] * 400 + [.9] * 500), drops=[dict(t=52., strength=1.)], sections=[]); W = [dict(text="la", start=2 + .6 * k, end=2.5 + .6 * k) for k in range(25)]
    assert director.window(song, 18)[0] > 30 and director.window(song, 18, words=W)[0] < 4
