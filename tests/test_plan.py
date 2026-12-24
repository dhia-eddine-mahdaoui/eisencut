import copy
import pytest
from eisencut import invent, project
from eisencut.polish import shape


def test_the_edit_is_whole(made):
    C = made.plan["clips"]
    assert len(C) >= 3 and not project.check(made.plan)
    assert all(abs(a["end"] - b["start"]) < .005 for a, b in zip(C, C[1:]))


def test_cuts_sit_on_the_music(made):
    s = made.song; a = made.plan["song"].get("start", 0); grid = sorted([*s["beats"], *((x + y) / 2 for x, y in zip(s["beats"], s["beats"][1:])), *(h["t"] for h in s["hits"])])
    off = [min(abs(g - a - c["start"]) for g in grid) for c in made.plan["clips"][1:] if c.get("src")]     # the closing fade is free
    assert max(off) < .06


def test_same_seed_same_edit_other_seed_other_style(made):
    S = list(made.shots().values()); a, b, c = (invent.invent(made.song, S, seed=k) for k in (5, 5, 6))
    assert a == b and a != c


def test_seeds_do_not_look_alike(made):
    S = list(made.shots().values()); L = [invent.invent(made.song, S, seed=k) for k in range(12)]
    assert len({str(invent.tell(x)["palette"]) for x in L}) > 8 and len({str(x["phrases"]) for x in L}) > 8


def test_edits_keep_the_timeline_closed(made):
    before = made.d["version"]; c = made.plan["clips"][2]
    made.edit([dict(op="split", id=c["id"], at=(c["start"] + c["end"]) / 2, snap=False, new_id="half"), dict(op="delete", id="half")])
    C = made.plan["clips"]; assert all(abs(a["end"] - b["start"]) < .005 for a, b in zip(C, C[1:]))
    made.restore(before)


@pytest.mark.parametrize("values, word", [({"cut": {"type": "wobble"}}, "unknown cut"), ({"move": {"type": "jump"}}, "unknown move"), ({"colour": 1}, "unknown setting"), ({"end": -1}, "end must be after start")])
def test_mistakes_are_named_and_change_nothing(made, values, word):
    v = made.d["version"]; old = copy.deepcopy(made.plan)
    with pytest.raises(ValueError, match=word): made.edit([dict(op="set", id=made.plan["clips"][0]["id"], values=values)])
    assert made.d["version"] == v and made.plan == old


def test_drift_becomes_a_path(made):
    v = made.d["version"]; i = made.plan["clips"][1]["id"]; made.edit([dict(op="set", id=i, values={"move": {"type": "drift"}})])
    assert next(c for c in made.plan["clips"] if c["id"] == i)["move"]["keys"]; made.restore(v)


@pytest.mark.parametrize("name, size", [("9:16", lambda w, h: abs(w / h - 9 / 16) < .01), ("square", lambda w, h: w == h), ("1080x1350", lambda w, h: (w, h) == (1080, 1350)), ("wide", lambda w, h: abs(w / h - 16 / 9) < .01)])
def test_shapes(name, size): assert size(*shape(name))


def test_long_words_break_on_a_phone():
    from eisencut import polish
    from eisencut.text import TextLayer
    assert polish._lines("every light we left behind".split(), 2) == "every light\nwe left behind"
    p = {"size": [1920, 1080], "fps": 24, "duration": 4, "clips": [{"id": "a", "src": None, "color": "#000000", "start": 0, "end": 4}], "text": [{"text": "every light we left behind", "start": 0, "end": 3, "size": .055, "pos": [.5, .78], "font": "narrow", "tracking": .16}]}
    q, _ = polish.reshape(p, (1080, 1920), visual=False); t = q["text"][0]
    assert t["text"].count("\n") == 1 and t["size"] > .035 and TextLayer(dict(t, pos=[.5, .5]), 1080, 1920).over <= 1.01
