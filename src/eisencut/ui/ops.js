// What an editor does to a plan. Pictures always touch: V1 has no gaps, so the edit never loses the music.
import { S, emit, cutSpan, clips, clip, dur, edit, select, speedAt, srcTime, asset, cutInfo, grid, chosen, seek, songStart, flush, load, LIST, mates } from './store.js'
import { round, clamp, title, toast, job, fail } from './core.js'

export const fresh = (P, k = 'n') => { let n = 1; const ids = new Set(P.clips.map(c => c.id)); while (ids.has(k + n)) n++; return k + n }
const order = P => P.clips.sort((a, b) => a.start - b.start)
const beat = () => 60 / (S.song?.bpm || 120)
const by = (P, id) => P.clips.find(c => c.id === id)
const movePic = (x, d) => { x.start = round(x.start + d, 3); x.end = round(x.end + d, 3); if (x.keys) x.keys = x.keys.map(k => ({ ...k, t: round(k.t + d, 3) })) }
/** Move everything after `t` by `d` seconds: later clips, words, accents, sounds and the end of the song. */
function shift(P, t, d) {
  for (const c of P.clips) if (c.start >= t - .002) { c.start = round(c.start + d, 4); c.end = round(c.end + d, 4) }
  for (const x of P.text || []) if (x.start >= t - .002) { x.start = round(x.start + d, 3); x.end = round(x.end + d, 3); if (x.words) x.words = x.words.map(w => round(w + d, 3)) }
  for (const x of P.pictures || []) if (x.start >= t - .002) movePic(x, d); for (const g of Object.values(P.groups || {})) for (const k of g.keys || []) if (k.t >= t - .002) k.t = round(k.t + d, 3)
  for (const k of ['hits', 'sfx']) for (const x of P[k] || []) if (x.t >= t - .002) x.t = round(x.t + d, 3)
  end(P)
}
export function end(P) { if (P.song) { const L = S.song?.duration || 1e9, e = Math.max(...P.clips.map(c => c.end)); P.song.end = round(Math.min(L, (P.song.start || 0) + e), 3) } }
/** Which file and moment a clip shows: everything that belongs to the picture and not to its place in time. */
const PICTURE = ['src', 'shot', 'in', 'speed', 'reverse', 'focus', 'zoom', 'rotate', 'move', 'subject', 'depth', 'panes', 'color', 'look', 'fx', 'sound', 'allow_cuts', 'repeat_ok', 'why', 'hold', 'fit']

export function split(t = S.t, ids) {
  const L = clips().filter(c => c.start < t - .04 && c.end > t + .04 && (!ids || ids.includes(c.id))); if (!L.length) return
  let made
  edit('split', P => { for (const o of L) { const c = by(P, o.id), n = JSON.parse(JSON.stringify(c)); n.id = made = fresh(P); n.start = round(t, 4); if (c.src && c.in != null) n.in = round(srcTime(c, t), 3); delete n.cut; if (Array.isArray(c.speed)) { const u = (t - c.start) / (c.end - c.start); n.speed = round(speedAt(c, (1 + u) / 2), 2); c.speed = round(speedAt(c, u / 2), 2) } c.end = round(t, 4); P.clips.push(n) } order(P) })
  select('clip', made)
}

/** Remove clips. `ripple` closes the gap; otherwise the shot before holds longer and every later cut stays on its beat. */
export function remove(ripple) {
  const k = S.sel.kind, ids = [...S.sel.ids]; if (!k) return
  if (k === 'cut') edit('remove transition', P => { for (const i of ids) delete by(P, i).cut })
  else if (k === 'clip') {
    if (ids.length >= clips().length) return toast('An edit needs at least one clip.')
    edit(ids.length > 1 ? 'delete clips' : 'delete clip', P => {
      for (const id of ids) {
        const i = P.clips.findIndex(c => c.id === id), c = P.clips[i], d = c.end - c.start; P.clips.splice(i, 1)
        if (ripple) shift(P, c.end, -d); else if (i > 0) P.clips[i - 1].end = c.end; else { const n = P.clips[0]; if (n.src && n.in != null) n.in = round(Math.max(0, n.in - d * speedAt(n, 0)), 3); n.start = c.start }
      }
      if (P.clips.length) delete P.clips[0].cut; end(P)
    })
  } else { const key = LIST[k], gone = k === 'pic' ? ids.flatMap(mates) : ids; edit('delete ' + (k === 'pic' ? 'picture' : k), P => { P[key] = P[key].filter((_, i) => !gone.includes(i)) }) }
  select(null)
}

