//! Python binding. Each `Core` owns a thread with an OpenGL context; calls are queued to it with the GIL released.
pub mod ctx;
pub mod engine;
pub mod feed;
pub mod flow;
pub mod m3;
pub mod media;
pub mod moves;
pub mod net;
pub mod photo;
pub mod plan;
pub mod pool;
pub mod seek;
pub mod stage;
pub mod store;
pub mod study;
pub mod text;
use engine::Engine;
use photo::Image;
use pyo3::{exceptions::PyRuntimeError, prelude::*, types::PyBytes};
use std::{sync::{atomic::{AtomicUsize, Ordering}, mpsc::{channel, Sender}, Arc, Mutex}, thread};

type Cmd = Box<dyn FnOnce(&mut Engine) + Send>;

#[pyclass(weakref)]
struct Core { tx: Mutex<Option<Sender<Cmd>>>, gl: Mutex<Option<thread::JoinHandle<()>>>, done: Arc<AtomicUsize>, stop: Arc<AtomicUsize>, #[pyo3(get)] renderer: String }

impl Core {
    fn call<R: Send + 'static>(&self, py: Python<'_>, f: impl FnOnce(&mut Engine) -> R + Send + 'static) -> PyResult<R> {
        let (tx, rx) = channel(); self.tx.lock().unwrap().as_ref().and_then(|q| q.send(Box::new(move |e| { let _ = tx.send(f(e)); })).ok()).ok_or_else(|| PyRuntimeError::new_err("the renderer has stopped"))?;
        py.allow_threads(move || rx.recv()).map_err(|_| PyRuntimeError::new_err("the renderer crashed; open the project again"))
    }
}
fn err<T>(r: Result<T, String>) -> PyResult<T> { r.map_err(PyRuntimeError::new_err) }

