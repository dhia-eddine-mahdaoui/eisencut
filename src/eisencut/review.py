"""Look back at the work: contact sheets for Claude's eyes, measurements for what eyes miss, and study of reference edits."""
from __future__ import annotations
import json, math
from pathlib import Path
import cv2
import numpy as np
from . import ff, media


def times_sheet(r, times, cols=6, w=300):
    return media.sheet([(im, f"{t:.2f}s " + next((c.c["id"] for c in r.clips if c.t0 <= t < c.t1), "")) for t, im in zip(times, r.frames(times))], cols, w)


def critique(plan: dict, song: dict | None, root=".", height=144, r=None) -> dict:
    """Renders a tiny proxy of the whole edit and reports problems, most important first."""
    from .engine import Renderer
    own = r is None; r = r or Renderer(plan, root, height, "draft"); fps = 15.0; n = int(r.dur * fps); F = np.stack([cv2.resize(im, (96, max(16, int(96 * r.H / r.W))), interpolation=cv2.INTER_AREA) for im in r.frames(np.arange(n) / fps)]).astype(np.float32) / 255
    L = F.mean((1, 2, 3)); D = np.r_[0, np.abs(np.diff(F, axis=0)).mean((1, 2, 3))]; clips = plan["clips"]; iss = []
    add = lambda sev, t, what, fix: iss.append(dict(severity=sev, t=round(float(t), 2), problem=what, fix=fix))
    real = [c for c in clips if c.get("src")]; cuts = [c["start"] for c in clips[1:]]; out = dict(duration=round(r.dur, 2), clips=len(real), average_shot=round(float(np.mean([c["end"] - c["start"] for c in real])), 2) if real else 0)
    for x, y in zip(clips, clips[1:]):
        if y["start"] - x["end"] > .02: add("high", x["end"], f"gap of {y['start'] - x['end']:.2f}s between {x['id']} and {y['id']}", "make the clips meet")
        if x["end"] - y["start"] > .002: add("high", y["start"], f"{x['id']} and {y['id']} overlap", "make the clips meet")
    if song and cuts:
        a = plan["song"].get("start", 0); B = np.array(song["beats"]); per = 60 / song["bpm"]; H = np.array([h["t"] for h in song["hits"]] or [-9]); half = np.sort(np.r_[B, (B[1:] + B[:-1]) / 2, (B[1:] * 3 + B[:-1]) / 4, (B[1:] + 3 * B[:-1]) / 4]); off = []
        for c in clips[1:]:
            t = c["start"] + a; o = min(np.abs(half - t).min(), np.abs(H - t).min()); off.append(o)
            if o > .07 and (c.get("cut") or {}).get("type", "cut") not in ("dissolve", "dip", "defocus", "luma") and c.get("src"): add("medium", c["start"], f"cut into {c['id']} is {o * 1000:.0f} ms away from any beat or hit", "move it to the nearest beat")
        out["cuts_on_music"] = round(float((np.array(off) < .05).mean()), 2)
        for d in song["drops"]:
            t = d["t"] - a
            if .5 < t < r.dur - 3:
                if min([abs(c - t) for c in cuts]) > .06: add("high", t, "no cut on the drop", "start a strong new shot exactly here")
                if not any(abs(h["t"] - t) < .06 for h in plan.get("hits", [])): add("medium", t, "the drop has no accent", "add punch, shake or flash hits here")
                i = int(t * fps); 
                if 3 < i < n - 8 and D[i:i + 8].mean() < D[max(0, i - 15):i].mean(): add("medium", t, "the picture calms down when the drop lands", "use higher-action shots or a faster speed after the drop")
        sec = [(s, [c for c in real if s["start"] <= c["start"] + a < s["end"]]) for s in song["sections"]]; q = [(s["energy"], np.mean([c["end"] - c["start"] for c in cs])) for s, cs in sec if cs]
        if len(q) > 2 and np.ptp([x[0] for x in q]) > .2:
            out["pace_follows_energy"] = round(float(-np.corrcoef(*zip(*q))[0, 1]), 2)
            if out["pace_follows_energy"] < .2 and len(real) > 14 and out.get("average_shot", 1) < 2: add("medium", 0, "cutting speed does not follow the music's energy", "hold shots longer in quiet parts, cut faster in loud ones")
    for c in real:
        i, j = int(c["start"] * fps), max(int(c["start"] * fps) + 1, int(c["end"] * fps)); d = c["end"] - c["start"]; l = L[i:j].mean() if j <= n else .3
        if l < .035 and d > .4: add("high", c["start"], f"{c['id']} is almost black", "raise look.ex on this clip or use another shot")
        if l > .86 and d > .4: add("medium", c["start"], f"{c['id']} is blown out", "lower look.ex on this clip")
        if d > .9 and D[i + 1:j].mean() < .0022: add("medium", c["start"], f"{c['id']} barely moves for {d:.1f}s", "add a move, a speed change, or shorten it")
    for ci, c in enumerate(r.clips):                                        # a cut-out that found nobody looks like a mistake
        want = c.c.get("subject") or (c.c.get("cut") or {}).get("type") == "subject"; bt = [T for T in r.text if T.behind and T.t0 < c.t1 - .05 and T.t1 > c.t0 + .05]
        if c.info and c.info["kind"] == "video" and (want or bt):
            tm = (max(c.t0, bt[0].t0) + min(c.t1, bt[0].t1)) / 2 if bt and not want else c.t0 + .1; al = r.mask(ci, tm); ar = float((al > .5).mean())
            if ar < .03 or ar > .93: add("medium", c.t0, f"no clear subject found in {c.c['id']} for its cut-out or the text behind it ({ar:.0%} of the frame)", "use a shot with a clear figure, another cut type, or put the text in front")
    seen = {}
    for c in real:
        s = c.get("speed", 1); m = s if isinstance(s, (int, float)) else float(np.trapezoid([v for _, v in s], [u for u, _ in s])); a0 = c.get("in", 0); z = (a0, a0 + m * (c["end"] - c["start"]))
        info = media.analyze(c["src"], root)
        if info["kind"] == "video":
            if z[1] > info["duration"] + .05: add("high", c["start"], f"{c['id']} runs past the end of its source", "move `in` earlier or slow it down")
            for x in info["shots"]:
                if z[0] + .06 < x["start"] < z[1] - .06 and not c.get("allow_cuts"): add("high", c["start"], f"{c['id']} contains a cut from the source at {c['start'] + (x['start'] - z[0]) / max(m, .01):.2f}s", "change `in`, `speed` or length so it stays inside one shot"); break
            for y, k in seen.get(c["src"], []):
                ov = min(z[1], y[1]) - max(z[0], y[0])
                if ov > .5 * min(z[1] - z[0], y[1] - y[0]) and not c.get("repeat_ok"): add("low", c["start"], f"{c['id']} repeats the same moment as {k}", "pick another moment, or set repeat_ok if it is a deliberate callback"); break
            seen.setdefault(c["src"], []).append((z, c["id"]))
    for x in plan.get("text", []):
        w = len(str(x["text"]).split()); d = x["end"] - x["start"]; T = next(t for t in r.text if t.s is x or t.s == x)
        if d < .22 + .16 * w: add("medium", x["start"], f"text \"{str(x['text'])[:30]}\" is on screen {d:.2f}s, too short to read", f"give it at least {.22 + .16 * w:.2f}s")
        if T.behind and not any(c.get("src") and c["start"] < x["end"] and c["end"] > x["start"] for c in clips): add("low", x["start"], "text is behind a subject but there is no picture here", "use layer front")
        if T.box[0] < -.01 or T.box[2] > 1.01 or T.box[1] < -.02 or T.box[3] > 1.02: add("medium", x["start"], f"text \"{str(x['text'])[:30]}\" leaves the frame", "reduce size or move pos")
    # photosensitivity: opposing luminance jumps, more than three pairs in any second (WCAG 2.3.1)
    nf = int(r.dur * 30); G = None
    J = np.r_[0, np.diff(L)]; sg = [(k, np.sign(v)) for k, v in enumerate(J) if abs(v) > .10]; alt = [k for (k, s), (_, p) in zip(sg[1:], sg) if s != p]
    for k in alt:
        c = sum(1 for m in alt if 0 <= m - k < fps)
        if c > 6: add("high", k / fps, f"{c // 2} full flashes in one second can trigger seizures", "keep it to three; soften or remove flash/negative hits here"); break
    kinds = [(c.get("cut") or {}).get("type", "cut") for c in clips[1:]]; run = 1
    for k in range(1, len(kinds)):
        run = run + 1 if kinds[k] == kinds[k - 1] != "cut" else 1
        if run == 4: add("low", clips[k + 1]["start"], f"four '{kinds[k]}' transitions in a row", "vary them, or use a plain cut")
    if own: r.close()
    o = dict(high=0, medium=1, low=2); iss.sort(key=lambda x: (o[x["severity"]], x["t"])); out.update(transitions={k: kinds.count(k) for k in sorted(set(kinds))}, brightness=round(float(L.mean()), 2), motion=round(float(D.mean()), 3), issues=iss)
    return out


