"""Reading a finished edit and making it again from its footage."""
import json
import subprocess
import cv2
import numpy as np
import pytest
from conftest import film, gl, song
from eisencut import ff, media, mirror, place, reference, remake, retell, seek
from eisencut.project import Project, check


def pictures(path, n=5, secs=5, size=(640, 360), seed=11):
    """A film of `n` busy scenes that drift slowly: blobs, boxes and grain, every scene its own."""
    w, h = size; rng = np.random.default_rng(seed); c = subprocess.Popen([ff.ffmpeg(), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "24", "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
    for _ in range(n):
        im = np.full((h + 80, w + 160, 3), rng.integers(20, 120, 3), np.uint8)
        for _ in range(90): x, y, r = rng.integers(0, w + 160), rng.integers(0, h + 80), rng.integers(6, 46); col = tuple(int(v) for v in rng.integers(0, 255, 3)); cv2.circle(im, (int(x), int(y)), int(r), col, -1) if rng.random() < .5 else cv2.rectangle(im, (int(x), int(y)), (int(x + r * 2), int(y + r)), col, -1)
        for k in range(secs * 24): dx, dy = int(k * 1.1), 20 + int(18 * np.sin(k / 24)); f = im[dy:dy + h, dx:dx + w].copy(); cv2.circle(f, (int(w * .2 + k * 3) % w, int(h * .5 + 60 * np.sin(k / 9))), 26, (250, 240, 60), -1); c.stdin.write(f.tobytes())
    c.stdin.close(); assert c.wait() == 0; return str(path)


CUTS = [(6.0, 1.5, 1.0), (1.2, 1.0, 1.35), (16.4, 2.0, 1.0), (11.5, 1.0, 1.2), (21.0, 1.5, 1.0)]        # source second, length, zoom


@pytest.fixture(scope="module")
def pair(tmp_path_factory):
    """A film, and an edit cut from it by ffmpeg alone: known moments, zooms and a warm, contrasty grade."""
    d = tmp_path_factory.mktemp("mirror"); src = pictures(d / "film.mp4"); s = song(d / "song.wav", secs=12, drop=4); a, F = [], []
    for i, (t, n, z) in enumerate(CUTS): a += ["-ss", str(t), "-t", str(n), "-i", src]; F.append(f"[{i}:v]crop=iw/{z}:ih/{z},scale=640:360,eq=contrast=1.25:saturation=.7,colorbalance=rm=.12:bm=-.12,setsar=1[v{i}]")
    ref = str(d / "edit.mp4"); subprocess.run([ff.ffmpeg(), "-y", "-v", "error", *a, "-i", s, "-filter_complex", ";".join(F) + ";" + "".join(f"[v{i}]" for i in range(len(CUTS))) + f"concat=n={len(CUTS)}:v=1[o]", "-map", "[o]", "-map", f"{len(CUTS)}:a", "-t", "7", "-r", "24", "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-c:a", "aac", ref], check=True); return d, src, ref, s


def test_every_cut_is_read_to_the_frame(pair):
    b = reference.read(pair[2], pair[0]); T = np.cumsum([n for _, n, _ in CUTS])[:-1]; got = [s["start"] for s in b["shots"][1:]]
    assert len(got) == len(T) and np.abs(np.array(got) - T).max() < .05 and all(s["cut"]["type"] == "cut" for s in b["shots"][1:]); assert b["shots"][0]["start"] == 0 and abs(b["shots"][-1]["end"] - 7) < .06


def test_shots_are_found_with_their_moment_framing_and_grade(pair):
    b = reference.read(pair[2], pair[0]); F = place.locate(b, [pair[1]], pair[0])
    for s, (t, n, z) in zip(b["shots"], CUTS):
        f = F[s["n"]]; assert f["src"] == pair[1] and abs(f["first"] - t) < .09 and f["speed"] == 1 and not f["reverse"]; assert abs(np.median([k[1] for k in f["path"]]) - z) < .03; assert f["look"]["off"] < .03


def test_nearly_equal_places_are_compared_by_their_pictures(pair, monkeypatch):
    """Counts of features differ a little between processors; that must not decide between two moments of a slow shot."""
    b = reference.read(pair[2], pair[0]); find = seek.search
    for name, lean in dict(early=lambda t: 1 - .03 * (t % 5), late=lambda t: .85 + .03 * (t % 5)).items():          # every scene lasts five seconds
        monkeypatch.setattr(seek, "search", lambda *a: [sorted((dict(x, agree=x["agree"] * lean(x["t"])) for x in f), key=lambda x: -x["agree"]) for f in find(*a)]); F = place.locate(b, [pair[1]], pair[0])
        assert [abs(F[s["n"]]["first"] - t) < .09 for s, (t, _, _) in zip(b["shots"], CUTS)] == [True] * len(CUTS), (name, [F[s["n"]]["first"] for s in b["shots"]])
    t, _, z = CUTS[1]; t += .5; right = np.array([[z, 0, -(z - 1) / 2 * 640 / 360], [0, z, -(z - 1) / 2]]); drift = lambda q: np.array([1.1 * 24 * q, -18 * np.sin(q)])         # where the picture of `pictures` has moved to
    def place_at(q, agree): M = right.copy(); M[:, 2] += (drift(q) - drift(t)) / 360 * z; return dict(src=pair[1], t=q, M=M, agree=agree)
    monkeypatch.setattr(seek, "search", lambda pics, *a: [[place_at(t - .9, 40), place_at(t, 36)] if i == 1 else [] for i in range(len(pics))])          # the right place, less than a second from a wrong one that seems better
    F = place.locate(dict(b, shots=b["shots"][1:2]), [pair[1]], pair[0]); assert abs(F[b["shots"][1]["n"]]["first"] - CUTS[1][0]) < .09


def test_a_mirrored_and_cropped_picture_is_still_found(pair):
    im = media.frame(pair[1], 8.0); h, w = im.shape[:2]; c = im[20:h - 30, 130:w - 150]; g = cv2.cvtColor(cv2.resize(c, seek._tall(c.shape[1], c.shape[0])), cv2.COLOR_RGB2GRAY); r = seek.search([g], [pair[1]], pair[0])[0]; assert r and any(abs(x["t"] - 8) < .3 and x["agree"] > .8 * r[0]["agree"] for x in r)          # this drawing only drifts, so another moment may fit as well


def test_the_plan_repeats_the_edit(pair, tmp_path):
    p = Project(tmp_path / "p"); p.add_assets([pair[1]]); mirror.study(p, pair[2]); r = mirror.recreate(p); C = p.plan["clips"]
    assert not check(p.plan) and len(C) == len(CUTS) and r["exact"] == [1, 2, 3, 4, 5] and not r["replaced"]; assert all(abs(a["end"] - b["start"]) < 1e-6 for a, b in zip(C, C[1:])); assert p.plan["song"]["path"] == str(p.d["song"]) and p.plan["song"]["start"] == 0


@gl
def test_the_rebuilt_picture_looks_like_the_reference(pair, tmp_path):
    p = Project(tmp_path / "p"); p.add_assets([pair[1]]); mirror.study(p, pair[2]); mirror.recreate(p, size=(640, 360)); sheet, s = mirror.compare(p); assert min(s) > .8, s


def test_the_song_is_lined_up_with_the_edit(pair, tmp_path):
    from eisencut import song as S
    long = tmp_path / "long.wav"; subprocess.run([ff.ffmpeg(), "-y", "-v", "error", "-i", pair[3], "-af", "adelay=2500:all=1", str(long)], check=True); at, sure = remake.align(None, None, S.features(ff.audio(pair[2], S.SR)), S.features(ff.audio(str(long), S.SR))); assert abs(at - 2.5) < .04 and sure > .3


def test_another_song_moves_the_cuts_onto_its_beats(pair):
    from eisencut import song as S
    b = reference.read(pair[2], pair[0]); d = S.analyze(song(pair[0] / "slow.wav", bpm=100, secs=24, drop=9.6)); at, P, v = remake.retime(b, d); assert 1.1 < v < 1.3; x, y = zip(*P); t = float(np.interp(b["shots"][2]["start"], x, y)) + at; assert min(abs(t - q) for q in d["beats"]) < .06 or min(abs(t - q) for q in (np.array(d["beats"][1:]) + d["beats"][:-1]) / 2) < .06


def test_words_are_timed_and_measured_on_the_picture(tmp_path):
    f = str(tmp_path / "w.mp4"); c = subprocess.Popen([ff.ffmpeg(), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "640x360", "-r", "24", "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", "-pix_fmt", "yuv420p", f], stdin=subprocess.PIPE); rng = np.random.default_rng(4); big = cv2.resize(rng.integers(20, 110, (30, 60, 3), np.uint8), (900, 450), interpolation=cv2.INTER_LINEAR)
    for k in range(96):
        im = big[40:400, k * 2:k * 2 + 640].copy()
        if 24 <= k < 72: cv2.putText(im, "RED", (120, 200), cv2.FONT_HERSHEY_DUPLEX, 3, (240, 40, 40), 8)
        if 36 <= k < 72: cv2.putText(im, "SUN", (350, 200), cv2.FONT_HERSHEY_DUPLEX, 3, (240, 40, 40), 8)
        c.stdin.write(im.tobytes())
    c.stdin.close(); c.wait(); b = dict(path=f, width=640, height=360, fps=24., duration=4.); t = retell.words(b, [{"text": "RED SUN", "from": 1.2, "to": 2.8, "box": [.19, .36, .66, .2]}], (1920, 1080))[0]
    assert abs(t["start"] - 1) < .1 and abs(t["end"] - 3) < .1 and abs(t["words"][1] - 1.5) < .1 and int(t["fill"][1:3], 16) > 180 > int(t["fill"][3:5], 16) + 60; assert not check(dict(clips=[dict(id="a", src=None, start=0, end=4)], text=[t]))


def test_wishes_change_the_feeling_and_not_the_structure():
    p = dict(size=[640, 360], clips=[dict(id="a", src="x", start=0, end=2, look=dict(sat=1, curve=np.repeat(np.linspace(0, 1, 8)[:, None], 3, 1).tolist())), dict(id="b", src="x", start=2, end=4, cut=dict(type="flash", dur=.2))], hits=[dict(t=2, type="flash")], text=[]); mid = lambda q: np.array(q["clips"][0]["look"]["curve"])[4]
    assert mid(remake.wish(p, "much brighter")).mean() > mid(p).mean() + .05 > mid(remake.wish(p, "darker")).mean() + .1; s = remake.wish(p, "sadder"); assert not s["hits"] and s["clips"][1]["cut"]["type"] == "dissolve" and s["clips"][0]["look"]["sat"] < 1 and len(s["clips"]) == 2; w = mid(remake.wish(p, {"warmth": 1})); assert w[0] > w[2]; assert p["hits"]
    with pytest.raises(ValueError, match="unknown feeling"): remake.wish(p, "purple")


def test_shots_change_places_and_people(pair, tmp_path):
    p = Project(tmp_path / "p"); p.add_assets([pair[1]]); mirror.study(p, pair[2]); r = mirror.recreate(p, order=[5, 4, 3, 2, 1]); assert abs(p.plan["clips"][0]["in"] - 21) < .15 and [round(c["end"] - c["start"], 1) for c in p.plan["clips"]] == [n for _, n, _ in CUTS]
    other = Project(tmp_path / "q"); other.add_assets([pictures(tmp_path / "other.mp4", 4, 3, seed=77)]); mirror.study(other, pair[2]); ids = list(other.shots()); r = mirror.recreate(other, shots={"2": ids[1]}, about=ids[1:3]); assert not r["exact"] and r["replaced"]["2"] == ids[1] and set(r["replaced"].values()) <= set(ids[1:3])
    with pytest.raises(ValueError, match="no footage shot"): mirror.recreate(other, shots={"2": "nope.1"})
