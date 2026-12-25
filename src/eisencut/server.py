"""MCP server (stdio). Lets Claude listen, look, cut, watch and render.

    claude mcp add eisencut -- eisencut mcp
"""
from __future__ import annotations
import functools, io, json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from . import __version__
try:                                        # mcp >= 2
    from mcp.server.mcpserver import Image, MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError
    _more = {"version": __version__}
except ImportError:                         # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server, Image
    from mcp.server.fastmcp.exceptions import ToolError
    _more = {}
from . import engine, ff, matte, media, mirror, prefs, review, sound, update
from .project import Project

mcp = _Server("eisencut", **_more, instructions="Eisencut makes music-driven video edits. Read editing_guide first: it holds the working order, the craft and the whole plan language. Look at the pictures these tools return; never judge an edit from numbers alone. Ask the user only for things you cannot decide yourself.")
if not _more: mcp._mcp_server.version = __version__
_P: dict[str, Project] = {}; _cur = [None]; _jobs = {}
_gpu = ThreadPoolExecutor(1)                # one thread owns the graphics context


def tool(f):
    """Register a tool whose errors say what went wrong and what to do, so the assistant can correct itself."""
    @functools.wraps(f)
    def g(*a, **k):
        try: return f(*a, **k)
        except (ValueError, RuntimeError, OSError) as e: raise ToolError(str(e)) from e
        except (KeyError, TypeError, IndexError, AttributeError) as e: raise ToolError(f"{type(e).__name__}: {e}. Check the names and types against editing_guide.") from e
    return mcp.tool()(g)


def _pr(folder=None) -> Project:
    if folder:
        k = str(Path(folder).resolve()); _P.setdefault(k, Project(k)); _cur[0] = k
    if not _cur[0]: raise ValueError("open a project first with open_project")
    return _P[_cur[0]]


def _img(a: np.ndarray, q=86):
    ok, b = cv2.imencode(".jpg", a[..., ::-1], [1, q]); return Image(data=b.tobytes(), format="jpeg")


def _newer() -> dict:
    s = update.status(); return dict(update=f"Eisencut {s['latest']} is out, this is {s['current']}. Mention it once: `eisencut update` installs it.") if s["newer"] and prefs.load()["updates"] != "off" else {}
def _brief(s):
    return dict(bpm=s["bpm"], beat_confidence=s["beat_confidence"], key=s["key"], mood=s["mood"], duration=s["duration"], sections=s["sections"], drops=s["drops"], breaths=s["breaths"][:12], lyric_words=len(s["words"]))


def _table(shots):
    return [f"{s['id']} {s['start']:.1f}-{s['end']:.1f}s {s['camera']} action {s['action']:.2f} light {s['light']:.2f} peak +{s['peak']:.1f}s" for s in shots]


@tool
def editing_guide() -> str:
    """The craft and the plan language. Read this before anything else."""
    return (Path(__file__).parent / "guide.md").read_text("utf8")


@tool
def open_project(folder: str, song: str | None = None, assets: list[str] | None = None, lyrics: str | None = None) -> dict:
    """Open or create a project folder and analyse the material. `assets` are video/image files or folders.
    `lyrics` is a .lrc/.srt file, the timed text itself, or "auto" to transcribe the vocals. Originals are never changed."""
    p = _pr(folder)
    if song: p.set_song(song, lyrics)
    I = p.add_assets(assets or []) if assets else p.infos
    ask = []
    if not p.song: ask.append("Which song should the edit follow?")
    if not I: ask.append("Which footage or images may I use?")
    return dict(folder=str(p.dir), song=_brief(p.song) if p.song else None, footage=[dict(file=Path(i["path"]).name, kind=i["kind"], size=[i["width"], i["height"]], duration=i["duration"], shots=len(i["shots"])) for i in I],
                has_plan=bool(p.d.get("plan")), version=p.d["version"], missing_ask_the_user=ask, **_newer())


