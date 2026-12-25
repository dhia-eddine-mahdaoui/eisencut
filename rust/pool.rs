//! The threads that measure and compute. Their number is a setting, and they step back behind whatever else the computer is doing.
use std::sync::{Arc, Mutex};

static POOL: Mutex<Option<(usize, Arc<rayon::ThreadPool>)>> = Mutex::new(None);

#[cfg(windows)]
pub fn step_back() {
    #[link(name = "kernel32")]
    extern "system" { fn GetCurrentThread() -> *mut std::ffi::c_void; fn SetThreadPriority(t: *mut std::ffi::c_void, p: i32) -> i32; }
    unsafe { SetThreadPriority(GetCurrentThread(), -1); }
}
#[cfg(not(windows))]
pub fn step_back() {}

fn half() -> usize { std::thread::available_parallelism().map(|n| n.get() / 2).unwrap_or(2).max(1) }

/// How many threads the heavy work may use from now on.
pub fn set(n: usize) { let mut p = POOL.lock().unwrap(); if p.as_ref().is_some_and(|q| q.0 != n) { *p = None; } if p.is_none() { *p = make(n.max(1)); } }

fn make(n: usize) -> Option<(usize, Arc<rayon::ThreadPool>)> { rayon::ThreadPoolBuilder::new().num_threads(n).thread_name(|i| format!("eisencut-{i}")).start_handler(|_| step_back()).build().ok().map(|p| (n, Arc::new(p))) }

pub fn get() -> Arc<rayon::ThreadPool> { let mut p = POOL.lock().unwrap(); if p.is_none() { *p = make(half()); } p.as_ref().expect("threads could not be started").1.clone() }

pub fn size() -> usize { get().current_num_threads() }
