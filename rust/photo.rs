//! Photographs at the size an edit needs. They are made when they are about to be drawn and shared by everyone who draws,
//! so an edit of a hundred photographs has only a few of them in memory.
use crate::store::Held;
use std::{collections::HashSet, sync::{Arc, Condvar, Mutex}, thread};

pub struct Image { pub w: usize, pub h: usize, pub p: Vec<u8> }
/// Makes the picture with this name, and whatever belongs to it (`name:bg`, the same without its figure).
pub type Maker = Arc<dyn Fn(&str) -> Result<Vec<(String, Image)>, String> + Send + Sync>;

/// Bytes remembered over all renderers.
const ROOM: usize = 256 << 20;
static KEPT: Mutex<Option<Held<Arc<Image>>>> = Mutex::new(None);
static MAKING: Mutex<Option<HashSet<String>>> = Mutex::new(None);
static MADE: Condvar = Condvar::new();

fn kept(key: &str) -> Option<Arc<Image>> { KEPT.lock().unwrap().as_mut()?.get(&(key.into(), 0)) }
fn base(key: &str) -> &str { key.strip_suffix(":bg").unwrap_or(key) }

/// The picture with this name. Two who ask at the same time get the same one.
pub fn get(key: &str, make: &Maker) -> Result<Option<Arc<Image>>, String> {
    let b = base(key);
    { let mut m = MAKING.lock().unwrap(); loop { if let Some(i) = kept(key) { return Ok(Some(i)); } if m.get_or_insert_with(HashSet::new).insert(b.into()) { break; } m = MADE.wait(m).unwrap(); } }
    let r = make(b).map(|v| v.into_iter().map(|(k, i)| (k, Arc::new(i))).collect::<Vec<_>>());
    if let Ok(v) = &r { let mut h = KEPT.lock().unwrap(); for (k, i) in v { h.get_or_insert_with(Held::new).put((k.clone(), 0), i.clone(), i.p.len(), ROOM); } }
    if let Some(m) = MAKING.lock().unwrap().as_mut() { m.remove(b); } MADE.notify_all(); Ok(r?.into_iter().find(|q| q.0 == key).map(|q| q.1))
}

/// Make this one in the background, because it is drawn next. One at a time: a photograph takes several times its size while it is made.
pub fn soon(key: &str, make: &Maker) {
    if kept(key).is_some() || MAKING.lock().unwrap().as_ref().is_some_and(|m| !m.is_empty()) { return; }
    let (k, m) = (key.to_string(), make.clone()); thread::spawn(move || { let _ = get(&k, &m); });
}

/// Wait until nothing is being made any more, five seconds at most.
pub fn settle() { for _ in 0..500 { if MAKING.lock().unwrap().as_ref().map_or(true, HashSet::is_empty) { return; } thread::sleep(std::time::Duration::from_millis(10)); } }
pub fn forget() { if let Some(h) = KEPT.lock().unwrap().as_mut() { h.clear(); } }

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::{AtomicUsize, Ordering};
    #[test]
    fn made_once_for_all_and_only_few_are_kept() {
        let n = Arc::new(AtomicUsize::new(0)); let c = n.clone();
        let make: Maker = Arc::new(move |k| { c.fetch_add(1, Ordering::SeqCst); thread::sleep(std::time::Duration::from_millis(30)); if k == "broken" { return Err("no".into()); } Ok(vec![(k.into(), Image { w: 4096, h: 4096, p: vec![1; 64 << 20] }), (format!("{k}:bg"), Image { w: 1, h: 1, p: vec![2; 4] })]) });
        thread::scope(|s| for _ in 0..6 { s.spawn(|| assert!(get("a", &make).unwrap().is_some())); }); assert_eq!(n.load(Ordering::SeqCst), 1); assert_eq!(get("a:bg", &make).unwrap().unwrap().p[0], 2);
        assert!(get("broken", &make).is_err() && get("broken", &make).is_err());
        for i in 0..9 { get(&format!("p{i}"), &make).unwrap(); } assert!(KEPT.lock().unwrap().as_ref().unwrap().bytes <= ROOM); let k = n.load(Ordering::SeqCst); get("p8", &make).unwrap(); assert_eq!(n.load(Ordering::SeqCst), k); settle(); forget();
    }
}