/** Drag the edge between two shots. Both keep showing the same moments on screen; only the cut moves. */
export function roll(P, id, t) {
  const i = P.clips.findIndex(c => c.id === id), c = P.clips[i], b = P.clips[i - 1]; if (!b) return
  t = clamp(t, b.start + .08, c.end - .08); const d = t - c.start
  if (c.src && c.in != null && asset(c.src)?.kind !== 'image') c.in = round(Math.max(0, c.in + d * speedAt(c, 0)), 3)
  c.start = b.end = round(t, 4)
}
/** Make one clip longer or shorter; everything after it moves along. */
export function ripple(P, id, t) { const c = by(P, id), e = c.end, v = Math.max(c.start + .08, t); c.end = round(v, 4); const rest = P.clips.filter(x => x.id !== id && x.start >= e - .002); if (rest.length) shift({ ...P, clips: rest, song: null }, e, v - e); end(P) }

export function reorder(ids, before) {
  edit('move clip', P => {
    const a = P.clips.filter(c => ids.includes(c.id)), r = P.clips.filter(c => !ids.includes(c.id)); let i = before == null ? r.length : r.findIndex(c => c.id === before); if (i < 0) return false
    const first = P.clips[0].start; r.splice(i, 0, ...a); if (r.every((c, k) => c.id === P.clips[k].id)) return false
    let t = first; for (const c of r) { const d = c.end - c.start; c.start = round(t, 4); t += d; c.end = round(t, 4) } P.clips = r; delete P.clips[0].cut
  })
}

export function shotClip(s, a, len) {
  if (!s) return { src: a.path, depth: undefined }
  if (a.kind === 'image') return { src: a.path, shot: s.id, move: { type: 'push', amount: .1 } }
  const L = s.end - s.start, i = clamp((s.peak != null ? s.start + s.peak : s.start) - len * .4, s.start + .04, Math.max(s.start + .04, s.end - len - .06)); return { src: a.path, shot: s.id, in: round(i, 3), speed: L < len ? round(clamp(L / len * .94, .3, 1), 2) : 1 }
}
export function placeShot(s, a, how, ref) {
  const len = how === 'replace' ? ref.end - ref.start : round(Math.max(beat() * 2, .5), 4), q = shotClip(s, a, len)
  if (how === 'replace') { edit('replace shot', P => { const c = by(P, ref.id); for (const k of PICTURE) delete c[k]; Object.assign(c, q) }); select('clip', ref.id); look(clip(ref.id)); return }
  let id
  edit('add shot', P => { const t = ref; shift(P, t, len); id = fresh(P); P.clips.push({ id, start: round(t, 4), end: round(t + len, 4), ...q }); order(P); end(P) }); select('clip', id); look(clip(id))
}
/** First shot on an empty timeline takes over the black placeholder. */
export const isEmpty = () => clips().length === 1 && !clips()[0].src

