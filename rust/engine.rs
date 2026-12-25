//! The compositor: linear light, real motion blur, everything on the GPU.
use crate::{ctx::Ctx, feed::{Feed, Item, Key, Pic}, m3::{self, M}, media, moves, photo::{self, Maker}, plan::*, stage, store, text::Text};
use glow::HasContext;
use serde_json::Value as V;
use std::{collections::{HashMap, VecDeque}, io::{Read, Write}, process::{Command, Stdio}, sync::{atomic::{AtomicUsize, Ordering}, mpsc::sync_channel, Arc}, thread};

#[path = "layers.rs"]
mod layers;
type Tx = glow::NativeTexture;
#[derive(Clone, Copy, PartialEq)]
pub struct Fbo { fb: glow::NativeFramebuffer, t: Tx, w: i32, h: i32 }
#[derive(Clone, Copy)]
pub enum U<'a> { F(f64), I(i32), V2(f64, f64), V3([f32; 3]), V4([f32; 4]), M3(&'a M), T(Tx) }
use U::*;
struct Prog { p: glow::NativeProgram, loc: HashMap<String, Option<glow::NativeUniformLocation>>, code: String }

pub const SHADERS: [(&str, &str); 13] = [("card", include_str!("../src/eisencut/shaders/card.frag")), ("fill", include_str!("../src/eisencut/shaders/fill.frag")), ("interp", include_str!("../src/eisencut/shaders/interp.frag")), ("plate", include_str!("../src/eisencut/shaders/plate.frag")), ("textmix", include_str!("../src/eisencut/shaders/textmix.frag")), ("mix", include_str!("../src/eisencut/shaders/mix.frag")), ("impact", include_str!("../src/eisencut/shaders/impact.frag")), ("down", include_str!("../src/eisencut/shaders/down.frag")), ("up", include_str!("../src/eisencut/shaders/up.frag")), ("final", include_str!("../src/eisencut/shaders/final.frag")), ("conv", include_str!("../src/eisencut/shaders/conv.frag")), ("pack", include_str!("../src/eisencut/shaders/pack.frag")), ("glyph", include_str!("../src/eisencut/shaders/glyph.frag"))];
const COMMON: &str = include_str!("../src/eisencut/shaders/common.glsl");
const QUAD: &str = include_str!("../src/eisencut/shaders/quad.vert");
const GLYPH: &str = include_str!("../src/eisencut/shaders/glyph.vert");
/// Bytes of photographs on the graphics card.
const CARD: usize = 256 << 20;
const CUT_HEAD: &str = "in vec2 uv;out vec4 o;uniform sampler2D tA,tB;uniform float p,aspect,seed,t,amount;uniform vec2 at,dir;uniform vec3 col;\nvec3 A(vec2 u){return texture(tA,u).rgb;}\nvec3 B(vec2 u){return texture(tB,u).rgb;}\n";
const LAYERS: &str = include_str!("../src/eisencut/shaders/layers.glsl");
const FAR_FIGURE: i32 = 5;                                          // plate mode: the figure, seen by the camera of its world
const CUT_TAIL: &str = "\nvoid main(){float q=clamp(p,0.,1.);vec3 c=cut(uv,q);c=mix(A(uv),c,smoothstep(0.,.05,q));c=mix(c,B(uv),smoothstep(.95,1.,q));if(any(isnan(c))||any(isinf(c)))c=B(uv);o=vec4(max(c,0.),1.);}\n";
const FX_HEAD: &str = "in vec2 uv;out vec4 o;uniform sampler2D s;uniform sampler2D tF;uniform float e,aspect,seed,t;uniform vec2 at;uniform vec3 col;\nvec3 S(vec2 u){return texture(s,u).rgb;}\nvec4 F(vec2 u){return texture(tF,u);}\n";
const FX_TAIL: &str = "\nvoid main(){vec3 c=fx(uv,e);if(any(isnan(c))||any(isinf(c)))c=S(uv);o=vec4(max(c,0.),1.);}\n";

pub struct Engine {
    gl: Ctx, progs: HashMap<String, Prog>, vao: glow::NativeVertexArray, gvao: glow::NativeVertexArray, gvb: glow::NativeBuffer, pub plan: Arc<Plan>, w: i32, h: i32, f: Vec<Fbo>, more: Vec<Fbo>, txt: Fbo, out: Fbo, pk: Fbo, chain: Vec<(Fbo, Fbo)>, light: Vec<(Fbo, Fbo)>,
    tex: HashMap<String, (Tx, u64)>, spare: Vec<(Tx, i32, i32)>, sharp: std::collections::HashSet<Tx>, planes: HashMap<(i32, i32, u8), Tx>, ups: Vec<glow::NativeBuffer>, upn: usize, clock: u64, pub text: Vec<Text>, atlas: Vec<Tx>, photos: Vec<String>, maker: Option<Maker>, weigh: HashMap<String, usize>, now: u64, pub wrong: Option<String>, plook: V, pub looks: Vec<V>, pub ff: String, pub renderer: String, prof: Option<HashMap<String, (f64, u32)>>,
}

fn asp3(l: &V, k: &str) -> [f32; 3] { rgb(l.get(k), [0.; 3]) }

impl Engine {
    pub fn new() -> Result<Engine, String> {
        let c = crate::ctx::open()?;
        unsafe {
            let gl = &c.gl; let renderer = gl.get_parameter_string(glow::RENDERER); let vao = gl.create_vertex_array()?; gl.bind_vertex_array(Some(vao)); let vb = gl.create_buffer()?; gl.bind_buffer(glow::ARRAY_BUFFER, Some(vb)); let q: [f32; 6] = [-1., -1., 3., -1., -1., 3.]; gl.buffer_data_u8_slice(glow::ARRAY_BUFFER, bytes(&q), glow::STATIC_DRAW); gl.enable_vertex_attrib_array(0); gl.vertex_attrib_pointer_f32(0, 2, glow::FLOAT, false, 8, 0);
            let gvao = gl.create_vertex_array()?; gl.bind_vertex_array(Some(gvao)); let gvb = gl.create_buffer()?; gl.bind_buffer(glow::ARRAY_BUFFER, Some(gvb)); let mut off = 0; for (i, n) in [4, 2, 4, 4, 4].into_iter().enumerate() { gl.enable_vertex_attrib_array(i as u32); gl.vertex_attrib_pointer_f32(i as u32, n, glow::FLOAT, false, 72, off); off += n * 4; }
            gl.pixel_store_i32(glow::UNPACK_ALIGNMENT, 1); gl.pixel_store_i32(glow::PACK_ALIGNMENT, 1); gl.disable(glow::DITHER);
            let z = Fbo { fb: gl.create_framebuffer()?, t: gl.create_texture()?, w: 0, h: 0 }; let plan = Arc::new(Plan::new(&V::Null));
            let mut e = Engine { gl: c, progs: HashMap::new(), vao, gvao, gvb, plan, w: 0, h: 0, f: vec![], more: vec![], txt: z, out: z, pk: z, chain: vec![], light: vec![], tex: HashMap::new(), spare: vec![], sharp: Default::default(), planes: HashMap::new(), ups: vec![], upn: 0, clock: 0, text: vec![], atlas: vec![], photos: vec![], maker: None, weigh: HashMap::new(), now: 0, wrong: None, plook: V::Null, looks: vec![], ff: String::new(), renderer, prof: std::env::var_os("EISENCUT_PROFILE").map(|_| HashMap::new()) };
            for (n, s) in SHADERS { e.compile(n, if n == "glyph" { GLYPH } else { QUAD }, s)?; } Ok(e)
        }
    }

