//! One feeder per clip: decodes, loads mattes and computes flow ahead of the renderer, all clips in parallel.
use crate::{flow, media::{Buf, Mask, Src, Stream}, plan::{Plan, Want}, pool, store};
use std::{collections::{BTreeMap, BTreeSet, HashMap}, sync::{atomic::AtomicUsize, mpsc::{sync_channel, Receiver}, Arc, Condvar, Mutex}, thread};

pub type Key = (usize, usize);
#[derive(Clone)]
pub struct Pic { pub i: i64, pub yuv: Arc<Vec<u8>>, pub matte: Option<Mask> }
pub type Flow = (usize, usize, Vec<f32>, Vec<f32>);
#[derive(Default)]
pub struct Job { v: Mutex<Option<Arc<Flow>>>, c: Condvar }
impl Job {
    pub fn get(&self) -> Arc<Flow> { let mut g = self.v.lock().unwrap(); while g.is_none() { g = self.c.wait(g).unwrap(); } g.clone().unwrap() }
    fn set(&self, f: Flow) { *self.v.lock().unwrap() = Some(Arc::new(f)); self.c.notify_all(); }
}
pub struct Item { pub t: f64, pub w: Want, pub a: Option<Pic>, pub b: Option<Pic>, pub flow: Option<Arc<Job>> }

pub struct Feed { plan: Arc<Plan>, ff: String, times: Vec<f64>, order: Vec<(Key, usize, Vec<f64>)>, next: usize, live: HashMap<Key, Receiver<Item>>, last: HashMap<Key, usize>, behind: Arc<Vec<(f64, f64)>>, force: bool, par: usize, given: Option<Arc<HashMap<(String, i64), Buf>>>, stop: Arc<AtomicUsize> }

