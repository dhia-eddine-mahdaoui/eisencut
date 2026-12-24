import pytest
from conftest import gl
from eisencut import export, ff


def test_wrong_settings_are_explained():
    for bad, word in (({"format": "avi"}, "unknown format"), ({"mbps": "fast"}, "must be a number"), ({"shapes": ["blob"]}, "unknown shape"), ({"colour": 1}, "unknown export setting"), ({"quality": 0}, "between")):
        with pytest.raises(ValueError, match=word): export.settings(bad)


@gl
@pytest.mark.parametrize("given, codec", [({}, "h264"), ({"format": "h265"}, "hevc"), ({"format": "prores"}, "prores"), ({"format": "webm", "speed": "fast"}, "vp9"), ({"format": "gif", "fps": 10}, "gif")])
def test_formats(made, tmp_path, given, codec):
    f, = export.run(made, tmp_path / "x", {"from": 1, "to": 2.5, "height": 180, **given}); i = ff.probe(str(f))
    assert i["codec"] == codec and f.suffix == export.FORMATS[given.get("format", "h264")] and i["height"] == 180 and abs(i["duration"] - 1.5) < .15


@gl
def test_size_frames_and_shapes(made, tmp_path):
    a, b = export.run(made, tmp_path / "x.mp4", {"to": 1, "height": 720, "fps": 48, "shapes": ["same", "phone"], "sound": False}); i, j = ff.probe(str(a)), ff.probe(str(b))
    assert (i["width"], i["height"], i["fps"]) == (1280, 720, 48) and j["height"] > j["width"] and "phone" in b.name
    with pytest.raises(RuntimeError): ff.audio(str(a))


@gl
def test_file_size_is_kept(made, tmp_path):
    f, = export.run(made, tmp_path / "x", {"rate": "fit", "fit_mb": 1, "sound_kbps": 96}); assert f.stat().st_size < 1.05e6


@gl
def test_stopping_leaves_nothing(made, tmp_path):
    with pytest.raises(export.Stopped): export.run(made, tmp_path / "x", {}, lambda *a: False)
    assert not list(tmp_path.iterdir())


def test_sound_only(made, tmp_path):
    f, = export.run(made, tmp_path / "x", {"format": "wav", "from": 2, "to": 5}); assert abs(len(ff.audio(str(f))) / 22050 - 3) < .05
