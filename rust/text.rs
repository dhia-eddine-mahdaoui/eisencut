//! Animates laid-out letters. Layout and the glyph atlas come from Python; every frame's motion is computed here.
use crate::{m3::{self, M}, plan::*};
use serde_json::Value as V;
use std::f64::consts::PI;

struct Glyph { r: [f64; 4], uv: [f32; 4], cy: [f64; 2], w: usize }
pub struct Text { pub s: V, pub t0: f64, pub t1: f64, pub behind: bool, g: Vec<Glyph>, c: [f64; 2], u2: [f64; 2], pub atlas: (usize, usize), top: [f32; 3], bot: [f32; 3], accent: Vec<(usize, [f32; 3])>, words: Vec<f64>, pin: Vec<[f64; 5]>, seed: f64, asp: f64 }

fn eo(x: f64, p: i32) -> f64 { 1. - (1. - x.clamp(0., 1.)).powi(p) }
fn ei(x: f64, p: i32) -> f64 { x.clamp(0., 1.).powi(p) }
fn ease_(k: &str, x: f64) -> f64 { let x = x.clamp(0., 1.); match k { "back" => { let y = x - 1.; 1. + 2.7 * y * y * y + 1.7 * y * y } "bounce" => 1. - (-6. * x).exp() * (14. * x).cos() * (1. - x), "steps" => (x * 5.).floor() / 5. + if x >= 1. { 0. } else { 0. }, _ => ease(k, x) } }
fn h(i: f64, k: f64) -> f64 { ((i * 127.1 + k * 311.7).sin() * 43758.5453).rem_euclid(1.) }

