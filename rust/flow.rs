//! Dense optical flow by inverse search on overlapping patches, coarse to fine. Used to invent the frames between
//! two film frames when a shot is slowed down.
use rayon::prelude::*;

#[derive(Clone)]
pub struct Img { pub w: usize, pub h: usize, pub p: Vec<f32> }

impl Img {
    pub fn from_luma(src: &[u8], sw: usize, sh: usize, w: usize) -> Img {
        let h = (w * sh / sw).max(16); let mut p = vec![0f32; w * h];
        p.par_chunks_mut(w).enumerate().for_each(|(y, row)| {
            let (y0, y1) = (y * sh / h, ((y + 1) * sh / h).max(y * sh / h + 1).min(sh)); let sy = ((y1 - y0) / 3).max(1);
            for (x, o) in row.iter_mut().enumerate() {
                let (x0, x1) = (x * sw / w, ((x + 1) * sw / w).max(x * sw / w + 1).min(sw)); let (mut s, mut n) = (0u32, 0u32);
                for yy in (y0..y1).step_by(sy) { for v in &src[yy * sw + x0..yy * sw + x1] { s += *v as u32; n += 1; } }
                *o = s as f32 / n as f32;
            }
        });
        Img { w, h, p }
    }
    fn half(&self) -> Img {
        let (w, h) = (self.w / 2, self.h / 2); let mut p = vec![0.; w * h];
        for y in 0..h { for x in 0..w { let i = 2 * y * self.w + 2 * x; p[y * w + x] = (self.p[i] + self.p[i + 1] + self.p[i + self.w] + self.p[i + self.w + 1]) * 0.25; } }
        Img { w, h, p }
    }
    #[inline]
    fn get(&self, x: f32, y: f32) -> f32 {
        let x = x.clamp(0., (self.w - 2) as f32 + 0.999); let y = y.clamp(0., (self.h - 2) as f32 + 0.999); let (xi, yi) = (x as usize, y as usize); let (fx, fy) = (x - xi as f32, y - yi as f32); let i = yi * self.w + xi;
        let a = self.p[i] + (self.p[i + 1] - self.p[i]) * fx; let b = self.p[i + self.w] + (self.p[i + self.w + 1] - self.p[i + self.w]) * fx; a + (b - a) * fy
    }
}

const P: usize = 8;

fn level(a: &Img, b: &Img, init: Option<(&Vec<[f32; 2]>, usize, usize)>) -> Vec<[f32; 2]> {
    let (w, h) = (a.w, a.h); let st = 4; let nx = (w - P) / st + 1; let ny = (h - P) / st + 1;
    let start = |x: usize, y: usize| -> [f32; 2] { match init { Some((f, fw, fh)) => { let q = f[(y / 2).min(fh - 1) * fw + (x / 2).min(fw - 1)]; [q[0] * 2., q[1] * 2.] } None => [0., 0.] } };
    let patches: Vec<[f32; 2]> = (0..ny * nx).into_par_iter().map(|k| {
        let (px, py) = ((k % nx) * st, (k / nx) * st); let u0 = start(px + P / 2, py + P / 2); let mut u = u0;
        let mut g = [[0f32; 2]; P * P]; let mut t = [0f32; P * P]; let (mut hxx, mut hxy, mut hyy, mut m) = (0f32, 0f32, 0f32, 0f32);
        for j in 0..P { for i in 0..P {
            let (x, y) = (px + i, py + j); let v = |x: usize, y: usize| a.p[y.min(h - 1) * w + x.min(w - 1)];
            let gx = (v(x + 1, y) - v(x.saturating_sub(1), y)) * 0.5; let gy = (v(x, y + 1) - v(x, y.saturating_sub(1))) * 0.5; g[j * P + i] = [gx, gy]; t[j * P + i] = v(x, y); m += v(x, y); hxx += gx * gx; hxy += gx * gy; hyy += gy * gy;
        } }
        m /= (P * P) as f32; hxx += 40.; hyy += 40.; let det = hxx * hyy - hxy * hxy;
        let cost = |u: [f32; 2], r: &mut [f32; P * P]| -> f32 { let mut mb = 0.; for j in 0..P { for i in 0..P { let q = b.get((px + i) as f32 + u[0], (py + j) as f32 + u[1]); r[j * P + i] = q; mb += q; } } mb /= (P * P) as f32; let mut e = 0.; for i in 0..P * P { r[i] = (r[i] - mb) - (t[i] - m); e += r[i] * r[i]; } e };
        let mut r = [0f32; P * P]; let mut e = cost(u, &mut r); if init.is_some() { let mut r2 = [0f32; P * P]; let z = cost([0., 0.], &mut r2); if z < e * 0.8 { u = [0., 0.]; e = z; r = r2; } }
        for _ in 0..10 {
            let (mut bx, mut by) = (0., 0.); for i in 0..P * P { bx += g[i][0] * r[i]; by += g[i][1] * r[i]; }
            let d = [(hyy * bx - hxy * by) / det, (hxx * by - hxy * bx) / det]; let n = [u[0] - d[0], u[1] - d[1]]; let mut rn = [0f32; P * P]; let en = cost(n, &mut rn);
            if en >= e { break; } u = n; e = en; r = rn; if d[0] * d[0] + d[1] * d[1] < 4e-4 { break; }
        }
        let far = (u[0] - u0[0]).hypot(u[1] - u0[1]); if far > P as f32 * 1.5 { u0 } else { u }
    }).collect();
    let mut o = vec![[0f32; 2]; w * h];
    o.par_chunks_mut(w).enumerate().for_each(|(y, row)| {
        let j1 = (y / st).min(ny - 1); let j0 = (y.saturating_sub(P - 1) + st - 1) / st;
        for (x, q) in row.iter_mut().enumerate() {
            let i1 = (x / st).min(nx - 1); let i0 = (x.saturating_sub(P - 1) + st - 1) / st; let (mut s, mut sw) = ([0f32; 2], 0f32); let v = a.p[y * w + x];
            for j in j0.min(j1)..=j1 { for i in i0.min(i1)..=i1 { let u = patches[j * nx + i]; let e = (b.get(x as f32 + u[0], y as f32 + u[1]) - v).abs(); let k = 1. / e.max(1.); s[0] += u[0] * k; s[1] += u[1] * k; sw += k; } }
            *q = [s[0] / sw, s[1] / sw];
        }
    });
    o
}

