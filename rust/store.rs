//! Decoded pictures that were asked for lately, and a way to fetch many from all over the footage at once.
//!
//! Every ffmpeg process costs tens of milliseconds before the first picture, and an edit asks for hundreds of single
//! pictures. Here one process opens many places in turn, and nothing is decoded twice while it is still remembered.
use crate::media::{quiet, Buf, Mask, Src, Stream};
use std::{collections::{BTreeSet, HashMap}, io::Read, process::{Command, Stdio}, sync::{atomic::{AtomicUsize, Ordering}, Mutex}, thread, time::Instant};

/// Bytes remembered over all renderers.
const ROOM: usize = 192 << 20;
/// Pictures one process may be asked for from one place. Longer stretches are better read as a stream.
const MANY: usize = 24;

/// The most recently used of something, up to a number of bytes.
pub struct Held<T> { map: HashMap<(String, i64), (T, usize, u64)>, pub bytes: usize, clock: u64 }
impl<T: Clone> Held<T> {
    pub fn new() -> Self { Held { map: HashMap::new(), bytes: 0, clock: 0 } }
    pub fn get(&mut self, k: &(String, i64)) -> Option<T> { self.clock += 1; let c = self.clock; self.map.get_mut(k).map(|v| { v.2 = c; v.0.clone() }) }
    pub fn put(&mut self, k: (String, i64), v: T, size: usize, room: usize) {
        self.clock += 1; if let Some(o) = self.map.insert(k, (v, size, self.clock)) { self.bytes -= o.1; } self.bytes += size;
        if self.bytes > room { let mut age: Vec<_> = self.map.iter().map(|(k, v)| (v.2, k.clone())).collect(); age.sort(); for (_, k) in age { if self.bytes <= room / 4 * 3 { break; } if let Some(o) = self.map.remove(&k) { self.bytes -= o.1; } } }
    }
    pub fn clear(&mut self) { self.map = HashMap::new(); self.bytes = 0; }
}

static PICTURES: Mutex<Option<Held<Buf>>> = Mutex::new(None);
static MASKS: Mutex<Option<Held<Mask>>> = Mutex::new(None);
static OPEN: Mutex<Vec<(String, Stream, Instant)>> = Mutex::new(Vec::new());

pub fn get(name: &str, i: i64) -> Option<Buf> { PICTURES.lock().unwrap().as_mut()?.get(&(name.into(), i)) }
pub fn put(name: &str, i: i64, b: &Buf) { PICTURES.lock().unwrap().get_or_insert_with(Held::new).put((name.into(), i), b.clone(), b.len(), ROOM); }

/// The figure's mask for one source frame, read once.
pub fn mask(dir: &str, i: i64) -> Option<Mask> {
    let k = (dir.to_string(), i); if let Some(m) = MASKS.lock().unwrap().as_mut().and_then(|h| h.get(&k)) { return Some(m); }
    let m: Mask = std::sync::Arc::new(crate::media::matte(dir, i)?); let n = m.2.len(); MASKS.lock().unwrap().get_or_insert_with(Held::new).put(k, m.clone(), n, ROOM / 4); Some(m)
}

static COMING: AtomicUsize = AtomicUsize::new(0);
/// Somebody is making masks (+1) or has finished (-1).
pub fn coming(n: isize) { if n > 0 { COMING.fetch_add(n as usize, Ordering::SeqCst); } else { COMING.fetch_sub(n.unsigned_abs(), Ordering::SeqCst); } }
/// The same as `media::matte`, but as long as masks are being made, one that is not there yet is waited for.
pub fn arriving(dir: &str, i: i64, stop: &AtomicUsize) -> Option<Mask> {
    loop { let more = COMING.load(Ordering::SeqCst) > 0; if let Some(m) = crate::media::matte(dir, i) { return Some(std::sync::Arc::new(m)); } if !more || stop.load(Ordering::Relaxed) > 0 { return None; } thread::sleep(std::time::Duration::from_millis(15)); }
}

static AGE: AtomicUsize = AtomicUsize::new(0);
/// Masks in this folder were written again. Whoever keeps pictures made with masks puts `age` into their names.
pub fn renewed(dir: &str) { if let Some(h) = MASKS.lock().unwrap().as_mut() { let k: Vec<_> = h.map.keys().filter(|k| k.0 == dir).cloned().collect(); for k in k { if let Some(o) = h.map.remove(&k) { h.bytes -= o.1; } } } AGE.fetch_add(1, Ordering::Relaxed); }
pub fn age() -> usize { AGE.load(Ordering::Relaxed) }

/// A decoder that somebody used a moment ago and that can go on to frame `i`, for stepping and scrubbing.
pub fn reuse(name: &str, i: i64) -> Option<Stream> { let mut o = OPEN.lock().unwrap(); let k = o.iter().position(|q| q.0 == name && q.1.near(i))?; Some(o.remove(k).1) }
pub fn park(name: String, s: Stream) { let mut o = OPEN.lock().unwrap(); if o.len() >= 3 { o.remove(0); } o.push((name, s, Instant::now())); }