impl Text {
    pub fn new(s: &V, asp: f64, seed: usize) -> Text {
        let a4 = |v: &V, k: &str| { let a = arr(v, k); [a[0], a[1], a[2], a[3]] }; let w = V::String("#ffffff".into()); let fill = s.get("fill").unwrap_or(&w); let (t, b_) = match fill { V::Array(a) if a[0].is_string() => (rgb(a.first(), [1.; 3]), rgb(a.last(), [1.; 3])), x => (rgb(Some(x), [1.; 3]), rgb(Some(x), [1.; 3])) };
        let l = &s["_layout"]; let at = xy(l, "atlas", [8., 8.]);
        Text { t0: f(s, "start", 0.), t1: f(s, "end", 0.), behind: st(s, "layer", "") == "behind", g: list(l, "glyphs").iter().map(|g| Glyph { r: a4(g, "r"), uv: a4(g, "uv").map(|v| v as f32), cy: xy(g, "cy", [0., 1.]), w: f(g, "w", 0.) as usize }).collect(), c: xy(l, "center", [0., 0.]), u2: xy(l, "u2", [1., 1.]), atlas: (at[0] as usize, at[1] as usize), top: t, bot: b_, accent: s.get("accent").and_then(V::as_object).map(|m| m.iter().filter_map(|(k, v)| Some((k.parse().ok()?, rgb(Some(v), [1.; 3])))).collect()).unwrap_or_default(), words: arr(s, "words"), pin: list(s, "pin").iter().filter_map(|k| { let a: Vec<f64> = k.as_array()?.iter().filter_map(V::as_f64).collect(); (a.len() == 5).then(|| [a[0], a[1], a[2], a[3], a[4]]) }).collect(), seed: seed as f64, asp, s: s.clone() }
    }
    /// Where the scene has gone since the text was laid out, for words that are fixed to it: [seconds after its start, x, y, scale, degrees].
    pub fn pinned(&self, t: f64) -> Option<M> {
        let (a, z) = (self.pin.first()?, self.pin.last()?); let x = (t - self.t0).clamp(a[0], z[0]); let i = self.pin.iter().rposition(|k| k[0] <= x).unwrap_or(0); let (p, q) = (&self.pin[i], &self.pin[(i + 1).min(self.pin.len() - 1)]); let u = if q[0] > p[0] { (x - p[0]) / (q[0] - p[0]) } else { 0. };
        let v = |j: usize| p[j] + (q[j] - p[j]) * u; Some(m3::chain(&[m3::t(v(1), v(2)), m3::r(v(4).to_radians()), m3::s(v(3).max(0.01))]))
    }
    pub fn verts(&self, t: f64, cam: &M) -> Vec<f32> {
        let s = &self.s; let n0 = V::Null; let pick = |k: &str| { let v = s.get(k).unwrap_or(&n0); (v.as_str().unwrap_or(st(v, "type", "blur")).to_string(), v) }; let ((ik, iv), (ok, ov)) = (pick("in"), pick("out")); let (ik, ok) = (ik.as_str(), ok.as_str()); let (idu, odu) = (f(iv, "dur", 0.35).max(1e-3), f(ov, "dur", 0.25).max(1e-3));
        let stg = f(iv, "stagger", if ["letters", "track", "type", "drop", "scatter"].contains(&ik) { 0.025 } else { 0. }); let order = st(iv, "order", "forward"); let n = self.g.len() as f64; let life = (t - self.t0) / (self.t1 - self.t0).max(0.001); let q = (t - (self.t1 - odu)) / odu;
        let s0 = 1. + f(s, "drift", 0.03) * (life - 0.5); let tl = arr(s, "tilt"); let g = |i: usize| tl.get(i).copied().unwrap_or(0.).to_radians(); let sw = f(s, "sway", 0.); let (rx, ry, rz) = (g(0) + sw * 0.10 * (t * 1.3).sin(), g(1) + sw * 0.16 * (t * 0.9 + 1.).sin(), g(2) + sw * 0.02 * (t * 1.1 + 2.).sin());
        let mm = |a: &M, b: &M| m3::mul(a, b); let r = mm(&mm(&m3::r(rz), &[[ry.cos(), 0., ry.sin()], [0., 1., 0.], [-ry.sin(), 0., ry.cos()]]), &[[1., 0., 0.], [0., rx.cos(), -rx.sin()], [0., rx.sin(), rx.cos()]]);
        let [cx, cy] = self.c; let mul = f(s, "opacity", 1.); let fr = (t * 24.).floor(); let mut out = Vec::with_capacity(self.g.len() * 108);
        for (i, gl) in self.g.iter().enumerate() {
            let fi = i as f64; let a0 = if self.words.is_empty() { self.t0 } else { self.words[gl.w.min(self.words.len() - 1)] } + stg * match order { "reverse" => n - 1. - fi, "center" => (fi - (n - 1.) / 2.).abs(), "random" => h(fi, 3.) * n, _ if ik == "scatter" => h(fi, 3.) * n, _ => fi }; let p = (t - a0) / idu; if p < 0. { continue; }
            let (mut dx, mut dy, mut rot, mut bl, mut smx, mut smy, mut sc, mut al, mut hot) = (0., 0., 0., 0., 0., 0., 1., 1f64, 0f64); let e = eo(p, 4); let p1 = p < 1.;
            match ik {
                "blur" | "letters" => { al = (p * 1.6).min(1.); bl = (1. - e) * 0.035; sc = 1. + (1. - e) * 0.10; dy = (1. - e) * if ik == "blur" { 0.012 } else { 0.03 }; }
                "rise" => { al = (p * 2.5).min(1.); dy = (1. - eo(p, 5)) * 0.11; if p1 { smy = (1. - p).powi(4) * 0.05; } }
                "slam" => { let e = eo(p, 6); al = (p * 5.).min(1.); sc = 1. + (1. - e) * 1.5 - if p1 { 0.05 * (p * PI).sin() } else { 0. }; bl = (1. - e) * 0.03; hot = (1. - p * 1.1).max(0.); }
                "track" => { al = (p * 1.5).min(1.); dx = (gl.r[0] - cx) * (1. - e) * 0.55; bl = (1. - e) * 0.018; }
                "flicker" => { al = if !p1 || h(fr, 7. + self.seed) > 0.45 { 1. } else { 0. }; if p1 { hot = 0.5; } }
                "type" => hot = (1. - p * 2.).max(0.) * 0.6,
                "whip" => { let d = f(iv, "dir", 1.); dx = d * (1. - eo(p, 5)) * 1.5; smx = (1.5 * 5. * (1. - p).max(0.).powi(4) / idu / 60. * 1.6).min(0.5); al = (p * 4.).min(1.); }
                "drop" => { let w = (-3.2 * p * idu).exp() * (9. * p * idu).cos(); dy = -0.35 * (1. - eo(p, 3)); rot = 0.25 * w * if h(fi, 0.) > 0.5 { 1. } else { -1. }; al = (p * 4.).min(1.); }
                "scatter" => { dx = (h(fi, 1.) - 0.5) * 0.5 * (1. - e); dy = (h(fi, 2.) - 0.5) * 0.5 * (1. - e); rot = (h(fi, 4.) - 0.5) * 2. * (1. - e); bl = (1. - e) * 0.03; al = (p * 2.).min(1.); }
                "fade" => al = p.min(1.),
                "custom" => { let k = 1. - ease_(st(iv, "ease", "expo"), p); let fr = iv.get("from").unwrap_or(&n0); dx = f(fr, "x", 0.) * k; dy = f(fr, "y", 0.) * k; sc = 1. + (f(fr, "scale", 1.) - 1.) * k; rot = f(fr, "rotate", 0.).to_radians() * k; bl = f(fr, "blur", 0.) * k; smx = f(fr, "smear_x", 0.) * k; smy = f(fr, "smear_y", 0.) * k; al = (f(fr, "alpha", 0.) + (1. - f(fr, "alpha", 0.)) * (p * 2.5).min(1.)).min(1.); hot = f(fr, "hot", 0.) * k; }
                _ => {}
            }
            if q > 0. && ok != "cut" {
                let k = ei(q, 2);
                match ok { "blur" | "fade" => { al *= 1. - q.min(1.); if ok == "blur" { bl += k * 0.03; } } "whip" => { dx += f(ov, "dir", 1.) * ei(q, 3) * 1.6; smx += 0.22 * q * q; } "zoom" => { sc *= (2. * ei(q, 3)).exp(); bl += k * 0.04; al *= 1. - ei(q, 4); } "scatter" => { dx += (h(fi, 1.) - 0.5) * 0.7 * k; dy += (h(fi, 2.) - 0.7) * 0.5 * k; rot += (h(fi, 4.) - 0.5) * 2. * k; al *= 1. - q; bl += k * 0.02; } "track" => { dx += (gl.r[0] - cx) * k * 0.5; al *= 1. - q; bl += k * 0.02; } "custom" => { let to = ov.get("to").unwrap_or(&n0); let k = ease_(st(ov, "ease", "in"), q); dx += f(to, "x", 0.) * k; dy += f(to, "y", 0.) * k; sc *= 1. + (f(to, "scale", 1.) - 1.) * k; rot += f(to, "rotate", 0.).to_radians() * k; bl += f(to, "blur", 0.) * k; smx += f(to, "smear_x", 0.) * k; smy += f(to, "smear_y", 0.) * k; al *= 1. - (1. - f(to, "alpha", 0.)) * q.min(1.); }
                    "flicker" => al *= (h(fr, 9. + self.seed) > 0.3 + 0.6 * q) as u8 as f64, _ => {} }
            }
            if al <= 0.003 { continue; }
            let [x0, y0, x1, y1] = gl.r; let (mx, my) = ((x0 + x1) / 2., (y0 + y1) / 2.); let whole = ["slam", "blur", "track"].contains(&ik) || ok == "zoom"; let (ox, oy) = if whole && self.words.is_empty() { (cx, cy) } else { (mx, my) }; let (sn, c) = rot.sin_cos(); let u = gl.uv; let mut v = [[0f32; 18]; 4];
            for (k, (px, py, tu, tv)) in [(x0, y0, u[0], u[1]), (x1, y0, u[2], u[1]), (x1, y1, u[2], u[3]), (x0, y1, u[0], u[3])].into_iter().enumerate() {
                let (a, b) = (px - mx, py - my); let (a, b) = (a * c - b * sn + mx, a * sn + b * c + my); let (a, b) = ((a - ox) * sc + ox + dx, (b - oy) * sc + oy + dy); let (a, b) = ((a - cx) * s0, (b - cy) * s0);
                let (x, y, z) = (r[0][0] * a + r[0][1] * b, r[1][0] * a + r[1][1] * b, r[2][0] * a + r[2][1] * b); let (x, y) = m3::at(cam, x + cx, y + cy); let ty = ((py - gl.cy[0]) / (gl.cy[1] - gl.cy[0]).max(1e-6)).clamp(0., 1.) as f32;
                let mut col = self.accent.iter().find(|a| a.0 == gl.w).map(|a| a.1).unwrap_or([0, 1, 2].map(|j| self.top[j] * (1. - ty) + self.bot[j] * ty)); for q in &mut col { *q = *q * (1. + hot as f32 * 0.7) + hot as f32 * 0.10; }
                v[k] = [(x / self.asp * 2.) as f32, (y * 2.) as f32, 0., (1. + z / 1.7) as f32, tu, tv, col[0], col[1], col[2], 1., (bl * self.u2[0]) as f32, (smx * self.u2[0]) as f32, (smy * self.u2[1]) as f32, (al * mul) as f32, u[0], u[1], u[2], u[3]];
            }
            for k in [0, 1, 2, 0, 2, 3] { out.extend_from_slice(&v[k]); }
        }
        out
    }
}
