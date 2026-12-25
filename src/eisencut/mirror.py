"""Make one like this: understand a finished edit, make it again from the user's own material, and change it on request."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
from . import engine, ff, library, media, place, reference, remake, retell


def _ref(p, path=None) -> tuple[str, list | None]:
    """The asked reference, or the one looked at last."""
    R = p.d.get("refs") or []
    if path: q = str(Path(path).resolve()); r = next((r for r in R if r.get("path") == q), {}); return q, r.get("area")
    if not R: raise ValueError("look at a reference first with study_reference")
    return R[-1]["path"], R[-1].get("area")


def study(p, path, area=None, page=1) -> tuple[dict, list[np.ndarray]]:
    """What there is to know about a finished edit: a card, one line for every shot, and the pictures that go with it."""
    if area is not None and (len(area) != 4 or min(area[2:]) <= 0): raise ValueError("area is [left, top, width, height] as shares of the picture")
    q = str(Path(path).resolve()); b = reference.read(q, p.dir, area=area); S = b["shots"]; s = b.get("song"); T = np.array([x["start"] for x in S[1:]]); L = np.array([x["end"] - x["start"] for x in S]); near = None
    if s and len(s["beats"]) > 3 and len(T): B = np.array(s["beats"]); G = np.r_[B, (B[1:] + B[:-1]) / 2, [h["t"] for h in s["hits"]]]; near = round(float((np.abs(G[None] - T[:, None]).min(1) < .06).mean()), 2)
    kinds: dict = {}
    for x in S[1:]: kinds[x["cut"]["type"]] = kinds.get(x["cut"]["type"], 0) + 1
    card = dict(path=q, area=area, size=[b["width"], b["height"]], fps=b["fps"], duration=b["duration"], shots=len(S), typical_shot=round(float(np.median(L)), 2), changes=kinds, changes_on_music=near, bars=b["bars"], accents=[[h["t"], h["type"]] for h in b["hits"]], bpm=s and s["bpm"], mood=s and s["mood"]["tags"], drops=s and [d["t"] if isinstance(d, dict) else d for d in s["drops"]])
    p.d["refs"] = [r for r in p.d.get("refs") or [] if r.get("path") != q] + [card]; p.save(); per = 72; n = -(-len(S) // per); page = min(max(1, page), n); one, two = reference.sheets(b, page - 1)
    def line(x): c, l = x["camera"], x["colour"]; k = x.get("cut") or {}; m = " ".join(f"{a} {c[a]:+.2f}" for a in ("zoom", "pan", "tilt", "turn") if abs(c[a]) > .06); return f"{x['n']}  {x['start']:.2f}-{x['end']:.2f}  {k.get('type', 'start')}{' ' + format(k['dur'], '.2f') + 's' if 'dur' in k else ''}{' ' + k['dir'] if 'dir' in k else ''}  light {l['light'][3]:.2f}{'  black and white' if l['sat'] < .02 else ''}{'  ' + m if m else ''}{'  shaken' if c['shake'] > .12 else ''}{'  again ' + str(x['like']) if 'like' in x else ''}"
    return dict(card, page=f"{page} of {n}", lines=[line(x) for x in S[(page - 1) * per:page * per]]), [x for x in (one, two) if x is not None]


def closer(p, start, end, path=None, frames=12) -> np.ndarray:
    """Exact frames between two moments, large enough to read, with a scale on the sides for measuring boxes."""
    q, area = _ref(p, path); b = reference.read(q, p.dir, area=area); fps = b["fps"]; last = int(b["duration"] * fps) - 1; a, z = int(max(0, start) * fps), min(last, int(end * fps)); K = sorted({int(round(k)) for k in np.linspace(a, max(a, z), max(1, min(frames, 24)))}); asp = b["width"] / b["height"]; w, cols = (400, 4) if asp > 1.2 else (300, 5) if asp > .8 else (230, 7); h = round(w / asp / 2) * 2; F = reference._pick(q, K, w, h, reference._crop(area)); out = []
    for k in K:
        if k not in F: continue
        f = F[k].copy()
        for j in range(1, 10): L = 9 if j == 5 else 5; x, y = round(w * j / 10), round(h * j / 10); f[-L:, x - 1:x + 1] = (255, 214, 90); f[:L, x - 1:x + 1] = (255, 214, 90); f[y - 1:y + 1, :L] = (255, 214, 90); f[y - 1:y + 1, -L:] = (255, 214, 90)
        out.append(reference._label(f, f"{k / fps:.3f}s", w + 4))
    return reference._grid(out, min(cols, len(out)))


def _located(p, b, paths) -> dict:
    if not paths: return {}
    k = hashlib.sha1(json.dumps([b["key"], place.__name__, reference.READ, 4, [(x, Path(x).stat().st_size, int(Path(x).stat().st_mtime)) for x in sorted(paths)]]).encode()).hexdigest()[:12]; f = ff.cache_dir(p.dir) / "reference" / f"{b['key']}-{k}.json"
    try: return {int(n): v for n, v in json.loads(f.read_text("utf8")).items()}
    except (OSError, ValueError): pass
    X = place.locate(b, paths, p.dir); ff.dump(X, f); return X


def _music(p, b, sound, start):
    """Which sound the edit gets, where it begins, and how the reference's clock maps onto it."""
    from . import song as S
    q = b["path"]; d = p.d; mine = d.get("own_song") or (d.get("song") if d.get("song") != q else None)
    if sound not in ("reference", "song"): raise ValueError('sound is "reference", the edit\'s own sound track, or "song", the project\'s song')
    if sound == "reference" or not mine:
        if sound == "song": raise ValueError("this project has no song of its own; add one with open_project, or use sound: \"reference\"")
        if not b.get("song"): raise ValueError("the reference has no sound; add a song with open_project and use sound: \"song\"")
        if mine: d["own_song"] = mine
        if d.get("song") != q: p.set_song(q)
        return p.song, 0., None, "the reference's own sound"
    if d.get("song") != mine: p.set_song(mine)
    d.pop("own_song", None)
    if start is not None or not b.get("song"): return p.song, float(start or 0), None, "the project's song from the asked second"
    at, sure = remake.align(b["song"], p.song, S.features(ff.audio(q, S.SR)), S.features(ff.audio(mine, S.SR)))
    if sure > .3: return p.song, at, None, f"the same recording, from {at:.2f}s"
    at, pairs, v = remake.retime(b, p.song); return p.song, at, pairs, f"another song: cuts moved onto its beats, from {at:.2f}s, everything {v:.2f} times as long"


