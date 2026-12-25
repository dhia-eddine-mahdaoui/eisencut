// The open project: plan, song, footage, selection, playhead, undo. Every change goes through `edit`.
import { api, toast, fail, round, sleep, tc, title } from './core.js'

const bus = {}
export const on = (n, f) => { (bus[n] ||= []).push(f); return f }
export const emit = (n, a) => { for (const f of bus[n] || []) f(a) }

export const S = { project: null, plan: null, song: null, assets: [], catalog: null, version: 0, t: 0, playing: false, sel: { kind: null, ids: [] }, tool: 'select', snap: true, undo: [], redo: [], dirty: false, live: false }
const copy = x => JSON.parse(JSON.stringify(x))

export const dur = () => S.plan ? Math.max(...S.plan.clips.map(c => c.end)) : 0
export const fps = () => S.plan?.fps || 24
export const clips = () => S.plan?.clips || []
export const clip = id => clips().find(c => c.id === id)
export const soundName = x => x.type === 'source' ? x.says || { voice: 'Voice', hit: 'Blow', air: 'Atmosphere' }[x.as] || 'Footage sound' : title(x.type)
/** Where the plan keeps each kind of thing that is chosen by its place in a list. */
export const LIST = { text: 'text', hit: 'hits', sfx: 'sfx', pic: 'pictures' }
/** Pictures of one group are handled as one. */
export const mates = i => { const P = S.plan.pictures || [], g = P[i]?.group; return g ? P.flatMap((q, k) => q.group === g ? [k] : []) : [i] }
export const chosen = () => S.sel.kind === 'clip' || S.sel.kind === 'cut' ? S.sel.ids.map(clip).filter(Boolean) : S.sel.kind ? S.sel.ids.map(i => S.plan[LIST[S.sel.kind]]?.[i]).filter(Boolean) : []
/** What a person would call this clip: the file and the moment in it. */
export const nameOf = c => { const a = asset(c.src); if (!a) return c.panes ? 'Split screen' : 'Black'; const n = a.name.replace(/\.\w+$/, '').replace(/[_-]+/g, ' '); return a.kind === 'image' ? n : `${tc(c.in || 0, a.fps || 24, true)}  ${n}` }
/** The file's name without its folder and ending. */
export const fileName = src => String(src).split(/[\\/]/).pop().replace(/\.\w+$/, '').replace(/[_-]+/g, ' ')
export const asset = src => S.assets.find(a => a.path === src)
export const cutInfo = n => S.catalog.cuts.find(c => c.name === n) || { name: n, dur: .5, before: .5 }

/** When the transition into clip c is on screen. */
export function cutSpan(c) { const k = c.cut; if (!k || !k.type || k.type === 'cut') return null; const i = cutInfo(k.type), d = +(k.dur ?? i.dur); return [c.start - d * i.before, c.start + d * (1 - i.before)] }

export const speedAt = (c, u) => { const s = c.speed ?? 1; if (!Array.isArray(s)) return +s; let p = s[0]; for (const q of s) { if (q[0] >= u) { const k = q[0] === p[0] ? 0 : (u - p[0]) / (q[0] - p[0]); return p[1] + (q[1] - p[1]) * k } p = q } return p[1] }
export const srcTime = (c, t) => { const d = c.end - c.start, n = 16, u = (t - c.start) / d; let a = 0; for (let i = 0; i < n; i++) a += speedAt(c, u * (i + .5) / n); return (c.in || 0) + a / n * (t - c.start) }

export function select(kind, ids = [], add) {
  ids = [].concat(ids)
  if (add && S.sel.kind === kind) ids = ids.every(i => S.sel.ids.includes(i)) ? S.sel.ids.filter(i => !ids.includes(i)) : [...new Set([...S.sel.ids, ...ids])]
  S.sel = ids.length ? { kind, ids } : { kind: null, ids: [] }; emit('select')
}
export function seek(t, from) { S.t = Math.min(Math.max(0, t), Math.max(0, dur() - 1e-3)); emit('time', from) }

// ---- changing the plan
let base = null, timer = null, saving = null
/** Change the plan. `live` changes (while dragging) are shown but only become an undo step when the drag ends. */
export function edit(note, fn, live) {
  if (!S.plan) return
  if (!base) { base = S.plan; S.plan = copy(S.plan) } else if (!live && !S.live) S.plan = copy(S.plan)
  if (fn(S.plan) === false) { S.plan = base; base = null; S.live = false; emit('plan'); return }
  S.live = !!live
  if (!live) { S.undo.push([note, base]); if (S.undo.length > 200) S.undo.shift(); S.redo = []; base = null; save(note) }
  emit('plan', live)
}
/** Go on from the state before the drag, so repeated live changes never add up. */
export const redrag = () => { if (base) S.plan = copy(base) }
export const cancel = () => { if (base) { S.plan = base; base = null; S.live = false; emit('plan') } }
export function undo() { const u = S.undo.pop(); if (!u) return; S.redo.push([u[0], S.plan]); S.plan = u[1]; tidy(); save('undo ' + u[0]); emit('plan') }
export function redo() { const u = S.redo.pop(); if (!u) return; S.undo.push([u[0], S.plan]); S.plan = u[1]; tidy(); save('redo ' + u[0]); emit('plan') }
const tidy = () => { if (chosen().length !== S.sel.ids.length) select(null) }

