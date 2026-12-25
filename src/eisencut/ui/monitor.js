// The program monitor: still frames while editing, a live stream while playing, sound as the clock.
import { h, icon, url, KEY, tc, pick, fail, clamp, round, menu } from './core.js'
import { S, on, emit, dur, fps, seek, flush, edit, clip, chosen, clips } from './store.js'
import { jump } from './ops.js'

let cv, g, wait, stage, box, time, total, btn, pin, H = +(localStorage.quality || 540), safe = false, loop = false
const audio = new Audio(); audio.preload = 'auto'
let till = null, home = null, want = 0, busy = false, stream = null, soundKey = ''

export function monitor() {
  cv = h('canvas', { width: 960, height: 540, 'aria-label': 'Program monitor' }); g = cv.getContext('2d', { alpha: false }); wait = h('div.spin'); pin = h('div.pin', { title: 'Drag to place' }); box = h('div.frame', {}, cv, h('div.safe'), pin, wait)
  stage = h('div.stage', {}, box); time = h('span.tc', { title: 'Position' }, '00:00:00:00'); total = h('span.tc.dim'); btn = h('button.playb', { title: 'Play (Space)', onclick: play }, icon('play', 18))
  const ib = (i, t, f) => h('button.ib', { title: t, onclick: f }, icon(i))
  const el = h('section.panel.monitor', { 'aria-label': 'Program' }, h('div.ptitle', {}, h('b', {}, 'Program'), h('span.pname')), stage,
    h('div.transport', {}, h('div.tl', {}, time), h('div.tm', {}, ib('back', 'Previous cut (Up)', () => jump(-1)), ib('prev', 'One frame back (Left)', () => step(-1)), btn, ib('next', 'One frame on (Right)', () => step(1)), ib('fwd', 'Next cut (Down)', () => jump(1))),
      h('div.tr', {}, loop0(), h('button.ib', { title: 'Safe margins', onclick: e => { safe = !safe; box.classList.toggle('safeon', safe); e.currentTarget.classList.toggle('on', safe) } }, icon('guides')), pick(String(H), [['360', 'Fast'], ['540', 'Standard'], ['720', 'Sharp'], ['1080', 'Full']], v => { H = +v; localStorage.quality = v; stop(); draw() }, 'Preview quality'), ib('full', 'Full screen (F)', full), total)))
  new ResizeObserver(fit).observe(stage)
  box.addEventListener('pointerdown', drag); return el
}
const loop0 = () => h('button.ib', { title: 'Loop', onclick: e => { loop = !loop; e.currentTarget.classList.toggle('on', loop) } }, icon('loop'))
export const full = () => document.fullscreenElement ? document.exitFullscreen() : stage.requestFullscreen()
export const step = n => { stop(); seek((Math.round(S.t * fps()) + n) / fps() + 1e-4) }

function fit() {
  const [w, hh] = S.plan?.size || [1920, 1080], r = stage.getBoundingClientRect(), k = Math.min((r.width - 24) / w, (r.height - 16) / hh); box.style.width = Math.max(20, w * k) + 'px'; box.style.height = Math.max(20, hh * k) + 'px'; mark()
}
async function draw() {                                             // only the newest request matters
  want++; if (busy || S.playing || !S.plan) return; busy = true
  try {
    while (!S.playing && S.plan) {
      const me = want, slow = setTimeout(() => wait.classList.add('on'), 260)
      try { const r = await fetch(url('frame', { t: S.t, h: S.live ? Math.min(H, 360) : H }), { method: 'POST', body: JSON.stringify({ plan: S.plan }) }); if (!r.ok) throw new Error((await r.json()).error); if (!S.playing) await show(await createImageBitmap(await r.blob())); box.classList.remove('bad') }
      catch (e) { if (me === want) { box.classList.add('bad'); if (!S.live && !/still watching/.test(e.message)) fail(e) } }
      finally { clearTimeout(slow); wait.classList.remove('on') }
      if (me === want) break
    }
  } finally { busy = false }
}
/** Has the viewer caught up with the playhead? */
export const settled = () => !busy
function show(b) { if (cv.width !== b.width || cv.height !== b.height) { cv.width = b.width; cv.height = b.height } g.drawImage(b, 0, 0); b.close() }

