//! Animates laid-out letters. Layout and the glyph atlas come from Python; every frame's motion is computed here.
//!
//! Every letter has a `Pose` at every moment. How it arrives, lives and leaves are separate changes to that pose, and motion
//! blur is not drawn by hand: it is the way the letter really travelled while the shutter was open.
use crate::{m3::{self, M}, plan::*};
use serde_json::Value as V;
use std::f64::consts::PI;

/// `r` its box in the frame, `uv` in the atlas, `cy` top and foot of its capitals, `w` its word, `i` of `n` in that word, `wx` where the word runs.
struct Glyph { r: [f64; 4], uv: [f32; 4], cy: [f64; 2], w: usize, row: usize, i: usize, n: usize, wx: [f64; 2], hollow: bool }
pub struct Text { pub s: V, pub t0: f64, pub t1: f64, pub behind: bool, g: Vec<Glyph>, c: [f64; 2], wide: f64, pub atlas: (usize, usize), top: [f32; 3], bot: [f32; 3], accent: Vec<(usize, [f32; 3])>, words: Vec<f64>, pulse: Vec<f64>, pin: Vec<[f64; 5]>, seed: f64, asp: f64 }

/// Half a frame at 24 pictures a second: what a film camera leaves open.
const SHUTTER: f64 = 0.5 / 24.;
/// How many slices make the side of a solid letter.
const SIDE: usize = 9;

fn eo(x: f64, p: i32) -> f64 { 1. - (1. - x.clamp(0., 1.)).powi(p) }
fn ei(x: f64, p: i32) -> f64 { x.clamp(0., 1.).powi(p) }
/// Fast away with a long soft landing, the curve nearly all current type animation uses.
fn expo(x: f64) -> f64 { if x >= 1. { 1. } else { (1. - 2f64.powf(-10. * x.max(0.))) / (1. - 2f64.powi(-10)) } }
fn soft(x: f64) -> f64 { let x = x.clamp(0., 1.); x * x * (3. - 2. * x) }
/// A little past the mark and back.
fn back(x: f64) -> f64 { let y = x.clamp(0., 1.) - 1.; 1. + 2.7 * y * y * y + 1.7 * y * y }
fn ease_(k: &str, x: f64) -> f64 { let x = x.clamp(0., 1.); match k { "back" => back(x), "bounce" => 1. - (-6. * x).exp() * (14. * x).cos() * (1. - x), "steps" => (x * 5.).floor() / 5., _ => ease(k, x) } }
fn h(i: f64, k: f64) -> f64 { ((i * 127.1 + k * 311.7).sin() * 43758.5453).rem_euclid(1.) }

/// Where a letter is and how it looks, relative to its place in the layout. Lengths are shares of the frame height.
/// `cover`: how far it is cut off along the foot of its line, `turn` around its upright, `tilt` around its foot.
#[derive(Clone, Copy)]
struct Pose { x: f64, y: f64, rot: f64, tilt: f64, turn: f64, sc: f64, sx: f64, blur: f64, smear: [f64; 2], al: f64, hot: f64, cover: f64 }
const REST: Pose = Pose { x: 0., y: 0., rot: 0., tilt: 0., turn: 0., sc: 1., sx: 1., blur: 0., smear: [0.; 2], al: 1., hot: 0., cover: 0. };

/// What an animation may know about the letter it moves.
struct Who { i: f64, tall: f64, from_word: f64, from_all: f64, along: f64, seed: f64, frame: f64 }

/// Animations that move a word, or all of the text, as one body.
fn as_one(k: &str) -> bool { matches!(k, "slam" | "blur" | "dive" | "emerge" | "pop") }

