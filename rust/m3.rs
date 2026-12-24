//! 3x3 matrices for moving pictures around, row-major.
pub type M = [[f64; 3]; 3];
pub const I: M = [[1., 0., 0.], [0., 1., 0.], [0., 0., 1.]];
pub fn t(x: f64, y: f64) -> M { [[1., 0., x], [0., 1., y], [0., 0., 1.]] }
pub fn s(k: f64) -> M { [[k, 0., 0.], [0., k, 0.], [0., 0., 1.]] }
pub fn d(x: f64, y: f64) -> M { [[x, 0., 0.], [0., y, 0.], [0., 0., 1.]] }
pub fn r(a: f64) -> M { let (s, c) = a.sin_cos(); [[c, -s, 0.], [s, c, 0.], [0., 0., 1.]] }
pub fn mul(a: &M, b: &M) -> M {
    let mut o = [[0.; 3]; 3];
    for i in 0..3 { for j in 0..3 { o[i][j] = a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j]; } }
    o
}
pub fn chain(l: &[M]) -> M { l.iter().fold(I, |a, b| mul(&a, b)) }
pub fn inv(m: &M) -> M {
    let c = |a: usize, b: usize, e: usize, f: usize| m[a][b] * m[e][f] - m[a][f] * m[e][b];
    let det = m[0][0] * c(1, 1, 2, 2) - m[0][1] * c(1, 0, 2, 2) + m[0][2] * c(1, 0, 2, 1);
    let k = 1. / if det.abs() < 1e-12 { 1e-12 } else { det };
    [[c(1, 1, 2, 2) * k, -c(0, 1, 2, 2) * k, c(0, 1, 1, 2) * k], [-c(1, 0, 2, 2) * k, c(0, 0, 2, 2) * k, -c(0, 0, 1, 2) * k], [c(1, 0, 2, 1) * k, -c(0, 0, 2, 1) * k, c(0, 0, 1, 1) * k]]
}
pub fn at(m: &M, x: f64, y: f64) -> (f64, f64) { (m[0][0] * x + m[0][1] * y + m[0][2], m[1][0] * x + m[1][1] * y + m[1][2]) }
/// Column-major for GLSL.
pub fn gl(m: &M) -> [f32; 9] { let mut o = [0.; 9]; for i in 0..3 { for j in 0..3 { o[j * 3 + i] = m[i][j] as f32; } } o }

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn inverse_undoes() {
        let m = chain(&[t(0.3, -0.2), r(0.7), s(1.8), d(1.2, 0.7)]); let e = mul(&m, &inv(&m));
        for i in 0..3 { for j in 0..3 { assert!((e[i][j] - I[i][j]).abs() < 1e-9); } }
    }
}
