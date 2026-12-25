//! Shots taken apart: the figure, the world, and the world as it would be without the figure.
//! Transitions and effects ask for these by saying so in the first lines of their shader (`figure=`, `clean=`).
use super::*;

impl Engine {
    /// Spare full-size pictures, made the first time an edit needs them.
    fn extra(&mut self, n: usize) -> Fbo { while self.more.len() <= n { let f = self.fbo(self.w, self.h, glow::RGBA16F, glow::RGBA, glow::HALF_FLOAT); self.more.push(f); } self.more[n] }

    /// The figure of clip i alone, premultiplied. Empty when the clip has none.
    pub(super) fn figure(&mut self, i: usize, t: f64, d: Fbo, near: bool, it: &HashMap<Key, Item>) {
        self.clear(d, [0.; 4]); let pl = self.plan.clone(); if pl.clips[i].src.as_ref().is_some_and(|s| s.alpha || s.matte.is_some()) { self.plate(i, t, d, if near { 1 } else { FAR_FIGURE }, 0., [1., 1., 1., 0.], None, it); }
    }

    /// `full` with its figure painted out: what surrounds the figure grows into the hole.
    pub(super) fn clean(&mut self, full: Tx, fig: Tx, d: Fbo) {
        let x = self.txt; self.run("fill", x, &[("s", T(full)), ("fig", T(fig)), ("near", T(full)), ("far", T(full)), ("stage", I(0))]); let far = self.blur(x.t, 7, 0., 0); let near = self.chain[1.min(self.chain.len() - 1)].0.t;
        self.run("fill", d, &[("s", T(full)), ("fig", T(fig)), ("near", T(near)), ("far", T(far)), ("stage", I(1))]);
    }

    /// The layers a transition asked for: figure and empty world of the leaving shot, then of the arriving one.
    /// `x` and `u` are the finished scenes, each with its spare buffer.
    pub(super) fn layers(&mut self, j: usize, t: f64, cut: &V, x: (Fbo, Fbo), u: (Fbo, Fbo), it: &HashMap<Key, Item>) -> [Tx; 4] {
        let (fig, cl) = (f(cut, "figure", 0.) as i32, f(cut, "clean", 0.) as i32); let mut o = [x.0.t, x.0.t, u.0.t, u.0.t];
        for (n, (i, (full, spare))) in [(j - 1, x), (j, u)].into_iter().enumerate() {
            let bit = 1 << n; if fig & bit == 0 { continue; } self.figure(i, t, spare, true, it); o[2 * n] = spare.t; if cl & bit != 0 { let d = self.extra(n); self.clean(full.t, spare.t, d); o[2 * n + 1] = d.t; }
        } o
    }

    /// A moving shot with depth: the empty world first, then the figure with a camera of its own.
    pub(super) fn deep(&mut self, i: usize, t: f64, d: Fbo, blur: f64, tint: [f32; 4], over: bool, it: &HashMap<Key, Item>) {
        let (w, g) = (self.extra(0), self.extra(1)); self.plate(i, t, w, 0, blur, tint, None, it); self.figure(i, t, g, false, it); self.clean(w.t, g.t, d); if over { self.plate(i, t, d, 1, blur, tint, None, it); }
    }

    /// The figure on screen now, for effects that work round it.
    pub(super) fn figure_now(&mut self, i: usize, t: f64, it: &HashMap<Key, Item>) -> Tx { let d = self.extra(0); self.figure(i, t, d, true, it); d.t }
}