static ASKED: Mutex<Option<(String, i64)>> = Mutex::new(None);
/// Is somebody going through this footage picture by picture? Only then is it worth leaving the decoder open: it works ahead, for nothing when the next question is about another place.
pub fn stepping(name: &str, i: i64) -> bool { let mut a = ASKED.lock().unwrap(); let y = a.as_ref().is_some_and(|q| q.0 == name && (i - 12..=i).contains(&q.1)); *a = Some((name.into(), i)); y }

/// Let go of everything. With `idle`, only of decoders that nobody has used for that many seconds.
pub fn forget(idle: Option<f64>) -> usize {
    let mut o = OPEN.lock().unwrap(); match idle { Some(s) => o.retain(|q| q.2.elapsed().as_secs_f64() < s), None => { o.clear(); if let Some(h) = PICTURES.lock().unwrap().as_mut() { h.clear(); } if let Some(h) = MASKS.lock().unwrap().as_mut() { h.clear(); } crate::photo::forget(); } } o.len()
}

/// Frames of one file that one input of ffmpeg can deliver.
struct Run<'a> { src: &'a Src, name: String, at: Vec<i64> }

/// Fetch single frames from many places. What cannot be fetched this way is missing in the answer and has to be streamed.
pub fn gather(ff: &str, want: &[(&Src, BTreeSet<i64>)], par: usize) -> HashMap<(String, i64), Buf> {
    let mut out = HashMap::new(); let mut runs: Vec<Run> = vec![];
    for (src, frames) in want {
        let name = src.name(); let mut run: Vec<i64> = vec![]; let leap = src.leap(); let mut close = |r: &mut Vec<i64>| if !r.is_empty() { runs.push(Run { src, name: name.clone(), at: std::mem::take(r) }) };
        for &i in frames { if out.contains_key(&(name.clone(), i)) { continue; } if let Some(b) = get(&name, i) { out.insert((name.clone(), i), b); continue; } if run.last().is_some_and(|l| i - l > leap) { close(&mut run); } run.push(i); }
        close(&mut run);
    }
    runs.retain(|r| r.at.len() <= MANY && !r.src.full); if runs.len() < 2 { return out; }          // one place alone is read as a stream, which can then go on from there
    runs.sort_by_key(|r| (r.src.w, r.src.h)); let par = par.max(1); let chunk = runs.len().div_ceil(par).max(runs.len().min(3)).min(8); let mut jobs: Vec<&[Run]> = vec![];
    for same in runs.chunk_by(|a, b| (a.src.w, a.src.h) == (b.src.w, b.src.h)) { jobs.extend(same.chunks(chunk)); }
    let (next, got) = (AtomicUsize::new(0), Mutex::new(vec![]));
    thread::scope(|s| for _ in 0..par.min(jobs.len()) { s.spawn(|| while let Some(j) = jobs.get(next.fetch_add(1, Ordering::Relaxed)) { if let Some(b) = batch(ff, j) { got.lock().unwrap().extend(b); } }); });
    for (k, b) in got.into_inner().unwrap() { put(&k.0, k.1, &b); out.insert(k, b); } out
}

/// One process, several places. Each is made to give exactly as many pictures as asked, so the stream can be told apart by counting; if the count is wrong, nothing is used.
fn batch(ff: &str, runs: &[Run]) -> Option<Vec<((String, i64), Buf)>> {
    let mut c = Command::new(ff); quiet(&mut c).args(["-v", "error", "-nostdin"]); let mut g = String::new();
    for (k, r) in runs.iter().enumerate() {
        let (s, a, n) = (r.src, r.at[0] - r.src.off, r.at.len()); let len = (r.at[n - 1] - r.at[0]) as f64 / s.fps; let len = if s.quick { len + 0.9 / s.fps } else { len * 1.25 + 0.3 };
        c.args(["-threads", "1"]); if a > 0 { c.args(["-ss", &format!("{:.4}", (a as f64 - 0.5) / s.fps)]); } c.args(["-t", &format!("{len:.4}"), "-i", &s.path]);
        let pick = if n == 1 { String::new() } else { format!("select='{}',", r.at.iter().map(|i| format!("eq(n,{})", i - r.at[0])).collect::<Vec<_>>().join("+")) };
        g += &format!("[{k}:v:0]{pick}{},format=yuv420p,tpad=stop_mode=clone:stop={n},trim=end_frame={n},setpts=N,setsar=1[v{k}];", s.filter());
    }
    for k in 0..runs.len() { g += &format!("[v{k}]"); } g += &format!("concat=n={}:v=1[o]", runs.len());
    c.args(["-filter_complex_threads", "1", "-filter_complex", &g, "-map", "[o]", "-fps_mode", "passthrough", "-pix_fmt", "yuv420p", "-f", "rawvideo", "-"]).stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null());
    let mut ch = c.spawn().ok()?; let mut p = ch.stdout.take()?; let size = runs[0].src.w * runs[0].src.h * 3 / 2; let mut o = vec![]; let mut whole = true;
    'all: for r in runs { for &i in &r.at { let mut b = vec![0u8; size]; if p.read_exact(&mut b).is_err() { whole = false; break 'all; } o.push(((r.name.clone(), i), Buf::new(b))); } }
    whole &= matches!(p.read(&mut [0u8; 1]), Ok(0)); drop(p); if !whole { let _ = ch.kill(); } let _ = ch.wait(); whole.then_some(o)
}