export function setCut(ids, type, values = {}) {
  ids = ids.filter(i => clips().findIndex(c => c.id === i) > 0); if (!ids.length) return toast('A transition sits between two clips. Drop it on a cut.')
  edit(type === 'cut' ? 'plain cut' : title(type) + ' transition', P => { for (const i of ids) { const c = by(P, i); if (type === 'cut') { delete c.cut; continue } const n = cutInfo(type), room = Math.min(c.end - c.start, 2 * (c.start - P.clips[P.clips.findIndex(x => x.id === i) - 1].start)); c.cut = { type, dur: round(Math.min(n.dur, Math.max(.12, room * .9)), 2), ...values } } })
  if (type === 'cut') return select(null); select('cut', ids); const c = clip(ids[0]), [a, b] = cutSpan(c); emit('preview', [a - .45, b + .4, c.start])
}
export const nearestCut = t => clips().slice(1).reduce((a, c) => !a || Math.abs(c.start - t) < Math.abs(a.start - t) ? c : a, null)

/** Put a picture or a shot on top of the edit, free to place, turn and move. */
export function addPicture(s, a, t) {
  const e = Math.min(dur(), t + Math.max(1.6, beat() * 4)); if (e - t < .1) return toast('There is no room after this point.'); const q = shotClip(s, a, e - t); let i
  edit('add picture', P => { (P.pictures ||= []).push({ src: q.src, ...(a.kind === 'image' ? {} : { in: q.in || 0, speed: q.speed || 1 }), start: round(t, 3), end: round(e, 3), pos: [.5, .5], size: .5, shadow: .5, enter: 'pop', leave: 'fade' }); i = P.pictures.length - 1 }); select('pic', i); look(S.plan.pictures[i], .8)
}
/** Move a picture in time, or a whole group together with the keys that carry it. */
export function slidePic(P, i, d) {
  const L = mates(i), g = P.pictures[i].group; for (const k of L) movePic(P.pictures[k], d); const G = g && P.groups?.[g]; if (G?.keys) G.keys = G.keys.map(k => ({ ...k, t: round(k.t + d, 3) }))
}

export function addText(t = S.t, v = {}) {
  const on = v.layer === 'behind' && clips().find(c => c.start <= t && t < c.end); if (on) t = Math.max(on.start + .05, Math.min(t, on.end - 1.4))      // whoever stands in front of it leaves with the shot
  const e = Math.min(on ? on.end - .02 : dur(), t + Math.max(1.6, beat() * 4)), f = S.plan.text.find(x => x.font)?.font || 'wide'; let i
  edit('add text', P => { P.text.push({ text: 'YOUR TEXT', start: round(t, 3), end: round(e, 3), font: f, size: .12, pos: [.5, .5], glow: 0, shadow: .4, in: 'letters', out: 'blur', ...v }); i = P.text.length - 1 }); select('text', i); look(S.plan.text[i], .8); emit('focus-text'); if (v.layer === 'behind') place(i, true)
}
/** Let the app find where a word fits behind the person on screen, and tie it to the scene. */
export async function place(i, quiet) {
  await flush(); const own = JSON.stringify(S.plan.text[i]), had = S.plan.text[i]
  try {
    const r = await job('place', { i }); if (JSON.stringify(S.plan.text[i]) !== own) return
    if (JSON.stringify(r.text) !== own) { const words = r.text.text !== had.text; edit('behind the figure', P => { P.text[i] = r.text }); if (words) select('text', i) } if (!quiet || !r.text.pin) toast(r.note)
  } catch (e) { if (!quiet) fail(e) }
}
/** Bring the playhead to something that was just changed, unless it is already on it. */
export function look(x, u = .5) { const e = x.end ?? x.t + (x.dur || .3), a = x.start ?? x.t; if (S.t < a + .3 * (e - a) || S.t >= e) seek(Math.min(a + (e - a) * u, a + 1)) }
export function addHit(type, t = S.t) { const d = S.catalog.hits.find(h => h.name === type)?.dur || .4, v = { t: round(t, 3), type, amount: 1, dur: d }; edit('add ' + type, P => { P.hits.push(v); P.hits.sort((a, b) => a.t - b.t) }); select('hit', S.plan.hits.findIndex(h => h.t === v.t && h.type === type)) }
export function addSound(type, t = S.t, v = {}) { edit('add sound', P => { P.sfx.push({ t: round(t, 3), type, gain: .3, ...v }) }); select('sfx', S.plan.sfx.length - 1) }
export function setLook(ids, name) { edit(ids ? 'clip look' : 'look', P => { if (!ids) { P.look = name; return } for (const i of ids) { const c = by(P, i); name ? c.look = { preset: name } : delete c.look } }); if (ids) look(clip(ids[0])) }
export function addFx(ids, name) { edit('add ' + name, P => { for (const i of ids) { const c = by(P, i), L = list(c.fx); if (!L.some(f => f.type === name)) L.push({ type: name, amount: 1 }); c.fx = L } }); if (ids.length) look(clip(ids[0])) }
export const list = fx => !fx ? [] : (Array.isArray(fx) ? fx : [fx]).map(x => typeof x === 'string' ? { type: x, amount: 1 } : { ...x })