fn smooth(f: &mut Vec<[f32; 2]>, w: usize, h: usize) {
    let k = [0.06f32, 0.24, 0.40, 0.24, 0.06]; let mut t = vec![[0f32; 2]; w * h];
    t.par_chunks_mut(w).enumerate().for_each(|(y, row)| for (x, o) in row.iter_mut().enumerate() { let mut s = [0f32; 2]; for (i, c) in k.iter().enumerate() { let q = f[y * w + (x + i).saturating_sub(2).min(w - 1)]; s[0] += q[0] * c; s[1] += q[1] * c; } *o = s; });
    f.par_chunks_mut(w).enumerate().for_each(|(y, row)| for (x, o) in row.iter_mut().enumerate() { let mut s = [0f32; 2]; for (i, c) in k.iter().enumerate() { let q = t[(y + i).saturating_sub(2).min(h - 1) * w + x]; s[0] += q[0] * c; s[1] += q[1] * c; } *o = s; });
}

/// Flow from a to b in fractions of the frame, at half the working size. Returns (width, height, xy pairs).
pub fn flow(a: &Img, b: &Img) -> (usize, usize, Vec<f32>) {
    let mut pa = vec![a.half()]; let mut pb = vec![b.half()];
    while pa.len() < 5 && pa.last().unwrap().w.min(pa.last().unwrap().h) >= 34 { let (x, y) = (pa.last().unwrap().half(), pb.last().unwrap().half()); pa.push(x); pb.push(y); }
    let mut f: Option<(Vec<[f32; 2]>, usize, usize)> = None;
    for l in (0..pa.len()).rev() { let r = level(&pa[l], &pb[l], f.as_ref().map(|(v, w, h)| (v, *w, *h))); let (w, h) = (pa[l].w, pa[l].h); let mut r = r; smooth(&mut r, w, h); f = Some((r, w, h)); }
    let (v, w, h) = f.unwrap(); (w, h, v.iter().flat_map(|q| [q[0] / w as f32, q[1] / h as f32]).collect())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn finds_a_shift() {
        let (w, h) = (480, 270); let f = |x: f32, y: f32| 128. + 50. * (x * 0.07).sin() * (y * 0.05).cos() + 40. * (x * 0.021 + y * 0.033).sin(); let mk = |dx: f32, dy: f32| Img { w, h, p: (0..w * h).map(|i| f((i % w) as f32 - dx, (i / w) as f32 - dy)).collect() };
        let (fw, fh, v) = flow(&mk(0., 0.), &mk(9., -5.)); let i = (fh / 2 * fw + fw / 2) * 2; let (dx, dy) = (v[i] * w as f32, v[i + 1] * h as f32); assert!((dx - 9.).abs() < 0.8 && (dy + 5.).abs() < 0.8, "{dx} {dy}");
    }
    /// `cargo test --release speed -- --nocapture --ignored`
    #[test]
    #[ignore]
    fn speed() {
        let (w, h) = (1920usize, 818usize); let mk = |d: f32| -> Vec<u8> { (0..w * h).map(|i| (128. + 60. * ((i % w) as f32 * 0.02 - d).sin() * ((i / w) as f32 * 0.03).cos()) as u8).collect() }; let (a, b) = (mk(0.), mk(0.15)); let t = std::time::Instant::now(); for _ in 0..20 { let x = Img::from_luma(&a, w, h, 480); std::hint::black_box(&x); } println!("luma {:.2} ms", t.elapsed().as_secs_f64() * 50.);
        let (x, y) = (Img::from_luma(&a, w, h, 480), Img::from_luma(&b, w, h, 480)); let t = std::time::Instant::now(); for _ in 0..20 { std::hint::black_box(flow(&x, &y)); } println!("flow, all cores {:.2} ms", t.elapsed().as_secs_f64() * 50.);
        let p = rayon::ThreadPoolBuilder::new().num_threads(1).build().unwrap(); let t = std::time::Instant::now(); p.install(|| for _ in 0..10 { std::hint::black_box(flow(&x, &y)); }); println!("flow, one core {:.2} ms", t.elapsed().as_secs_f64() * 100.);
    }
}