impl Feed {
    pub fn new(plan: Arc<Plan>, ff: &str, times: Vec<f64>, behind: Vec<(f64, f64)>, force: Option<usize>) -> Feed {
        let mut ix: HashMap<Key, usize> = HashMap::new(); let mut order: Vec<(Key, usize, Vec<f64>)> = vec![]; let mut last = HashMap::new();
        for (n, t) in times.iter().enumerate() {
            for k in match force { Some(i) => vec![(i, 0)], None => plan.visible(*t) } {
                if plan.clip(k).src.as_ref().map(|s| s.image).unwrap_or(true) { continue; }
                let j = *ix.entry(k).or_insert_with(|| { order.push((k, n, vec![])); order.len() - 1 }); order[j].2.push(*t); last.insert(k, n);
            }
        }
        Feed { plan, ff: ff.into(), times, order, next: 0, live: HashMap::new(), last, behind: Arc::new(behind), force: force.is_some(), given: None, stop: Default::default(), par: pool::size().clamp(3, 8) }
    }
    /// Whoever sets this to something else than zero no longer waits for anything.
    pub fn until(mut self, stop: Arc<AtomicUsize>) -> Feed { self.stop = stop; self }
    /// The same for single pictures: what is remembered from earlier questions is used again, and the rest is fetched from all places together.
    pub fn stills(plan: Arc<Plan>, ff: &str, times: Vec<f64>, behind: Vec<(f64, f64)>, force: Option<usize>) -> Feed {
        let mut f = Feed::new(plan, ff, times, behind, force); let mut want: BTreeMap<String, (&Src, BTreeSet<i64>)> = BTreeMap::new();
        for (k, _, ts) in &f.order { let s = f.plan.clip(*k).src.as_ref().unwrap(); let q = &mut want.entry(s.name()).or_insert_with(|| (s, BTreeSet::new())).1; for w in ts.iter().filter_map(|t| f.plan.want(*k, *t, &f.behind, f.force)) { q.extend([w.a, w.b]); } }
        let got = store::gather(ff, &want.into_values().collect::<Vec<_>>(), pool::size()); f.given = Some(Arc::new(got)); f
    }
    fn start(&mut self) {
        let (k, _, ts) = &self.order[self.next]; let (k, ts) = (*k, ts.clone()); self.next += 1; let (tx, rx) = sync_channel(6); let (plan, ff, behind, force, given, stop) = (self.plan.clone(), self.ff.clone(), self.behind.clone(), self.force, self.given.clone(), self.stop.clone()); self.live.insert(k, rx);
        thread::spawn(move || {
            let s = plan.clip(k).src.clone().unwrap(); let size = s.w * s.h * 3 / 2; let ws: Vec<Want> = ts.iter().filter_map(|t| plan.want(k, *t, &behind, force)).collect(); let mut st: Option<Stream> = None; let mut fl: Option<(i64, Arc<Job>)> = None; let mut mk: HashMap<i64, Option<Mask>> = HashMap::new();
            let name = s.name(); let still = given.is_some(); let rev = ws.windows(2).any(|p| p[1].a < p[0].a); let (lo, hi) = (ws.iter().map(|w| w.a).min().unwrap_or(0), ws.iter().map(|w| w.b).max().unwrap_or(0)); let gap = ws.windows(2).map(|p| p[1].a - p[0].b).max().unwrap_or(0); let ahead = if ws.len() < 3 || gap > 40 { 1 } else { 5 };
            for (t, w) in ts.iter().zip(&ws) {
                let mut pic = |i: i64| -> Option<Pic> {
                    let matte = if !w.matte { None } else if still { store::mask(s.matte.as_ref().unwrap(), i) } else { if mk.len() > 6 { mk.clear(); } mk.entry(i).or_insert_with(|| store::arriving(s.matte.as_ref().unwrap(), i, &stop)).clone() };
                    if let Some(g) = &given { if let Some(yuv) = g.get(&(name.clone(), i)).cloned().or_else(|| store::get(&name, i)) { return Some(Pic { i, yuv, matte }); } if st.is_none() { st = store::reuse(&name, i - s.off); } }
                    if !st.as_ref().map(|q| q.fits(i - s.off)).unwrap_or(false) { drop(st.take()); let keep = if rev { ((hi - lo + 2) as usize).min(400_000_000 / size).max(3) } else { 4 }; let from = if rev { (i - keep as i64 + 2).max(lo) } else { i }; st = Stream::open(&ff, &s, from - s.off, keep, ahead).ok(); }
                    let yuv = st.as_mut()?.get(i - s.off)?; if still { store::put(&name, i, &yuv); } Some(Pic { i, yuv, matte })
                };
                let a = pic(w.a); let b = if w.b != w.a { pic(w.b) } else { None };
                let flow = match (&a, &b) {
                    (Some(a), Some(b)) if w.flow => { if fl.as_ref().map(|f| f.0) != Some(w.a) { let j = Arc::new(Job::default()); let (q, y0, y1, sw, sh) = (j.clone(), a.yuv.clone(), b.yuv.clone(), s.w, s.h); pool::get().spawn(move || { let g = |y: &[u8]| flow::Img::from_luma(&y[..sw * sh], sw, sh, 480.min(sw)); let (p, n) = (g(&y0), g(&y1)); let ((w, h, f), (_, _, r)) = rayon::join(|| flow::flow(&p, &n), || flow::flow(&n, &p)); q.set((w, h, f, r)); }); fl = Some((w.a, j)); } fl.as_ref().map(|f| f.1.clone()) }
                    _ => None,
                };
                if tx.send(Item { t: *t, w: *w, a, b, flow }).is_err() { break; }
            }
            if still && ws.last().is_some_and(|w| store::stepping(&name, w.a)) && !rev { if let Some(q) = st { store::park(name, q); } }
        });
    }
    /// Everything needed for the n-th time. Must be called in order.
    pub fn take(&mut self, n: usize) -> HashMap<Key, Item> {
        let t = self.times[n]; let mut o = HashMap::new(); let done: Vec<Key> = self.live.keys().filter(|k| self.last[*k] < n).copied().collect(); for k in done { self.live.remove(&k); }
        while self.next < self.order.len() && (self.order[self.next].1 <= n || self.live.len() < self.par && self.order[self.next].1 < n + 60) { self.start(); }
        for (k, rx) in &self.live { let first = self.order.iter().find(|q| q.0 == *k).map(|q| q.1).unwrap_or(0); if first > n { continue; } if !self.force && !self.plan.visible(t).contains(k) { continue; } if let Ok(i) = rx.recv() { debug_assert!((i.t - t).abs() < 1e-9); o.insert(*k, i); } } o
    }
}