def study(path: str, root=".", song_mod=None) -> tuple[dict, np.ndarray, np.ndarray]:
    """Take a finished edit apart: its pace, how it sits on the music, its accents and its colours."""
    from . import song as S
    s = S.analyze(path); R = media.Reader(path, 0, 96, 54, fps=30); F = np.stack(list(R)).astype(np.float32) / 255; R.close(); fps = 30
    L = F.mean((1, 2, 3)); D = np.r_[0, np.abs(np.diff(F, axis=0)).mean((1, 2, 3))]; hsv = np.stack([cv2.cvtColor(f, cv2.COLOR_RGB2HSV) for f in F]); med = np.array([np.median(D[max(0, k - 8):k + 9]) for k in range(len(D))])
    cuts = [k for k in range(1, len(D) - 1) if D[k] > .055 and D[k] >= D[k - 1] and D[k] >= D[k + 1] and D[k] > 2.0 * med[k]]; m = []
    for k in cuts:
        if not m or k - m[-1] > 4: m.append(k)
    t = np.array(m) / fps; B = np.array(s["beats"]); H = np.array([h["t"] for h in s["hits"]] or [-9]); near = np.array([min(np.abs(B - x).min(), np.abs((B[1:] + B[:-1]) / 2 - x).min(), np.abs(H - x).min()) for x in t]) if len(t) else np.array([1.])
    fl = [k / fps for k in range(1, len(L) - 1) if L[k] > .78 and L[k] - min(L[max(0, k - 5):k + 6]) > .3]; bl = L < .02; run = []; k = 0
    while k < len(bl):
        if bl[k]:
            j = k
            while j < len(bl) and bl[j]: j += 1
            if .1 < (j - k) / fps < 2.5: run.append([round(k / fps, 2), round(j / fps, 2)])
            k = j
        k += 1
    gaps = np.diff(np.r_[0, t]); card = dict(path=str(path), duration=round(len(F) / fps, 2), bpm=s["bpm"], mood=s["mood"]["tags"], hard_changes=len(t), typical_gap=round(float(np.median(gaps)), 2) if len(gaps) else None, fastest_gaps=np.round(np.sort(gaps)[:5], 2).tolist(), longest_holds=np.round(np.sort(gaps)[-4:], 2).tolist(),
        changes_on_music=round(float((near < .06).mean()), 2), white_flashes=len([x for a, x in zip([-9, *fl], fl) if x - a > .15]), black_breaths=run, brightness=round(float(L.mean()), 2), contrast=round(float(F.std()), 2), saturation=round(float(hsv[..., 1].mean()), 2), motion=round(float(D.mean()), 3), palette=media.palette((F[:: max(1, len(F) // 40)] * 255).astype(np.uint8), 5))
    card["pace"] = round(float(np.clip(card["typical_gap"] / (60 / s["bpm"]), .4, 3)), 2) if card["typical_gap"] else 1
    ov = media.sheet([(media.frame(path, x, 320), f"{x:.1f}s") for x in np.linspace(.2, len(F) / fps - .3, 36)], 6, 300)
    pick = list(t[np.argsort(-D[np.array(m, int)])][:8]) if len(m) else []; det = media.sheet([(media.frame(path, max(0, x + k / fps), 320), f"{x + k / fps:.2f}s") for x in sorted(pick) for k in (-6, -4, -2, -1, 0, 1, 3, 6)], 8, 230) if pick else ov
    return card, ov, det
