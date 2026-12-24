import numpy as np
import pytest
from conftest import gl
from eisencut import engine, ff, library, sound

pytestmark = gl


def test_frames_are_pictures(made):
    r = engine.Renderer(made.plan, made.dir, 180, "draft")
    try: F = r.frames(np.linspace(.4, r.dur - 1, 6))
    finally: r.close()
    assert all(f.shape == (180, 320, 3) for f in F) and sum(f.std() > 12 for f in F) >= 4


def test_render_makes_a_film_with_sound(made, tmp_path):
    wav = sound.mix(made.plan, tmp_path / "x.wav", made.plan["clips"][-1]["end"]); out = engine.render(made.plan, tmp_path / "x.mp4", made.dir, 180, "preview", 0, 3, audio=wav); i = ff.probe(out)
    assert i["width"] == 320 and abs(i["duration"] - 3) < .15 and np.abs(ff.audio(out)).max() > .05


@pytest.mark.parametrize("kind", sorted({*engine.CUTS, *library.CUTS} - {"cut", "subject"}))
def test_every_transition_draws(made, media_dir, kind):
    f = str(media_dir / "film.mp4"); p = dict(size=[640, 360], fps=24, song={}, clips=[dict(id="a", src=f, start=0, end=1.5, **{"in": .5}), dict(id="b", src=f, start=1.5, end=3, **{"in": 4.8}, cut={"type": kind})])
    r = engine.Renderer(p, made.dir, 90, "draft")
    try: a, b = r.frames([.3, 2.7])
    finally: r.close()
    assert a.std() > 8 and b.std() > 8 and np.abs(a.astype(int) - b).mean() > 6


def test_own_transition_and_effect(made, media_dir):
    f = str(media_dir / "film.mp4"); p = dict(size=[640, 360], fps=24, song={}, transitions={"mine": {"glsl": "vec3 cut(vec2 uv,float p){return uv.x<p?B(uv):A(uv);}", "dur": 1.0}}, effects={"red": "vec3 fx(vec2 uv,float e){return mix(S(uv),vec3(1.,0.,0.),e);}"},
        clips=[dict(id="a", src=f, start=0, end=1.5, **{"in": .5}), dict(id="b", src=f, start=1.5, end=3, **{"in": 4.8}, cut={"type": "mine"}, fx={"type": "red", "amount": 1})])
    r = engine.Renderer(p, made.dir, 90, "draft")
    try: b = r.frame(2.8)
    finally: r.close()
    assert b[..., 0].mean() > b[..., 1].mean() + 60


def test_reshape_keeps_the_cuts(made):
    v = made.d["version"]; old = [c["start"] for c in made.plan["clips"]]; made.reshape("9:16"); w, h = made.plan["size"]
    assert h > w and [c["start"] for c in made.plan["clips"]] == pytest.approx(old, abs=.02); made.restore(v)


@gl
def test_edits_work_without_the_figure_model(made, monkeypatch):
    from eisencut import engine, matte
    monkeypatch.setattr(matte, "ready", lambda *a: False); p = dict(made.plan, text=[dict(text="AB", start=0, end=2, size=.3, pos=[.5, .5], layer="behind")], clips=[dict(c, depth=1, subject={"bg": "dim"}) for c in made.plan["clips"]])
    r = engine.Renderer(p, made.dir, 180, "draft")
    try: a = r.frame(1.); assert r._matte(0) is None and a.std() > 5
    finally: r.close()


def test_versions_agree():
    import json, re, eisencut
    from pathlib import Path
    root = Path(__file__).parent.parent; v = [re.search(r"^version = \"(.+?)\"", (root / f).read_text("utf8"), re.M)[1] for f in ("pyproject.toml", "Cargo.toml")]; v.append(json.loads((root / "npm/package.json").read_text("utf8"))["version"]); assert v == [eisencut.__version__] * 3
