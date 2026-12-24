//! Measures footage while it decodes: how much each frame differs from the last, how things move, and which frames to keep.
use crate::{flow::{sketch, Img}, media::quiet};
use std::{io::{BufReader, Read}, process::{Command, Stdio}};

pub struct Scan { pub n: usize, pub kept: Vec<u8>, pub diff: Vec<f32>, pub flow: Vec<f32>, pub ok: bool }

const SW: usize = 32;
const SH: usize = 18;

/// Average colours of a 32 x 18 grid.
fn small(f: &[u8], w: usize, h: usize) -> Vec<f32> {
    let mut o = vec![0f32; SW * SH * 3];
    for y in 0..SH { for x in 0..SW {
        let (y0, y1) = (y * h / SH, ((y + 1) * h / SH).max(y * h / SH + 1)); let (x0, x1) = (x * w / SW, ((x + 1) * w / SW).max(x * w / SW + 1)); let mut s = [0u32; 3];
        for yy in y0..y1 { for p in f[(yy * w + x0) * 3..(yy * w + x1) * 3].chunks_exact(3) { for c in 0..3 { s[c] += p[c] as u32; } } }
        for c in 0..3 { o[(y * SW + x) * 3 + c] = s[c] as f32 / ((y1 - y0) * (x1 - x0)) as f32; }
    } }
    o
}

/// Shares of 12 hues x 4 saturations x 4 brightnesses.
fn hist(f: &[u8]) -> [f32; 192] {
    let mut n = [0u32; 192];                                        // every second pixel is plenty
    for p in f.chunks_exact(3).step_by(2) {
        let (r, g, b) = (p[0] as i32, p[1] as i32, p[2] as i32); let v = r.max(g).max(b); let d = v - r.min(g).min(b); let s = if v == 0 { 0 } else { 255 * d / v };
        let hue = if d == 0 { 0. } else if v == r { 60. * (g - b) as f32 / d as f32 } else if v == g { 120. + 60. * (b - r) as f32 / d as f32 } else { 240. + 60. * (r - g) as f32 / d as f32 }; let hue = if hue < 0. { hue + 360. } else { hue };
        n[(hue / 30.).min(11.) as usize * 16 + (s >> 6) as usize * 4 + (v >> 6) as usize] += 1;
    }
    let t = (f.len() / 3).div_ceil(2) as f32; std::array::from_fn(|i| n[i] as f32 / t)
}

fn median(v: &mut [f32]) -> f32 { let m = v.len() / 2; *v.select_nth_unstable_by(m, |a, b| a.total_cmp(b)).1 }

/// Runs ffmpeg with `args`, which must write rgb24 frames of w x h to its output. `tick` hears about every 48 frames.
pub fn scan(ff: &str, args: &[String], w: usize, h: usize, fps: f32, keep: usize, mut tick: impl FnMut(usize)) -> Result<Scan, String> {
    let mut c = Command::new(ff); let mut ch = quiet(&mut c).args(args).stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn().map_err(|e| format!("could not start ffmpeg: {e}"))?;
    let size = w * h * 3; let mut pipe = BufReader::with_capacity(size * 8, ch.stdout.take().unwrap()); let mut f = vec![0u8; size]; let mut o = Scan { n: 0, kept: vec![], diff: vec![], flow: vec![], ok: false };
    let k = fps / 24.; let (cx, cy) = (w as f32 / 2., h as f32 / 2.); let rr = (0..w).map(|x| (x as f32 - cx).powi(2)).sum::<f32>() / w as f32 + (0..h).map(|y| (y as f32 - cy).powi(2)).sum::<f32>() / h as f32; let mut last: Option<(Img, Vec<f32>, [f32; 192])> = None;
    while pipe.read_exact(&mut f).is_ok() {
        let g = Img { w, h, p: f.chunks_exact(3).map(|p| 0.299 * p[0] as f32 + 0.587 * p[1] as f32 + 0.114 * p[2] as f32).collect() }; let (s, hi) = (small(&f, w, h), hist(&f));
        match &last {
            None => { o.diff.extend([0.; 2]); o.flow.extend([0.; 4]); }
            Some((pg, ps, ph)) => {
                o.diff.push(s.iter().zip(ps).map(|(a, b)| (a - b).abs()).sum::<f32>() / s.len() as f32); o.diff.push(hi.iter().zip(ph).map(|(a, b)| (a - b).abs()).sum::<f32>() * 0.5);
                let v = sketch(pg, &g); let n = v.len() as f32; let (mut dx, mut dy): (Vec<f32>, Vec<f32>) = v.iter().map(|q| (q[2], q[3])).unzip(); let (mut mag, mut zoom) = (0f32, 0f32);
                for [x, y, u, w] in &v { mag += (u * u + w * w).sqrt(); zoom += u * (x - cx) + w * (y - cy); }
                o.flow.extend([mag / n * k, median(&mut dx) * k, median(&mut dy) * k, zoom / n / rr / 2. * k]);
            }
        }
        if o.n % keep == 0 { o.kept.extend_from_slice(&f); }
        o.n += 1; last = Some((g, s, hi)); if o.n % 48 == 0 { tick(48); }
    }
    o.ok = ch.wait().map(|s| s.success()).unwrap_or(false); Ok(o)
}

