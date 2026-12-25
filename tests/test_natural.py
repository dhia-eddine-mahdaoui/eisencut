"""The footage's own sound, and words behind people."""
import random
import subprocess
import wave
import numpy as np
import pytest
from conftest import gl
from eisencut import engine, events, ff, hear, natural, polish, sound
from eisencut.project import Project, check


def bangs(path, at, secs=12, sr=48000, hits=None):
    """A film whose sound is quiet air with a bang at each of these moments, every one at its own pitch. At `hits` (all of them) a block lands in the picture."""
    n = secs * sr; rng = np.random.default_rng(5); x = rng.standard_normal(n) * .002
    for j, a in enumerate(at):
        k = np.arange(int(.18 * sr)) / sr; y = (rng.standard_normal(len(k)) * .8 + .3 * np.sin(2 * np.pi * (90 + 60 * j) * k)) * np.exp(-k * 26) * .6; x[int(a * sr):int(a * sr) + len(k)] += y
    w = path.with_suffix(".wav")
    with wave.open(str(w), "wb") as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr); f.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    subprocess.run([ff.ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-t", str(secs), "-i", "color=0x384048:size=320x180:rate=24", "-i", str(w), "-vf", ",".join(f"drawbox=x={40 + 60 * j}:y=60:w=50:h=60:c=white:t=fill:enable='gte(t,{a})'" for j, a in enumerate(at if hits is None else hits)) or "null", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "pcm_s16le", str(path)], check=True); return str(path)


@pytest.fixture(scope="module")
def loud(tmp_path_factory): return bangs(tmp_path_factory.mktemp("loud") / "bangs.mov", (2., 5., 8.5))


def peak(x, a, b, sr=sound.SR): i = int(a * sr); return a + int(np.argmax(np.abs(x[i:int(b * sr)]))) / sr


def test_blows_are_found_where_they_are(loud, tmp_path):
    d = hear.study(dict(kind="video", path=loud, key="bangs"), tmp_path); T = [h[0] for h in d["hits"]]
    assert all(min(abs(t - x) for t in T) < .05 for x in (2., 5., 8.5)) and len(T) <= 5 and not d["lines"]


def test_a_bang_that_nobody_sees_is_not_used(tmp_path):
    d = hear.study(dict(kind="video", path=bangs(tmp_path / "b.mov", (2., 5., 8.5), hits=(5.,)), key="unseen"), tmp_path); assert [round(h[0]) for h in d["hits"]] == [5] and d["hits"][0][3] in events.KINDS


def film_of(loud, tmp_path, at, dur=4.):
    """One clip of the film with the bangs, its first bang at `at` seconds of the edit, and a song with a beat every half second."""
    i = dict(kind="video", path=loud, key="lay", width=320, height=180, fps=24, duration=12., shots=[]); p = dict(size=[320, 180], fps=24, song={"start": 0}, clips=[dict(id="a", src=loud, start=0, end=dur, **{"in": 5 - at})]); return p, {loud: i}, dict(beats=[x / 2 for x in range(30)], curves=dict(rate=10, level=[.9] * 300))


@pytest.mark.parametrize("at,n", [(2., 1), (2.12, 0)])
def test_a_blow_is_heard_on_the_beat_or_not_at_all(loud, tmp_path, at, n):
    p, info, song = film_of(loud, tmp_path, at, 3.4); natural.lay(p, info, tmp_path, dict(lines=0, hits=.6, air=0), random.Random(1), song); S = [x for x in p["sfx"] if x["type"] == "source"]
    assert len(S) == n and all(abs(x["t"] - at) < .06 and x["what"] in events.KINDS for x in S)


def test_no_wish_no_sounds(loud, tmp_path):
    p, info, song = film_of(loud, tmp_path, 2.); natural.lay(p, info, tmp_path, dict(lines=0, hits=0, air=0), random.Random(1), song); assert not p.get("sfx")


def test_subtitles_give_whole_sentences(tmp_path):
    f = tmp_path / "talk.mp4"; f.write_bytes(b""); f.with_suffix(".srt").write_text("1\n00:00:01,000 --> 00:00:02,400\n<i>We could have left</i>\n\n2\n00:00:02,500 --> 00:00:03,500\nthat night.\n\n3\n00:00:06,000 --> 00:00:07,000\n[door slams]\n", "utf8")
    on = np.zeros(400, bool); on[32:75] = on[80:110] = on[188:219] = True; L = hear._spoken(hear.captions(str(f)), on, on, 12.); assert [l[2] for l in L] == ["We could have left that night."] and .9 < L[0][0] < 1.15 and 3.2 < L[0][1] < 3.8


def test_a_fragment_is_no_line():
    l = dict(a=1., b=3., clear=20, sure=.95, tone=.05, gap=1., text="This blade has a dark past.", words=[1, 1.3, 1.6, 2, 2.2, 2.5]); assert hear.good(l) > hear.good(dict(l, text="and then with the")) + .3


def test_silent_and_missing_sound_is_no_problem(media_dir, tmp_path):
    d = hear.study(dict(kind="video", path=str(media_dir / "film.mp4"), key="none"), tmp_path); assert d["lines"] == [] and d["hits"] == []
    assert hear.study(dict(kind="image", path="x.jpg", key="x"), tmp_path)["lines"] == []


def test_noise_is_not_speech():
    pytest.importorskip("onnxruntime")
    assert float(np.mean(hear.speech(np.random.default_rng(0).standard_normal(16000 * 3).astype(np.float32) * .1))) < .3


def test_footage_sound_lands_on_time_in_the_mix(loud, tmp_path):
    p = dict(size=[320, 180], fps=24, song={}, clips=[dict(id="a", src=loud, start=0, end=6, **{"in": 0})], sfx=[dict(type="source", src=loud, t=3., dur=1., gain=1, **{"in": 4.5}, **{"as": "sound"})])
    x = ff.audio(sound.mix(p, tmp_path / "m.wav", 6), sound.SR); x = x if x.ndim == 1 else x.mean(1); assert abs(peak(x, 2.6, 4.4) - 3.5) < .02


@pytest.mark.parametrize("speed", [.5, 1, 2, [[0, 1], [.5, .4], [1, 1.6]]])
def test_clip_sound_stays_with_its_picture(loud, speed):
    c = dict(id="a", src=loud, start=0, end=4, speed=speed, **{"in": 1.}); k = engine.Clip(c, None, 1.78); T = np.linspace(0, 4, 4001); S = np.array([k.src_t(t) for t in T]); x = sound.follow(c, 4).mean(1); n = 0
    for b in (2., 5., 8.5):
        if S.min() + .2 < b < S.max() - .4: t = T[int(np.argmin(np.abs(S - b)))]; assert abs(peak(x, max(0, t - .3), t + .3) - t) < .03; n += 1
    assert n


def test_amounts_follow_the_wish():
    R = np.random.default_rng(0); off = natural.amounts(0, R, .5); assert not any(off.values())
    assert natural.amounts("off", R, .5) == off and natural.amounts("fit", R, .5)["hits"] > 0
    with pytest.raises(ValueError): natural.amounts("loud", R, .5)
    assert natural.amounts(1, R, .5)["lines"] >= natural.amounts(.3, R, .5)["lines"]


def test_check_knows_footage_sounds(loud):
    p = lambda e: dict(size=[320, 180], fps=24, song={}, clips=[dict(id="a", src=loud, start=0, end=4, **{"in": 0})], sfx=[e])
    assert not check(p({"type": "source", "src": loud, "in": 1, "t": 1, "dur": 1}))
    assert check(p({"type": "source", "t": 1}))


# ---------------------------------------------------------------- words behind people

class Fake:
    W, H = 320, 180


def person(x0=.4, x1=.6, y0=.25):
    m = np.zeros((180, 320), np.float32); m[int(y0 * 180):, int(x0 * 320):int(x1 * 320)] = 1; return m


def behind(text, m):
    from eisencut.text import TextLayer
    t = dict(text=text, start=0, end=2, font="anton", layer="behind", _try=dict(text=text, start=0, end=2, font="anton", pos="auto")); F = [np.full((180, 320), .3, np.float32)] * 3; return polish._behind(t, F, [m] * 3, Fake, lambda *z: None, TextLayer), t


def test_a_word_goes_behind_someone_with_room():
    s, t = behind("LONDON", person()); assert s > -5 and t["layer"] == "behind"


def test_a_word_never_hides_behind_a_wall(): assert behind("LONDON", person(.02, .98, .02))[0] < -5


def test_nobody_in_front_is_no_reason_to_go_behind(): assert behind("LONDON", person(.0, .01, .98))[0] < -5


def test_a_doubtful_cut_out_is_refused():
    im = np.zeros((180, 320, 3), np.uint8); assert polish.sure(person(), person(), im)
    assert not polish.sure(person(), person(.7, .95), im) and not polish.sure(person() * .5, person(), im)


@gl
def test_a_measurement_ends_with_its_picture(loud, tmp_path):
    p = dict(size=[320, 180], fps=24, song={}, clips=[dict(id="a", src=loud, start=0, end=4, **{"in": 0})], text=[dict(text="A", start=1, end=2)]); t = p["text"][0]; t["pin"] = [engine.scene_key(p, t), [1, 0, 0, 1, 0], [2, .1, 0, 1, 0]]
    assert "pin" in engine.flat(p)["text"][0]; p["clips"][0]["in"] = 3; assert "pin" not in engine.flat(p)["text"][0]


@gl
def test_a_title_is_never_lost_without_a_word(media_dir, tmp_path):
    P = Project(tmp_path / "p"); P.set_song(str(media_dir / "song.wav")); P.add_assets([str(media_dir / "film.mp4")]); p = P.direct({"length": 10, "title": "HELLO"}, (640, 360), 24, 2)
    assert any("HELLO" in t["text"].replace("\n", " ") for t in p["text"]) or any("HELLO" in n for n in P.notes)
    assert not any(k.startswith("_") for t in p["text"] for k in t) and not any(k.startswith("_") for c in p["clips"] for k in c)


@gl
def test_python_ends_cleanly_with_renderers_left_open():
    import sys
    code = "from eisencut import engine, hear; import numpy as np; a = [engine.core() for _ in range(3)]; engine._free.append(a.pop()); hear.speech(np.zeros(16000, np.float32)) if 'voice' in sys.argv[1:] else None"
    for _ in range(4): assert subprocess.run([sys.executable, "-c", "import sys; " + code, "voice" if _has_onnx() else ""], timeout=60).returncode == 0


def _has_onnx():
    import importlib.util
    return importlib.util.find_spec("onnxruntime") is not None
