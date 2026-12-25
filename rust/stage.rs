//! Pictures that float over the edit: where each one is in space at a moment, alone or carried by its group.
use crate::{m3::{self, M}, plan::{arr, ease, f, list, nz, st, xy}};
use serde_json::Value as V;

const EYE: f64 = 1.5;                                               // how far the eye is from the screen, in screen heights
type R3 = [[f64; 3]; 3];

#[derive(Clone, Copy, Debug)]
pub struct Pose { pub at: [f64; 3], pub size: f64, pub r: R3, pub opacity: f64, pub blur: f64 }

fn turn(z: f64, yaw: f64, pitch: f64) -> R3 {
    let (sy, cy) = yaw.to_radians().sin_cos(); let (sx, cx) = pitch.to_radians().sin_cos();
    m3::chain(&[m3::r(z.to_radians()), [[cy, 0., sy], [0., 1., 0.], [-sy, 0., cy]], [[1., 0., 0.], [0., cx, -sx], [0., sx, cx]]])
}

/// One setting at t. It moves from the key before the one that mentions it, or from the start of the picture; a key that does not mention it holds it.
fn value(v: &V, k: &str, i: Option<usize>, d: f64, t: f64) -> f64 {
    let get = |q: &V| match i { None => q.get(k).and_then(V::as_f64), Some(i) => q.get(k).and_then(|a| a.get(i)).and_then(V::as_f64) }; let mut a = get(v).map(|b| (f(v, "start", 0.), b));
    for q in list(v, "keys") { let s = f(q, "t", 0.); let Some(x) = get(q) else { if s <= t { if let Some(p) = &mut a { p.0 = s; } else { a = Some((s, d)); } } else if let Some(p) = &mut a { if p.0 <= t { p.0 = s; } } continue }; if s <= t { a = Some((s, x)); continue; } return match a.or(Some((f(v, "start", 0.), d))) { Some((s0, x0)) if s0 < s => x0 + (x - x0) * ease(st(q, "ease", "inout"), (t - s0) / (s - s0)), Some((_, x0)) if t < s => x0, _ => x }; }
    a.map(|a| a.1).unwrap_or(d)
}

/// How far along an entrance or exit is: 1 is in place.
fn arrival(v: &V, side: &str, t: f64) -> Option<(String, f64)> {
    let q = v.get(side)?; let k = q.as_str().unwrap_or(st(q, "type", "cut")); if k == "cut" { return None; } let d = f(q, "dur", if side == "enter" { 0.5 } else { 0.35 }).max(1e-3); let x = if side == "enter" { (t - f(v, "start", 0.)) / d } else { (f(v, "end", 0.) - t) / d };
    (x < 1.).then(|| (k.to_string(), x.clamp(0., 1.)))
}

/// `scale` is 1 for a group and the height on screen for a picture.
pub fn pose(v: &V, t: f64, asp: f64, scale: f64, seed: f64) -> Pose {
    let g = |k: &str, d: f64| value(v, k, None, d, t); let p = [value(v, "pos", Some(0), 0.5, t), value(v, "pos", Some(1), 0.5, t)]; let (mut x, mut y, mut z) = ((p[0] - 0.5) * asp, p[1] - 0.5, g("z", 0.)); let mut size = g("size", scale); let (mut ro, mut yaw, mut pit) = (g("rotate", 0.), value(v, "turn", Some(0), 0., t), value(v, "turn", Some(1), 0., t)); let mut op = g("opacity", 1.); let mut bl = g("blur", 0.);
    let fl = f(v, "float", 0.); if fl > 0. { y += 0.02 * fl * nz(t * 0.55, seed); x += 0.012 * fl * nz(t * 0.4, seed + 3.); ro += 2.2 * fl * nz(t * 0.45, seed + 5.); yaw += 9. * fl * nz(t * 0.5, seed + 7.); pit += 5. * fl * nz(t * 0.42, seed + 9.); }
    for side in ["enter", "leave"] { if let Some((k, x0)) = arrival(v, side, t) {
        let e = 1. - (1. - x0).powi(4); let q = 1. - e; let soft = (x0 * 2.).min(1.);
        match k.as_str() { "fade" => op *= x0, "pop" => { let b = 1. + 2.7 * (x0 - 1.).powi(3) + 1.7 * (x0 - 1.).powi(2); size *= b.max(0.001); op *= (x0 * 5.).min(1.); } "rise" => { y += 0.16 * q; op *= soft; } "fall" => { y -= 0.16 * q; op *= soft; } "left" => x -= (asp + size) * q, "right" => x += (asp + size) * q, "up" => y += (1. + size) * q, "down" => y -= (1. + size) * q, "spin" => { ro -= 200. * q; size *= e.max(0.001); } "flip" => { yaw += 100. * q; op *= (x0 * 4.).min(1.); } "zoom" => { z -= 1.1 * q; op *= soft; } "far" => { z += 7. * q; op *= soft; } "blur" => { bl += 0.07 * q; op *= soft; } _ => {} }
    } }
    Pose { at: [x, y, z], size, r: turn(ro, yaw, pit), opacity: op.clamp(0., 1.), blur: bl.max(0.) }
}

/// The picture as its group carries it.
pub fn carried(p: Pose, g: Pose) -> Pose {
    let c = p.at.map(|v| v * g.size); let r = |i: usize| g.r[i][0] * c[0] + g.r[i][1] * c[1] + g.r[i][2] * c[2] + g.at[i];
    Pose { at: [r(0), r(1), r(2)], size: p.size * g.size, r: m3::mul(&g.r, &p.r), opacity: p.opacity * g.opacity, blur: p.blur + g.blur }
}

