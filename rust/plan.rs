//! Typed view of the resolved plan that the Python side hands over.
use crate::{m3::{self, M}, media::Src};
use serde_json::Value as V;
use std::collections::HashMap;

pub fn f(v: &V, k: &str, d: f64) -> f64 { v.get(k).and_then(|x| x.as_f64().or(x.as_bool().map(|b| b as u8 as f64))).unwrap_or(d) }
pub fn st<'a>(v: &'a V, k: &str, d: &'a str) -> &'a str { v.get(k).and_then(V::as_str).unwrap_or(d) }
pub fn b(v: &V, k: &str) -> bool { v.get(k).map(|x| x.as_bool().unwrap_or(x.as_f64().unwrap_or(0.) != 0.)).unwrap_or(false) }
pub fn arr(v: &V, k: &str) -> Vec<f64> { v.get(k).and_then(V::as_array).map(|a| a.iter().filter_map(V::as_f64).collect()).unwrap_or_default() }
pub fn xy(v: &V, k: &str, d: [f64; 2]) -> [f64; 2] { let a = arr(v, k); if a.len() > 1 { [a[0], a[1]] } else { d } }
pub fn list<'a>(v: &'a V, k: &str) -> &'a [V] { v.get(k).and_then(V::as_array).map(|a| a.as_slice()).unwrap_or(&[]) }
pub fn rgb(v: Option<&V>, d: [f32; 3]) -> [f32; 3] {
    match v {
        Some(V::String(s)) => { let s = s.trim_start_matches('#'); let s: String = if s.len() == 3 { s.chars().flat_map(|c| [c, c]).collect() } else { s.into() }; let p = |i: usize| s.get(i..i + 2).and_then(|x| u8::from_str_radix(x, 16).ok()).unwrap_or(255) as f32 / 255.; [p(0), p(2), p(4)] }
        Some(V::Array(a)) if a.len() > 2 => [a[0].as_f64().unwrap_or(1.) as f32, a[1].as_f64().unwrap_or(1.) as f32, a[2].as_f64().unwrap_or(1.) as f32],
        _ => d,
    }
}
pub fn lin(c: [f32; 3]) -> [f32; 3] { c.map(|v| v.powf(2.2)) }
pub fn ease(k: &str, x: f64) -> f64 { let x = x.clamp(0., 1.); match k { "linear" => x, "out" => 1. - (1. - x).powi(3), "in" => x.powi(3), "expo" => 1. - (1. - x).powi(5), _ => x * x * (3. - 2. * x) } }
pub fn nz(t: f64, k: f64) -> f64 { let i = t.floor(); let q = t - i; let q = q * q * (3. - 2. * q); let h = |n: f64| ((n * 127.1 + k * 311.7).sin() * 43758.5453).rem_euclid(1.) * 2. - 1.; h(i) * (1. - q) + h(i + 1.) * q }

pub const MOTION: [&str; 7] = ["whip", "push", "pull", "spin", "roll", "drop", "shake"];
pub fn blend(k: &str) -> Option<i32> { Some(match k { "dissolve" => 0, "luma" => 1, "ink" => 2, "portal" | "iris" => 3, "slices" => 4, "burn" => 5, "glitch" => 6, "wipe" => 7, _ => return None }) }
fn deflen(k: &str) -> f64 { match k { "whip" => 0.42, "push" | "pull" | "roll" | "iris" => 0.5, "spin" | "subject" => 0.55, "drop" | "wipe" => 0.45, "shake" | "flash" => 0.3, "dissolve" | "ink" | "burn" | "dip" => 0.8, "luma" | "defocus" => 0.7, "portal" => 0.6, "slices" => 0.75, "glitch" => 0.35, "cut" => 0., "negative" => 0.17, _ => 0.6 } }

pub struct Clip { pub c: V, pub look: V, pub t0: f64, pub t1: f64, pub d: f64, v: Vec<f64>, s: Vec<f64>, pub a0: f64, pub rev: bool, pub sa: f64, pub light: f64, pub src: Option<Src>, pub color: [f32; 3], pub cut: String, pub panes: Vec<Clip> }