/// `p`: how far the arrival has come, 1 when it is over. `d`: how long it takes in seconds.
fn arrive(kind: &str, v: &V, p: f64, d: f64, g: &Who) -> Pose {
    let mut o = REST; if p >= 1. && kind != "drop" { return o; } let l = 1. - expo(p); let (tall, fine) = (g.tall, g.tall.min(0.2));
    match kind {
        "blur" => { o.al = soft(p * 1.5); o.blur = l * fine * 0.26; o.sc = 1. + l * 0.10; o.y = l * tall * 0.10; }
        "focus" => { o.al = soft(p * 1.3); o.blur = (1. - p).powi(2) * fine * 0.34; o.x = g.from_word * 0.30 * l; o.y = (h(g.i, 5.) - 0.5) * tall * 0.24 * l; }
        "letters" => { o.al = soft(p * 1.8); o.y = l * tall * 0.55; o.blur = l * fine * 0.12; o.tilt = -0.6 * l; }
        "lift" => { o.y = l * tall * 1.25; o.cover = 1. - soft((p - 0.55) / 0.4); }
        "rise" => { o.al = soft(p * 2.5); o.y = l * tall; }
        "pop" => { o.sc = 1. + 0.16 * (1. - eo(p, 3)); o.hot = (1. - p).powi(2) * 0.8; }
        "slam" => { let e = eo(p, 6); o.al = (p * 5.).min(1.); o.sc = 1. + (1. - e) * 1.3 - 0.045 * (p * PI).sin(); o.blur = (1. - e) * 0.02; o.hot = (1. - p * 1.1).max(0.); }
        "swing" => { o.al = soft(p * 3.); o.tilt = -1.65 * (1. - back(eo(p, 2))); }
        "turn" => { o.al = soft(p * 2.4); o.turn = 1.45 * l; o.x = g.from_word * 0.18 * l; o.blur = l * fine * 0.06; }
        "dive" => { o.al = soft(p * 1.6); o.sc = 1. + 2.4 * l; o.blur = l * 0.045; }
        "emerge" => { o.al = soft(p * 1.4); o.sc = 1. - 0.5 * l; o.blur = l * 0.02; }
        "stretch" => { o.al = soft(p * 3.); o.sx = 1. + 4. * l; o.x = g.from_word * 2.2 * l; o.smear[0] = l * 0.10; }
        "sweep" => { let f = p * 1.4 - g.along; o.al = soft(f / 0.35); o.hot = (-((f - 0.2) / 0.16).powi(2)).exp() * 0.9; o.blur = (1. - soft(f / 0.4)) * fine * 0.14; }
        "track" => { o.al = soft(p * 1.5); o.x = g.from_all * l * 0.55; o.blur = l * 0.018; }
        "flicker" => { o.al = if h(g.frame, 7. + g.seed) > 0.45 { 1. } else { 0. }; o.hot = 0.5; }
        "type" => o.hot = (1. - p * 2.).max(0.) * 0.6,
        "whip" => { o.x = f(v, "dir", 1.) * (1. - eo(p, 5)) * 1.5; o.al = (p * 4.).min(1.); }
        "drop" => { let w = (-3.2 * p * d).exp() * (9. * p * d).cos(); o.y = -0.35 * (1. - eo(p, 3)); o.rot = 0.25 * w * if h(g.i, 0.) > 0.5 { 1. } else { -1. }; o.al = (p * 4.).min(1.); }
        "scatter" => { let l = 1. - eo(p, 4); o.x = (h(g.i, 1.) - 0.5) * 0.5 * l; o.y = (h(g.i, 2.) - 0.5) * 0.5 * l; o.rot = (h(g.i, 4.) - 0.5) * 2. * l; o.blur = l * 0.03; o.al = (p * 2.).min(1.); }
        "fade" => o.al = soft(p),
        "custom" => { let k = 1. - ease_(st(v, "ease", "expo"), p); let q = v.get("from").unwrap_or(&V::Null); o.x = f(q, "x", 0.) * k; o.y = f(q, "y", 0.) * k; o.sc = 1. + (f(q, "scale", 1.) - 1.) * k; o.rot = f(q, "rotate", 0.).to_radians() * k; o.blur = f(q, "blur", 0.) * k; o.smear = [f(q, "smear_x", 0.) * k, f(q, "smear_y", 0.) * k]; o.al = (f(q, "alpha", 0.) + (1. - f(q, "alpha", 0.)) * (p * 2.5).min(1.)).min(1.); o.hot = f(q, "hot", 0.) * k; }
        _ => {}
    }
    o
}

