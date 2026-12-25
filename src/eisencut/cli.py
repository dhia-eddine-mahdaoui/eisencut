"""eisencut: music-driven video edits, directed by Claude or from the command line."""
from __future__ import annotations
import argparse, json, re, sys, time
from pathlib import Path
from . import __version__


def _render(P, a):
    from . import engine, sound
    pl = P.plan; short = min(pl["size"]); q = "final" if a.quality == "final" else "draft"; h = a.height or (None if q == "final" else 540)
    out = Path(a.out) if a.out else P.dir / f"{'edit' if q == 'final' else 'preview'}-v{P.d['version']:03d}.mp4"
    dur = max(c["end"] for c in pl["clips"]); wav = sound.mix(pl, P.dir / ".eisencut" / "mix.wav", dur); t = time.time()
    def prog(k, n):
        nonlocal t
        e = time.time() - t; print(f"{100 * k // n}%  frame {k}/{n}  {k / max(e, .1):.1f} fps  about {(n - k) * e / max(k, 1):.0f}s left", flush=True)
    if a.set:
        from . import export
        g = {"height": a.height, "from": a.t0, "to": a.t1, **({"shapes": ["same", *a.also.split(",")]} if a.also else {})}
        for x in a.set:
            k, eq, v = x.partition("=")
            if not eq: raise ValueError(f"write --set {k}=value")
            try: g[k] = v.split(",") if k == "shapes" else json.loads(v)
            except ValueError: g[k] = v
        for o in export.run(P, out, g, lambda i, n, part, parts: prog(i, n)): print(f"done {o}", flush=True)
        return
    engine.render(pl, out, P.dir, h, q, a.t0, a.t1, wav, prog); print(f"done {out}", flush=True)
    for s in filter(None, (a.also or "").split(",")):                   # the same edit for other screens
        v = P.reshape(s, keep=False); o = out.with_stem(out.stem + "-" + re.sub(r"\W+", "x", s.strip())); t = time.time(); engine.render(v, o, P.dir, round((h or pl["size"][1]) / pl["size"][1] * short * v["size"][1] / min(v["size"]) / 2) * 2, q, a.t0, a.t1, wav, prog); print(f"done {o}", flush=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="eisencut", description=__doc__); s = p.add_subparsers(dest="cmd", required=True)
    w = s.add_parser("studio", help="open the editor window"); w.add_argument("project", nargs="?"); w.add_argument("--port", type=int, default=0); w.add_argument("--no-window", action="store_true", help="only print the address"); w.add_argument("--key", help=argparse.SUPPRESS)
    p.add_argument("--version", action="version", version=f"eisencut {__version__}"); u = s.add_parser("update", help="get the newest version"); u.add_argument("--check", action="store_true", help="only look, change nothing"); u.add_argument("--auto", choices=["auto", "tell", "off"], help="what the Studio does with new versions: install them, tell you, or never look")
    s.add_parser("mcp", help="run as an MCP server for Claude Code and other clients"); s.add_parser("doctor", help="check that everything needed is in place")
    m = s.add_parser("make", help="song + footage -> finished edit, without an assistant"); m.add_argument("song"); m.add_argument("assets", nargs="+"); m.add_argument("-p", "--project", default="eisencut-project"); m.add_argument("-l", "--length", type=float, default=30); m.add_argument("--style", default="auto"); m.add_argument("--look"); m.add_argument("--title"); m.add_argument("--size", default="1920x1080"); m.add_argument("--fps", type=int, default=30); m.add_argument("--seed", type=int, default=7); m.add_argument("--lyrics", help="timed words of the song: a .lrc or .srt file, or auto to hear them (needs faster-whisper)"); m.add_argument("--words", choices=["none", "title", "few", "video"], help="words on screen: none, only the title, a few sung lines, or a whole lyric video"); m.add_argument("--sounds", choices=["off", "fit", "more"], help="sounds of the footage: off, only when they fit, more"); m.add_argument("--order", default="energy", choices=["energy", "story"])
    k = s.add_parser("like", help="make a finished edit again from your own footage"); k.add_argument("reference"); k.add_argument("assets", nargs="*"); k.add_argument("-p", "--project", default="eisencut-project"); k.add_argument("--song", help="another song instead of the reference's own sound"); k.add_argument("--feeling", help='for example "sadder, darker"'); k.add_argument("--missing", choices=["closest", "reference", "black"], help="what to show where the footage has no such shot")
    r = s.add_parser("render", help="render a project's current plan"); r.add_argument("project")
    for x in (m, r): x.add_argument("-o", "--out"); x.add_argument("--quality", default="final", choices=["final", "preview"]); x.add_argument("--height", type=int); x.add_argument("--also", help="more shapes of the same edit, framed again: wide, phone, portrait, square, cinema, 9:16, 1080x1350 (comma separated)"); x.add_argument("--from", dest="t0", type=float, default=0); x.add_argument("--to", dest="t1", type=float); x.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="any export setting, as in the Studio: format=h264|h265|prores|webm|gif|wav|mp3, shapes=same,phone, fps=60, rate=quality|mbps|fit, quality=1-100, mbps=20, fit_mb=16, speed=fast|balanced|small, sound=false, sound_kbps=320, loudness=-14")
    l = s.add_parser("listen", help="print what it hears in a song"); l.add_argument("song"); y = s.add_parser("study", help="measure a finished edit"); y.add_argument("video"); y.add_argument("-o", "--out", default="study.jpg")
    a = p.parse_args(argv)
    for f in (sys.stdout, sys.stderr):
        if hasattr(f, "reconfigure"): f.reconfigure(encoding="utf8", errors="replace")
    try:
        if a.cmd == "mcp":
            from .server import main as run; run()
        elif a.cmd == "studio":
            from .studio import main as run; return run(a.project, a.port, not a.no_window, a.key) or 0
        elif a.cmd == "update":
            return _update(a)
        elif a.cmd == "doctor":
            return doctor()
        elif a.cmd == "listen":
            from . import song; d = song.analyze(a.song); print(json.dumps({k: d[k] for k in ("duration", "bpm", "beat_confidence", "key", "mood", "sections", "drops", "breaths")}, indent=1))
        elif a.cmd == "study":
            from . import review; import cv2; c, o, d = review.study(a.video); cv2.imencode(".jpg", d[..., ::-1])[1].tofile(a.out); print(json.dumps(c, indent=1)); print("frames of the hardest cuts:", a.out)
        else:
            from .project import Project
            P = Project(a.project)
            if a.cmd == "make":
                print("listening..."); P.set_song(a.song, a.lyrics); print("looking at the footage..."); P.add_assets(a.assets); w, h = (int(v) for v in a.size.lower().split("x"))
                P.draft(length=a.length, style=dict(base=a.style, natural=a.sounds) if a.sounds else a.style, look=a.look, title=a.title, size=(w, h), fps=a.fps, seed=a.seed, order=a.order, **({"text": False} if a.words == "none" else {"lyrics": "off" if a.words == "title" else a.words} if a.words else {}))
            if a.cmd == "like":
                from . import mirror; print("reading the reference..."); c, _ = mirror.study(P, a.reference); print(f"{c['shots']} shots in {c['duration']:.1f}s")
                if a.song: print("listening..."); P.set_song(a.song)
                if a.assets: print("looking at the footage..."); P.add_assets(a.assets)
                r = mirror.recreate(P, a.reference, a.missing, "song" if a.song else "reference", feeling=a.feeling); print(f"{len(r['exact'])} shots found exactly, {len(r['replaced'])} chosen to fit")
            _render(P, a)
    except (ValueError, RuntimeError, FileNotFoundError) as e:
        print("error:", e, file=sys.stderr); return 1
    return 0