impl Clip {
    pub fn new(c: &V, asp: f64) -> Clip {
        let (t0, t1) = (f(c, "start", 0.), f(c, "end", 0.)); let d = (t1 - t0).max(1e-3); const N: usize = 200;
        let sp: Vec<[f64; 2]> = match c.get("speed") { Some(V::Array(a)) => a.iter().filter_map(|p| Some([p.get(0)?.as_f64()?, p.get(1)?.as_f64()?])).collect(), Some(x) => { let q = x.as_f64().unwrap_or(1.); vec![[0., q], [1., q]] } None => vec![[0., 1.], [1., 1.]] };
        let interp = |u: f64| { if u <= sp[0][0] { return sp[0][1]; } for w in sp.windows(2) { if u <= w[1][0] { return w[0][1] + (w[1][1] - w[0][1]) * (u - w[0][0]) / (w[1][0] - w[0][0]).max(1e-9); } } sp[sp.len() - 1][1] };
        let mut v: Vec<f64> = (0..=N).map(|i| interp(i as f64 / N as f64)).collect();
        if sp.len() > 2 { let k: Vec<f64> = (0..15).map(|i| 0.5 - 0.5 * (std::f64::consts::TAU * i as f64 / 14.).cos()).collect(); let ks: f64 = k.iter().sum(); let o = v.clone(); for i in 0..=N { v[i] = (0..15).map(|j| o[(i + j).saturating_sub(7).min(N)] * k[j]).sum::<f64>() / ks; } }
        let mut s = vec![0.; N + 1]; for i in 1..=N { s[i] = s[i - 1] + (v[i] + v[i - 1]) / 2. * d / N as f64; }
        let src = c.get("_src").filter(|x| x.is_object()).map(|q| { let cr = arr(q, "crop"); Src { path: st(q, "path", "").into(), image: b(q, "image"), w: f(q, "w", 2.) as usize, h: f(q, "h", 2.) as usize, tw: f(q, "tw", f(q, "w", 2.)) as usize, th: f(q, "th", f(q, "h", 2.)) as usize, fps: f(q, "fps", 25.), n: f(q, "n", 1.) as i64, crop: if cr.len() == 4 { [cr[0], cr[1], cr[2], cr[3]] } else { [0.; 4] }, scale: b(q, "scale"), full: b(q, "full"), bt709: b(q, "bt709"), matte: q.get("matte").and_then(V::as_str).map(String::from), alpha: b(q, "alpha"), key: st(q, "key", "").into(), off: f(q, "off", 0.) as i64 } });
        let panes = list(c, "panes").iter().map(|p| { let r = arr(p, "rect"); let mut q = p.clone(); q["start"] = (t0 + f(p, "at", 0.)).into(); q["end"] = t1.into(); Clip::new(&q, asp * r[2] / r[3]) }).collect();
        Clip { look: c.get("_look").cloned().unwrap_or(V::Null), t0, t1, d, v, s, a0: f(c, "in", 0.), rev: b(c, "reverse"), sa: f(c, "_sa", asp), light: f(c, "_light", 0.4), src, color: rgb(c.get("color"), [0.; 3]), cut: c.get("cut").map(|q| st(q, "type", "cut")).unwrap_or("cut").into(), panes, c: c.clone() }
    }
    fn at(a: &[f64], u: f64) -> f64 { let n = a.len() - 1; let x = (u.clamp(0., 1.)) * n as f64; let i = (x as usize).min(n - 1); a[i] + (a[i + 1] - a[i]) * (x - i as f64) }
    pub fn src_t(&self, t: f64) -> f64 { let u = (t - self.t0) / self.d; let mut s = Self::at(&self.s, u) + u.min(0.) * self.d * self.v[0] + (u - 1.).max(0.) * self.d * self.v[self.v.len() - 1]; if self.rev { s = self.s[self.s.len() - 1] - s; } self.a0 + s }
    pub fn rate(&self, t: f64) -> f64 { Self::at(&self.v, (t - self.t0) / self.d) }
    pub fn fx(&self, t: f64) -> f64 { let s = self.src.as_ref().unwrap(); (self.src_t(t) * s.fps).clamp(0., (s.n as f64 - 1.001).max(0.)) }
}