@tool
def listen(start: float = 0, end: float = 30) -> dict:
    """Beats, bars, drum hits and lyric words between two times of the song, plus its energy curve."""
    s = _pr().song; f = lambda L, k="t": [x for x in L if start <= x[k] < end]; r = s["curves"]["rate"]; a, b = int(start * r), int(end * r); st = max(1, (b - a) // 60)
    return dict(**_brief(s), beats=[b for b in s["beats"] if start <= b < end], bars=[b for b in s["bars"] if start <= b < end], hits=[[h["t"], h["kind"], h["s"]] for h in f(s["hits"])][:160], words=f(s["words"], "start"), level=s["curves"]["level"][a:b:st])


@tool
def look_at_footage(page: int = 1, per_page: int = 48, only: str | None = None) -> list:
    """Contact sheet of every shot with its id. `only` filters by file name. Look at all pages before choosing."""
    p = _pr(); S = [(i, s) for i in p.infos for s in i["shots"] if not only or only.lower() in i["path"].lower()]; n = max(1, -(-len(S) // per_page)); Q = S[(page - 1) * per_page: page * per_page]
    if not Q: raise ValueError(f"page {page} is empty; there are {n}")
    with ThreadPoolExecutor(6) as e: it = list(e.map(lambda q: (media.frame(q[0]["path"], q[1]["start"] + min(q[1]["peak"], (q[1]["end"] - q[1]["start"]) * .8), 300), f"{q[1]['id']}  {q[1]['end'] - q[1]['start']:.1f}s a{q[1]['action']:.1f}"), Q))
    return [_img(media.sheet(it, 8, 236)), "\n".join([f"page {page} of {n}", *_table([s for _, s in Q])])]


@tool
def listen_to_footage(only: str | None = None, everything: bool = False) -> list[str]:
    """What the footage itself lets you hear: spoken lines with ids, exact source times and, when speech recognition is installed, their words; noises that belong to something you can see (a shot, a blade, glass); and which shot each one belongs to.
    Best first. `only` filters by file name. Use a line as an act's `voice`, or `hear` in a shot, so the edit speaks with its own people."""
    from . import hear
    p = _pr(); out = []
    for i in p.infos:
        if i["kind"] != "video" or only and only.lower() not in i["path"].lower(): continue
        g = hear.study(i, p.dir); g = hear.words(i, g, p.dir); of = lambda t: next((s["id"] for s in i["shots"] if s["start"] <= t < s["end"]), "-"); L = [l for l in g["lines"] if everything or hear.good(l) > -.1]; L.sort(key=lambda l: -hear.good(l)); H = sorted((h for h in g["hits"] if everything or h[1] > .45), key=lambda h: -h[1])
        out.append(f"{Path(i['path']).name}: {len(L)} lines, {len(H)} noises" + (", music on most of its sound track" if g.get("music", 0) > .5 else ""))
        out += [f"  line {l['id']}  {l['a']:.2f}-{l['b']:.2f}s  shot {of(l['a'])}  quality {hear.good(l):.2f}" + (f"  \"{l['text']}\"" if l.get("text") else "") for l in L[:200 if everything else 40]]
        if H: out.append("  noises: " + ", ".join(f"{h[3]} {h[0]:.2f}s ({of(h[0])})" for h in H[:200 if everything else 30]))
    return out or ["no footage with sound"]


@tool
def look_at_shot(shot: str, frames: int = 12, subject: bool = False) -> list:
    """One shot frame by frame with source times, to choose the exact `in` point. `subject` also finds the character's box."""
    p = _pr(); s = p.shots().get(shot)
    if not s: raise ValueError(f"no shot '{shot}'")
    T = np.linspace(s["start"] + .02, max(s["start"] + .02, s["end"] - .06), max(1, frames)) if s["kind"] == "video" else [0]
    with ThreadPoolExecutor(6) as e: it = list(e.map(lambda t: (media.frame(s["src"], t, 420), f"{t:.2f}s"), T))
    d = {k: v for k, v in s.items() if k not in ("src",)}
    if subject: d["subject"] = matte.subject_box(matte.refine(it[len(it) // 2][0], matte.infer(it[len(it) // 2][0]), 480))
    return [_img(media.sheet(it, 4, 420)), json.dumps(d)]


@tool
def tag_shots(tags: dict[str, dict]) -> str:
    """Remember what you saw: {"ab12.3": {"rate":5,"role":"hero","tags":["eyes"],"focus":[0.6,0.4],"best":12.4,"skip":false}}. `best` is the source second of the peak moment."""
    p = _pr(); S = p.shots(); bad = [k for k in tags if k not in S]
    if bad: raise ValueError(f"unknown shots {bad}")
    for k, v in tags.items(): p.d["tags"].setdefault(k, {}).update(v)
    p.save(); return f"{len(tags)} shots tagged, {len(p.d['tags'])} in total"


@tool
def study_reference(path: str, area: list[float] | None = None, page: int = 1) -> list:
    """Understand a finished edit in seconds: every shot with its exact times, how each change is made, camera, light, colour, accents and music.
    The first picture shows every shot once with its number: read the story, the words on screen and the style from it. The second shows every change that is more than a cut, step by step.
    `area` [left, top, width, height] in shares when the edit fills only part of the picture. Use it to learn a style for `direct`, or to make the edit again with `recreate`."""
    d, P = mirror.study(_pr(), path, area, page); return [json.dumps({k: v for k, v in d.items() if k != "lines"}), "\n".join(d["lines"]), *[_img(x, 84) for x in P]]


@tool
def look_at_reference(start: float, end: float, frames: int = 12, path: str | None = None) -> list:
    """Exact frames of the reference between two seconds, large, with a scale of tenths on every side: to read words and measure their boxes, or to understand a change."""
    return [_img(mirror.closer(_pr(), start, end, path, frames), 88)]


@tool
def recreate(path: str | None = None, missing: str | None = None, sound: str = "reference", start: float | None = None, words: list[dict] | None = None, cuts: dict[str, str | dict] | None = None, shots: dict[str, str | dict] | None = None,
             about: list[str] | None = None, order: list[int] | None = None, feeling: str | dict[str, float] | None = None, width: int | None = None, height: int | None = None, extra_sounds: bool = False) -> list:
    """Make the studied edit again as a new version of this project. Shots that exist in the footage are found by themselves, to the frame, with their speed, framing and grade. The guide's section on references explains every setting.
    `words`: what is written on screen, `{text, from, to, box:[left,top,width,height], font, layer, in, out, ...}`. `cuts`: a better match for a change, by shot number. `shots`: your choice of footage, by shot number. `about`: only these footage shots may stand in.
    `missing`: "closest" footage, "reference" pictures, or "black". `sound`: "reference" or "song". `order`: shot numbers in another order. `feeling`: "sadder, darker", or numbers. Returns the reference above the result."""
    if (width is None) != (height is None): raise ValueError("give both width and height, or neither")
    p = _pr(); d = _gpu.submit(lambda: mirror.recreate(p, path, missing, sound, start, words, cuts, shots, about, order, feeling, (width, height) if width else None, extra_sounds)).result(); sh, sc = _gpu.submit(lambda: mirror.compare(p)).result(); return [json.dumps(dict(d, agreement=round(float(np.median(sc)), 2))), _img(sh, 82)]


@tool
def compare_with_reference(times: list[float] | None = None) -> list:
    """The reference above the edit as it is now, at the same moments. `times` are seconds of the reference."""
    p = _pr(); sh, sc = _gpu.submit(lambda: mirror.compare(p, times)).result(); return [json.dumps(dict(agreement=sc)), _img(sh, 84)]


@tool
def draft_edit(length: float | None = 30, style: str = "auto", look: str | None = None, title: str | None = None, width: int = 1920, height: int = 1080, fps: int | None = None, seed: int = 7, order: str = "energy", start: float | None = None) -> list:
    """An edit with nobody directing: the tool picks the shots itself. Prefer `direct`, which tells a story.
    A new style is invented for every song, footage and `seed`; `style` (hard, cinematic, dreamy, collage, night, clean) only pushes it one way. order: energy, or story to follow the footage's own order. `length` null uses the whole song. Use 1080x1920 for phones."""
    p = _pr(); d = p.draft(length=length, style=style, look=look, title=title, size=(width, height), fps=fps, seed=seed, order=order, start=start); return _shown(p, d)


@tool
def direct(treatment: dict, width: int = 1920, height: int = 1080, fps: int | None = None, seed: int = 7) -> list:
    """Turn your treatment into a finished, polished edit in one step. This is the main tool: see `editing_guide` for the
    treatment language. You decide acts, moments and words; it places every cut on the music, designs the transitions,
    adds accents and sound, then checks and repairs exposure, framing, readability and safety. Returns the whole edit as a contact sheet."""
    p = _pr(); d = p.direct(treatment, (width, height), fps, seed); return _shown(p, d)


def _shown(p, d):
    from .polish import _still
    def job():
        r = engine.Renderer(d, p.dir, 240 if width_first(d) else 400, "draft")
        try: return review.times_sheet(r, [_still(r, i) for i in range(len(r.clips))][:80], 8 if width_first(d) else 14, 236 if width_first(d) else 134)
        finally: r.close()
    rows = [f"{c['id']} {c['start']:.2f}-{c['end']:.2f} {(c.get('cut') or {}).get('type', 'cut')} {c.get('shot') or ''} {c.get('why', '')}" for c in d["clips"]]
    return [_img(_gpu.submit(job).result()), json.dumps(dict(version=p.d["version"], style=p.made, song=d["song"], notes=p.notes, repairs=p.log, text=[[t["text"], t["start"], t["end"], t.get("layer", "front")] for t in d["text"]])) + "\nclips:\n" + "\n".join(rows)]


def width_first(d): return d["size"][0] > d["size"][1]


@tool
def reshape(to: str) -> list:
    """Turn the edit into another shape and keep it: wide, phone, portrait, square, cinema, a ratio like 9:16, or a size like 1080x1350. Shots are framed again on their subjects and words laid out again."""
    p = _pr(); d = p.reshape(to); p.notes = []; p.made = getattr(p, "made", {}); return _shown(p, d)


@tool
def polish() -> dict:
    """Run the automatic repairs again after your own changes: source cuts, exposure, framing, readable words, flash safety."""
    p = _pr(); log = p.polish(); return dict(version=p.d["version"], repairs=log)


@tool
def get_plan(start: float = 0, end: float = 1e9) -> dict:
    """The current plan, or the part of it between two times."""
    p = _pr().plan; return dict(p, clips=[c for c in p["clips"] if c["end"] > start and c["start"] < end], text=[dict(t, index=i, **({"pin": "measured"} if t.get("pin") else {})) for i, t in enumerate(p["text"]) if t["end"] > start and t["start"] < end], pictures=[dict(q, index=i) for i, q in enumerate(p.get("pictures") or []) if q["end"] > start and q["start"] < end], hits=[h for h in p["hits"] if start <= h["t"] < end], sfx=[h for h in p["sfx"] if start <= h["t"] < end])


@tool
def edit_plan(ops: list[dict], note: str = "") -> dict:
    """Change the plan with a list of operations (see editing_guide). All or nothing; every change is a new version."""
    p = _pr(); v = p.edit(ops, note); return dict(version=v, clips=[[c["id"], c["start"], c["end"], (c.get("cut") or {}).get("type", "cut")] for c in p.plan["clips"]])


@tool
def restore_version(version: int) -> dict:
    """Go back to an earlier version of the plan."""
    p = _pr(); return dict(version=p.restore(version))


@tool
def watch(start: float = 0, end: float | None = None, frames: int = 24, around: str | None = None, height: int = 360) -> list:
    """See rendered frames. Either evenly between two times, or densely around the cut into clip `around` (for example "c5"). Always check transitions this way."""
    p = _pr(); pl = p.plan
    def job():
        r = engine.Renderer(pl, p.dir, height, "draft")
        try:
            if around:
                i = next((k for k, c in enumerate(r.clips) if c.c["id"] == around), None)
                if i is None: raise ValueError(f"no clip '{around}'")
                _, _, a, b = r.windows(i); a, b = min(a, r.clips[i].t0 - .1) - .04, max(b, r.clips[i].t0 + .15) + .06
            else: a, b = start, min(end if end is not None else r.dur, r.dur)
            n = min(max(2, frames), 60); return review.times_sheet(r, np.linspace(max(0, a), b - 1e-3, n), 6 if n > 8 else 4, 310 if n > 8 else 460)
        finally: r.close()
    return [_img(_gpu.submit(job).result())]


@tool
def critique() -> dict:
    """Measure the whole edit: cuts against beats, dark or static shots, repeated moments, unreadable text, unsafe flashing. Fix high and medium issues."""
    p = _pr(); return _gpu.submit(lambda: review.critique(p.plan, p.song, p.dir)).result()


@tool
def render(quality: str = "preview", out: str | None = None, start: float = 0, end: float | None = None, height: int | None = None, also: list[str] | None = None, settings: dict | None = None) -> dict:
    """Render in the background, to MP4 unless `settings` says otherwise. quality: preview (540p, quick) or final (full size). Then call render_status.
    `also` renders the same edit for other screens as well, each framed again: "wide", "phone", "portrait", "square", "cinema", or a ratio.
    `settings` (all optional): format h264, h265, prores, webm, gif, wav or mp3; fps; rate quality, mbps or fit with quality 1-100, mbps, or fit_mb (largest file size); speed fast, balanced or small; sound true or false; sound_kbps; loudness in LUFS."""
    if settings:
        from . import export as X
        X.settings(settings)
    p = _pr(); p.plan; out = str(Path(out).resolve()) if out else str(p.dir / f"{'edit' if quality == 'final' else 'preview'}-v{p.d['version']:03d}.mp4"); lg = p.dir / ".eisencut" / "render.log"; lg.parent.mkdir(exist_ok=True)
    a = [sys.executable, "-m", "eisencut", "render", str(p.dir), "-o", out, "--quality", quality, "--from", str(start), *(["--to", str(end)] if end else []), *(["--height", str(height)] if height else []), *(["--also", ",".join(also)] if also else []), *(x for k, v in (settings or {}).items() if v is not None for x in ("--set", f"{k}={v if isinstance(v, str) else ','.join(v) if isinstance(v, list) else json.dumps(v)}"))]
    j = f"r{len(_jobs) + 1}"; _jobs[j] = (subprocess.Popen(a, stdout=open(lg, "w"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **ff.NOWIN), out, lg, time.time()); return dict(job=j, out=out)


@tool
def render_status(job: str, wait: float = 40) -> dict:
    """Progress of a render. Waits up to `wait` seconds for it to finish."""
    if job not in _jobs: raise ValueError(f"no render '{job}'")
    q, out, lg, t = _jobs[job]
    try: q.wait(min(wait, 100))
    except subprocess.TimeoutExpired: pass
    tail = lg.read_text("utf8", "replace").strip().splitlines()[-1:] or [""]
    return dict(state="running" if q.poll() is None else "done" if q.returncode == 0 else "failed", seconds=round(time.time() - t), out=out, message=tail[0][-300:])


def main():
    threading.Thread(target=update.check, daemon=True).start()          # at most once a day, and not when it is turned off
    mcp.run()