    fn compile(&mut self, name: &str, vs: &str, fs: &str) -> Result<(), String> {
        if self.progs.get(name).is_some_and(|p| p.code == fs) { return Ok(()); }
        unsafe {
            let gl = &self.gl.gl; let p = gl.create_program()?; for (i, n) in if vs == GLYPH { vec!["pos", "tc", "col", "fx", "box"] } else { vec!["p"] }.into_iter().enumerate() { gl.bind_attrib_location(p, i as u32, n); }
            let mut sh = vec![]; for (ty, src) in [(glow::VERTEX_SHADER, vs.to_string()), (glow::FRAGMENT_SHADER, format!("{COMMON}\n#line 1\n{fs}"))] { let s = gl.create_shader(ty)?; gl.shader_source(s, &src); gl.compile_shader(s); if !gl.get_shader_compile_status(s) { let m = gl.get_shader_info_log(s); return Err(format!("shader '{name}' does not compile: {}", m.trim())); } gl.attach_shader(p, s); sh.push(s); }
            gl.link_program(p); if !gl.get_program_link_status(p) { return Err(format!("shader '{name}' does not link: {}", gl.get_program_info_log(p).trim())); } for s in sh { gl.delete_shader(s); }
            if let Some(o) = self.progs.insert(name.into(), Prog { p, loc: HashMap::new(), code: fs.into() }) { gl.delete_program(o.p); } Ok(())
        }
    }

    fn texture(&self, w: i32, h: i32, ifmt: u32, fmt: u32, ty: u32, filter: u32) -> Tx {
        unsafe { let gl = &self.gl.gl; let t = gl.create_texture().unwrap(); gl.active_texture(glow::TEXTURE0); gl.bind_texture(glow::TEXTURE_2D, Some(t)); gl.tex_image_2d(glow::TEXTURE_2D, 0, ifmt as i32, w, h, 0, fmt, ty, None); for (k, v) in [(glow::TEXTURE_MIN_FILTER, filter), (glow::TEXTURE_MAG_FILTER, if filter == glow::NEAREST { filter } else { glow::LINEAR }), (glow::TEXTURE_WRAP_S, glow::CLAMP_TO_EDGE), (glow::TEXTURE_WRAP_T, glow::CLAMP_TO_EDGE)] { gl.tex_parameter_i32(glow::TEXTURE_2D, k, v as i32); } t }
    }
    fn fbo_of(&self, t: Tx, w: i32, h: i32) -> Fbo { unsafe { let gl = &self.gl.gl; let fb = gl.create_framebuffer().unwrap(); gl.bind_framebuffer(glow::FRAMEBUFFER, Some(fb)); gl.framebuffer_texture_2d(glow::FRAMEBUFFER, glow::COLOR_ATTACHMENT0, glow::TEXTURE_2D, Some(t), 0); Fbo { fb, t, w, h } } }
    fn fbo(&self, w: i32, h: i32, ifmt: u32, fmt: u32, ty: u32) -> Fbo { let t = self.texture(w, h, ifmt, fmt, ty, glow::LINEAR); self.fbo_of(t, w, h) }
    fn drop_fbo(&self, f: Fbo) { unsafe { self.gl.gl.delete_framebuffer(f.fb); self.gl.gl.delete_texture(f.t); } }

    /// Take a new plan. The context, shaders and, if the size is the same, the buffers and the pictures on the graphics card are kept.
    /// `photos` names the stills in the order they are shown; `maker` is asked for each when it is needed.
    pub fn load(&mut self, js: &str, atlases: Vec<Vec<u8>>, photos: Vec<String>, maker: Maker, ff: &str) -> Result<(), String> {
        let v: V = serde_json::from_str(js).map_err(|e| e.to_string())?; let plan = Plan::new(&v); let (w, h) = (plan.w as i32, plan.h as i32); self.ff = ff.into(); self.plook = v.get("_look").cloned().unwrap_or(V::Null);
        if (w, h) != (self.w, self.h) {
            unsafe { let gl = &self.gl.gl; for (_, (t, _)) in self.tex.drain() { gl.delete_texture(t); } for (t, _, _) in self.spare.drain(..) { gl.delete_texture(t); } for (_, t) in self.planes.drain() { gl.delete_texture(t); } self.sharp.clear(); self.weigh.clear(); }
            for f in std::mem::take(&mut self.f).into_iter().chain(std::mem::take(&mut self.more)).chain([self.txt, self.out, self.pk]) { self.drop_fbo(f); } for (a, b) in std::mem::take(&mut self.chain).into_iter().chain(std::mem::take(&mut self.light)) { self.drop_fbo(a); self.drop_fbo(b); }
            let hf = (glow::RGBA16F, glow::RGBA, glow::HALF_FLOAT); let mk = |s: &Engine, w, h| s.fbo(w, h, hf.0, hf.1, hf.2); self.f = (0..5).map(|_| mk(self, w, h)).collect(); self.txt = mk(self, w, h); self.out = self.fbo(w, h, glow::RGBA8, glow::RGBA, glow::UNSIGNED_BYTE); self.pk = self.fbo(w, h * 3 / 2, glow::R8, glow::RED, glow::UNSIGNED_BYTE);
            let (mut a, mut b) = (w / 2, h / 2); while a.min(b) > 6 && self.chain.len() < 7 { let q = (mk(self, a, b), mk(self, a, b)); self.chain.push(q); let l = |s: &Engine| s.fbo(a, b, glow::R11F_G11F_B10F, glow::RGB, glow::HALF_FLOAT); let q = (l(self), l(self)); self.light.push(q); a /= 2; b /= 2; } self.w = w; self.h = h;
        }
        unsafe {
            let gl = &self.gl.gl; for a in self.atlas.drain(..) { gl.delete_texture(a); } self.photos = photos; self.maker = Some(maker); self.wrong = None;
            self.text = list(&v, "text").iter().enumerate().map(|(i, s)| Text::new(s, plan.asp, i)).collect();
            let mut at = vec![]; for (t, a) in self.text.iter().zip(&atlases) { let (aw, ah) = (t.atlas.0 as i32, t.atlas.1 as i32); let x = self.texture(aw, ah, glow::R8, glow::RED, glow::UNSIGNED_BYTE, glow::LINEAR_MIPMAP_LINEAR); gl.tex_sub_image_2d(glow::TEXTURE_2D, 0, 0, 0, aw, ah, glow::RED, glow::UNSIGNED_BYTE, glow::PixelUnpackData::Slice(a)); gl.generate_mipmap(glow::TEXTURE_2D); gl.tex_parameter_f32(glow::TEXTURE_2D, 0x84FE, 8.); at.push(x); } self.atlas = at;
        }
        let cut = format!("{CUT_HEAD}{LAYERS}"); for (kind, head, tail) in [("transitions", cut.as_str(), CUT_TAIL), ("effects", FX_HEAD, FX_TAIL)] { if let Some(m) = v.get(kind).and_then(V::as_object) { for (n, q) in m { let code = q.as_str().unwrap_or(st(q, "glsl", "")); self.compile(&format!("{kind}:{n}"), QUAD, &format!("{head}\n{code}\n{tail}"))?; } } }
        self.looks = plan.clips.iter().map(|c| c.look.clone()).collect(); self.plan = Arc::new(plan); Ok(())
    }

    /// Compile someone's shader without using it, to report mistakes early.
    pub fn check(&mut self, kind: &str, code: &str) -> Result<(), String> { let cut = format!("{CUT_HEAD}{LAYERS}"); let (h, t) = if kind == "transitions" { (cut.as_str(), CUT_TAIL) } else { (FX_HEAD, FX_TAIL) }; self.compile("check", QUAD, &format!("{h}\n{code}\n{t}")) }