/// Smooth curve through camera keys.
fn path(k: &[V], u: f64) -> [f64; 4] {
    let g = |i: usize| -> [f64; 5] { let a = k[i.min(k.len() - 1)].as_array().map(|a| a.iter().filter_map(V::as_f64).collect::<Vec<_>>()).unwrap_or_default(); let v = |j: usize, d: f64| a.get(j).copied().unwrap_or(d); [v(0, 0.), v(1, 0.), v(2, 0.), v(3, 1.), v(4, 0.)] };
    let n = k.len(); let mut i = 0; while i + 1 < n && g(i + 1)[0] <= u { i += 1; }
    let (p0, p1, p2, p3) = (g(i.saturating_sub(1)), g(i), g(i + 1), g(i + 2)); let x = ((u - p1[0]) / (p2[0] - p1[0]).max(1e-6)).clamp(0., 1.);
    let mut o = [0.; 4]; for j in 0..4 { let (a, b, c, d) = (p0[j + 1], p1[j + 1], p2[j + 1], p3[j + 1]); o[j] = 0.5 * (2. * b + (c - a) * x + (2. * a - 5. * b + 4. * c - d) * x * x + (3. * b - a - 3. * c + d) * x * x * x); } o
}

/// Which source frames show clip `(clip, pane)` at one moment.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Want { pub a: i64, pub b: i64, pub f: f64, pub flow: bool, pub matte: bool }

pub struct Win { pub a: f64, pub b: f64 }

pub struct Plan { pub w: usize, pub h: usize, pub asp: f64, pub fps: f64, pub fin: bool, pub clips: Vec<Clip>, pub hits: Vec<V>, pub dur: f64, pub shutter: f64, pub handheld: f64, pub matching: f64, pub bars: Vec<[f64; 2]>, pub flare: f64, pub custom: HashMap<String, V>, pub pictures: Vec<Clip>, pub groups: V }

