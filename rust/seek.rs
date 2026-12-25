//! Finds pictures again: how many small features of each asked picture appear in each stored one.
use rayon::prelude::*;

const NEAR: u32 = 46;                                               // of 256 bits; unrelated features differ in about 128

fn words(b: &[u8]) -> Vec<[u64; 4]> { b.chunks_exact(32).map(|d| std::array::from_fn(|i| u64::from_le_bytes(d[i * 8..i * 8 + 8].try_into().unwrap()))).collect() }

#[inline(always)]
fn count(q: &[[u64; 4]], d: &[[u64; 4]]) -> u16 {
    let mut n = 0;
    for a in q {
        for b in d {                                                // a quarter of the bits is enough to refuse almost all
            let k = (a[0] ^ b[0]).count_ones();
            if k <= 20 && k + (a[1] ^ b[1]).count_ones() + (a[2] ^ b[2]).count_ones() + (a[3] ^ b[3]).count_ones() <= NEAR { n += 1; break; }
        }
    }
    n
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "popcnt")]
unsafe fn count_fast(q: &[[u64; 4]], d: &[[u64; 4]]) -> u16 { count(q, d) }

/// Features are 32 bytes each; `qe` and `de` say where each picture's features end. Returns one row per asked picture.
pub fn find(q: &[u8], qe: &[u32], d: &[u8], de: &[u32]) -> Vec<u16> {
    let (q, d) = (words(q), words(d)); let part = |e: &[u32], i: usize, n: usize| (if i == 0 { 0 } else { e[i - 1] as usize }.min(n), (e[i] as usize).min(n));
    #[cfg(target_arch = "x86_64")]
    let fast = std::arch::is_x86_feature_detected!("popcnt");
    let mut out = vec![0u16; qe.len() * de.len()]; if de.is_empty() { return out; }
    out.par_chunks_mut(de.len()).enumerate().for_each(|(i, row)| { let (a, b) = part(qe, i, q.len()); for (j, r) in row.iter_mut().enumerate() {
        let (x, y) = part(de, j, d.len());
        #[cfg(target_arch = "x86_64")]
        if fast { *r = unsafe { count_fast(&q[a..b], &d[x..y]) }; continue; }
        *r = count(&q[a..b], &d[x..y]);
    } });
    out
}

#[cfg(test)]
mod tests {
    #[test]
    fn finds_the_picture_it_came_from() {
        let mut s = 7u64; let mut d: Vec<u8> = (0..3 * 40 * 32).map(|_| { s ^= s << 13; s ^= s >> 7; s ^= s << 17; s as u8 }).collect(); let mut q = d[40 * 32..80 * 32].to_vec(); for b in q.iter_mut().step_by(5) { *b ^= 4; }
        assert_eq!(super::find(&q, &[40], &d, &[40, 80, 120]), vec![0, 40, 0]); d.clear(); assert!(super::find(&q, &[40], &d, &[]).is_empty());
    }
}