    fn run(&mut self, name: &str, d: Fbo, u: &[(&str, U)]) {
        let c0 = self.tick();
        unsafe {
            let gl = &self.gl.gl; let p = self.progs.get_mut(name).expect("program"); gl.use_program(Some(p.p)); gl.bind_framebuffer(glow::FRAMEBUFFER, Some(d.fb)); gl.viewport(0, 0, d.w, d.h); let mut k = 0;
            for (n, v) in u {
                let l = match p.loc.get(*n) { Some(l) => *l, None => { let l = gl.get_uniform_location(p.p, n); p.loc.insert(n.to_string(), l); l } }; if l.is_none() { continue; } let l = l.as_ref();
                match v { F(x) => gl.uniform_1_f32(l, *x as f32), I(x) => gl.uniform_1_i32(l, *x), V2(x, y) => gl.uniform_2_f32(l, *x as f32, *y as f32), V3(c) => gl.uniform_3_f32(l, c[0], c[1], c[2]), V4(c) => gl.uniform_4_f32(l, c[0], c[1], c[2], c[3]), M3(m) => gl.uniform_matrix_3_f32_slice(l, false, &m3::gl(m)), T(t) => { gl.active_texture(glow::TEXTURE0 + k); gl.bind_texture(glow::TEXTURE_2D, Some(*t)); gl.uniform_1_i32(l, k as i32); k += 1; } }
            }
            if name != "glyph" { gl.bind_vertex_array(Some(self.vao)); gl.draw_arrays(glow::TRIANGLES, 0, 3); }
        }
        self.tock(name, c0);
    }
    fn tick(&self) -> Option<std::time::Instant> { self.prof.is_some().then(|| { unsafe { self.gl.gl.finish(); } std::time::Instant::now() }) }
    fn tock(&mut self, n: &str, c: Option<std::time::Instant>) { if let (Some(c), Some(p)) = (c, self.prof.as_mut()) { unsafe { self.gl.gl.finish(); } let e = p.entry(n.into()).or_default(); e.0 += c.elapsed().as_secs_f64() * 1e3; e.1 += 1; } }
    fn clear(&self, d: Fbo, c: [f32; 4]) { unsafe { let gl = &self.gl.gl; gl.bind_framebuffer(glow::FRAMEBUFFER, Some(d.fb)); gl.clear_color(c[0], c[1], c[2], c[3]); gl.clear(glow::COLOR_BUFFER_BIT); } }
    fn srgb(&self, on: bool) { unsafe { if on { self.gl.gl.enable(glow::FRAMEBUFFER_SRGB); } else { self.gl.gl.disable(glow::FRAMEBUFFER_SRGB); } } }
    fn blend(&self, on: bool) { unsafe { let gl = &self.gl.gl; if on { gl.enable(glow::BLEND); gl.blend_func(glow::ONE, glow::ONE_MINUS_SRC_ALPHA); } else { gl.disable(glow::BLEND); } } }

    // ---------- pictures
    fn stamp(&mut self, k: &str) -> Option<Tx> { self.clock += 1; let c = self.clock; self.tex.get_mut(k).map(|q| { q.1 = c; q.0 }) }
    fn keep(&mut self, k: String, t: Tx, w: i32, h: i32) -> Tx {
        self.clock += 1; self.tex.insert(k, (t, self.clock));
        if self.tex.len() - self.weigh.len() > 14 { let o = self.tex.iter().filter(|q| !q.0.starts_with("img")).min_by_key(|q| q.1 .1).map(|q| q.0.clone()); if let Some(o) = o { if let Some((t, _)) = self.tex.remove(&o) { self.sharp.remove(&t); unsafe { if self.spare.len() < 3 && o.ends_with(&format!("|{w}x{h}")) { self.spare.push((t, w, h)); } else { self.gl.gl.delete_texture(t); } } } } } t
    }
    fn picture_tex(&mut self, w: i32, h: i32) -> Tx {
        if let Some(i) = self.spare.iter().position(|s| (s.1, s.2) == (w, h)) { return self.spare.remove(i).0; }
        let t = self.texture(w, h, glow::SRGB8_ALPHA8, glow::RGBA, glow::UNSIGNED_BYTE, glow::LINEAR_MIPMAP_LINEAR); self.mips(t); unsafe { let gl = &self.gl.gl; gl.tex_parameter_i32(glow::TEXTURE_2D, glow::TEXTURE_WRAP_S, glow::MIRRORED_REPEAT as i32); gl.tex_parameter_i32(glow::TEXTURE_2D, glow::TEXTURE_WRAP_T, glow::MIRRORED_REPEAT as i32); gl.tex_parameter_f32(glow::TEXTURE_2D, 0x84FE, 2.); } t
    }
    fn mips(&self, t: Tx) { unsafe { let gl = &self.gl.gl; gl.active_texture(glow::TEXTURE0); gl.bind_texture(glow::TEXTURE_2D, Some(t)); gl.generate_mipmap(glow::TEXTURE_2D); } }
    /// Mipmaps are made once, and only for pictures that are drawn directly.
    fn mipped(&mut self, t: Tx) -> Tx { if self.sharp.insert(t) { let c = self.tick(); self.mips(t); self.tock("mipmaps", c); } t }
    fn plane(&mut self, w: i32, h: i32, n: u8, d: &[u8]) -> Tx {
        let t = match self.planes.get(&(w, h, n)) { Some(t) => *t, None => { let t = self.texture(w, h, glow::R8, glow::RED, glow::UNSIGNED_BYTE, glow::LINEAR); self.planes.insert((w, h, n), t); t } };
        let c = self.tick(); unsafe { let gl = &self.gl.gl; if self.ups.len() < 8 { self.ups.push(gl.create_buffer().unwrap()); } self.upn = (self.upn + 1) % self.ups.len(); gl.bind_buffer(glow::PIXEL_UNPACK_BUFFER, Some(self.ups[self.upn])); gl.buffer_data_u8_slice(glow::PIXEL_UNPACK_BUFFER, d, glow::STREAM_DRAW); gl.active_texture(glow::TEXTURE0); gl.bind_texture(glow::TEXTURE_2D, Some(t)); gl.tex_sub_image_2d(glow::TEXTURE_2D, 0, 0, 0, w, h, glow::RED, glow::UNSIGNED_BYTE, glow::PixelUnpackData::BufferOffset(0)); gl.bind_buffer(glow::PIXEL_UNPACK_BUFFER, None); } self.tock("upload", c); t
    }
    fn still(&mut self, key: &str) -> Option<Tx> {
        let k = format!("img:{key}"); if let Some(t) = self.stamp(&k) { return Some(t); } let make = self.maker.clone()?; let name = key.strip_suffix(":bg").unwrap_or(key);
        if let Some(n) = self.photos.iter().position(|p| p == name) { for q in self.photos[n + 1..].iter().filter(|q| *q != name && !self.weigh.contains_key(&format!("img:{q}"))).take(2) { photo::soon(q, &make); } }
        let im = match photo::get(key, &make) { Ok(i) => i?, Err(e) => { self.wrong = Some(e); return None; } }; let (w, h) = (im.w as i32, im.h as i32);
        while self.weigh.values().sum::<usize>() + im.p.len() > CARD { let Some(o) = self.tex.iter().filter(|q| self.weigh.contains_key(q.0) && q.1 .1 <= self.now).min_by_key(|q| q.1 .1).map(|q| q.0.clone()) else { break }; self.weigh.remove(&o); if let Some((t, _)) = self.tex.remove(&o) { self.sharp.remove(&t); unsafe { self.gl.gl.delete_texture(t); } } }       // never one that this very picture uses
        let t = self.picture_tex(w, h);
        unsafe { let gl = &self.gl.gl; gl.bind_texture(glow::TEXTURE_2D, Some(t)); gl.tex_sub_image_2d(glow::TEXTURE_2D, 0, 0, 0, w, h, glow::RGBA, glow::UNSIGNED_BYTE, glow::PixelUnpackData::Slice(&im.p)); } self.mips(t); self.clock += 1; self.weigh.insert(k.clone(), im.p.len()); self.tex.insert(k, (t, self.clock)); Some(t)
    }
    /// Pictures stay on the card from one plan to the next, so their names must say everything they depend on.
    fn source(&self, s: &media::Src) -> String { format!("{}{}{}", s.name(), s.full as u8, s.bt709 as u8) }
    /// The mask a picture was uploaded with, if it had one.
    fn with(s: &media::Src, matte: bool, p: &Pic) -> String { if matte && p.matte.is_some() { format!("{}{}", s.matte.as_deref().unwrap_or(""), store::age()) } else { String::new() } }
    fn upload(&mut self, s: &media::Src, p: &Pic, matte: bool) -> Tx {
        let (w, h, tw, th) = (s.w as i32, s.h as i32, s.tw as i32, s.th as i32); let k = format!("{}:{}:{}|{tw}x{th}", self.source(s), p.i, Self::with(s, matte, p)); if let Some(t) = self.stamp(&k) { return t; }
        let n = s.w * s.h; let (cw, ch) = (w / 2, h / 2); let y = self.plane(w, h, 0, &p.yuv[..n]); let u = self.plane(cw, ch, 1, &p.yuv[n..n + n / 4]); let v = self.plane(cw, ch, 2, &p.yuv[n + n / 4..]); let (m, has) = match (&p.matte, matte) { (Some(m), true) => (self.plane(m.0 as i32, m.1 as i32, 3, &m.2), 1), (None, true) => (y, 2), _ => (y, 0) };
        let t = self.picture_tex(tw, th); let f = self.fbo_of(t, tw, th); self.srgb(true); self.run("conv", f, &[("py", T(y)), ("pu", T(u)), ("pv", T(v)), ("pm", T(m)), ("full", I(s.full as i32)), ("b709", I(s.bt709 as i32)), ("hasm", I(has))]); unsafe { self.gl.gl.delete_framebuffer(f.fb); } self.srgb(false); self.keep(k, t, tw, th)
    }
    /// The clip's frame as a texture; slow parts get real in-between frames.
    fn picture(&mut self, k: Key, it: &HashMap<Key, Item>) -> Option<Tx> {
        let pl = self.plan.clone(); let s = pl.clip(k).src.as_ref()?; if s.image { return self.still(&s.key); }
        let i = it.get(&k)?; let a = self.upload(s, i.a.as_ref()?, i.w.matte); let b = match &i.b { Some(b) => self.upload(s, b, i.w.matte), None => return Some(self.mipped(a)) };
        let (w, h) = (s.tw as i32, s.th as i32); let key = format!("{}:{}~{:.3}:{}:{}|{w}x{h}", self.source(s), i.w.a, i.w.f, Self::with(s, i.w.matte, i.a.as_ref()?), i.w.flow as u8); if let Some(t) = self.stamp(&key) { return Some(self.mipped(t)); }
        let mut u = vec![("a", T(a)), ("b", T(b)), ("f", F(i.w.f)), ("mode", I(i.flow.is_some() as i32))];
        if let Some(j) = &i.flow { let c = self.tick(); let q = j.get(); self.tock("waiting for flow", c); for (n, name, d) in [(4u8, "fa", &q.2), (5, "fb", &q.3)] { let (fw, fh) = (q.0 as i32, q.1 as i32); let t = match self.planes.get(&(fw, fh, n)) { Some(t) => *t, None => { let t = self.texture(fw, fh, glow::RG32F, glow::RG, glow::FLOAT, glow::LINEAR); self.planes.insert((fw, fh, n), t); t } }; unsafe { let gl = &self.gl.gl; gl.active_texture(glow::TEXTURE0); gl.bind_texture(glow::TEXTURE_2D, Some(t)); gl.tex_sub_image_2d(glow::TEXTURE_2D, 0, 0, 0, fw, fh, glow::RG, glow::FLOAT, glow::PixelUnpackData::Slice(bytes(d))); } u.push((name, T(t))); } }
        let t = self.picture_tex(w, h); let f = self.fbo_of(t, w, h); self.srgb(true); self.run("interp", f, &u); self.srgb(false); unsafe { self.gl.gl.delete_framebuffer(f.fb); } self.keep(key, t, w, h); Some(self.mipped(t))
    }

