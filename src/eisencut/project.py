"""A project folder: the song, the footage, the plan, and every earlier version of the plan."""
from __future__ import annotations
import copy, json, random, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from . import director, engine, ff, hear, library, looks, media, natural, polish as fixer, segments, song as songmod, suit
from .sound import KINDS, SOURCE
from .text import FONTS

CLIP_KEYS = {"id", "src", "shot", "start", "end", "in", "speed", "reverse", "hold", "focus", "zoom", "rotate", "fit", "move", "look", "cut", "subject", "depth", "panes", "color", "sound", "duck", "flip", "why", "allow_cuts", "repeat_ok", "free", "fx"}
TEXT_KEYS = {"text", "start", "end", "font", "size", "pos", "align", "tracking", "leading", "stretch", "fit", "margin", "fill", "accent", "outline", "glow", "glow_color", "shadow", "opacity", "blend", "layer", "in", "out", "words", "tilt", "sway", "drift", "follow", "upper", "ghost", "ghost_width", "pin", "styles", "width", "height", "row", "echo", "echo_gap", "solid", "side", "past", "sheen", "jitter", "travel", "spread", "pulse", "kick"}
PICTURE_KEYS = {"id", "src", "shot", "start", "end", "in", "speed", "reverse", "hold", "crop", "key", "soft", "pos", "size", "rotate", "turn", "z", "opacity", "blur", "float", "follow", "group", "layer", "keys", "frame", "radius", "shadow", "glow", "glow_color", "look", "enter", "leave", "why"}
POSE_KEYS = {"pos", "size", "rotate", "turn", "z", "opacity", "blur"}; ARRIVE = {"cut", "fade", "pop", "rise", "fall", "left", "right", "up", "down", "spin", "flip", "zoom", "far", "blur"}
MOVES = {"push", "pull", "left", "right", "up", "down", "tilt", "drift", "still", "dolly", "orbit", "layers"}
TEXT_IN = ("focus", "sweep", "lift", "turn", "swing", "dive", "emerge", "stretch", "pop", "slam", "letters", "blur", "track", "flicker", "whip", "rise", "drop", "scatter", "type", "fade", "cut", "custom")
TEXT_OUT = ("burn", "sink", "blur", "fade", "whip", "zoom", "scatter", "track", "flicker", "cut", "custom")


def _pictures(plan, need_files):
    e = []; G = plan.get("groups") or {}; hold = lambda v, n: isinstance(v, (list, tuple)) and len(v) == n and all(isinstance(x, (int, float)) for x in v)
    def pose(n, q, keys):
        for k, m in (("pos", 2), ("turn", 2)):
            if q.get(k) is not None and not hold(q[k], m): e.append(f"{n}: {k} is two numbers")
        for k in ("size", "rotate", "z", "opacity", "blur"):
            if q.get(k) is not None and not isinstance(q[k], (int, float)): e.append(f"{n}: {k} is a number")
        if keys and (bad := set(q) - POSE_KEYS - {"t", "ease"}): e.append(f"{n}: a key holds t, ease and {', '.join(sorted(POSE_KEYS))}, not {sorted(bad)}")
        if keys and not isinstance(q.get("t"), (int, float)): e.append(f"{n}: every key needs t, the second of the edit")
    for g, q in G.items():
        if bad := set(q) - POSE_KEYS - {"keys", "float"}: e.append(f"group '{g}': unknown setting {sorted(bad)}")
        pose(f"group '{g}'", q, False); [pose(f"group '{g}'", k, True) for k in q.get("keys") or []]
    for i, q in enumerate(plan.get("pictures") or []):
        n = f"picture {i}"; bad = set(q) - PICTURE_KEYS
        if bad: e.append(f"{n}: unknown setting {sorted(bad)}")
        if not q.get("src"): e.append(f"{n}: needs src, a file, or shot, one of the footage")
        elif need_files and not Path(q["src"]).exists(): e.append(f"{n}: file not found {q['src']}")
        if not q.get("end", 0) > q.get("start", 1e9): e.append(f"{n}: needs start and a later end")
        pose(n, q, False); [pose(n, k, True) for k in q.get("keys") or []]
        for side in ("enter", "leave"):
            v = q.get(side); v = v.get("type") if isinstance(v, dict) else v
            if v and v not in ARRIVE: e.append(f"{n}: unknown '{side}' '{v}'. Use one of {', '.join(sorted(ARRIVE))}")
        k = q.get("key")
        if k and k not in ("figure", "black", "white") and not (str(k).startswith("#") and len(str(k)) == 7): e.append(f"{n}: key is figure, black, white or a colour like #00ff00")
        if q.get("crop") is not None and (not hold(q["crop"], 4) or min(q["crop"][2:]) <= 0): e.append(f"{n}: crop is [left, top, width, height] in shares")
        f = q.get("frame"); f = f.get("type", "plain") if isinstance(f, dict) else f
        if f and f not in ("gold", "wood", "paper", "plain"): e.append(f"{n}: frame is gold, wood, paper or plain")
        if q.get("layer", "under") not in ("under", "over"): e.append(f"{n}: layer is under (the words) or over")
        if q.get("group") and q["group"] not in G: e.append(f"{n}: there is no group '{q['group']}' in `groups`")
    return e