/// `q`: 0 when the leaving begins, 1 when it is over.
fn leave(kind: &str, v: &V, q: f64, g: &Who, o: &mut Pose) {
    if q <= 0. || kind == "cut" { return; } let q = q.min(1.); let k = ei(q, 2); let fine = g.tall.min(0.2);
    match kind {
        "fade" => o.al *= 1. - soft(q),
        "blur" => { o.al *= 1. - soft(q); o.blur += k * fine * 0.30; o.x += g.from_all * k * 0.06; }
        "sink" => { o.y += ei(q, 3) * g.tall * 1.3; o.cover = 1.; }
        "burn" => { o.al *= (1. - k) * if h(g.i, 11. + g.seed) > q * 1.15 - 0.15 { 1. } else { 0.25 }; o.hot += 0.7 * q; o.blur += k * fine * 0.10; }
        "whip" => o.x += f(v, "dir", 1.) * ei(q, 3) * 1.6,
        "zoom" => { o.sc *= (1.4 * ei(q, 3)).exp(); o.blur += k * 0.04; o.al *= 1. - ei(q, 3); }
        "scatter" => { o.x += (h(g.i, 1.) - 0.5) * 0.7 * k; o.y += (h(g.i, 2.) - 0.7) * 0.5 * k; o.rot += (h(g.i, 4.) - 0.5) * 2. * k; o.al *= 1. - q; o.blur += k * 0.02; }
        "track" => { o.x += g.from_all * k * 0.5; o.al *= 1. - q; o.blur += k * 0.02; }
        "flicker" => o.al *= (h(g.frame, 9. + g.seed) > 0.3 + 0.6 * q) as u8 as f64,
        "custom" => { let to = v.get("to").unwrap_or(&V::Null); let k = ease_(st(v, "ease", "in"), q); o.x += f(to, "x", 0.) * k; o.y += f(to, "y", 0.) * k; o.sc *= 1. + (f(to, "scale", 1.) - 1.) * k; o.rot += f(to, "rotate", 0.).to_radians() * k; o.blur += f(to, "blur", 0.) * k; o.smear[0] += f(to, "smear_x", 0.) * k; o.smear[1] += f(to, "smear_y", 0.) * k; o.al *= 1. - (1. - f(to, "alpha", 0.)) * q; }
        _ => {}
    }
}