    fn grade<'a>(&self, l: &V, c: &Clip) -> Vec<(&'static str, U<'a>)> {
        let auto = if c.src.is_some() { (2.2 * (0.36 / c.light.max(0.04)).log2() * self.plan.matching * 0.55).clamp(-0.3, 1.) } else { 0. };
        let mut u = vec![("ex", F(f(l, "ex", 0.) + auto))]; for k in ["con", "piv", "sat", "temp", "tint", "lift", "crisp", "hue", "split", "duo"] { u.push((k, F(f(l, k, if k == "piv" { 0.42 } else if k == "sat" { 1. } else { 0. })))); } for k in ["shA", "hiA", "d0", "d1", "d2"] { u.push((k, V3(asp3(l, k)))); }
        let cv = list(l, "curve"); u.push(("curved", F((cv.len() == 8) as i32 as f64))); if cv.len() == 8 { for (k, q) in ["cv0", "cv1", "cv2", "cv3", "cv4", "cv5", "cv6", "cv7"].into_iter().zip(cv) { u.push((k, V3(std::array::from_fn(|j| q.get(j).and_then(V::as_f64).unwrap_or(0.) as f32)))); } } u
    }

    fn plate(&mut self, i: usize, t: f64, d: Fbo, mode: i32, blur: f64, tint: [f32; 4], tex: Option<Tx>, it: &HashMap<Key, Item>) {
        let pl = self.plan.clone(); let c = &pl.clips[i]; let Some(tx) = tex.or_else(|| self.picture((i, 0), it)) else { if mode == 0 { self.clear(d, [0., 0., 0., 1.]); } return; }; let h = pl.shutter / 2.; let m = [-h, 0., h].map(|s| pl.view(i, t + s, mode == 1)); let mode = if mode == FAR_FIGURE { 1 } else { mode };
        let mut mv = 0f64; for x in [-1., 0., 1.] { for y in [-1., 0., 1.] { let p = m.map(|q| m3::at(&q, x * pl.asp / 2., y / 2.)); mv = mv.max((p[0].0 - p[2].0).abs()).max((p[0].1 - p[2].1).abs()).max((p[0].0 - p[1].0).abs()).max((p[0].1 - p[1].1).abs()); } } mv *= pl.h as f64;
        let base = if pl.fin { 24 } else { 12 }; let mut taps = ((mv / 2.8) as i32).clamp(1, base * if mv > 160. { 3 } else if mv > 60. { 2 } else { 1 }); if blur > 0.002 { taps = taps.max(if pl.fin { 44 } else { 24 }); }
        let n = V::Null; let s = c.c.get("subject").unwrap_or(&n); let bg = st(s, "bg", ""); let on = mode == 0 && s.is_object(); let am = |d| f(s, "bg_amount", d); let rim = f(s, "rim", 0.); let rc = lin(rgb(s.get("rim_color"), [1.; 3]));
        let mut u = vec![("src", T(tx)), ("M0", M3(&m[0])), ("M1", M3(&m[1])), ("M2", M3(&m[2])), ("aspect", F(pl.asp)), ("seed", F((t * 7.13) % 1.)), ("taps", I(taps)), ("edge", I((st(&c.c, "fit", "") == "contain" || c.src.as_ref().unwrap().alpha) as i32)), ("mode", I(mode)), ("defocus", F(blur)), ("tintw", V4(tint)), ("clipr", V4([0., 0., 1., 1.])), ("alpha", F(1.)),
            ("bgmix", F(if on && bg.starts_with('#') { am(1.) } else { 0. })), ("bgcol", V3(if bg.starts_with('#') { lin(rgb(s.get("bg"), [0.; 3])) } else { [0.; 3] })), ("bgdim", F(if on && bg == "dim" { am(0.8) } else { 0. })), ("bgduo", F(if on && bg == "duo" { am(0.9) } else { 0. })), ("rim", V4(if on { [rc[0], rc[1], rc[2], rim as f32] } else { [0.; 4] }))];
        u.extend(self.grade(&self.looks[i], c)); if mode == 1 { self.blend(true); } self.run("plate", d, &u); if mode == 1 { self.blend(false); }
    }

    /// Tiles and layers that arrive one after another on the beat.
    fn panes(&mut self, i: usize, t: f64, d: Fbo, it: &HashMap<Key, Item>) {
        let pl = self.plan.clone(); let c = &pl.clips[i];
        for (k, p) in c.panes.iter().enumerate() {
            let dur = f(&p.c, "dur", 0.32).max(1e-3); let q = (t - p.t0) / dur; if q <= 0. { continue; } let Some(tx) = self.picture((i, k + 1), it) else { continue }; let r = arr(&p.c, "rect"); let r = [r[0], r[1], r[2], r[3]]; let off = match st(&p.c, "from", ["up", "down", "left", "right"][k % 4]) { "up" => (0., -1.1), "down" => (0., 1.1), "left" => (-1.1, 0.), "right" => (1.1, 0.), _ => (0., 0.) };
            let e = |t: f64| 1. - (1. - ((t - p.t0) / dur).clamp(0., 1.)).powi(5); let out = |t: f64| { let z = (t - (p.t1 - 0.22)) / 0.22; if st(&p.c, "to", "") == "" { 0. } else { z.clamp(0., 1.).powi(3) } }; let to = match st(&p.c, "to", "") { "up" => (0., -1.1), "down" => (0., 1.1), "left" => (-1.1, 0.), "right" => (1.1, 0.), _ => (0., 0.) };
            let place = |t: f64| [r[0] + off.0 * (1. - e(t)) + to.0 * out(t), r[1] + off.1 * (1. - e(t)) + to.1 * out(t), r[2], r[3]]; let hs = pl.shutter / 2.; let m = [-hs, 0., hs].map(|s| pl.pane_view(p, t + s, place(t + s))); let z = place(t); let al = p.src.as_ref().map(|s| s.alpha).unwrap_or(false); let g = f(&p.c, "gap", if al { 0. } else { 0.004 }); let ga = g / pl.asp;
            let cl = if al { [-1f32, -1., 2., 2.] } else { [(z[0] + ga) as f32, (z[1] + g) as f32, (z[0] + z[2] - ga) as f32, (z[1] + z[3] - g) as f32] }; let fl = (1. - q).max(0.).powi(2) * f(&p.c, "flash", if al { 0. } else { 1. }); let op = f(&p.c, "opacity", 1.) * if off == (0., 0.) { q.min(1.) } else { 1. };
            let mut u = vec![("src", T(tx)), ("M0", M3(&m[0])), ("M1", M3(&m[1])), ("M2", M3(&m[2])), ("aspect", F(pl.asp)), ("seed", F(t % 1.)), ("taps", I(if q < 1. || out(t) > 0. { if pl.fin { 24 } else { 12 } } else { 1 })), ("edge", I(al as i32)), ("mode", I(if al { 3 } else { 2 })), ("defocus", F(0.)), ("tintw", V4([1.4, 1.4, 1.4, fl as f32])), ("clipr", V4(cl)), ("alpha", F(op)), ("bgmix", F(0.)), ("bgdim", F(0.)), ("bgduo", F(0.)), ("rim", V4([0.; 4]))];
            u.extend(self.grade(&p.look, p)); self.blend(true); self.run("plate", d, &u); self.blend(false);
        }
    }

    /// Pictures that float over the edit, the far ones first.
    fn pictures(&mut self, t: f64, over: bool, d: Fbo, it: &HashMap<Key, Item>) {
        let pl = self.plan.clone(); let n = pl.clips.len(); let nul = V::Null; let hs = pl.shutter / 2.; let mut all = vec![];
        for (j, c) in pl.pictures.iter().enumerate() {
            if t < c.t0 || t >= c.t1 || (st(&c.c, "layer", "under") == "over") != over { continue; }
            let g = pl.groups.get(st(&c.c, "group", "")).unwrap_or(&nul); let pose = |t: f64| { let p = stage::pose(&c.c, t, pl.asp, 0.4, j as f64 * 3.7); if g.is_null() { p } else { stage::carried(p, stage::pose(g, t, pl.asp, 1., 0.)) } }; all.push((j, pose(t - hs), pose(t), pose(t + hs)));
        }
        all.sort_by(|a, b| b.2.at[2].partial_cmp(&a.2.at[2]).unwrap_or(std::cmp::Ordering::Equal));
        for (j, a, p, z) in all {
            if p.opacity <= 0.002 || p.size <= 0.002 { continue; } let c = &pl.pictures[j]; let q = &c.c; let part = stage::part(q); let ar = c.sa * (part[2] - part[0]) / (part[3] - part[1]).max(1e-6); let bx = (p.size * ar, p.size); let fo = f(q, "follow", 1.); let w = |t: f64| { let m = pl.world(t); let mut o = m3::I; for i in 0..3 { for k in 0..3 { o[i][k] += (m[i][k] - o[i][k]) * fo; } } o };
            let m = [(a, t - hs), (p, t), (z, t + hs)].map(|(p, t)| m3::mul(&w(t), &stage::onto(&p))); let fr = q.get("frame").unwrap_or(&nul); let bw = if fr.is_null() { 0. } else { f(fr, "width", if fr.is_string() { 0.09 } else { 0.03 }) * p.size }; let sh = stage::shadow(q); let sh = sh.map(|v| v * p.size / 0.5); let glow_ = f(q, "glow", 0.); let more = bw + if glow_ > 0. { 0.2 } else { 0. } + if sh[3] > 0. { sh[2] + sh[0].abs().max(sh[1].abs()) } else { 0. };
            let mut lo = (f64::MAX, f64::MAX); let mut hi = (f64::MIN, f64::MIN); let mut mv = 0f64; let mut gone = false; for (sx, sy) in [(-1., -1.), (1., -1.), (1., 1.), (-1., 1.)] { let k = m.map(|m| stage::at(&m, sx * (bx.0 / 2. + more), sy * (bx.1 / 2. + more))); let [Some(k0), Some(k1), Some(k2)] = k else { gone = true; break }; for k in [k0, k1, k2] { lo = (lo.0.min(k.0), lo.1.min(k.1)); hi = (hi.0.max(k.0), hi.1.max(k.1)); } mv = mv.max((k0.0 - k2.0).abs()).max((k0.1 - k2.1).abs()); } if gone { continue; }
            let bl = p.blur; let (h, wd) = (self.h as f64, self.w as f64); let (x0, y0, x1, y1) = ((((lo.0 - bl) / pl.asp + 0.5) * wd - 2.).max(0.), ((lo.1 - bl + 0.5) * h - 2.).max(0.), (((hi.0 + bl) / pl.asp + 0.5) * wd + 2.).min(wd), ((hi.1 + bl + 0.5) * h + 2.).min(h)); if x1 <= x0 || y1 <= y0 { continue; }
            let Some(tx) = self.picture((n, j + 1), it) else { continue }; let taps = (((mv * h) / 2.8) as i32).clamp(1, if pl.fin { 28 } else { 12 }).max(if bl > 0.002 { if pl.fin { 40 } else { 20 } } else { 1 }); let ks = st(q, "key", ""); let key = match ks { "black" => 1, "white" => 2, s if s.starts_with('#') => 3, _ => 0 }; let src = c.src.as_ref().unwrap(); let cutout = src.alpha || ks == "figure"; let l = q.get("look").unwrap_or(&nul); let cut = key != 0 || cutout;
            let style = match fr.as_str().unwrap_or(st(fr, "type", "plain")) { "gold" => 1, "wood" => 2, "paper" => 3, _ => 0 }; let bc = lin(rgb(fr.get("color"), [0.96, 0.95, 0.92])); let gc = lin(rgb(q.get("glow_color"), [1., 0.9, 0.7])); let inv = m.map(|m| m3::inv(&m)); let u = [("src", T(tx)), ("M0", M3(&inv[0])), ("M1", M3(&inv[1])), ("M2", M3(&inv[2])), ("aspect", F(pl.asp)), ("seed", F((t * 7.13) % 1.)), ("taps", I(taps)), ("key", I(key)), ("style", I(style)), ("box", V2(bx.0, bx.1)), ("part", V4(part.map(|v| v as f32))), ("shadow", V4(if key == 1 { [0.; 4] } else { sh.map(|v| v as f32) })), ("keyc", V3(rgb(q.get("key"), [0.; 3]))), ("bcol", V3(bc)), ("gcol", V3(gc)), ("soft", F(f(q, "soft", if key == 3 { 0.12 } else { 0.35 }))), ("radius", F(f(q, "radius", 0.))), ("border", F(bw)), ("alpha", F(p.opacity)), ("defocus", F(bl)), ("glow", F(glow_)), ("ex", F(f(l, "ex", 0.))), ("con", F(f(l, "con", 0.))), ("sat", F(f(l, "sat", 1.))), ("temp", F(f(l, "temp", 0.))), ("sharp", F(if cut { -1. } else { 0.4 }))];
            unsafe { let gl = &self.gl.gl; gl.enable(glow::SCISSOR_TEST); gl.scissor(x0 as i32, y0 as i32, (x1 - x0).ceil() as i32, (y1 - y0).ceil() as i32); } self.blend(true); self.run("card", d, &u); self.blend(false); unsafe { self.gl.gl.disable(glow::SCISSOR_TEST); }
        }
    }

    // ---------- type
    fn draw_text(&mut self, k: usize, t: f64, s: Tx, d: Fbo, ghost: Option<(f64, Tx)>) -> bool {
        let w = self.plan.world(t); let l = &self.text[k]; if l.atlas.0 == 0 { return false; } let fo = f(&l.s, "follow", 0.5); let mut cam = [[0.; 3]; 3]; for i in 0..3 { for j in 0..3 { cam[i][j] = m3::I[i][j] * (1. - fo) + w[i][j] * fo; } } if let Some(m) = l.pinned(t) { cam = m; }
        let v = l.verts(t, &cam); if v.is_empty() { return false; } let (ol, glow_, sh, ah) = (f(&l.s, "outline", 0.), f(&l.s, "glow", 0.35), f(&l.s, "shadow", 0.35), l.atlas.1 as f64); let bl = match st(&l.s, "blend", "normal") { "light" => 1, "difference" => 2, "glass" => 3, _ => 0 }; let (ol, glow_, sh) = if ghost.is_some() { (f(&l.s, "ghost_width", 3.2), 0., 0.) } else { (ol, glow_, sh) }; let bl = if ghost.is_some() { 0 } else { bl }; let gc = l.s.get("glow_color").filter(|v| !v.is_null()).map(|c| lin(rgb(Some(c), [1.; 3])));
        let x = self.txt; self.clear(x, [0.; 4]); self.blend(true); let a = self.atlas[k]; self.run("glyph", x, &[("atlas", T(a)), ("figure", T(ghost.map_or(a, |g| g.1))), ("only", F(ghost.is_some() as i32 as f64)), ("outline", F(ol * ah / 400.))]);
        unsafe { let gl = &self.gl.gl; gl.bind_vertex_array(Some(self.gvao)); gl.bind_buffer(glow::ARRAY_BUFFER, Some(self.gvb)); gl.buffer_data_u8_slice(glow::ARRAY_BUFFER, bytes(&v), glow::STREAM_DRAW); gl.draw_arrays(glow::TRIANGLES, 0, (v.len() / 18) as i32); } self.blend(false);
        let g = if glow_ > 0. || sh > 0. { self.blur(x.t, if self.h > 700 { 4 } else { 3 }, 0., 0) } else { x.t };
        self.run("textmix", d, &[("scene", T(s)), ("txt", T(x.t)), ("glow", T(g)), ("blend", I(bl)), ("glowAmt", F(glow_)), ("shadow", F(sh)), ("opacity", F(ghost.map_or(1., |g| g.0))), ("glowCol", V3(gc.unwrap_or([1.; 3]))), ("ownGlow", F(if gc.is_some() { 0. } else { 1. }))]); true
    }
    fn blur(&mut self, tex: Tx, n: usize, thr: f64, first: i32) -> Tx {
        let n = n.min(self.chain.len()); let z = if first == 1 && self.h > 400 { 1 } else { 0 }; let mut s = tex; for k in z..n { let d = if first == 1 { self.light[k].0 } else { self.chain[k].0 }; self.run("down", d, &[("s", T(s)), ("thr", F(thr)), ("first", I(if k == z { first + z as i32 } else { 0 }))]); s = d.t; }
        for k in (z..n.saturating_sub(1)).rev() { let (b, d) = if first == 1 { self.light[k] } else { self.chain[k] }; self.run("up", d, &[("s", T(s)), ("base", T(b.t)), ("k", F(0.72))]); s = d.t; } s
    }

    // ---------- one shot with everything that lives inside it
    fn scene(&mut self, i: usize, t: f64, d: Fbo, tmp: Fbo, blur: f64, tint: [f32; 4], it: &HashMap<Key, Item>) -> (Fbo, Fbo) {
        let pl = self.plan.clone(); let c = &pl.clips[i]; let (mut a, mut b) = (d, tmp); let be: Vec<usize> = (0..self.text.len()).filter(|k| { let l = &self.text[*k]; l.behind && l.t0 <= t && t < l.t1 }).collect(); let n = V::Null; let s = c.c.get("subject").unwrap_or(&n); let mut has = false;
        if let Some(src) = &c.src {
            has = src.alpha || src.matte.is_some(); let soft = f(s, "bg_blur", 0.) * 0.02; let far = f(&c.c, "depth", 0.) != 0.; let deep = far && src.image; let back = if deep { self.still(&format!("{}:bg", src.key)) } else { None };
            if far && !src.image && has { self.deep(i, t, a, blur + soft, tint, be.is_empty(), it); } else { self.plate(i, t, a, 0, blur + soft, tint, back, it); } if (soft > 0. || back.is_some()) && be.is_empty() { self.plate(i, t, a, 1, blur, tint, None, it); }
        } else { let q = lin(c.color); self.clear(a, [q[0], q[1], q[2], 1.]); }
        if !c.panes.is_empty() { self.panes(i, t, a, it); }
        let mut drew = false; for &k in &be { if self.draw_text(k, t, a.t, b, None) { std::mem::swap(&mut a, &mut b); drew = true; } }
        if drew && has { let no_tint = [1., 1., 1., 0.]; self.plate(i, t, a, 1, blur, tint, None, it); for &k in &be { let g = f(&self.text[k].s, "ghost", 0.); if g <= 0. { continue; } self.clear(b, [0.; 4]); self.plate(i, t, b, 1, 0., no_tint, None, it); if self.draw_text(k, t, a.t, b, Some((g, b.t))) { std::mem::swap(&mut a, &mut b); } } } (a, b)
    }

    /// Draw the finished picture at t into `out`.
    fn frame(&mut self, t: f64, it: &HashMap<Key, Item>) {
        self.now = self.clock;
        let pl = self.plan.clone(); let n = pl.clips.len(); if n == 0 { self.clear(self.out, [0.; 4]); return; } let t = t.clamp(0., (pl.dur - 1e-4).max(0.)); let no = [1f32, 1., 1., 0.]; let (mut white, mut black, mut neg, mut edge) = (0f64, 0f64, 0f64, 0f64); let i = match pl.at(t) { Some(i) => i, None => { black = 1.; pl.clips.iter().rposition(|c| c.t0 <= t).unwrap_or(0) } };
        let fb = self.f.clone(); let (fa, fb_, fc, fd, fe) = (fb[0], fb[1], fb[2], fb[3], fb[4]); let (mut a, mut b); let act = pl.active(t); let half = V2(0.5, 0.5); let nul = V::Null;
        if let Some((j, w)) = &act {
            let j = *j; let cut = pl.clips[j].c.get("cut").unwrap_or(&nul); let k = pl.clips[j].cut.as_str(); let p = (t - w.a) / (w.b - w.a).max(1e-6); let tc = pl.clips[j].t0; let q = ((t - tc).abs() / (if t < tc { tc - w.a } else { w.b - tc }).max(1e-6)).min(1.); let dir = match st(cut, "dir", "down") { "left" => (-1., 0.), "right" => (1., 0.), "up" => (0., -1.), _ => (0., 1.) }; let col = lin(rgb(cut.get("color"), [1., 0.851, 0.69])); let seed = (j as f64 * 0.37) % 1.;
            if pl.custom.contains_key(k) || blend(k).is_some() {
                let (x, y) = self.scene(j - 1, t, fa, fb_, 0., no, it); let (u, v) = self.scene(j, t, fc, fd, 0., no, it); let cu = pl.custom.contains_key(k); let ly = if cu { self.layers(j, t, &pl.custom[k], (x, y), (u, v), it) } else { [x.t, x.t, u.t, u.t] }; let aim = moves::aim(cut, t, tc); let at = [aim[0], aim[1]]; let to = xy(cut, "to", [0.5, 0.5]); let bx = |n: &str| { let b = arr(cut, n); V4(if b.len() > 3 { [b[0] as f32, b[1] as f32, b[2] as f32, b[3] as f32] } else { [0.5, 0.5, 0.6, 0.] }) }; let name = if cu { format!("transitions:{k}") } else { "mix".into() };
                self.run(&name, fe, &[("A", T(x.t)), ("B", T(u.t)), ("tA", T(x.t)), ("tB", T(u.t)), ("tFA", T(ly[0])), ("tWA", T(ly[1])), ("tFB", T(ly[2])), ("tWB", T(ly[3])), ("mid", F((tc - w.a) / (w.b - w.a).max(1e-6))), ("dp", F(pl.shutter / (w.b - w.a).max(1e-6))), ("rad", F(aim[2])), ("to", V2(to[0], to[1])), ("boxA", bx("a")), ("boxB", bx("b")), ("kind", I(blend(k).unwrap_or(0))), ("p", F(p)), ("aspect", F(pl.asp)), ("seed", F(seed)), ("t", F(t)), ("amount", F(f(cut, "amount", 1.))), ("at", V2(at[0], at[1])), ("dir", V2(dir.0, dir.1)), ("col", V3(col)), ("soft", F(f(cut, "soft", 0.5)))]); a = fe; b = y;
            } else { match k {
                "subject" => { let q = (t - tc) / (w.b - tc).max(1e-6); if q < 0.62 { let (x, y) = self.scene(j - 1, t, fa, fb_, 0., no, it); self.run("impact", y, &[("s", T(x.t)), ("neg", F(0.)), ("ink", F(0.)), ("edgeA", F(0.)), ("rgb", F(0.)), ("radial", F(0.)), ("glitch", F(0.)), ("aspect", F(pl.asp)), ("seed", F(0.)), ("at", half)]); a = y; b = x; let g = (1. - q / 0.28).max(0.); self.plate(j, t, a, 1, 0., [1.5, 1.5, 1.5, if q > 0.14 { g.sqrt() as f32 } else { 1. }], None, it); } else { (a, b) = self.scene(j, t, fa, fb_, 0., no, it); white = (0.75 * (1. - (q - 0.62) / 0.38)).max(0.).powf(1.6); } }
                "flash" => { (a, b) = self.scene(j, t, fa, fb_, 0., no, it); white = (1. - p).max(0.).powf(2.2) * f(cut, "amount", 0.9); }
                "dip" => { (a, b) = self.scene(if t >= tc { j } else { j - 1 }, t, fa, fb_, 0.045 * (1. - q).powi(2), no, it); black = if q > 0.06 { (1. - q).powf(1.5) } else { 1. }; }
                "defocus" => { let m = 0.05 * (1. - q).powf(1.5); if q < 0.45 { let (x, y) = self.scene(j - 1, t, fa, fb_, m, no, it); let (u, _) = self.scene(j, t, fc, fd, m, no, it); let p = 0.5 + 0.5 * (t - tc) / (0.45 * if t < tc { tc - w.a } else { w.b - tc }).max(1e-6); self.run("mix", fe, &[("A", T(x.t)), ("B", T(u.t)), ("kind", I(0)), ("p", F(p)), ("aspect", F(pl.asp)), ("seed", F(0.)), ("at", half), ("dir", V2(0., 1.)), ("col", V3([0.; 3])), ("soft", F(0.))]); a = fe; b = y; } else { (a, b) = self.scene(if t >= tc { j } else { j - 1 }, t, fa, fb_, m, no, it); } }
                _ => { (a, b) = self.scene(j, t, fa, fb_, 0., no, it); let x = ((t - tc) * 24. + 0.01) as i32; if x < 2 { neg = 1.; } else if x == 2 { edge = 1.; } }
            } }
        } else { (a, b) = self.scene(i, t, fa, fb_, 0., no, it); }
        if !pl.pictures.is_empty() { self.pictures(t, false, a, it); }
        // accents
        let c = &pl.clips[i]; let (mut rg, mut rad, mut gli, mut ink, mut expo) = (0f64, 0f64, 0f64, 0f64, 0f64); let mut fl = pl.flare; let mut at = [0.5, 0.5]; let mut ic = (rgb(Some(&"#0a0a0c".into()), [0.; 3]), rgb(Some(&"#e9e6df".into()), [1.; 3])); let mut fx: Vec<(String, f64, V)> = vec![];
        match c.c.get("fx") { Some(V::Array(l)) => for x in l { fx.push((x.as_str().unwrap_or(st(x, "type", "")).into(), f(x, "amount", 1.), x.clone())); }, Some(x) if !x.is_null() => fx.push((x.as_str().unwrap_or(st(x, "type", "")).into(), f(x, "amount", 1.), x.clone())), _ => {} }
        for h in &pl.hits {
            let k = st(h, "type", ""); let d = f(h, "dur", match k { "negative" | "edge" => 0.085, "ink" => 0.125, "black" => 0.1, "strobe" => 0.4, _ => 0.3 }); let q = t - f(h, "t", 0.); let am = f(h, "amount", 1.); if q < -1e-6 || q >= d { continue; } let e = (1. - q / d).powi(2);
            match k { "flash" => white = white.max(e * am * 0.85), "negative" => neg = neg.max(am), "ink" => { ink = ink.max(am); let l = list(h, "colors"); if l.len() > 1 { ic = (rgb(l.first(), [0.; 3]), rgb(l.last(), [1.; 3])); } } "edge" => edge = edge.max(am), "rgb" => rg = rg.max(e * am), "radial" => { rad = rad.max(e * am * 0.5); at = xy(h, "at", at); } "glitch" => gli = gli.max(e * am), "black" => black = black.max(am), "dim" => expo -= 1.6 * am * (1. - (2. * q / d - 1.).abs()), "flare" => fl += e * am, "strobe" => white = white.max(am * 0.6 * (((q * 24.) as i64 % 4 < 2) as u8 as f64)), "punch" | "shake" => {} _ => fx.push((k.into(), e * am, h.clone())) }
        }
        let seed = (((t * 24.) as i64) as f64 * 0.173) % 1.;
        if neg + edge + ink + rg + rad + gli > 0. { let d = if a != fe { fe } else { fa }; self.run("impact", d, &[("s", T(a.t)), ("neg", F(neg)), ("ink", F(ink)), ("edgeA", F(edge)), ("rgb", F(rg)), ("radial", F(rad)), ("glitch", F(gli)), ("aspect", F(pl.asp)), ("seed", F(seed)), ("at", V2(at[0], at[1])), ("inkA", V3(lin(ic.0))), ("inkB", V3(lin(ic.1)))]); if b == d { b = fd; } a = d; }
        for (k, e, x) in fx { let n = format!("effects:{k}"); if !self.progs.contains_key(&n) || e <= 0.001 { continue; } let d = *fb.iter().find(|f| **f != a).unwrap(); let at = xy(&x, "at", [0.5, 0.5]); let fig = if pl.around.contains(&k) { self.figure_now(i, t, it) } else { a.t }; self.run(&n, d, &[("s", T(a.t)), ("tF", T(fig)), ("e", F(e)), ("aspect", F(pl.asp)), ("seed", F(seed)), ("t", F(t)), ("at", V2(at[0], at[1])), ("col", V3(lin(rgb(x.get("color"), [1.; 3]))))]); a = d; }
        for k in 0..self.text.len() { let l = &self.text[k]; if !l.behind && l.t0 <= t && t < l.t1 { let d = *fb.iter().find(|f| **f != a).unwrap(); if self.draw_text(k, t, a.t, d, None) { a = d; } } } let _ = b;
        if !pl.pictures.is_empty() { self.pictures(t, true, a, it); }
        // look: follow the clip on screen
        let l = if self.looks[i].is_null() { self.plook.clone() } else { self.looks[i].clone() }; let card = c.src.is_none() && c.panes.is_empty() && act.is_none(); let q = |k: &str| if card && ["dust", "embers", "leak"].contains(&k) { 0. } else if card && k == "grain" { f(&l, k, 0.) * 0.3 } else { f(&l, k, 0.) }; let bl = self.blur(a.t, 7, 0.7, 1); let nc = self.chain.len(); let wd = self.light[4.min(nc - 1)]; let wide = if nc > 5 { wd.1.t } else { wd.0.t }; let br = arr(&l, "bars"); let (b0, b1) = if br.len() > 1 { (br[0], br[1]) } else { (f(&l, "bars", 0.), 0.) };
        let sg = ((t * pl.fps.min(24.)).round() * 0.6180339) % 1.; let o = self.out;
        self.run("final", o, &[("s", T(a.t)), ("bloom", T(bl)), ("wide", T(wide)), ("bloomA", F(0.16 * q("bloom"))), ("halA", F(0.09 * q("halation"))), ("halC", V3(lin(asp3(&l, "halC")))), ("grain", F(q("grain"))), ("vig", F(q("vignette"))), ("ca", F(q("ca"))), ("dust", F(q("dust"))), ("ember", F(q("embers"))), ("leak", F(q("leak"))), ("flare", F(fl.max(0.))), ("partC", V3(asp3(&l, "partC"))), ("aspect", F(pl.asp)), ("t", F(t)), ("seed", F(sg)), ("black", F(black.min(1.))), ("white", F(white.min(1.))), ("whiteC", V3([1.25, 1.22, 1.18])), ("expo", F(expo)), ("bars", V2(pl.bar(t, b0), b1)), ("at", half), ("H", F(pl.h as f64))]);
    }

    pub fn behind(&self) -> Vec<(f64, f64)> { self.text.iter().filter(|t| t.behind).map(|t| (t.t0, t.t1)).collect() }

    /// RGB pictures at the given times (sorted), decoded in parallel.
    pub fn stills(&mut self, times: &[f64]) -> Vec<Vec<u8>> {
        let pl = self.plan.clone(); let ts: Vec<f64> = times.iter().map(|t| t.clamp(0., (pl.dur - 1e-4).max(0.))).collect(); let mut fd = Feed::stills(pl, &self.ff, ts.clone(), self.behind(), None); let n = (self.w * self.h * 4) as usize; let mut o = vec![];
        for (k, t) in ts.iter().enumerate() { let it = fd.take(k); self.frame(*t, &it); let mut b = vec![0u8; n]; unsafe { let gl = &self.gl.gl; gl.bind_framebuffer(glow::FRAMEBUFFER, Some(self.out.fb)); gl.read_pixels(0, 0, self.w, self.h, glow::RGBA, glow::UNSIGNED_BYTE, glow::PixelPackData::Slice(&mut b)); } let mut r = Vec::with_capacity(n / 4 * 3); for p in b.chunks_exact(4) { r.extend_from_slice(&p[..3]); } o.push(r); } o
    }
    /// Where the figure of a clip is on screen, one byte per pixel.
    pub fn mask(&mut self, i: usize, t: f64) -> Option<Vec<u8>> {
        let pl = self.plan.clone(); pl.clips.get(i)?.src.as_ref()?; let mut fd = Feed::stills(pl, &self.ff, vec![t], vec![], Some(i)); let it = fd.take(0); let d = self.f[4]; self.clear(d, [0.; 4]); self.plate(i, t, d, 1, 0., [1., 1., 1., 0.], None, &it); let n = (self.w * self.h * 4) as usize; let mut b = vec![0u8; n * 4];
        unsafe { let gl = &self.gl.gl; gl.bind_framebuffer(glow::FRAMEBUFFER, Some(d.fb)); gl.read_pixels(0, 0, self.w, self.h, glow::RGBA, glow::FLOAT, glow::PixelPackData::Slice(&mut b)); } Some(b.chunks_exact(16).map(|p| (f32::from_ne_bytes([p[12], p[13], p[14], p[15]]).clamp(0., 1.) * 255.) as u8).collect())
    }
    pub fn set_look(&mut self, i: usize, js: &str) { if let (Some(c), Ok(v)) = (self.looks.get_mut(i), serde_json::from_str(js)) { *c = v; } }

    /// Render a range straight into ffmpeg. `args` go between the raw video input and the output file.
    pub fn render(&mut self, t0: f64, n: usize, pre: Vec<String>, args: Vec<String>, done: Arc<AtomicUsize>, stop: Arc<AtomicUsize>) -> Result<(), String> {
        let pl = self.plan.clone(); let ts: Vec<f64> = (0..n).map(|k| (t0 + k as f64 / pl.fps).clamp(0., (pl.dur - 1e-4).max(0.))).collect(); let mut fd = Feed::new(pl.clone(), &self.ff, ts.clone(), self.behind(), None).until(stop.clone()); let size = (self.w * self.h * 3 / 2) as usize;
        let mut c = Command::new(&self.ff); media::quiet(&mut c).args(["-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "nv12", "-colorspace", "bt709", "-color_range", "tv", "-s", &format!("{}x{}", self.w, self.h), "-r", &format!("{}", pl.fps), "-i", "-"]).args(pre).args(args).stdin(Stdio::piped()).stderr(Stdio::piped()).stdout(Stdio::null()); let mut ch = c.spawn().map_err(|e| e.to_string())?; let mut inp = ch.stdin.take().unwrap(); let mut er = ch.stderr.take().unwrap(); let errs = thread::spawn(move || { let mut s = String::new(); let _ = er.read_to_string(&mut s); s });
        let (tx, rx) = sync_channel::<Vec<u8>>(6); let (btx, brx) = std::sync::mpsc::channel::<Vec<u8>>(); let wr = thread::spawn(move || { for b in rx { if inp.write_all(&b).is_err() { break; } let _ = btx.send(b); } });
        let pbo: Vec<_> = unsafe { (0..3).map(|_| { let gl = &self.gl.gl; let b = gl.create_buffer().unwrap(); gl.bind_buffer(glow::PIXEL_PACK_BUFFER, Some(b)); gl.buffer_data_size(glow::PIXEL_PACK_BUFFER, size as i32, glow::STREAM_READ); gl.bind_buffer(glow::PIXEL_PACK_BUFFER, None); b }).collect() }; let mut q: VecDeque<usize> = VecDeque::new(); let mut ok = true;
        let fetch = |s: &Engine, k: usize| -> bool { let mut b = brx.try_recv().unwrap_or_else(|_| vec![0u8; size]); unsafe { let gl = &s.gl.gl; gl.bind_buffer(glow::PIXEL_PACK_BUFFER, Some(pbo[k])); let p = gl.map_buffer_range(glow::PIXEL_PACK_BUFFER, 0, size as i32, glow::MAP_READ_BIT); if !p.is_null() { std::ptr::copy_nonoverlapping(p, b.as_mut_ptr(), size); } gl.unmap_buffer(glow::PIXEL_PACK_BUFFER); gl.bind_buffer(glow::PIXEL_PACK_BUFFER, None); } tx.send(b).is_ok() };
        let mut tm = [0f64; 4]; let clk = std::time::Instant::now;
        for (k, t) in ts.iter().enumerate() {
            if stop.load(Ordering::Relaxed) > 0 { ok = false; break; } let c0 = clk(); let it = fd.take(k); tm[0] += c0.elapsed().as_secs_f64(); let c1 = clk(); self.frame(*t, &it); let (o, pk, hh) = (self.out, self.pk, self.h); self.run("pack", pk, &[("s", T(o.t)), ("HH", I(hh))]); tm[1] += c1.elapsed().as_secs_f64(); let c2 = clk(); if q.len() == 3 { let j = q.pop_front().unwrap(); if !fetch(self, j) { ok = false; break; } }
            tm[2] += c2.elapsed().as_secs_f64(); let j = k % 3; unsafe { let gl = &self.gl.gl; gl.bind_buffer(glow::PIXEL_PACK_BUFFER, Some(pbo[j])); gl.read_pixels(0, 0, pk.w, pk.h, glow::RED, glow::UNSIGNED_BYTE, glow::PixelPackData::BufferOffset(0)); gl.bind_buffer(glow::PIXEL_PACK_BUFFER, None); } q.push_back(j); done.store(k + 1, Ordering::Relaxed);
        }
        let c3 = clk(); while ok { match q.pop_front() { Some(j) => ok = fetch(self, j), None => break } } drop(tx); let _ = wr.join(); tm[3] = c3.elapsed().as_secs_f64(); if std::env::var_os("EISENCUT_TIMING").is_some() { if let Some(p) = &self.prof { let mut v: Vec<_> = p.iter().collect(); v.sort_by(|a, b| b.1 .0.total_cmp(&a.1 .0)); for (k, (m, c)) in v { eprintln!("  {k}: {:.2} ms a frame, {c} runs, {:.2} ms each", m / n as f64, m / *c as f64); } } eprintln!("waiting for frames {:.2}s, drawing {:.2}s, reading back and encoder {:.2}s, finishing {:.2}s", tm[0], tm[1], tm[2], tm[3]); } unsafe { for b in pbo { self.gl.gl.delete_buffer(b); } } if stop.load(Ordering::Relaxed) > 0 { let _ = ch.kill(); let _ = ch.wait(); return Err("stopped".into()); }
        let s = ch.wait().map_err(|e| e.to_string())?; let e = errs.join().unwrap_or_default(); if s.success() { Ok(()) } else { Err(format!("encoding failed: {}", e.trim())) }
    }
}

fn bytes<X>(v: &[X]) -> &[u8] { unsafe { std::slice::from_raw_parts(v.as_ptr() as *const u8, std::mem::size_of_val(v)) } }