/// Largest (or smallest) value within r rows above and below. van Herk's method: the cost does not depend on r. Whole rows at a time.
fn reach(p: &[u8], w: usize, h: usize, r: usize, max: bool) -> Vec<u8> {
    let k = 2 * r + 1; let m = h + 2 * r; let edge = vec![if max { 0 } else { 255u8 }; w]; let at = |i: usize| if i < r || i >= h + r { &edge[..] } else { &p[(i - r) * w..(i - r + 1) * w] };
    let join = |o: &mut [u8], a: &[u8], b: &[u8]| if max { for i in 0..w { o[i] = a[i].max(b[i]); } } else { for i in 0..w { o[i] = a[i].min(b[i]); } };
    let (mut a, mut b, mut o) = (vec![0u8; m * w], vec![0u8; m * w], vec![0u8; w * h]);
    for i in 0..m { let (x, y) = a.split_at_mut(i * w); if i % k == 0 { y[..w].copy_from_slice(at(i)); } else { join(&mut y[..w], &x[(i - 1) * w..], at(i)); } }
    for i in (0..m).rev() { let (x, y) = b.split_at_mut((i + 1) * w); if i % k == k - 1 || i == m - 1 { x[i * w..].copy_from_slice(at(i)); } else { join(&mut x[i * w..], &y[..w], at(i)); } }
    for i in 0..h { join(&mut o[i * w..(i + 1) * w], &b[i * w..(i + 1) * w], &a[(i + 2 * r) * w..(i + 2 * r + 1) * w]); }
    o
}

fn turn(p: &[u8], w: usize, h: usize) -> Vec<u8> {
    let mut o = vec![0u8; w * h]; for by in (0..h).step_by(16) { for bx in (0..w).step_by(16) { for y in by..(by + 16).min(h) { for x in bx..(bx + 16).min(w) { o[x * h + y] = p[y * w + x]; } } } } o
}

/// The picture without anything thinner than 2r + 1 pixels: erosion, then dilation, in both directions.
fn open(p: &[u8], w: usize, h: usize, r: usize) -> Vec<u8> {
    let t = turn(&reach(p, w, h, r, false), w, h); let t = reach(&reach(&t, h, w, r, false), h, w, r, true); reach(&turn(&t, h, w), w, h, r, true)
}

/// Boxes (x, y, w, h, area) of the connected blobs in a mask, 8 neighbours.
fn blobs(m: &[bool], w: usize, h: usize) -> Vec<[i32; 5]> {
    let mut id = vec![0u32; w * h]; let mut up = vec![0u32]; fn root(up: &mut [u32], mut i: u32) -> u32 { while up[i as usize] != i { up[i as usize] = up[up[i as usize] as usize]; i = up[i as usize]; } i }
    for y in 0..h { for x in 0..w {
        if !m[y * w + x] { continue; }
        let mut l = 0; let mut see = |j: usize, up: &mut Vec<u32>| { let q = id[j]; if q != 0 { let q = root(up, q); if l == 0 { l = q; } else if q != l { let (a, b) = (l.min(q), l.max(q)); up[b as usize] = a; l = a; } } };
        if x > 0 { see(y * w + x - 1, &mut up); } if y > 0 { if x > 0 { see((y - 1) * w + x - 1, &mut up); } see((y - 1) * w + x, &mut up); if x + 1 < w { see((y - 1) * w + x + 1, &mut up); } }
        if l == 0 { l = up.len() as u32; up.push(l); } id[y * w + x] = l;
    } }
    let mut b = vec![[i32::MAX, i32::MAX, -1, -1, 0]; up.len()];
    for y in 0..h { for x in 0..w { let l = id[y * w + x]; if l == 0 { continue; } let q = &mut b[root(&mut up, l) as usize]; let (x, y) = (x as i32, y as i32); q[0] = q[0].min(x); q[1] = q[1].min(y); q[2] = q[2].max(x); q[3] = q[3].max(y); q[4] += 1; } }
    b.into_iter().filter(|q| q[4] > 0).map(|q| [q[0], q[1], q[2] - q[0] + 1, q[3] - q[1] + 1, q[4]]).collect()
}

