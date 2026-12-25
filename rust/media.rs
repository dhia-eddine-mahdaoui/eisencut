//! Decoders that run ahead of the renderer. Frames arrive as planar YUV; the GPU does the colour conversion.
use std::{collections::VecDeque, io::Read, process::{Child, Command, Stdio}, sync::{atomic::{AtomicBool, Ordering}, mpsc::{sync_channel, Receiver}, Arc, Mutex}, thread};

pub fn quiet(c: &mut Command) -> &mut Command {
    #[cfg(windows)]
    { use std::os::windows::process::CommandExt; c.creation_flags(0x0800_4000); }
    c
}

#[derive(Clone, Default)]
pub struct Src { pub path: String, pub image: bool, pub w: usize, pub h: usize, pub tw: usize, pub th: usize, pub fps: f64, pub n: i64, pub crop: [f64; 4], pub scale: bool, pub full: bool, pub bt709: bool, pub matte: Option<String>, pub alpha: bool, pub key: String, pub off: i64, pub quick: bool }

impl Src {
    /// How a frame of this source is cut and scaled on its way in.
    pub fn filter(&self) -> String {
        let c = self.crop; let s = format!("scale={}:{}:flags={}", self.w, self.h, if self.scale { "area" } else { "neighbor" });
        if c.iter().any(|v| *v > 0.) { format!("crop=iw*{:.5}:ih*{:.5}:iw*{:.5}:ih*{:.5},{s}", 1. - c[0] - c[2], 1. - c[1] - c[3], c[0], c[1]) } else { s }
    }
    /// Everything a decoded frame depends on, apart from its number.
    pub fn name(&self) -> String { format!("{}|{}|{}", self.path, self.key, self.filter()) }
    /// So many frames are skipped by decoding through them; a wider gap is worth a jump. Copies made by `segments` can be entered anywhere.
    pub fn leap(&self) -> i64 { if self.quick { 5 } else { 40 } }
}

pub type Buf = Arc<Vec<u8>>;
pub type Mask = Arc<(usize, usize, Vec<u8>)>;

pub struct Stream { rx: Receiver<Option<Buf>>, pub next: i64, held: VecDeque<(i64, Buf)>, keep: usize, child: Arc<Mutex<Child>>, stop: Arc<AtomicBool>, over: bool }

impl Stream {
    pub fn open(ff: &str, s: &Src, start: i64, keep: usize, ahead: usize) -> Result<Stream, String> {
        let mut a = Command::new(ff); quiet(&mut a).args(["-v", "error", "-nostdin", "-threads", "3"]);
        if start > 0 { a.args(["-ss", &format!("{:.4}", (start as f64 - 0.5) / s.fps)]); }
        let vf = if start > 0 { format!("setpts=PTS-STARTPTS,{}", s.filter()) } else { s.filter() };          // the jump lands half a frame early, and ffmpeg would fill that gap by showing the first frame twice
        a.args(["-i", &s.path, "-an", "-sn", "-dn", "-vf", &vf, "-pix_fmt", "yuv420p", "-f", "rawvideo", "-"]).stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null());
        let mut ch = a.spawn().map_err(|e| format!("could not start ffmpeg: {e}"))?; let mut out = ch.stdout.take().unwrap(); let n = s.w * s.h * 3 / 2; let (tx, rx) = sync_channel(ahead.max(1)); let stop = Arc::new(AtomicBool::new(false)); let st = stop.clone();
        thread::spawn(move || loop {
            let mut b = vec![0u8; n];
            if st.load(Ordering::Relaxed) || out.read_exact(&mut b).is_err() { let _ = tx.send(None); break; }
            if tx.send(Some(Arc::new(b))).is_err() { break; }
        });
        Ok(Stream { rx, next: start.max(0), held: VecDeque::new(), keep, child: Arc::new(Mutex::new(ch)), stop, over: false })
    }
    pub fn fits(&self, i: i64) -> bool { self.held.iter().any(|h| h.0 == i) || (i >= self.next && i < self.next + 40) || self.over }
    /// Can this decoder deliver frame `i` soon? Unlike `fits`, not when it has run out.
    pub fn near(&self, i: i64) -> bool { !self.over && (self.held.iter().any(|h| h.0 == i) || (i >= self.next && i < self.next + 12)) }
    pub fn get(&mut self, i: i64) -> Option<Buf> {
        while self.next <= i && !self.over {
            match self.rx.recv() { Ok(Some(b)) => { self.held.push_back((self.next, b)); self.next += 1; if self.held.len() > self.keep { self.held.pop_front(); } } _ => self.over = true }
        }
        self.held.iter().find(|h| h.0 == i).or(self.held.back()).map(|h| h.1.clone())
    }
}

impl Drop for Stream {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::Relaxed); let c = self.child.clone();
        if let Ok(mut c) = c.lock() { let _ = c.kill(); }
        thread::spawn(move || { if let Ok(mut c) = c.lock() { let _ = c.wait(); } });
    }
}

pub fn matte(dir: &str, i: i64) -> Option<(usize, usize, Vec<u8>)> {
    let f = std::fs::File::open(format!("{dir}/{i:06}.png")).ok()?; let mut r = png::Decoder::new(std::io::BufReader::new(f)).read_info().ok()?; let mut b = vec![0; r.output_buffer_size()]; let q = r.next_frame(&mut b).ok()?;
    if q.color_type != png::ColorType::Grayscale { return None; }
    b.truncate(q.buffer_size()); Some((q.width as usize, q.height as usize, b))
}