impl Plan {
    pub fn new(p: &V) -> Plan {
        let (w, h) = (f(p, "w", 1920.) as usize, f(p, "h", 1080.) as usize); let asp = w as f64 / h as f64; let clips: Vec<Clip> = list(p, "clips").iter().map(|c| Clip::new(c, asp)).collect(); let fps = f(p, "fps", 30.);
        Plan { w, h, asp, fps, fin: b(p, "final"), dur: clips.iter().map(|c| c.t1).fold(0., f64::max), clips, hits: list(p, "hits").to_vec(), shutter: f(p, "shutter", 0.75) / fps, handheld: f(p, "handheld", 0.15), matching: f(p, "match", 0.5), bars: list(p, "bars").iter().filter_map(|q| Some([q.get(0)?.as_f64()?, q.get(1)?.as_f64()?])).collect(), flare: f(p, "flare", 0.), custom: p.get("transitions").and_then(V::as_object).map(|m| m.iter().map(|(k, v)| (k.clone(), v.clone())).collect()).unwrap_or_default(), pictures: list(p, "pictures").iter().map(|c| Clip::new(c, asp)).collect(), groups: p.get("groups").cloned().unwrap_or(V::Null) }
    }
    /// A clip, one of its panes, or, one past the last clip, a picture that floats over the edit.
    pub fn clip(&self, k: (usize, usize)) -> &Clip { if k.0 == self.clips.len() { return &self.pictures[k.1 - 1]; } let c = &self.clips[k.0]; if k.1 == 0 { c } else { &c.panes[k.1 - 1] } }
    pub fn at(&self, t: f64) -> Option<usize> { self.clips.iter().position(|c| c.t0 <= t && t < c.t1) }
    /// The transition being drawn at t, if it needs more than moving the camera.
    pub fn active(&self, t: f64) -> Option<(usize, Win)> {
        let i = self.at(t)?; let mut o = None;
        for j in [i, i + 1] { if j > 0 && j < self.clips.len() { let k = self.clips[j].cut.as_str(); let w = self.window(j); if w.a <= t && t < w.b && !MOTION.contains(&k) && k != "cut" { o = Some((j, w)); } } } o
    }
    /// Every picture that may be drawn at t.
    pub fn visible(&self, t: f64) -> Vec<(usize, usize)> {
        let mut v = vec![]; let mut l = match self.at(t) { Some(i) => vec![i], None => self.clips.iter().rposition(|c| c.t0 <= t).into_iter().collect() }; if let Some((j, _)) = self.active(t) { l = vec![j - 1, j]; }
        for i in l { let c = &self.clips[i]; if c.src.is_some() { v.push((i, 0)); } for (p, q) in c.panes.iter().enumerate() { if t > q.t0 && q.src.is_some() { v.push((i, p + 1)); } } }
        for (p, q) in self.pictures.iter().enumerate() { if q.t0 <= t && t < q.t1 && q.src.is_some() { v.push((self.clips.len(), p + 1)); } } v
    }
    pub fn want(&self, k: (usize, usize), t: f64, behind: &[(f64, f64)], force: bool) -> Option<Want> {
        let c = self.clip(k); let s = c.src.as_ref()?; let has = |n: &str| c.c.get(n).map(|v| !v.is_null() && v.as_f64() != Some(0.)).unwrap_or(false);
        let matte = if k.0 == self.clips.len() { s.matte.is_some() } else { k.1 == 0 && s.matte.is_some() && (force || has("subject") || has("depth") || behind.iter().any(|b| b.0 - 0.04 <= t && t < b.1 + 0.04) || c.cut == "subject" && t < self.window(k.0).b) };
        let one = |a: i64| Some(Want { a, b: a, f: 0., flow: false, matte }); if s.image { return one(0); }
        let x = c.fx(t); let v = c.rate(t).abs() * s.fps / self.fps; let a = x as i64; let q = x - a as f64;
        if v > 1.6 && self.fin { let b = (x + (v * 0.5).min(3.)) as i64; let b = b.min(s.n - 1); return if a == b { one(a) } else { Some(Want { a, b, f: 0.5, flow: false, matte }) }; }
        if b(&c.c, "hold") || q < 0.06 || v > 0.97 && (s.fps - self.fps).abs() < 2. { return one(a); }
        if q > 0.94 { return one(a + 1); } Some(Want { a, b: a + 1, f: q, flow: true, matte })
    }
    pub fn window(&self, i: usize) -> Win {
        let c = &self.clips[i]; let k = c.cut.as_str(); let n = V::Null; let q = c.c.get("cut").unwrap_or(&n); let cu = self.custom.get(k); let d = f(q, "dur", cu.map(|x| f(x, "dur", 0.6)).unwrap_or(deflen(k)));
        let (a, b) = if let Some(x) = cu { let z = f(x, "before", 0.5).clamp(0., 1.); (z, 1. - z) } else if MOTION.contains(&k) { (0.42, 0.58) } else { match k { "flash" | "slices" | "subject" | "negative" => (0., 1.), "dip" | "defocus" | "burn" | "glitch" => (0.5, 0.5), _ => (0.35, 0.65) } };
        let d = d.min(1.7 * (c.t1 - c.t0)); let mut pre = d * a; if i > 0 { pre = pre.min(0.8 * (c.t0 - self.clips[i - 1].t0)); } Win { a: c.t0 - pre, b: c.t0 + d * b }
    }
    pub fn world(&self, t: f64) -> M {
        let (mut z, mut dx, mut dy, mut ro) = (0., 0., 0., 0.);
        for h in &self.hits {
            let q = t - f(h, "t", 0.); if q < 0. { continue; } let (am, d) = (f(h, "amount", 1.), f(h, "dur", 0.35).max(1e-3));
            match st(h, "type", "") { "punch" if q < d * 2.5 => z += 0.09 * am * (-5. * q / d).exp(), "shake" if q < d => { let e = (1. - q / d).powi(2) * am; let k = f(h, "t", 0.) * 7.; dx += 0.028 * e * nz(q * 17., k); dy += 0.034 * e * nz(q * 19., k + 9.); ro += 0.018 * e * nz(q * 13., k + 5.); z += 0.03 * e; } _ => {} }
        }
        let hh = self.handheld; dx += 0.006 * hh * nz(t * 0.9, 1.); dy += 0.006 * hh * nz(t * 1.1, 2.); ro += 0.004 * hh * nz(t * 0.7, 3.); z += 0.01 * hh; m3::chain(&[m3::t(dx, dy), m3::r(ro), m3::s(z.exp())])
    }
    fn trans(&self, k: &str, x: f64, side: usize, cut: &V) -> M {
        let am = f(cut, "amount", 1.); let at = xy(cut, "at", [0.5, 0.5]); let (vx, vy) = match cut.get("dir") { Some(V::Array(a)) if a.len() > 1 => (a[0].as_f64().unwrap_or(-1.), a[1].as_f64().unwrap_or(0.)), Some(V::String(s)) => match s.as_str() { "right" => (1., 0.), "up" => (0., -1.), "down" => (0., 1.), _ => (-1., 0.) }, _ => (-1., 0.) };
        let q = x.powf(3.2); let sg = if side == 0 { 1. } else { -1. }; let asp = self.asp; let (ax, ay) = if side == 0 { ((at[0] - 0.5) * asp, at[1] - 0.5) } else { (0., 0.) };
        match k {
            "whip" => { let ex = if vx != 0. { asp } else { 1. } * 0.95 * am; m3::mul(&m3::t(sg * vx * ex * q, sg * vy * ex * q), &m3::s(1. + 0.06 * q)) }
            "push" | "pull" => { let z = if k == "push" { if side == 0 { 1.15 } else { 0.62 } } else { -if side == 0 { 0.62 } else { 1.15 } } * am * sg * q; m3::chain(&[m3::t(ax, ay), m3::s(z.exp()), m3::t(-ax, -ay)]) }
            "spin" => m3::mul(&m3::r(if vx <= 0. { 1. } else { -1. } * sg * q * 1.25 * am), &m3::s((0.55 * q).exp())),
            "roll" => m3::chain(&[m3::t(sg * vx * asp * 0.55 * q, sg * 0.32 * q), m3::r(-vx * sg * q * 0.6), m3::s(1. + 0.25 * q)]),
            "drop" => if side == 0 { m3::t(0., 0.9 * q) } else { let p = 1. - x; let b = (-5. * p).exp() * (9. * p).cos(); m3::mul(&m3::t(0., if p < 1. { -0.75 * b } else { 0. }), &m3::s(1.02 + 0.05 * b)) },
            "shake" => { let j = x * x * am; let s = side as f64; m3::chain(&[m3::t(0.07 * j * nz(x * 9., 3. + s), 0.07 * j * nz(x * 9., 8. + s)), m3::r(0.05 * j * nz(x * 7., 4.)), m3::s(1. + 0.16 * j)]) }
            _ => m3::I,
        }
    }
    /// Matrix from frame space to source uv for clip i at time t.
    pub fn view(&self, i: usize, t: f64, subject: bool) -> M {
        let c = &self.clips[i]; let q = &c.c; let u = (t - c.t0) / c.d; let nul = V::Null; let m = q.get("move").unwrap_or(&nul); let ty = m.as_str().unwrap_or(st(m, "type", "still")); let am = f(m, "amount", 0.10); let e = if (0. ..=1.).contains(&u) { ease(st(m, "ease", "linear"), u) } else { u };
        let fo = xy(q, "focus", [0.5, 0.5]); let mut z = f(q, "zoom", 1.); let (mut sx, mut sy) = (0., 0.); let mut r = f(q, "rotate", 0.).to_radians(); let asp = self.asp;
        match ty { "push" => z *= (am * e).exp(), "pull" => z *= (am * (1. - e)).exp(), "left" | "right" => { z *= 1. + am; sx = am * 0.5 * asp * (e - 0.5) * if ty == "right" { 1. } else { -1. }; } "up" | "down" => { z *= 1. + am; sy = am * 0.8 * (e - 0.5) * if ty == "down" { 1. } else { -1. }; } "tilt" => { z *= 1. + am; r += 4f64.to_radians() * (e - 0.5) * am * 10.; } _ => {} }
        let keys = list(m, "keys");                                 // a free camera path: [position 0-1, x, y, zoom, degrees]
        if !keys.is_empty() { let k = path(keys, u.clamp(0., 1.)); sx += k[0]; sy += k[1]; z *= k[2]; r += k[3].to_radians(); }
        let dp = f(q, "depth", 0.); if dp != 0. { z *= (dp * if subject { 0.16 } else { 0.03 } * e).exp(); sx += dp * if subject { 0.035 } else { -0.02 } * (e - 0.5) * if fo[0] <= 0.5 { 1. } else { -1. }; }
        let sc = if st(q, "fit", "cover") == "cover" { (asp / c.sa).max(1.) } else { (asp / c.sa).min(1.) }; let k = sc * z; let (hw, hh) = (0.5 * c.sa * k, 0.5 * k);
        let (lx, ly) = ((hw - asp / 2. - f64::abs(sx) - 0.004).max(0.), (hh - 0.5 - f64::abs(sy) - 0.004).max(0.)); let ox = (-(fo[0] - 0.5) * 2. * hw).clamp(-lx, lx) + sx; let oy = (-(fo[1] - 0.5) * 2. * hh).clamp(-ly, ly) + sy;
        let fm = m3::chain(&[m3::t(ox, oy), m3::r(r), m3::d(if b(q, "flip") { -k } else { k }, k)]); let mut w = self.world(t); let n = V::Null;
        for (j, side) in [(i, 1usize), (i + 1, 0)] {
            if j == 0 || j >= self.clips.len() { continue; }
            let d = &self.clips[j]; let cut = d.c.get("cut").unwrap_or(&n); let k = d.cut.as_str(); let wd = self.window(j); let tc = d.t0;
            if MOTION.contains(&k) { let x = if side == 1 && t < wd.b { 1. - (t - tc) / (wd.b - tc).max(1e-6) } else if side == 0 && t > wd.a { (t - wd.a) / (tc - wd.a).max(1e-6) } else { continue }; w = m3::mul(&self.trans(k, x.clamp(0., 1.12), side, cut), &w); }
            else if k == "portal" {
                let x = ((t - wd.a) / (wd.b - wd.a).max(1e-6)).clamp(0., 1.); let at = xy(cut, "at", [0.5, 0.5]); let (ax, ay) = ((at[0] - 0.5) * asp, at[1] - 0.5);
                if side == 0 && t > wd.a { w = m3::chain(&[m3::t(ax * (1. - x), ay * (1. - x)), m3::s((1.5 * x * x).exp()), m3::t(-ax, -ay), w]); } else if side == 1 && t < wd.b { w = m3::mul(&m3::s(1. + 0.55 * (1. - x).powi(2)), &w); }
            }
        }
        m3::chain(&[m3::t(0.5, 0.5), m3::d(1. / c.sa, 1.), m3::inv(&m3::mul(&w, &fm))])
    }
    pub fn pane_view(&self, c: &Clip, t: f64, r: [f64; 4]) -> M {
        let pa = self.asp * r[2] / r[3]; let u = (t - c.t0) / c.d; let n = V::Null; let m = c.c.get("move").unwrap_or(&n); let am = f(m, "amount", 0.08); let fo = xy(&c.c, "focus", [0.5, 0.5]);
        let k = (pa / c.sa).max(1.) * f(&c.c, "zoom", 1.) * (am * if st(m, "type", "push") == "push" { u } else { 1. - u }).exp(); let (hw, hh) = (0.5 * c.sa * k, 0.5 * k); let (lx, ly) = ((hw - pa / 2.).max(0.), (hh - 0.5).max(0.));
        let fm = m3::chain(&[m3::t((r[0] + r[2] / 2. - 0.5) * self.asp, r[1] + r[3] / 2. - 0.5), m3::s(r[3]), m3::t((-(fo[0] - 0.5) * 2. * hw).clamp(-lx, lx), (-(fo[1] - 0.5) * 2. * hh).clamp(-ly, ly)), m3::s(k)]);
        m3::chain(&[m3::t(0.5, 0.5), m3::d(1. / c.sa, 1.), m3::inv(&m3::mul(&self.world(t), &fm))])
    }
    pub fn bar(&self, t: f64, base: f64) -> f64 { let k = &self.bars; if k.is_empty() { return base; } for w in k.windows(2) { if w[0][0] <= t && t < w[1][0] { return w[0][1] + (w[1][1] - w[0][1]) * ease("inout", (t - w[0][0]) / (w[1][0] - w[0][0]).max(1e-6)); } } if t < k[0][0] { k[0][1] } else { k[k.len() - 1][1] } }
}