export const under = (t = S.t) => clips().find(c => c.start <= t && t < c.end)
export const target = () => S.sel.kind === 'clip' || S.sel.kind === 'cut' ? S.sel.ids : under() ? [under().id] : []
export function jump(dir) { const L = [0, ...clips().map(c => c.end)], t = S.t; const n = dir > 0 ? L.find(x => x > t + .002) : [...L].reverse().find(x => x < t - .002); if (n != null) seek(n) }

/** Line every cut up with the nearest beat of the song. */
const run = async (what, f) => { emit('working', what); try { await f() } catch (e) { fail(e) } finally { emit('working', null) } }
export const reshape = to => run('Framing every shot again', async () => { await flush(); const had = S.plan; await job('reshape', { to }); await load(); S.undo.push(['format', had]); emit('undo') })
export function quantize() {
  const g = grid(); if (!g.length) return; let n = 0
  edit('cuts to the beat', P => { for (let i = 1; i < P.clips.length; i++) { const c = P.clips[i], b = g.reduce((a, x) => Math.abs(x - c.start) < Math.abs(a - c.start) ? x : a, g[0]); if (Math.abs(b - c.start) > .004 && Math.abs(b - c.start) < .24 && b > P.clips[i - 1].start + .12 && b < c.end - .12) { roll(P, c.id, b); n++ } } return n > 0 }); toast(n ? `${n} cuts moved onto the beat` : 'Every cut is already on the beat')
}
let held = null
export function copySel() { const L = chosen(); if (L.length) { held = { kind: S.sel.kind, L: JSON.parse(JSON.stringify(L)) }; toast(held.kind === 'clip' ? 'Copied. Paste gives another clip this look, motion, speed and effects.' : 'Copied') } }
export function paste() {
  if (!held) return
  if (held.kind === 'clip' && S.sel.kind === 'clip') { const f = held.L[0]; edit('paste attributes', P => { for (const i of S.sel.ids) { const c = by(P, i); for (const k of ['look', 'fx', 'move', 'zoom', 'rotate', 'subject']) f[k] !== undefined ? c[k] = JSON.parse(JSON.stringify(f[k])) : delete c[k]; if (typeof f.speed === 'object') c.speed = f.speed } }) }
  else if (held.kind === 'cut' && target().length) setCut(target(), held.L[0].cut.type, held.L[0].cut)
  else if (held.kind === 'text') { const a = held.L[0]; addText(S.t, { ...a, start: round(S.t, 3), end: round(S.t + a.end - a.start, 3), words: undefined }) }
  else if (held.kind === 'pic') { const a = held.L[0], d = S.t - a.start; edit('paste', P => { const q = JSON.parse(JSON.stringify(a)); movePic(q, d); (P.pictures ||= []).push(q) }); select('pic', S.plan.pictures.length - 1) }
  else if (held.kind === 'hit') for (const x of held.L) edit('paste', P => { P.hits.push({ ...x, t: round(S.t, 3) }) })
}