function save(note) { S.dirty = true; clearTimeout(timer); timer = setTimeout(() => flush(note).catch(() => {}), 500); emit('saved') }
export async function flush(note = 'edit') {
  clearTimeout(timer); if (saving) await saving; if (!S.dirty || !S.plan) return
  const sent = S.plan; S.dirty = false
  saving = api('plan', { plan: sent, base: S.version, note: 'by hand: ' + note }).then(r => { S.version = r.version }).catch(async e => {
    if (e.message === 'changed elsewhere') { S.undo.push(['your version', sent]); await load(); toast('This edit was also changed outside the window. The newest version is loaded; press Ctrl+Z to get yours back.') }
    else { S.plan = S.undo.length ? S.undo.pop()[1] : S.plan; emit('plan'); fail(e); throw e }
  }).finally(() => { saving = null; emit('saved') })
  return saving
}

export async function load(st) {
  st ||= await api('state'); const same = S.project?.dir === st.project?.dir
  Object.assign(S, { project: st.project, plan: st.plan ?? null, song: st.song ?? null, assets: st.assets || [], catalog: st.catalog || S.catalog, version: st.version || 0, treatment: st.treatment, busy: st.busy, recent: st.recent }); base = null; S.live = false
  if (!same) { S.undo = []; S.redo = []; S.t = 0; S.sel = { kind: null, ids: [] } } else tidy()
  S.t = Math.min(S.t, Math.max(0, dur() - .001)); emit('project', same); emit('plan')
}
/** Notice what Claude or the command line did to the same project. */
export async function watch() {
  let seen = ''
  for (;;) {
    if (document.hidden) await new Promise(r => document.addEventListener('visibilitychange', r, { once: true }))
    const asked = performance.now()
    try {
      const r = await api('rev', undefined, { seen, wait: 25 }); seen = r.seen; if (S.app && r.app && r.app !== S.app && !S.dirty) return location.reload(); S.app = r.app; const uu = JSON.stringify(r.update); if (uu !== S.upd) { S.upd = uu; emit('update', r.update) } if (r.loading?.name || S.loading?.name) { S.loading = r.loading; emit('busy') } if (!S.project) continue; const pr = Object.values(r.progress || {}); S.part = pr.length ? pr.reduce((a, b) => a + b, 0) / pr.length : null; if (r.busy !== S.busy || pr.length || S.had) { S.busy = r.busy; S.progress = r.progress; S.had = pr.length > 0; emit('busy') }
      if (r.dir !== S.project.dir || !(r.version > S.version || (r.song || '') !== (S.song?.path || '') && !r.busy || r.assets !== S.assets.length || r.known !== S.assets.filter(a => !a.pending && !a.missing).length)) continue
      if (S.dirty || saving || S.live) seen = ''; else { const had = S.plan, v = r.version > S.version; await load(); if (v && had) { S.undo.push(['outside change', had]); toast('Updated from outside: version ' + S.version) } }
    } catch { seen = '' } finally { await sleep(Math.max(150, 1000 - performance.now() + asked)) }                                    // the answer waits for news, and news come once a second at most
  }
}

// ---- musical time
export const songStart = () => S.plan?.song?.start || 0
export function grid(kind = 'beats') { const a = songStart(); return (S.song?.[kind] || []).map(b => b - a).filter(b => b > -.01 && b < dur() + 8) }
/** Nearest beat, drum hit or edge, within `px` pixels. */
export function snapTo(t, pps, skip, px = 9) {
  if (!S.snap) return { t }
  let best = { t, d: px / pps }; const a = songStart(), look = (x, why, w = 1) => { const d = Math.abs(x - t) * w; if (d < best.d) best = { t: x, d, why } }
  look(S.t, 'playhead'); look(0, 'start')
  for (const c of clips()) if (!skip?.(c)) { look(c.start, 'cut', .9); look(c.end, 'cut', .9) }
  for (const b of grid()) look(b, 'beat'); if (pps > 60) for (const x of S.song?.hits || []) if (x[2] > .45) look(x[0] - a, x[1], 1.25)
  return { t: round(best.t, 4), why: best.why }
}