/// Picture plane (screen heights from its middle) to screen (heights from the middle of the screen).
pub fn onto(p: &Pose) -> M { let (r, c) = (&p.r, &p.at); [[EYE * r[0][0], EYE * r[0][1], EYE * c[0]], [EYE * r[1][0], EYE * r[1][1], EYE * c[1]], [r[2][0], r[2][1], EYE + c[2]]] }
pub fn at(m: &M, x: f64, y: f64) -> Option<(f64, f64)> { let w = m[2][0] * x + m[2][1] * y + m[2][2]; (w > 0.03).then(|| ((m[0][0] * x + m[0][1] * y + m[0][2]) / w, (m[1][0] * x + m[1][1] * y + m[1][2]) / w)) }

/// Largest height a picture ever has on screen, to load it sharp enough.
pub fn largest(v: &V, g: &V) -> f64 {
    let top = |v: &V, k: &str, d: f64| list(v, "keys").iter().filter_map(|q| q.get(k).and_then(V::as_f64)).chain([f(v, k, d)]).fold(0., f64::max); let near = |v: &V| list(v, "keys").iter().filter_map(|q| q.get("z").and_then(V::as_f64)).chain([f(v, "z", 0.)]).fold(f64::MAX, f64::min);
    top(v, "size", 0.4) * top(g, "size", 1.) * EYE / (EYE + near(v).min(9.) * top(g, "size", 1.) + near(g).min(9.)).max(0.25)
}
/// The part of the source that is shown: [left, top, right, bottom].
pub fn part(v: &V) -> [f64; 4] { let c = arr(v, "crop"); if c.len() == 4 { [c[0], c[1], c[0] + c[2], c[1] + c[3]] } else { [0., 0., 1., 1.] } }
pub fn shadow(v: &V) -> [f64; 4] { let q = v.get("shadow"); match q { Some(V::Object(_)) => { let q = q.unwrap(); let o = xy(q, "offset", [0.01, 0.02]); [o[0], o[1], f(q, "blur", 0.04), f(q, "opacity", 0.6)] } Some(x) if x.as_f64().unwrap_or(0.) > 0. => [0.012, 0.024, 0.05, x.as_f64().unwrap()], _ => [0.; 4] } }

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    #[test]
    fn a_key_that_does_not_mention_a_setting_holds_it() { let v = json!({"start": 0., "end": 9., "size": 0.4, "pos": [0.5, 0.5], "keys": [{"t": 3., "size": 0.4}, {"t": 5., "pos": [0.9, 0.5], "ease": "linear"}]}); assert!(pose(&v, 2.9, 1., 0.4, 0.).at[0].abs() < 1e-9); assert!((pose(&v, 4., 1., 0.4, 0.).at[0] - 0.2).abs() < 1e-9); }
    #[test]
    fn keys_lead_from_the_plain_value_and_hold() {
        let v = json!({"start": 1., "end": 9., "size": 0.4, "pos": [0.5, 0.5], "keys": [{"t": 3., "size": 0.8, "ease": "linear"}, {"t": 5., "pos": [0.9, 0.5]}]});
        assert!((pose(&v, 2., 1.78, 0.4, 0.).size - 0.6).abs() < 1e-9); assert!((pose(&v, 8., 1.78, 0.4, 0.).size - 0.8).abs() < 1e-9); assert!((pose(&v, 8., 1.78, 0.4, 0.).at[0] - 0.4 * 1.78).abs() < 1e-9); assert!(pose(&v, 1., 1.78, 0.4, 0.).at[0].abs() < 1e-9);
    }
    #[test]
    fn a_flat_picture_lies_where_it_was_put_and_a_far_one_is_smaller() {
        let v = json!({"start": 0., "end": 2., "size": 0.5, "pos": [0.75, 0.25]}); let p = pose(&v, 1., 1.6, 0.5, 0.); let q = at(&onto(&p), 0., 0.25).unwrap(); assert!((q.0 - 0.4).abs() < 1e-9 && q.1.abs() < 1e-9);
        let mut w = v.clone(); w["z"] = json!(1.5); let b = at(&onto(&pose(&w, 1., 1.6, 0.5, 0.)), 0., 0.25).unwrap(); assert!((b.0 - 0.2).abs() < 1e-9);
    }
    #[test]
    fn a_group_carries_its_pictures() {
        let p = pose(&json!({"pos": [0.75, 0.5], "size": 0.2}), 0., 2., 0.2, 0.); let g = pose(&json!({"size": 2., "rotate": 90.}), 0., 2., 1., 0.); let c = carried(p, g); assert!(c.at[0].abs() < 1e-9 && (c.at[1] - 1.).abs() < 1e-9 && (c.size - 0.4).abs() < 1e-9);
    }
    #[test]
    fn entrances_end_in_place() { let v = json!({"start": 0., "end": 5., "enter": "left", "leave": {"type": "fade", "dur": 1.}}); assert!(pose(&v, 0., 1.78, 0.4, 0.).at[0] < -1.7); assert!(pose(&v, 1., 1.78, 0.4, 0.).at[0].abs() < 1e-9); assert!((pose(&v, 4.5, 1.78, 0.4, 0.).opacity - 0.5).abs() < 1e-9); }
}