#[pymethods]
impl Core {
    #[new]
    fn new(py: Python<'_>) -> PyResult<Core> {
        let (tx, rx) = channel::<Cmd>(); let (rt, rr) = channel(); let gl = thread::Builder::new().name("eisencut-gl".into()).stack_size(16 << 20).spawn(move || match Engine::new() { Ok(mut e) => { let _ = rt.send(Ok(e.renderer.clone())); for c in rx { c(&mut e); } } Err(x) => { let _ = rt.send(Err(x)); } }).map_err(|e| PyRuntimeError::new_err(e.to_string()))?;
        let r = py.allow_threads(move || rr.recv()).map_err(|_| PyRuntimeError::new_err("the graphics driver crashed"))?; Ok(Core { tx: Mutex::new(Some(tx)), gl: Mutex::new(Some(gl)), done: Default::default(), stop: Default::default(), renderer: err(r)? })
    }
    /// `photo(name)` gives (name, width, height, RGBA bytes) for that still and what belongs to it. It is called later, from other threads, when one is about to be drawn.
    fn load(&self, py: Python<'_>, plan: String, atlases: Vec<Bound<'_, PyBytes>>, photos: Vec<String>, photo: PyObject, ffmpeg: String) -> PyResult<()> {
        let atlases = atlases.iter().map(|b| b.as_bytes().to_vec()).collect();
        let make: photo::Maker = Arc::new(move |k| Python::with_gil(|py| { let v: Vec<(String, usize, usize, Bound<'_, PyBytes>)> = photo.call1(py, (k,))?.extract(py)?; Ok(v.into_iter().map(|(k, w, h, p)| (k, Image { w, h, p: p.as_bytes().to_vec() })).collect()) }).map_err(|e: PyErr| e.to_string()));
        err(self.call(py, move |e| e.load(&plan, atlases, photos, make, &ffmpeg))?)
    }
    fn check(&self, py: Python<'_>, kind: String, code: String) -> PyResult<()> { err(self.call(py, move |e| e.check(&kind, &code))?) }
    fn frames<'p>(&self, py: Python<'p>, times: Vec<f64>) -> PyResult<Vec<Bound<'p, PyBytes>>> { Ok(err(self.call(py, move |e| { let v = e.stills(&times); e.wrong.take().map_or(Ok(v), Err) })?)?.iter().map(|b| PyBytes::new(py, b)).collect()) }
    fn mask<'p>(&self, py: Python<'p>, clip: usize, t: f64) -> PyResult<Option<Bound<'p, PyBytes>>> { Ok(err(self.call(py, move |e| { let v = e.mask(clip, t); e.wrong.take().map_or(Ok(v), Err) })?)?.map(|b| PyBytes::new(py, &b))) }
    fn set_look(&self, py: Python<'_>, clip: usize, look: String) -> PyResult<()> { self.call(py, move |e| e.set_look(clip, &look)) }
    /// Source frames whose mattes will be needed: (clip, pane, frame).
    #[pyo3(signature = (times, only=None))]
    fn mattes(&self, py: Python<'_>, times: Vec<f64>, only: Option<usize>) -> PyResult<Vec<(usize, usize, i64)>> {
        self.call(py, move |e| { let b = e.behind(); let mut o = std::collections::BTreeSet::new(); for t in times { for k in match only { Some(i) => vec![(i, 0)], None => e.plan.visible(t) } { if let Some(w) = e.plan.want(k, t, &b, only.is_some()) { if w.matte && !e.plan.clip(k).src.as_ref().unwrap().image { o.insert((k.0, k.1, w.a)); o.insert((k.0, k.1, w.b)); } } } } o.into_iter().collect() })
    }
    fn view(&self, py: Python<'_>, clip: usize, t: f64) -> PyResult<Vec<Vec<f64>>> { self.call(py, move |e| e.plan.view(clip, t, false).iter().map(|r| r.to_vec()).collect()) }
    fn render(&self, py: Python<'_>, start: f64, frames: usize, before: Vec<String>, args: Vec<String>) -> PyResult<()> { self.done.store(0, Ordering::Relaxed); self.stop.store(0, Ordering::Relaxed); let (d, s) = (self.done.clone(), self.stop.clone()); err(self.call(py, move |e| { let r = e.render(start, frames, before, args, d, s); e.wrong.take().map_or(r, Err) })?) }
    fn progress(&self) -> usize { self.done.load(Ordering::Relaxed) }
    fn stop(&self) { self.stop.store(1, Ordering::Relaxed) }
    /// Ends the graphics thread and waits for it (five seconds at most), so that nothing is still drawing while Python shuts down.
    fn close(&self, py: Python<'_>) { self.stop(); drop(self.tx.lock().unwrap().take()); let h = self.gl.lock().unwrap().take(); if let Some(h) = h { py.allow_threads(move || { photo::settle(); for _ in 0..500 { if h.is_finished() { let _ = h.join(); return; } thread::sleep(std::time::Duration::from_millis(10)); } }) } }
}

/// The largest height a floating picture reaches, in screen heights.
#[pyfunction]
fn largest(picture: &str, group: &str) -> f64 { let v = |s: &str| serde_json::from_str(s).unwrap_or(serde_json::Value::Null); stage::largest(&v(picture), &v(group)) }

/// Measure the frames ffmpeg sends: (count, kept frames, 2 differences each, 4 movement values each, finished cleanly).
#[pyfunction]
#[pyo3(signature = (ffmpeg, args, w, h, fps, keep, tick=None))]
fn scan<'p>(py: Python<'p>, ffmpeg: String, args: Vec<String>, w: usize, h: usize, fps: f32, keep: usize, tick: Option<PyObject>) -> PyResult<(usize, Bound<'p, PyBytes>, Vec<f32>, Vec<f32>, bool)> {
    let r = py.allow_threads(move || {
        let one = rayon::ThreadPoolBuilder::new().num_threads(1).build().map_err(|e| e.to_string())?;        // files are read in parallel stretches, so each keeps to one core
        one.install(|| study::scan(&ffmpeg, &args, w, h, fps, keep.max(1), |k| if let Some(f) = &tick { Python::with_gil(|py| { let _ = f.call1(py, (k,)); }) }))
    });
    let s = err(r)?; Ok((s.n, PyBytes::new(py, &s.kept), s.diff, s.flow, s.ok))
}

/// A model on the graphics card: takes 3 x n x n floats, gives n x n. Raises RuntimeError where that is not possible.
#[pyclass]
struct Net { net: net::Net, n: usize }

#[pymethods]
impl Net {
    #[new]
    fn new(py: Python<'_>, path: String, n: usize) -> PyResult<Net> { Ok(Net { net: err(py.allow_threads(|| net::Net::open(path, n)))?, n }) }
    fn run<'p>(&self, py: Python<'p>, x: &[u8]) -> PyResult<Bound<'p, PyBytes>> {
        if x.len() != self.n * self.n * 12 { return Err(PyRuntimeError::new_err("wrong picture size")); }
        let x: Vec<f32> = x.chunks_exact(4).map(|b| f32::from_ne_bytes([b[0], b[1], b[2], b[3]])).collect(); let y = err(py.allow_threads(|| self.net.run(x)))?; let b: Vec<u8> = y.iter().flat_map(|v| v.to_ne_bytes()).collect(); Ok(PyBytes::new(py, &b))
    }
}

/// How many threads flow, study and masks may use.
#[pyfunction]
fn threads(n: usize) { pool::set(n) }

/// Let go of pictures and decoders kept for the next question. With `idle`, only of decoders unused for so many seconds. Returns how many decoders are still open.
#[pyfunction]
#[pyo3(signature = (idle=None))]
fn forget(py: Python<'_>, idle: Option<f64>) -> usize { py.allow_threads(|| store::forget(idle)) }

/// Masks in this folder were written again: whatever was made from the old ones no longer counts.
#[pyfunction]
fn renewed(folder: &str) { store::renewed(folder) }

/// Somebody starts (1) or has finished (-1) making masks while something is drawn. A render waits for a mask it runs into as long as that is so.
#[pyfunction]
fn coming(n: isize) { store::coming(n) }

#[pyfunction]
fn letters(py: Python<'_>, gray: &[u8], w: usize, h: usize) -> PyResult<usize> { if gray.len() != w * h { return Err(PyRuntimeError::new_err("wrong picture size")); } let g = gray.to_vec(); Ok(py.allow_threads(move || study::letters(&g, w, h))) }

/// Shared features between every asked picture and every stored one, row by row, as 16-bit numbers.
#[pyfunction]
fn find<'p>(py: Python<'p>, q: &[u8], qe: Vec<u32>, d: &[u8], de: Vec<u32>) -> Bound<'p, PyBytes> { let r = py.allow_threads(|| seek::find(q, &qe, d, &de)); PyBytes::new(py, &r.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<_>>()) }

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> { m.add_class::<Core>()?; m.add_class::<Net>()?; m.add_function(wrap_pyfunction!(scan, m)?)?; m.add_function(wrap_pyfunction!(largest, m)?)?; m.add_function(wrap_pyfunction!(find, m)?)?; m.add_function(wrap_pyfunction!(letters, m)?)?; m.add_function(wrap_pyfunction!(threads, m)?)?; m.add_function(wrap_pyfunction!(forget, m)?)?; m.add_function(wrap_pyfunction!(renewed, m)?)?; m.add_function(wrap_pyfunction!(coming, m)?)?; m.add("__version__", env!("CARGO_PKG_VERSION")) }