// ---- playing
/** Play a short stretch once and come back, to show what a transition or effect does. */
export function show_(a, b, back) { stop(); till = Math.min(b, dur()); home = back; S.t = Math.max(0, a); play(true) }
export async function play(short) {
  if (S.playing) return stop(); if (!S.plan) return; if (short !== true) till = home = null
  if (S.t >= dur() - .08) S.t = 0
  S.playing = true; emit('playing'); btn.replaceChildren(icon('pause', 18)); wait.classList.add('on')
  const me = stream = { q: [], end: false, abort: new AbortController(), wake: null }, t0 = S.t, f = fps(); let shown = -1, first = 0
  try {
    await flush(); const p = S.plan, k = JSON.stringify([p.song, p.sfx, dur(), p.clips.filter(c => c.sound).map(c => [c.id, c.in, c.start, c.end, c.sound, c.speed, c.duck])]); if (k !== soundKey) { audio.src = url('audio', { v: S.version }); soundKey = k }
    audio.currentTime = t0; pull(me, t0, Math.min(H, 720))
    while (stream === me && me.q.length < 10 && !me.end) await new Promise(r => me.wake = r)
    if (stream !== me) return; if (!me.q.length) throw new Error(me.err || 'The preview could not start')
    wait.classList.remove('on'); await audio.play().catch(() => { }); let mute = audio.paused, w0 = performance.now()
    const now = () => mute ? (performance.now() - w0) / 1000 + t0 : audio.currentTime
    const tick = () => {
      if (stream !== me) return; const t = now(), n = Math.floor((t - t0) * f + 1e-3); let b = null
      while (me.q.length && first <= n) { b?.close(); b = me.q.shift(); shown = first++; }
      if (b) { show(b); me.more?.() }
      if (me.end && !me.q.length || till != null && t >= till || t >= dur() - .02) { if (home != null) { const b = home; stop(); seek(b); return } const again = loop && S.playing; stop(); if (again) { seek(0); play() } else seek(dur()); return }
      if (!me.q.length && n > shown + 3 && !me.held) { me.held = true; mute ? 0 : audio.pause(); wait.classList.add('on') }                       // the picture fell behind: wait for it
      if (me.held && (me.q.length > 14 || me.end)) { me.held = false; wait.classList.remove('on'); if (!mute) { audio.currentTime = t0 + first / f; audio.play() } else w0 = performance.now() - first / f * 1000 }
      S.t = Math.min(dur() - .001, me.held ? t0 + shown / f : t); emit('time', 'play'); requestAnimationFrame(tick)
    }; requestAnimationFrame(tick)
  } catch (e) { if (stream === me) { stop(); if (e.name !== 'AbortError') fail(e) } }
}
async function pull(me, t, hh) {
  try {
    const r = await fetch(url('play', { t, h: hh }), { signal: me.abort.signal }), rd = r.body.getReader(); let b = new Uint8Array(1 << 20), n = 0, a = 0
    for (;;) {
      const { done, value } = await rd.read(); if (done || stream !== me) break
      if (n + value.length > b.length) { const c = new Uint8Array(Math.max(b.length * 2, n - a + value.length)); c.set(b.subarray(a, n)); b = c; n -= a; a = 0 }
      b.set(value, n); n += value.length
      while (n - a >= 4) { const L = b[a] | b[a + 1] << 8 | b[a + 2] << 16 | b[a + 3] << 24; if (n - a - 4 < L) break; me.q.push(await createImageBitmap(new Blob([b.slice(a + 4, a + 4 + L)], { type: 'image/jpeg' }))); a += 4 + L; me.wake?.(); while (me.q.length > 60 && stream === me) await new Promise(r => me.more = r) }
      if (a === n) a = n = 0
    }
  } catch (e) { if (e.name !== 'AbortError') me.err = e.message }
  me.end = true; me.wake?.()
}
export function stop() {
  const m = stream; stream = null; if (m) { m.abort.abort(); m.wake?.(); m.more?.(); m.q.forEach(b => b.close()) } audio.pause(); wait?.classList.remove('on')
  till = home = null; if (S.playing) { S.playing = false; btn.replaceChildren(icon('play', 18)); emit('playing'); draw() }
}

// ---- placing things by hand on the picture
function mark() {
  if (!pin) return; const k = S.sel.kind, x = chosen()[0]; let p = null
  if (!S.playing && k === 'text' && x && !x.fit && Array.isArray(x.pos)) p = x.pos; else if (!S.playing && k === 'clip' && x?.src && !x.move?.keys) p = x.focus && +(x.zoom || 1) > 1.02 ? x.focus : null
  pin.style.display = p ? '' : 'none'; if (p) { pin.style.left = p[0] * 100 + '%'; pin.style.top = p[1] * 100 + '%'; pin.className = 'pin ' + k } box.classList.toggle('grab', !!p)
}
function drag(e) {
  const k = S.sel.kind, i = S.sel.ids[0], x = chosen()[0]; if (e.button || !x || !(k === 'text' && !x.fit || k === 'clip' && x.src && +(x.zoom || 1) > 1.02)) return
  e.preventDefault(); const r = box.getBoundingClientRect(), from = k === 'text' ? (Array.isArray(x.pos) ? x.pos : [.5, .5]) : x.focus || [.5, .5], sg = k === 'text' ? 1 : -1 / (x.zoom || 1); let moved = false
  const at = (m, live) => { let nx = from[0] + (m.clientX - e.clientX) / r.width * sg, ny = from[1] + (m.clientY - e.clientY) / r.height * sg; if (k === 'text' && !m.altKey) { if (Math.abs(nx - .5) < .012) nx = .5; if (Math.abs(ny - .5) < .012) ny = .5 } nx = round(clamp(nx, 0, 1)); ny = round(clamp(ny, 0, 1)); edit(k === 'text' ? 'move text' : 'reframe', P => { k === 'text' ? P.text[i].pos = [nx, ny] : P.clips.find(c => c.id === i).focus = [nx, ny] }, live) }
  const mv = m => { if (!moved && Math.hypot(m.clientX - e.clientX, m.clientY - e.clientY) < 3) return; moved = true; at(m, true) }, up = m => { removeEventListener('pointermove', mv); if (moved) at(m, false) }
  addEventListener('pointermove', mv); addEventListener('pointerup', up, { once: true })
}

on('plan', live => { if (!box) return; if (S.playing) stop(); fit(); total.textContent = tc(dur(), fps()); box.classList.toggle('empty', !S.plan); draw() })
on('time', from => { if (!time) return; time.textContent = tc(S.t, fps()); if (from !== 'play') { if (S.playing) { stop() } draw() } })
on('select', mark); on('playing', mark)
on('preview', ([a, b, back]) => show_(a, b, back))
