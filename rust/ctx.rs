//! An invisible OpenGL 3.3 context, made with what the system already has.
use libloading::Library;
use std::{ffi::{c_char, c_int, c_void, CString}, mem::ManuallyDrop};

type P = *mut c_void;

/// The driver stays loaded for good: unloading it while its own threads are ending crashes on Linux.
pub struct Ctx { pub gl: glow::Context, _keep: ManuallyDrop<Vec<Library>> }

unsafe fn sym<T: Copy>(l: &Library, n: &str) -> Result<T, String> { l.get::<T>(n.as_bytes()).map(|s| *s).map_err(|e| e.to_string()) }

#[cfg(windows)]
pub fn open() -> Result<Ctx, String> {
    #[repr(C)]
    struct Pfd { size: u16, ver: u16, flags: u32, ty: u8, color: u8, r: [u8; 13], depth: u8, stencil: u8, aux: u8, layer: u8, res: u8, m: [u32; 3] }
    unsafe {
        let (u, g, o) = (Library::new("user32.dll").map_err(|e| e.to_string())?, Library::new("gdi32.dll").map_err(|e| e.to_string())?, Library::new("opengl32.dll").map_err(|e| e.to_string())?);
        let win: unsafe extern "system" fn(u32, *const c_char, *const c_char, u32, c_int, c_int, c_int, c_int, P, P, P, P) -> P = sym(&u, "CreateWindowExA")?;
        let dc: unsafe extern "system" fn(P) -> P = sym(&u, "GetDC")?;
        let choose: unsafe extern "system" fn(P, *const Pfd) -> c_int = sym(&g, "ChoosePixelFormat")?;
        let set: unsafe extern "system" fn(P, c_int, *const Pfd) -> c_int = sym(&g, "SetPixelFormat")?;
        let create: unsafe extern "system" fn(P) -> P = sym(&o, "wglCreateContext")?;
        let cur: unsafe extern "system" fn(P, P) -> c_int = sym(&o, "wglMakeCurrent")?;
        let del: unsafe extern "system" fn(P) -> c_int = sym(&o, "wglDeleteContext")?;
        let proc_: unsafe extern "system" fn(*const c_char) -> P = sym(&o, "wglGetProcAddress")?;
        let n = std::ptr::null_mut(); let cls = CString::new("STATIC").unwrap(); let w = win(0, cls.as_ptr(), cls.as_ptr(), 0x8000_0000, 0, 0, 8, 8, n, n, n, n); let d = dc(w); if d.is_null() { return Err("no device context".into()); }
        let p = Pfd { size: std::mem::size_of::<Pfd>() as u16, ver: 1, flags: 0x25, ty: 0, color: 32, r: [0; 13], depth: 0, stencil: 0, aux: 0, layer: 0, res: 0, m: [0; 3] };
        if set(d, choose(d, &p), &p) == 0 { return Err("no pixel format".into()); }
        let old = create(d); if old.is_null() || cur(d, old) == 0 { return Err("no OpenGL on this machine".into()); }
        let nm = CString::new("wglCreateContextAttribsARB").unwrap(); let f = proc_(nm.as_ptr()); if f.is_null() { return Err("OpenGL 3.3 is needed".into()); }
        let mk: unsafe extern "system" fn(P, P, *const c_int) -> P = std::mem::transmute(f); let a = [0x2091, 3, 0x2092, 3, 0x9126, 1, 0]; let c = mk(d, n, a.as_ptr()); if c.is_null() { return Err("OpenGL 3.3 is needed".into()); }
        cur(d, c); del(old);
        let gl = glow::Context::from_loader_function(|s| { let q = CString::new(s).unwrap(); let r = proc_(q.as_ptr()); if (r as isize) > 3 || (r as isize) < -1 { r as *const c_void } else { o.get::<unsafe extern "system" fn()>(q.as_bytes_with_nul()).map(|f| *f as *const c_void).unwrap_or(std::ptr::null()) } });
        Ok(Ctx { gl, _keep: ManuallyDrop::new(vec![u, g, o]) })
    }
}

