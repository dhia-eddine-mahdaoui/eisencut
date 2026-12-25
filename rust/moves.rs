//! How the camera carries one shot into the next.
//!
//! Both halves of a move are one curve: the leaving shot speeds up into the cut, the arriving shot takes over at
//! exactly that speed and uses most of the time to settle, with a small overshoot. The cut sits where the picture is
//! fastest, which is why it is not seen.
use crate::{m3::{self, M}, plan::{f, st, xy}};
use serde_json::Value as V;

/// Share of a camera move that lies before the cut. Mirrored in engine.py.
pub const BEFORE: f64 = 0.32;
const RUN: f64 = 3.;                                                // how sharply the leaving shot speeds up
const DAMP: f64 = 5.6;                                              // how quickly the arriving one settles
const SWING: f64 = 3.1;                                             // and how far it swings past its place

/// How far the picture is from rest, 0..1 before the cut (x: 0..1) and 1..0 after it (x: 1..0).
/// `pre` and `post` are the lengths of the two halves; their speeds are equal at the cut.
pub fn away(x: f64, side: usize, pre: f64, post: f64) -> f64 {
    if side == 0 { return x.powf(RUN); }
    let u = (1. - x).clamp(0., 1.); (RUN * post / (DAMP * pre.max(1e-3))).min(1.25) * (-DAMP * u).exp() * (SWING * u).cos() * (1. - u.powi(4))
}

/// Direction of a cut as a vector; to the left when nothing is said.
fn dir(cut: &V) -> (f64, f64) {
    match cut.get("dir") { Some(V::Array(a)) if a.len() > 1 => (a[0].as_f64().unwrap_or(-1.), a[1].as_f64().unwrap_or(0.)), _ => match st(cut, "dir", "left") { "right" => (1., 0.), "up" => (0., -1.), "down" => (0., 1.), _ => (-1., 0.) } }
}

/// The camera of a movement cut. `x` runs 0..1 towards the cut on the leaving side (0) and 1..0 after it on the arriving side (1).
pub fn camera(k: &str, x: f64, side: usize, cut: &V, asp: f64, pre: f64, post: f64) -> M {
    let am = f(cut, "amount", 1.); let (vx, vy) = dir(cut); let q = away(x, side, pre, post); let sg = if side == 0 { 1. } else { -1. };
    // both shots move round what is looked at: `at` in the leaving one, `to` in the arriving one
    let c = if side == 0 { xy(cut, "at", [0.5, 0.5]) } else { xy(cut, "to", [0.5, 0.5]) }; let (ax, ay) = ((c[0] - 0.5) * asp, c[1] - 0.5); let round = |m: M| m3::chain(&[m3::t(ax, ay), m, m3::t(-ax, -ay)]);
    match k {
        "whip" => { let l = if vx != 0. { asp } else { 1. } * 0.95 * am; m3::chain(&[m3::t(sg * vx * l * q, sg * vy * l * q), m3::r(-0.035 * (vx + vy) * sg * q), m3::s(1. + 0.07 * q.abs())]) }
        "push" => round(m3::s((if side == 0 { 1.15 } else { 0.8 } * am * sg * q).exp())),
        "pull" => round(m3::s((if side == 0 { 0.8 } else { 1.15 } * -am * sg * q).exp())),
        "spin" => m3::mul(&m3::r(if vx <= 0. { 1. } else { -1. } * sg * q * 1.25 * am), &m3::s((0.55 * q).exp())),
        "roll" => m3::chain(&[m3::t(sg * vx * asp * 0.5 * q, sg * 0.3 * q), m3::r(-vx * sg * q * 0.62), m3::s(1. + 0.3 * q.abs())]),
        "drop" => m3::mul(&m3::t(0., sg * 0.9 * q), &m3::s(1. + 0.05 * q.abs())),
        "shake" => { let j = x * x * am; let s = side as f64; let n = crate::plan::nz; m3::chain(&[m3::t(0.07 * j * n(x * 9., 3. + s), 0.07 * j * n(x * 9., 8. + s)), m3::r(0.05 * j * n(x * 7., 4.)), m3::s(1. + 0.16 * j)]) }
        _ => m3::I,
    }
}

/// Where a cut is aimed at time t, and how large the thing is (a share of the height): [x, y, r].
/// `path` holds [seconds, x, y, r] measured on the pictures, because what is aimed at keeps moving.
pub fn aim(cut: &V, t: f64, tc: f64) -> [f64; 3] {
    let at = xy(cut, "at", [0.5, 0.5]); let p: Vec<[f64; 4]> = crate::plan::list(cut, "path").iter().filter_map(|q| Some([q.get(0)?.as_f64()?, q.get(1)?.as_f64()?, q.get(2)?.as_f64()?, q.get(3)?.as_f64()?])).collect();
    let Some(first) = p.first() else { return [at[0], at[1], f(cut, "r", 0.05)] }; let u = t - tc; if u <= first[0] { return [first[1], first[2], first[3]]; }
    for w in p.windows(2) { if u <= w[1][0] { let k = (u - w[0][0]) / (w[1][0] - w[0][0]).max(1e-6); return [1, 2, 3].map(|i| w[0][i] + (w[1][i] - w[0][i]) * k); } } let l = p[p.len() - 1]; [l[1], l[2], l[3]]
}

/// Camera moves with depth: what the figure and the world behind it do differently. Returns (zoom, x, y, turn) for one layer.
/// `near` is the figure. `e` runs 0..1 over the shot.
pub fn deep(kind: &str, am: f64, e: f64, near: bool, side: f64) -> Option<[f64; 4]> {
    let h = e - 0.5;
    Some(match kind {
        // the figure keeps its size while the world falls away behind it
        "dolly" => if near { [1.02 + 0.10 * am * e, 0., 0., 0.] } else { [(1.9 * am * (1. - e)).exp() * 1.03, 0., 0., 0.] },
        // the camera walks round the figure
        "orbit" => { let s = side * h * am; if near { [1.05 + 0.25 * am * (1. - 4. * h * h), 0.35 * s, 0., 0.05 * s] } else { [1.06 + 1.1 * am, -0.95 * s, 0., -0.05 * s] } }
        // it flies in: near things grow much faster than far ones
        "layers" => if near { [(1.9 * am * e).exp(), 0., 0.12 * am * e, 0.] } else { [(0.45 * am * e).exp() * 1.02, 0., 0., 0.] },
        _ => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn speed_is_the_same_on_both_sides_of_the_cut() {
        for (pre, post) in [(0.16, 0.34), (0.2, 0.3), (0.1, 0.13)] { let h = 1e-4; let a = (away(1., 0, pre, post) - away(1. - h / pre, 0, pre, post)) / h; let b = (away(1., 1, pre, post) - away(1. - h / post, 1, pre, post)) / h; assert!((a - b).abs() / a < 0.02, "{a} {b}"); }
    }
    #[test]
    fn a_move_ends_at_rest() { assert!(away(0., 0, 0.2, 0.3).abs() < 1e-9 && away(0., 1, 0.2, 0.3).abs() < 1e-9); }
    #[test]
    fn aim_follows_the_path() { let c: V = serde_json::json!({"path": [[-0.2, 0.4, 0.4, 0.02], [0., 0.6, 0.5, 0.04]]}); let a = aim(&c, 0.9, 1.); assert!((a[0] - 0.5).abs() < 1e-9 && (a[2] - 0.03).abs() < 1e-9); assert!((aim(&c, 5., 1.)[0] - 0.6).abs() < 1e-9); }
}
