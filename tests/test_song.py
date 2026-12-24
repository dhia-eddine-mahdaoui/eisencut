import numpy as np


def test_tempo_and_beats(heard):
    assert min(abs(heard["bpm"] - k) for k in (60, 120)) < 1.5
    b = np.array(heard["beats"]); err = np.abs(b / .5 - np.round(b / .5)) * .5
    assert np.median(err) < .035


def test_finds_the_drop(heard):
    assert any(abs(d["t"] - 16) < .6 for d in heard["drops"])


def test_loud_and_quiet_masters_feel_the_same(media_dir, tmp_path):
    import wave
    from eisencut import song
    with wave.open(str(media_dir / "song.wav")) as w: x = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    with wave.open(str(tmp_path / "quiet.wav"), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes((x * .2).astype(np.int16).tobytes())
    a, b = song.analyze(str(media_dir / "song.wav"))["mood"], song.analyze(str(tmp_path / "quiet.wav"))["mood"]
    assert abs(a["arousal"] - b["arousal"]) < .06


def test_mastering_reaches_the_target():
    from eisencut import sound
    t = np.arange(sound.SR * 4) / sound.SR; x = np.stack([np.sin(2 * np.pi * 330 * t)] * 2, 1).astype(np.float32) * .05
    y = sound.master(x); assert abs(sound.loudness(y) + 14) < .7 and np.abs(y).max() < .9