#[cfg(all(unix, not(target_os = "macos")))]
pub fn open() -> Result<Ctx, String> {
    unsafe {
        let e = Library::new("libEGL.so.1").map_err(|x| format!("libEGL is needed: {x}"))?;
        let proc_: unsafe extern "C" fn(*const c_char) -> P = sym(&e, "eglGetProcAddress")?; let init: unsafe extern "C" fn(P, *mut c_int, *mut c_int) -> u32 = sym(&e, "eglInitialize")?; let bind: unsafe extern "C" fn(u32) -> u32 = sym(&e, "eglBindAPI")?;
        let cfg: unsafe extern "C" fn(P, *const c_int, *mut P, c_int, *mut c_int) -> u32 = sym(&e, "eglChooseConfig")?; let mk: unsafe extern "C" fn(P, P, P, *const c_int) -> P = sym(&e, "eglCreateContext")?; let cur: unsafe extern "C" fn(P, P, P, P) -> u32 = sym(&e, "eglMakeCurrent")?; let dis: unsafe extern "C" fn(P) -> P = sym(&e, "eglGetDisplay")?;
        let n = std::ptr::null_mut(); let nm = CString::new("eglGetPlatformDisplayEXT").unwrap(); let f = proc_(nm.as_ptr()); let (mut a, mut b) = (0, 0); let mut d = dis(n);
        if d.is_null() || init(d, &mut a, &mut b) == 0 { if f.is_null() { return Err("no EGL display".into()); } let g: unsafe extern "C" fn(u32, P, *const c_int) -> P = std::mem::transmute(f); d = g(0x31DD, n, std::ptr::null()); if d.is_null() || init(d, &mut a, &mut b) == 0 { return Err("no EGL display".into()); } }
        bind(0x30A2); let at = [0x3040, 8, 0x3033, 1, 0x3038]; let mut c = n; let mut k = 0; cfg(d, at.as_ptr(), &mut c, 1, &mut k); let ca = [0x3098, 3, 0x30FB, 3, 0x30FD, 1, 0x3038]; let x = mk(d, c, n, ca.as_ptr());
        if x.is_null() || cur(d, n, n, x) == 0 { return Err("OpenGL 3.3 is needed".into()); }
        let gl = glow::Context::from_loader_function(|s| { let q = CString::new(s).unwrap(); proc_(q.as_ptr()) as *const c_void }); Ok(Ctx { gl, _keep: ManuallyDrop::new(vec![e]) })
    }
}

#[cfg(target_os = "macos")]
pub fn open() -> Result<Ctx, String> {
    unsafe {
        let l = Library::new("/System/Library/Frameworks/OpenGL.framework/OpenGL").map_err(|e| e.to_string())?;
        let pf: unsafe extern "C" fn(*const u32, *mut P, *mut c_int) -> c_int = sym(&l, "CGLChoosePixelFormat")?; let mk: unsafe extern "C" fn(P, P, *mut P) -> c_int = sym(&l, "CGLCreateContext")?; let cur: unsafe extern "C" fn(P) -> c_int = sym(&l, "CGLSetCurrentContext")?;
        let a = [99u32, 0x3200, 0]; let mut p = std::ptr::null_mut(); let mut n = 0; let mut c = std::ptr::null_mut(); if pf(a.as_ptr(), &mut p, &mut n) != 0 || mk(p, std::ptr::null_mut(), &mut c) != 0 || cur(c) != 0 { return Err("OpenGL 3.3 is needed".into()); }
        let gl = glow::Context::from_loader_function(|s| { let q = CString::new(s).unwrap(); l.get::<unsafe extern "C" fn()>(q.as_bytes_with_nul()).map(|f| *f as *const c_void).unwrap_or(std::ptr::null()) }); Ok(Ctx { gl, _keep: ManuallyDrop::new(vec![l]) })
    }
}