impl Text {
    pub fn new(s: &V, asp: f64, seed: usize) -> Text {
        let a4 = |v: &V, k: &str| { let a = arr(v, k); [a[0], a[1], a[2], a[3]] }; let w = V::String("#ffffff".into()); let fill = s.get("fill").filter(|v| !v.is_null()).unwrap_or(&w); let (t, b_) = match fill { V::Array(a) if a[0].is_string() => (rgb(a.first(), [1.; 3]), rgb(a.last(), [1.; 3])), x => (rgb(Some(x), [1.; 3]), rgb(Some(x), [1.; 3])) };
        let l = &s["_layout"]; let at = xy(l, "atlas", [8., 8.]); let colours = |v: Option<&V>| -> Vec<(usize, [f32; 3])> { v.and_then(V::as_object).map(|m| m.iter().filter_map(|(k, v)| Some((k.parse().ok()?, rgb(Some(v), [1.; 3])))).collect()).unwrap_or_default() };
        let mut g: Vec<Glyph> = list(l, "glyphs").iter().map(|g| Glyph { r: a4(g, "r"), uv: a4(g, "uv").map(|v| v as f32), cy: xy(g, "cy", [0., 1.]), w: f(g, "w", 0.) as usize, row: f(g, "row", 0.) as usize, i: 0, n: 1, wx: [0., 0.], hollow: b(g, "hollow") }).collect();
        let mut a = 0; while a < g.len() { let mut z = a; while z < g.len() && g[z].w == g[a].w { z += 1; } let (x0, x1) = (g[a].r[0], g[z - 1].r[2]); for (i, q) in g[a..z].iter_mut().enumerate() { (q.i, q.n, q.wx) = (i, z - a, [x0, x1]); } a = z; }
        let wide = g.iter().map(|q| q.r[2]).fold(f64::MIN, f64::max) - g.iter().map(|q| q.r[0]).fold(f64::MAX, f64::min); let mut accent = colours(s.get("accent")); accent.extend(colours(l.get("fills")));
        Text { t0: f(s, "start", 0.), t1: f(s, "end", 0.), behind: st(s, "layer", "") == "behind", g, c: xy(l, "center", [0., 0.]), wide: wide.max(1e-3), atlas: (at[0] as usize, at[1] as usize), top: t, bot: b_, accent, words: arr(s, "words"), pulse: arr(s, "pulse"), pin: list(s, "pin").iter().filter_map(|k| { let a: Vec<f64> = k.as_array()?.iter().filter_map(V::as_f64).collect(); (a.len() == 5).then(|| [a[0], a[1], a[2], a[3], a[4]]) }).collect(), seed: seed as f64, asp, s: s.clone() }
    }
    /// Where the scene has gone since the text was laid out, for words that are fixed to it: [seconds after its start, x, y, scale, degrees].
    pub fn pinned(&self, t: f64) -> Option<M> {
        let (a, z) = (self.pin.first()?, self.pin.last()?); let x = (t - self.t0).clamp(a[0], z[0]); let i = self.pin.iter().rposition(|k| k[0] <= x).unwrap_or(0); let (p, q) = (&self.pin[i], &self.pin[(i + 1).min(self.pin.len() - 1)]); let u = if q[0] > p[0] { (x - p[0]) / (q[0] - p[0]) } else { 0. };
        let v = |j: usize| p[j] + (q[j] - p[j]) * u; Some(m3::chain(&[m3::t(v(1), v(2)), m3::r(v(4).to_radians()), m3::s(v(3).max(0.01))]))
    }
    /// Triangles for every visible letter at time `t`: position 4, atlas place 2, colour 3 with the width of an outline (1: solid), blur and smear and alpha 4, the letter's own box in the atlas 4.
    pub fn verts(&self, t: f64, cam: &M) -> Vec<f32> {
        let s = &self.s; let n0 = V::Null; let pick = |k: &str| { let v = s.get(k).unwrap_or(&n0); (v.as_str().unwrap_or(st(v, "type", "blur")).to_string(), v) }; let ((ik, iv), (ok, ov)) = (pick("in"), pick("out")); let (ik, ok) = (ik.as_str(), ok.as_str()); let (idu, odu) = (f(iv, "dur", 0.35).max(1e-3), f(ov, "dur", 0.25).max(1e-3));
        let stg = f(iv, "stagger", match ik { "letters" | "track" | "type" | "drop" | "scatter" | "swing" | "turn" => 0.025, "focus" | "lift" => 0.018, _ => 0. }); let order = st(iv, "order", "forward"); let ostg = f(ov, "stagger", if ok == "sink" { 0.012 } else { 0. });
        let n = self.g.len() as f64; let life = ((t - self.t0) / (self.t1 - self.t0).max(0.001)).clamp(0., 1.); let sung = !self.words.is_empty(); let began = |w: usize| self.words[w.min(self.words.len() - 1)]; let frame = (t * 24.).floor(); let [cx, cy] = self.c;
        let beat = self.pulse.iter().rev().find(|b| **b <= t).map_or(0., |b| (-(t - b) * 9.).exp()); let s0 = (1. + f(s, "drift", 0.03) * (life - 0.5)) * (1. + f(s, "kick", 0.05) * beat); let spread = f(s, "spread", 0.) * eo(life, 3); let (past, sheen, jitter, travel) = (f(s, "past", 1.), f(s, "sheen", 0.), f(s, "jitter", 0.), f(s, "travel", 0.) * (t - (self.t0 + self.t1) / 2.));
        let tl = arr(s, "tilt"); let g = |i: usize| tl.get(i).copied().unwrap_or(0.).to_radians(); let sw = f(s, "sway", 0.); let (rx, ry, rz) = (g(0) + sw * 0.10 * (t * 1.3).sin(), g(1) + sw * 0.16 * (t * 0.9 + 1.).sin(), g(2) + sw * 0.02 * (t * 1.1 + 2.).sin());
        let mm = |a: &M, b: &M| m3::mul(a, b); let r = mm(&mm(&m3::r(rz), &[[ry.cos(), 0., ry.sin()], [0., 1., 0.], [-ry.sin(), 0., ry.cos()]]), &[[1., 0., 0.], [0., rx.cos(), -rx.sin()], [0., rx.sin(), rx.cos()]]);
        let mul = f(s, "opacity", 1.); let whole = !sung && as_one(ik) || ok == "zoom"; let (echo, gap, deep) = (f(s, "echo", 0.).clamp(0., 4.) as i32, f(s, "echo_gap", 1.25), f(s, "solid", 0.)); let side = rgb(s.get("side"), [self.bot[0] * 0.22, self.bot[1] * 0.22, self.bot[2] * 0.22]);
        // back to front: outlined copies above and below, the side of solid letters, their faces
        let mut out: [Vec<f32>; 3] = [vec![], vec![], Vec::with_capacity(self.g.len() * 108)]; let mut sides: Vec<Vec<f32>> = vec![vec![]; if deep > 0. { SIDE } else { 0 }];
        for (i, gl) in self.g.iter().enumerate() {
            let fi = i as f64; let [x0, y0, x1, y1] = gl.r; let (mx, my) = ((x0 + x1) / 2., (y0 + y1) / 2.); let (at, of) = if sung { (gl.i as f64, gl.n as f64) } else { (fi, n) };
            let a0 = if sung { began(gl.w) } else { self.t0 } + stg * match order { "reverse" => of - 1. - at, "center" => (at - (of - 1.) / 2.).abs(), "random" => h(fi, 3.) * of, _ if ik == "scatter" => h(fi, 3.) * of, _ => at };
            if t < a0 { continue; }
            let word = (gl.wx[0] + gl.wx[1]) / 2.; let across = (mx - cx) / self.wide + 0.5; let who = Who { i: fi, tall: (gl.cy[1] - gl.cy[0]).abs(), from_word: mx - word, from_all: mx - cx, along: if sung { (mx - gl.wx[0]) / (gl.wx[1] - gl.wx[0]).max(1e-6) } else { across }, seed: self.seed, frame };
            let (ox, oy) = if whole { (cx, cy) } else if as_one(ik) { (word, (gl.cy[0] + gl.cy[1]) / 2.) } else { (mx, my) };
            let pose = |t: f64| { let mut o = arrive(ik, iv, (t - a0) / idu, idu, &who); leave(ok, ov, (t - (self.t1 - odu - ostg * (n - 1. - fi))) / odu, &who, &mut o); o }; let place = |o: &Pose| ((mx - ox) * o.sc + ox + o.x, (my - oy) * o.sc + oy + o.y);
            let mut o = pose(t); if o.al <= 0.003 { continue; }
            let now = place(&o); let was = if t - SHUTTER > a0 { let q = pose(t - SHUTTER); if q.al > 0.003 { place(&q) } else { now } } else { now }; let smear = [(o.smear[0] + (now.0 - was.0).abs()).min(0.5), (o.smear[1] + (now.1 - was.1).abs()).min(0.5)];
            if past < 1. && sung && gl.w + 1 < self.words.len() { o.al *= 1. - (1. - past) * soft((t - began(gl.w + 1)) / 0.3); }
            if sheen > 0. { let front = (t - self.t0 - idu * 0.8) / 0.9 * 1.6 - 0.3; o.hot += sheen * (-((across - front) / 0.13).powi(2)).exp(); }
            if jitter > 0. { o.y += (h(fi, 21.) - 0.5) * 0.16 * jitter * who.tall; o.rot += (h(fi, 22.) - 0.5) * 0.12 * jitter; }
            o.x += who.from_all * spread + travel * if gl.row % 2 == 0 { 1. } else { -1. };
            // a letter that comes up from behind its line is cut off along that line
            let u = gl.uv; let (mut yb, mut vb) = (y1, u[3]); if o.cover > 0. { let line = gl.cy[1] + 0.05 * who.tall; let line = line + (y1 - line).max(0.) * (1. - o.cover); let k = ((line - (y0 + o.y)) / (y1 - y0)).clamp(0., 1.); if k <= 0.01 { continue; } yb = y0 + (y1 - y0) * k; vb = u[1] + (u[3] - u[1]) * k as f32; }
            let (ux, uy) = ((u[2] - u[0]) as f64 / (x1 - x0), (u[3] - u[1]) as f64 / (y1 - y0)); let (rx_, ry_) = if o.cover > 0. { (0., 0.) } else { (o.blur + smear[0] / 2., o.blur + smear[1] / 2.) }; let (du, dv) = ((rx_ * ux) as f32, (ry_ * uy) as f32);      // room for the blur outside the letter's own box
            let corners = [(x0 - rx_, y0 - ry_, u[0] - du, u[1] - dv), (x1 + rx_, y0 - ry_, u[2] + du, u[1] - dv), (x1 + rx_, yb + ry_, u[2] + du, vb + dv), (x0 - rx_, yb + ry_, u[0] - du, vb + dv)]; let ((sn, c), (ts, tc), (us, uc)) = (o.rot.sin_cos(), o.tilt.sin_cos(), o.turn.sin_cos()); let ring = (0.0034 * uy * self.atlas.1 as f64 / 64.).clamp(0.02, 0.98) as f32;
            let face = self.accent.iter().find(|a| a.0 == gl.w).map(|a| a.1);
            let quad = |to: &mut Vec<f32>, dy: f64, dz: f64, own: Option<[f32; 3]>, faint: f64, ring: f32| {
                let mut v = [[0f32; 18]; 4];
                for (k, (px, py, tu, tv)) in corners.into_iter().enumerate() {
                    let (a, b) = ((px - mx) * o.sx, py - gl.cy[1]); let (b, z) = (b * tc, b * ts); let (a, z) = (a * uc + z * us, z * uc - a * us + dz); let b = b + gl.cy[1] - my;
                    let (a, b) = (a * c - b * sn + mx, a * sn + b * c + my); let (a, b) = ((a - ox) * o.sc + ox + o.x, (b - oy) * o.sc + oy + o.y + dy); let (a, b) = ((a - cx) * s0, (b - cy) * s0);
                    let (x, y, z) = (r[0][0] * a + r[0][1] * b + r[0][2] * z, r[1][0] * a + r[1][1] * b + r[1][2] * z, r[2][0] * a + r[2][1] * b + r[2][2] * z); let (x, y) = m3::at(cam, x + cx, y + cy); let ty = ((py - gl.cy[0]) / (gl.cy[1] - gl.cy[0]).max(1e-6)).clamp(0., 1.) as f32;
                    let mut col = own.or(face).unwrap_or([0, 1, 2].map(|j| self.top[j] * (1. - ty) + self.bot[j] * ty)); if own.is_none() { for q in &mut col { *q = *q * (1. + o.hot as f32 * 0.7) + o.hot as f32 * 0.10; } }
                    // the camera looks at the middle of the frame, so what is further away also moves towards it
                    v[k] = [(x / self.asp * 2.) as f32, (y * 2.) as f32, 0., (1. + z / 1.7).max(0.05) as f32, tu, tv, col[0], col[1], col[2], ring, (o.blur * ux) as f32, (smear[0] * ux) as f32, (smear[1] * uy) as f32, (o.al * mul * faint) as f32, u[0], u[1], u[2], vb];
                }
                for k in [0, 1, 2, 0, 2, 3] { to.extend_from_slice(&v[k]); }
            };
            for j in 1..=echo { for d in [-j, j] { quad(&mut out[0], d as f64 * gap * who.tall, 0., None, 0.55f64.powi(j), ring); } }
            for (j, l) in sides.iter_mut().enumerate() { let k = (SIDE - j) as f64 / SIDE as f64; let m = 1. + 0.9 * (1. - k as f32); quad(l, 0., deep * k, Some(side.map(|q| q * m)), 1., 1.); }
            quad(&mut out[2], 0., 0., None, 1., if gl.hollow { ring } else { 1. });
        }
        out[1] = sides.concat(); out.concat()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    const IN: [&str; 22] = ["blur", "focus", "letters", "lift", "rise", "pop", "slam", "swing", "turn", "dive", "emerge", "stretch", "sweep", "track", "flicker", "type", "whip", "drop", "scatter", "fade", "cut", "custom"];
    fn word(extra: V) -> Text {
        let g: Vec<V> = (0..4).map(|i| { let x = -0.4 + 0.2 * i as f64; json!({"r": [x, -0.1, x + 0.2, 0.1], "uv": [0.25 * i as f64, 0., 0.25 * (i + 1) as f64, 1.], "cy": [-0.07, 0.07], "w": i / 2}) }).collect();
        let mut s = json!({"start": 1., "end": 3., "drift": 0., "_layout": {"glyphs": g, "center": [0., 0.], "atlas": [64, 16]}}); for (k, v) in extra.as_object().unwrap() { s[k] = v.clone(); } Text::new(&s, 16. / 9., 0)
    }
    #[test]
    fn every_arrival_ends_at_rest() {
        for k in IN { let v = word(json!({"in": {"type": k, "dur": 0.3}, "out": "cut"})).verts(2.9, &m3::I); assert_eq!(v.len(), 4 * 108, "{k}"); for (q, x) in v.chunks(108).zip([-0.45, -0.225, 0., 0.225]) { assert!((q[0] - x).abs() < if k == "drop" { 0.02 } else { 1e-4 }, "{k}: {} {x}", q[0]); } for q in v.chunks(18) { assert!(q[13] > 0.999 && q[10] == 0. && q[11] < 0.01, "{k}"); } }
    }
    #[test]
    fn numbers_stay_sane_all_the_way() {
        for i in IN { for o in ["blur", "fade", "sink", "burn", "whip", "zoom", "scatter", "track", "flicker", "cut", "custom"] { let x = word(json!({"in": i, "out": o, "echo": 2, "solid": 0.05, "sheen": 0.5, "jitter": 1., "travel": 0.3, "pulse": [1.5, 2.], "tilt": [20., 30., 5.], "words": [1., 1.6], "past": 0.5})); for n in 0..80 { for q in x.verts(1. + n as f64 / 40., &m3::I) { assert!(q.is_finite(), "{i} {o}"); } } } }
    }
    #[test]
    fn a_word_waits_until_it_is_sung() {
        let x = word(json!({"in": "pop", "words": [1.2, 2.]})); assert!(x.verts(1.1, &m3::I).is_empty()); assert_eq!(x.verts(1.5, &m3::I).len(), 2 * 108); assert_eq!(x.verts(2.5, &m3::I).len(), 4 * 108);
    }
    #[test]
    fn lifted_letters_stay_above_their_line() {
        let x = word(json!({"in": {"type": "lift", "dur": 0.6, "stagger": 0.}})); let v = x.verts(1.05, &m3::I); assert!(!v.is_empty()); for q in v.chunks(18) { assert!(q[1] <= 2. * (0.07 + 0.05 * 0.14) + 1e-4); }
    }
    #[test]
    fn what_moves_is_blurred_the_way_it_moves() {
        let v = word(json!({"in": {"type": "whip", "dur": 0.4}})).verts(1.06, &m3::I); assert!(v[11] > 0.02 && v[12] < 1e-6, "{} {}", v[11], v[12]);
    }
    #[test]
    fn a_solid_letter_has_its_face_in_front() {
        let v = word(json!({"solid": 0.06, "in": "cut"})).verts(2., &m3::I); assert_eq!(v.len(), 4 * 108 * (1 + SIDE)); assert!(v[3] > 1.02 && (v[v.len() - 15] - 1.).abs() < 1e-6);
    }
}