def check(plan: dict, need_files=True) -> list[str]:
    """Plain-language problems that would stop a render."""
    e = []; C = plan.get("clips") or []
    if not C: return ["the plan has no clips"]
    cuts = {*engine.CUTS, *library.CUTS, *(plan.get("transitions") or {})}; fxs = {*library.FX, *(plan.get("effects") or {})}
    for c in C:
        n = c.get("id", "?"); bad = set(c) - CLIP_KEYS
        if bad: e.append(f"{n}: unknown setting {sorted(bad)}")
        if not c.get("end", 0) > c.get("start", 0): e.append(f"{n}: end must be after start")
        if need_files and c.get("src") and not Path(c["src"]).exists(): e.append(f"{n}: file not found {c['src']}")
        k = (c.get("cut") or {}).get("type", "cut")
        if k not in cuts: e.append(f"{n}: unknown cut '{k}'. Use one of {', '.join(sorted(cuts))}, or define it in `transitions`")
        for x, _ in library.names(c.get("fx")):
            if x not in fxs: e.append(f"{n}: unknown fx '{x}'. Use one of {', '.join(sorted(fxs))}, or define it in `effects`")
        try: looks.look(plan.get("look"), c.get("look"))
        except ValueError as x: e.append(f"{n}: {x}")
        m = c.get("move"); m = m.get("type") if isinstance(m, dict) else m
        if m and m not in MOVES: e.append(f"{n}: unknown move '{m}'. Use one of {', '.join(sorted(MOVES))}, or your own `keys`")
        s = c.get("speed", 1)
        if isinstance(s, list) and not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in s): e.append(f"{n}: speed must be a number or [[position 0-1, speed], ...]")
        for p in c.get("panes") or []:
            if len(p.get("rect", [])) != 4: e.append(f"{n}: each pane needs rect [x, y, w, h] in 0-1")
            elif need_files and not Path(p.get("src", "")).exists(): e.append(f"{n}: pane file not found {p.get('src')}")
    ids = [c.get("id") for c in C]
    if len(set(ids)) != len(ids): e.append("clip ids must be unique")
    for t in plan.get("text", []):
        n = f"text '{str(t.get('text'))[:24]}'"; bad = set(t) - TEXT_KEYS
        if bad: e.append(f"{n}: unknown setting {sorted(bad)}")
        if not t.get("text") or not t.get("end", 0) > t.get("start", -1): e.append(f"{n}: needs text, start and a later end")
        if t.get("font", "anton") not in FONTS and not Path(t["font"]).exists(): e.append(f"{n}: unknown font. Use one of {', '.join(FONTS)} or a font file path")
        for side, ok in (("in", TEXT_IN), ("out", TEXT_OUT)):
            v = t.get(side, "blur"); v = v.get("type", "blur") if isinstance(v, dict) else v
            if v not in ok: e.append(f"{n}: unknown '{side}' animation '{v}'. Use one of {', '.join(sorted(ok))}")
        for k, v in (t.get("styles") or {}).items():
            if not str(k).isdigit() or set(v) - {"font", "size", "fill", "hollow", "upper"}: e.append(f"{n}: `styles` is {{word number from 0: {{font, size (times the text's), fill, hollow, upper}}}}")
            elif v.get("font", "anton") not in FONTS and not Path(v["font"]).exists(): e.append(f"{n}: unknown font {v['font']}")
        if t.get("fit") not in (None, "width", "frame", "block"): e.append(f"{n}: fit is width, frame or block")
        if t.get("blend", "normal") not in ("normal", "light", "difference", "glass"): e.append(f"{n}: blend is normal, light, difference or glass")
    e += _pictures(plan, need_files)
    for h in plan.get("hits", []):
        if h.get("type") not in engine.HITS and h.get("type") not in fxs: e.append(f"unknown hit '{h.get('type')}'. Use one of {', '.join([*engine.HITS, *sorted(fxs)])}")
    for x in plan.get("sfx", []):
        if x.get("type") == SOURCE:
            if not x.get("src") or need_files and not Path(x["src"]).exists(): e.append(f"a sound from the footage at {x.get('t')}: file not found {x.get('src')}")
            continue
        if x.get("type") not in KINDS: e.append(f"unknown sound '{x.get('type')}'. Use one of {', '.join(KINDS)}")
    return e