def recreate(p, path=None, missing=None, sound="reference", start=None, words=None, cuts=None, shots=None, about=None, order=None, feeling=None, size=None, extra_sounds=False) -> dict:
    """A new version of the project's edit with the reference's structure. Returns what was found, what was replaced and what is left to decide."""
    q, area = _ref(p, path); b = reference.read(q, p.dir, area=area); mine = [i for i in p.infos if i["path"] != q]
    if missing is None: missing = "closest" if mine else "reference"
    if missing not in ("closest", "reference", "black"): raise ValueError('missing is "closest", "reference" or "black"')
    if missing == "closest" and not mine: raise ValueError("there is no footage to choose from; add some with open_project, or use missing: \"reference\"")
    if missing == "reference" and q not in p.d["assets"]: p.add_assets([q])
    song, at, pairs, heard = _music(p, b, sound, start); infos = media.with_faces(p.infos if missing == "reference" else mine, p.dir); size = [int(v) // 2 * 2 for v in (size or _size(b))]
    found = _located(p, b, [i["path"] for i in mine]); W = retell.words(b, words or [], size)
    if pairs: x, y = zip(*pairs); f = lambda t: round(float(np.interp(t, x, y)), 3); W = [dict(t, start=f(t["start"]), end=f(t["end"]), **({"words": [f(v) for v in t["words"]]} if t.get("words") else {})) for t in W]
    plan, notes = remake.rebuild(b, found, infos, dict(path=song["path"]), size, at, pairs, cuts, shots, about, W, p.d["tags"], order, own=q if missing == "reference" else None)
    if missing == "black": plan["clips"] = [c if int(c["id"][1:]) in found or c["id"][1:] in {str(k) for k in shots or {}} else dict(id=c["id"], start=c["start"], end=c["end"], src=None, color="#000000") for c in plan["clips"]]
    if extra_sounds and sound == "song" and not pairs: plan["sfx"] = retell.sounds(q, song["path"], at, b["duration"])
    if feeling: plan = remake.wish(plan, feeling, song)
    F = sorted([c["start"] for c in plan["clips"] if (c.get("cut") or {}).get("type") in ("flash", "negative")] + [h["t"] for h in plan["hits"] if h["type"] in ("flash", "negative", "ink", "edge", "strobe")]); fast = next((a for a, z in zip(F, F[3:]) if z - a < 1), None)
    if fast is not None: notes.append(f"like the reference, this flashes more than three times a second around {fast:.1f}s; tell the person, or remove some with edit_plan")
    v = p.commit(plan, f"like {Path(q).name}" + (f", {feeling}" if feeling else "")); p.d["mirror"] = dict(path=q, area=area, pairs=pairs, order=order); p.save(); have = {n for n, f in found.items() if f.get("src")}; lit = [s["n"] for s in b["shots"] if s["colour"]["light"][-1] > .05]
    return dict(version=v, sound=heard, exact=[n for n in lit if n in have], replaced={c["id"][1:]: c.get("shot") for c in plan["clips"] if c.get("shot")}, from_reference=[c["id"][1:] for c in plan["clips"] if c.get("src") == q], notes=notes[:40])


def _size(b):
    """As large as a finished file should be, in the reference's own shape."""
    a = b["width"] / b["height"]; k = 1080; return (round(k * a / 2) * 2, k) if a >= 1 else (k, round(k / a / 2) * 2)


def compare(p, times=None, count=24) -> tuple[np.ndarray, list[float]]:
    """The reference above the new edit at the same moments, with how far their shapes agree (1 the same, 0 unrelated)."""
    m = p.d.get("mirror")
    if not m: raise ValueError("nothing was made from a reference yet: use recreate first")
    b = reference.read(m["path"], p.dir, area=m["area"]); fps = b["fps"]; last = int(b["duration"] * fps) - 1
    if not times: S = b["shots"]; S = S if len(S) <= count else [S[round(i)] for i in np.linspace(0, len(S) - 1, count)]; times = [(s["clear"][0] + s["clear"][1]) / 2 for s in S]
    x, y = zip(*(m["pairs"] or [[0., 0.], [1e5, 1e5]])); plan = p.plan; W, H = plan["size"]; h = 156 if W >= H else 250; end = plan["clips"][-1]["end"]; r = engine.Renderer(plan, p.dir, height=h, quality="draft")
    try: N = r.frames([min(end - .02, float(np.interp(t, x, y))) for t in times])
    finally: r.close()
    a = b["width"] / b["height"]; hr, wr = N[0].shape[:2]; wo = round(hr * a / 2) * 2; F = reference._pick(m["path"], [min(last, round(t * fps)) for t in times], wo, hr, reference._crop(m["area"])); cells, score = [], []
    for t, n in zip(times, N):
        o = F.get(min(last, round(t * fps)), np.zeros((hr, wo, 3), np.uint8)); g = [reference.flatten(cv2.cvtColor(cv2.resize(q, (128, 72), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)) for q in (o, n)]; s = reference.alike(*g); score.append(round(s, 2)); w = max(wo, wr); c = np.zeros((2 * hr + 3, w, 3), np.uint8); c[:hr, :wo] = o; c[hr + 3:, :wr] = n; cells.append(reference._label(c, f"{t:.2f}s  {s:.2f}", w + 6))
    k = 1680 // cells[0].shape[1] or 1; return reference._grid(cells, min(k, len(cells))), score