def _update(a) -> int:
    from . import prefs, update
    if a.auto: prefs.save(dict(updates=a.auto)); print("new versions:", a.auto); return 0
    s = update.check(True)
    if not s["newer"]: print(f"You have the newest version, {s['current']}."); return 0
    print(f"Eisencut {s['latest']} is out. You have {s['current']}.\n{s['page']}")
    if a.check: return 0
    if s["source"]: print("This copy runs from source. Update it with git pull."); return 1
    print("Downloading..."); update.fetch(); print("Installing..."); r = update.apply()
    if r["error"]: raise RuntimeError(r["error"])
    print(f"Eisencut {r['to']} is in place."); return 0


def doctor() -> int:
    ok = True
    def line(n, f, must=True):
        nonlocal ok
        try: print(f"  ok       {n}: {f()}")
        except Exception as e: ok &= not must; print(f"  {'MISSING' if must else 'optional'} {n}: {e}")
    def gl(): 
        from .engine import core
        return core().renderer
    from . import ff
    line("ffmpeg", ff.ffmpeg); line("graphics (OpenGL 3.3)", gl); line("mcp", lambda: __import__("mcp") and "installed"); line("figure model", lambda: "onnxruntime " + __import__("onnxruntime").__version__, False); line("lyrics", lambda: "faster-whisper " + __import__("faster_whisper").__version__, False)
    return 0 if ok else 1