def _union(R):
    """Overlapping stretches as separate ones."""
    out = []
    for a, b in sorted(R):
        if out and a <= out[-1][1]: out[-1][1] = max(out[-1][1], b)
        else: out.append([a, b])
    return out


class Project:
    def __init__(self, folder: str | Path):
        self.dir = Path(folder).resolve(); self.dir.mkdir(parents=True, exist_ok=True); self.f = self.dir / "eisencut.json"
        self.d = json.loads(self.f.read_text("utf8")) if self.f.exists() else dict(song=None, assets=[], tags={}, plan=None, version=0, refs=[])
        self._song = None

    def save(self): ff.dump(self.d, self.f)

    # ---- material
    def set_song(self, path, lyrics=None):
        if not str(path).strip() or not Path(path).is_file(): raise ValueError(f"there is no song at '{path}'")
        self._song = s = songmod.analyze(path, lyrics); ff.dump(s, self.dir / ".eisencut" / "song.json"); self.d["song"] = str(Path(path).resolve()); self.save(); return s

    @property
    def song(self):
        f = self.dir / ".eisencut" / "song.json"
        if self._song is None and f.exists(): self._song = json.loads(f.read_text("utf8"))
        if self._song and self._song.get("v") != songmod.VERSION and Path(self._song["path"]).exists():      # heard by an older version
            W = self._song["words"]; self._song = songmod.analyze(self._song["path"]); self._song["words"] = W; ff.dump(self._song, f)
        return self._song

    @ff.calm()
    def add_assets(self, paths):
        for p in media.collect(paths):
            p = str(Path(p).resolve())
            if p not in self.d["assets"] and p != self.d.get("song"): self.d["assets"].append(p)
        self.save()
        with ThreadPoolExecutor(4) as ex: return list(ex.map(lambda p: media.analyze(p, self.dir), self.d["assets"]))          # how much of it really runs at once is up to ff.turn

    @property
    def infos(self): return [media.analyze(p, self.dir) for p in self.d["assets"]]

    def shots(self): return {s["id"]: dict(s, src=i["path"], kind=i["kind"]) for i in self.infos for s in i["shots"]}

    # ---- plan
    @property
    def plan(self):
        if not self.d.get("plan"): raise ValueError("there is no plan yet: call draft_edit first, or edit_plan with a replace_all operation")
        return self.d["plan"]

    def commit(self, plan, note=""):
        """Every change is a new version; nothing is ever lost."""
        for c in [*plan["clips"], *(plan.get("pictures") or [])]:
            if c.get("shot") and not c.get("src"):
                s = self.shots().get(c["shot"]); 
                if s: c["src"] = s["src"]; c.setdefault("in", s["start"] + .05)
        for c in plan["clips"]:
            m = c.get("move")
            if (m.get("type") if isinstance(m, dict) else m) == "drift" and not (isinstance(m, dict) and m.get("keys")): c["move"] = director._drift(random.Random(str(c.get("id"))), max(.2, c.get("end", 1) - c.get("start", 0)))
        plan["clips"].sort(key=lambda c: c["start"]); plan["hits"] = sorted(plan.get("hits", []), key=lambda h: h["t"]); plan.setdefault("text", []); plan.setdefault("sfx", [])
        e = check(plan)
        if not e: self.found = suit.fill(plan, self.dir)
        if e: raise ValueError("the plan was not changed:\n- " + "\n- ".join(e[:12]))
        self.d["version"] += 1; self.d["plan"] = plan; ff.dump(dict(note=note, time=time.strftime("%Y-%m-%d %H:%M"), plan=plan), self.dir / "versions" / f"v{self.d['version']:03d}.json"); self.save(); return self.d["version"]

    def restore(self, v): return self.commit(json.loads((self.dir / "versions" / f"v{int(v):03d}.json").read_text("utf8"))["plan"], f"back to version {v}")

    def draft(self, size=(1920, 1080), fps=None, seed=7, **k):
        """An edit nobody directed: `style`, `length`, `title`, `look`, `order` and `start` are all optional."""
        return self.direct({a: v for a, v in k.items() if v is not None}, size, fps, seed)

    @ff.calm()
    def direct(self, treatment: dict, size=(1920, 1080), fps=None, seed=7):
        """Compile a treatment, polish it, keep it as a new version."""
        if not self.song: raise ValueError("add a song first")
        if not self.d["assets"]: raise ValueError("add footage or images first")
        self.d["treatment"] = treatment; return self._finish(self._compile(treatment, size, fps, seed), "directed: " + str(treatment.get("idea", ""))[:80])

    def _compile(self, tr, size, fps, seed):
        """Compile, look for shots that turn out to show titles or credits, and choose again without them."""
        info = {i["path"]: i for i in self.infos}; S = self.shots(); asked = {x if isinstance(x, str) else x.get("shot") for A in tr.get("acts") or [] for x in A.get("shots") or []}; skip = set()
        def written(c):
            s = S.get(c.get("shot")) or {}; i = info.get(c.get("src"))
            if not s.get("text") or c["shot"] in asked: return False
            k = engine.Clip(c, i, 1.78); a, b = sorted((k.src_t(k.t0) - s["start"], k.src_t(k.t1) - s["start"])); return sum(max(0, min(b, y) - max(a, x)) for x, y in s["text"]) > .3 * (b - a)
        full = {k for k, s in S.items() if s.get("text") and k not in asked and sum(y - x for x, y in _union(s["text"])) > .45 * (s["end"] - s["start"])}
        if len(S) - len(full) >= max(8, .4 * len(S)): skip = full        # mostly titles: not worth a try
        info_ = hear.with_sounds(media.with_faces(list(info.values()), self.dir), self.dir)
        stage = fixer.stage(self.infos, self.dir, size) if tr.get("title") else None
        for _ in range(12):
            p = director.compile(tr, self.song, info_, {**self.d["tags"], **{k: dict(self.d["tags"].get(k, {}), skip=True) for k in skip}}, size, fps, seed, stage); bad = {c["shot"] for c in p["clips"] if c.get("shot") and written(c)}
            if not bad or len(skip | bad) >= len(S) - 2: break
            skip |= bad
        return p

    def _finish(self, p, note):
        self.notes = p.pop("notes", []); self.made = p.pop("made_style", {}); p, self.log = fixer.polish(p, self.song, self.dir); self._craft(p); self.log += natural.lay(p, {i["path"]: i for i in self.infos}, self.dir, self.made.get("natural") or dict(lines=0, hits=0, air=0), random.Random(len(p["clips"])), self.song); natural.clean(p); self.commit(p, note); return p

    def _craft(self, p):
        """The transitions and depth that come from what is in the pictures."""
        self.log += suit.finish(p, self.song, self.dir, self.made, random.Random(f"{len(p['clips'])}|{self.made.get('craft')}"))

    def reshape(self, to, keep=True):
        """This edit for another screen ("phone", "wide", "9:16", "1080x1350"), framed again. keep=False only returns it."""
        p, log = fixer.reshape(self.plan, fixer.shape(to, self.plan["size"]), self.song, self.dir)
        if keep: self.log = log; self.commit(p, f"reshaped to {p['size'][0]}x{p['size'][1]}")
        return p

    def polish(self, visual=True):
        p, self.log = fixer.polish(self.plan, self.song, self.dir, visual); self.commit(p, "polish"); return self.log

    def snap(self, t: float, tol=.12) -> float:
        s = self.song
        if not s: return t
        a = self.plan["song"].get("start", 0) if self.d.get("plan") else 0; B = np.array(s["beats"]); H = np.array([h["t"] for h in s["hits"] if h["s"] > .3] or [-9]); g = np.r_[B, (B[1:] + B[:-1]) / 2, H]; k = np.argmin(np.abs(g - t - a)); return round(float(g[k] - a), 4) if abs(g[k] - t - a) <= tol else t

    def edit(self, ops: list[dict], note="") -> int:
        p = copy.deepcopy(self.plan); C = p["clips"]; find = lambda i: next((c for c in C if c["id"] == i), None)
        def need(i):
            c = find(i)
            if not c: raise ValueError(f"no clip '{i}'. Clips: {', '.join(c['id'] for c in C)}")
            return c
        def merge(c, v):
            for k, x in v.items():
                if x is None: c.pop(k, None) if k != "src" else c.update(src=None)
                else: c[k] = x
        def fresh():
            n = 1; ids = {c["id"] for c in C}
            while f"n{n}" in ids: n += 1
            return f"n{n}"
        for o in ops:
            k = o.get("op")
            if k == "set": merge(need(o["id"]), o["values"])
            elif k == "move_cut":
                c = need(o["id"]); t = self.snap(float(o["to"])) if o.get("snap", True) else float(o["to"]); q = [x for x in C if abs(x["end"] - c["start"]) < .005]; 
                for x in q:
                    if t <= x["start"] + .04: raise ValueError(f"that would remove {x['id']}; delete it instead")
                    x["end"] = t
                c["start"] = t
            elif k == "split":
                c = need(o["id"]); t = self.snap(float(o["at"])) if o.get("snap", True) else float(o["at"])
                if not c["start"] < t < c["end"]: raise ValueError(f"split point {t} is outside {c['id']}")
                n = copy.deepcopy(c); info = media.analyze(c["src"], self.dir) if c.get("src") else None
                if info: n["in"] = round(engine.Clip(c, info, 1.78).src_t(t), 3)
                n.update(id=o.get("new_id") or fresh(), start=t); n.pop("cut", None); c["end"] = t; merge(n, o.get("values", {})); C.append(n)
            elif k == "insert":
                n = dict(o["clip"]); n.setdefault("id", fresh())
                if o.get("snap", True): n["start"], n["end"] = self.snap(float(n["start"])), self.snap(float(n["end"]))
                for x in list(C):
                    if x["start"] >= n["start"] - .003 and x["end"] <= n["end"] + .003: C.remove(x)
                    elif x["start"] < n["start"] and x["end"] > n["end"]:
                        y = copy.deepcopy(x); y["id"] = fresh() + "b"; y["start"] = n["end"]; y.pop("cut", None); C.append(y); x["end"] = n["start"]
                    elif x["start"] < n["end"] < x["end"]: x["start"] = n["end"]
                    elif x["start"] < n["start"] < x["end"]: x["end"] = n["start"]
                C.append(n)
            elif k == "delete":
                c = need(o["id"]); q = [x for x in C if abs(x["end"] - c["start"]) < .005]; r = [x for x in C if abs(x["start"] - c["end"]) < .005]; C.remove(c)
                if q: q[0]["end"] = c["end"]
                elif r: r[0]["start"] = c["start"]
            elif k == "swap":
                a, b = need(o["a"]), need(o["b"]); ka = {x: a[x] for x in ("src", "shot", "in", "focus", "zoom", "look", "subject", "move", "color") if x in a}; kb = {x: b[x] for x in ("src", "shot", "in", "focus", "zoom", "look", "subject", "move", "color") if x in b}
                for c, o_, n_ in ((a, ka, kb), (b, kb, ka)):
                    for x in o_: c.pop(x, None)
                    c.update(n_)
            elif k in ("text", "hit", "sfx", "picture"): p.setdefault({"text": "text", "hit": "hits", "sfx": "sfx", "picture": "pictures"}[k], []).append(o["value"])
            elif k == "set_text": merge(p["text"][int(o["index"])], o["values"])
            elif k == "set_picture": merge(p["pictures"][int(o["index"])], o["values"])
            elif k == "group": merge(p.setdefault("groups", {}), {o["name"]: o["value"]})
            elif k == "behind":
                C.sort(key=lambda c: c["start"]); i = int(o["index"]); t, say = fixer.place(p, i, self.dir)
                if t.get("layer") != "behind" or t == p["text"][i] and not t.get("pin"): raise ValueError(say)
                p["text"][i] = t
            elif k == "remove":
                key = {"text": "text", "hit": "hits", "sfx": "sfx", "picture": "pictures"}[o["kind"]]; p.setdefault(key, [])
                if "index" in o: p[key].pop(int(o["index"]))
                else:
                    a, b = float(o.get("from", -1)), float(o.get("to", 1e9)); f = "start" if key in ("text", "pictures") else "t"; p[key] = [x for x in p[key] if not (a <= x[f] <= b and (not o.get("type") or x.get("type") == o["type"]))]
            elif k == "plan": merge(p, o["values"])
            elif k == "replace_all": p = copy.deepcopy(o["plan"]); p.setdefault("version", 1); C = p["clips"]
            else: raise ValueError(f"unknown operation '{k}'. Use set, move_cut, split, insert, delete, swap, text, set_text, picture, set_picture, group, behind, hit, sfx, remove, plan or replace_all")
            C = p["clips"]
        return self.commit(p, note)