/// How many letters stand in the longest line of printed text: blobs that share a baseline, a height and a rhythm.
pub fn letters(gray: &[u8], w: usize, h: usize) -> usize {
    let mut best = 0;
    for flip in [false, true] {
        let g: Vec<u8> = gray.iter().map(|v| if flip { 255 - v } else { *v }).collect(); let plain = open(&g, w, h, 12); let m: Vec<bool> = g.iter().zip(&plain).map(|(a, b)| a.saturating_sub(*b) > 60).collect();
        let mut l: Vec<_> = blobs(&m, w, h).into_iter().filter(|q| q[3] >= 4 && q[3] <= 44 && q[2] <= 44 && q[4] >= 5 && q[2] as f32 <= q[3] as f32 * 2.2).collect();
        l.sort_by_key(|q| q[0]); if spaced(&l) { return 100; } if l.len() < 6 { continue; }
        let mut rows: std::collections::BTreeMap<i32, Vec<usize>> = Default::default(); for (i, q) in l.iter().enumerate() { rows.entry(q[1] + q[3]).or_default().push(i); }
        for y in rows.keys() {
            let mut r: Vec<usize> = (y - 1..=y + 1).filter_map(|k| rows.get(&k)).flatten().copied().collect(); if r.len() <= best { continue; } r.sort_unstable();
            let mut hs: Vec<f32> = r.iter().map(|i| l[*i][3] as f32).collect(); let hm = median(&mut hs); r.retain(|i| (l[*i][3] as f32 - hm).abs() <= (hm * 0.35).max(1.5)); let mut run = 1;
            for k in r.windows(2) { let gap = (l[k[1]][0] - l[k[0]][0] - l[k[0]][2]) as f32; run = if (-1. ..=2.2 * hm).contains(&gap) { run + 1 } else { 1 }; best = best.max(run); }
        }
    }
    best
}

/// A film title set wide apart, like "A R T E M I S": four or more shapes of one height, on one line, at an even pitch. Some letters may be missing while they fade in.
fn spaced(l: &[[i32; 5]]) -> bool {
    let c = |q: &[i32; 5]| q[0] as f32 + q[2] as f32 / 2.; let big: Vec<_> = l.iter().filter(|q| q[3] >= 8 && q[2] as f32 <= q[3] as f32 * 1.5).collect();
    big.iter().any(|a| {
        let r: Vec<_> = big.iter().filter(|q| (q[1] + q[3] - a[1] - a[3]).abs() <= 1 && (q[3] - a[3]).abs() <= (a[3] / 8).max(1)).collect(); if r.len() < 4 || r.len() > 14 { return false; }
        let gaps: Vec<f32> = r.windows(2).map(|k| c(k[1]) - c(k[0])).collect(); let p = gaps.iter().copied().fold(f32::MAX, f32::min); let h = a[3] as f32;
        let open = r.iter().filter(|q| (q[4] as f32) < 0.72 * (q[2] * q[3]) as f32).count();
        let clutter = l.iter().filter(|q| q[1] < a[1] + a[3] && q[1] + q[3] > a[1] && q[3] * 3 >= a[3]).count() - r.len(); if clutter > r.len() / 3 { return false; }          // a title stands on a clear line, grass and leaves do not
        p > 1.5 * h && p < 7. * h && open >= 3 && gaps.iter().all(|g| { let n = (g / p).round(); n <= 5. && (g / p - n).abs() < 0.3 })
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn reads_a_line_of_letters() {
        let (w, h) = (320, 100); let mut p = vec![20u8; w * h]; assert_eq!(letters(&p, w, h), 0);
        for i in 0..14 { for y in 40..54 { for x in 0..8 { p[y * w + 20 + i * 14 + x] = 240; } } }
        assert_eq!(letters(&p, w, h), 14);
    }
    #[test]
    fn reads_a_title_set_wide_apart() {
        let (w, h) = (480, 100); let bar = |p: &mut Vec<u8>, x0: usize, full: bool| for y in 40..52 { for x in 0..9 { if full || x < 2 || y < 42 || y > 49 { p[y * w + x0 + x] = 240; } } };
        let mut p = vec![12u8; w * h]; for i in 0..6 { if i != 3 { bar(&mut p, 40 + i * 36, false); } } assert_eq!(letters(&p, w, h), 100);
        let mut p = vec![12u8; w * h]; for i in 0..6 { bar(&mut p, 40 + i * 36, true); } assert!(letters(&p, w, h) < 10);          // lit windows, not letters
    }
    #[test]
    fn colours_are_counted_once() { let f = [255u8, 0, 0, 0, 255, 0, 0, 0, 0, 255, 255, 255]; assert!((hist(&f).iter().sum::<f32>() - 1.).abs() < 1e-6); }
}
