// The timeline: accents, words, pictures, song and sounds on one ruler that knows the music.
import { h, icon, url, tc, clamp, round, title, menu, seg } from './core.js'
import { S, nameOf, on, emit, clips, clip, dur, fps, edit, redrag, cancel, select, seek, cutSpan, srcTime, snapTo, songStart, asset, grid, undo, soundName, fileName, LIST, mates } from './store.js'
import * as ops from './ops.js'
import { stop } from './monitor.js'

const ROW = { ruler: 34, fx: 26, text: 28, pic: 24, video: 72, song: 62, sfx: 24 }, HEAD = 116
let fitted = true, pps = +(localStorage.pps || 60), scroll, body, cv, head, line, tip, zoomer, bigtc, lanes = 1, floors = 0, tools, tops = {}
const thumbs = new Map()

export function timeline() {
  cv = h('canvas.tlbg'); line = h('div.playhead', {}, h('i')); tip = h('div.tltip'); body = h('div.tlbody', {}); scroll = h('div.tlscroll', { onscroll: paint, tabIndex: -1 }, cv, body, line, tip); head = h('div.tlhead')
  bigtc = h('span.bigtc', { title: 'Playhead' }); tools = h('div.tools', { role: 'toolbar', 'aria-label': 'Tools' }); zoomer = h('input.zoom', { type: 'range', min: 0, max: 100, title: 'Zoom', 'aria-label': 'Zoom', oninput: e => zoom(minp() * Math.pow(900 / minp(), e.target.value / 100)) })
  const el = h('section.panel.timeline', { 'aria-label': 'Timeline' }, h('div.tlbar', {}, bigtc, tools, h('span.grow'), h('span.tlinfo'), h('button.ib', { title: 'Show everything (\\)', onclick: fitAll }, icon('fit')), h('button.ib', { title: 'Zoom out (-)', onclick: () => zoom(pps / 1.4) }, icon('minus', 14)), zoomer, h('button.ib', { title: 'Zoom in (+)', onclick: () => zoom(pps * 1.4) }, icon('plus', 14))), h('div.tlmain', {}, head, scroll))
  scroll.addEventListener('wheel', e => { if (e.ctrlKey || e.metaKey) { e.preventDefault(); zoom(pps * Math.exp(-e.deltaY * .0022), e.clientX) } else if (!e.shiftKey && Math.abs(e.deltaY) > Math.abs(e.deltaX) && scroll.scrollHeight <= scroll.clientHeight + 2) { e.preventDefault(); scroll.scrollLeft += e.deltaY } }, { passive: false })
  scroll.addEventListener('pointerdown', down); scroll.addEventListener('contextmenu', context); scroll.addEventListener('pointermove', hover); scroll.addEventListener('pointerleave', () => tip.style.display = 'none')
  scroll.addEventListener('dblclick', e => { const t = e.target.closest('[data-kind]'); if (t?.dataset.kind === 'text') emit('focus-text'); else if (t?.dataset.kind === 'cut') { const c = clip(t.dataset.id), [a, b] = cutSpan(c); emit('preview', [a - .45, b + .4, c.start]) } })
  new ResizeObserver(() => { const v = ROW.video; if (Math.abs(clamp(scroll.clientHeight - 14 - ROW.ruler - ROW.fx - ROW.text * lanes - ROW.pic * floors - ROW.song - ROW.sfx - 10, 64, 112) - v) > 1 || fitted) { if (fitted) pps = minp(); build() } size(); paint() }).observe(scroll); document.fonts.load('500 10px Archivo').then(() => paint()); bar(); return el
}
export function bar() {
  const T = [['select', 'Selection (V)'], ['razor', 'Razor (C)'], ['ripple', 'Ripple trim (B)'], ['slip', 'Slip (Y)']]
  tools.replaceChildren(...T.map(([k, t]) => h('button.ib', { title: t, 'aria-pressed': String(S.tool === k), class: S.tool === k ? 'on' : '', onclick: () => tool(k) }, icon(k))), h('span.vr'), h('button.ib', { title: 'Snap to beats, hits and cuts (S)', 'aria-pressed': String(S.snap), class: S.snap ? 'on' : '', onclick: () => { S.snap = !S.snap; bar() } }, icon('magnet')), h('button.ib', { title: 'Split at the playhead (Ctrl+K)', onclick: () => ops.split() }, icon('trans')), h('button.ib', { title: 'Delete (Del)', onclick: () => ops.remove() }, icon('trash')), h('span.vr'), h('button.ib', { title: 'Add text (T)', onclick: () => ops.addText() }, icon('text')), h('button.ib', { title: 'Move every cut onto the beat', onclick: ops.quantize }, icon('music')))
  if (scroll) scroll.dataset.tool = S.tool
}
export const tool = k => { S.tool = k; bar() }

const minp = () => Math.max(4, (scroll.clientWidth - 40) / Math.max(1, dur())), X = t => t * pps, at = x => (x - scroll.getBoundingClientRect().left + scroll.scrollLeft) / pps
export function zoom(v, cx) { fitted = false; v = clamp(v, minp() * .8, 900); const r = scroll.getBoundingClientRect(), px = cx != null ? cx - r.left : clamp(X(S.t) - scroll.scrollLeft, 0, r.width), t = (scroll.scrollLeft + px) / pps; pps = v; localStorage.pps = v; build(); scroll.scrollLeft = t * pps - px; paint() }
export const fitAll = () => { fitted = true; pps = minp(); localStorage.pps = pps; build(); scroll.scrollLeft = 0; paint() }

function laneOf(L, most = 4) { const E = []; const o = new Map(); [...L.keys()].sort((a, b) => L[a].start - L[b].start).forEach(i => { let k = E.findIndex(e => e <= L[i].start + .001); if (k < 0) { k = E.length; E.push(0) } E[k] = L[i].end; o.set(i, k) }); o.n = clamp(E.length, 1, most); return o }
function size() { cv.width = scroll.clientWidth * devicePixelRatio; cv.style.width = scroll.clientWidth + 'px'; line.style.height = Math.max(scroll.clientHeight, cv.height / devicePixelRatio) + 'px' }

// ---- drawing
export function build() {
  if (!body) return; const P = S.plan; zoomer.value = 100 * Math.log(pps / minp()) / Math.log(900 / minp())
  if (!P) { body.replaceChildren(); head.replaceChildren(); scroll.parentElement.parentElement.querySelector('.tlinfo').textContent = ''; line.style.display = 'none'; paint(); return } line.style.display = ''
  const LO = laneOf(P.text || []), O = [], pics = P.pictures || [], G = pics.map((q, i) => i).filter(i => mates(i)[0] === i).map(i => { const L = mates(i).map(k => pics[k]); return { i, n: L.length, start: Math.min(...L.map(q => q.start)), end: Math.max(...L.map(q => q.end)) } }), PO = laneOf(G); lanes = LO.n; floors = G.length ? PO.n : 0; ROW.video = clamp(scroll.clientHeight - 14 - ROW.ruler - ROW.fx - ROW.text * lanes - ROW.pic * floors - ROW.song - ROW.sfx - 10, 64, 112); let y = ROW.ruler; const row = (k, hh) => { tops[k] = [y, hh]; y += hh + 2 }
  row('fx', ROW.fx); row('text', ROW.text * lanes); delete tops.pic; if (floors) row('pic', ROW.pic * floors); row('video', ROW.video); row('song', ROW.song); row('sfx', ROW.sfx); body.style.height = y + 'px'; body.style.width = Math.max(scroll.clientWidth, X(dur()) + 220) + 'px'; cv.height = y * devicePixelRatio; cv.style.height = y + 'px'; size()
  const chip = (cls, kind, id, k, x, w, yy, hh, kids, attrs = {}) => O.push(h('div.' + cls, { data: { kind, id }, class: S.sel.kind === kind && S.sel.ids.includes(id) ? 'sel' : '', style: { left: x + 'px', width: w + 'px', top: yy + 'px', height: hh + 'px' }, ...attrs }, kids))
  const [vy, vh] = tops.video, had = new Map([...body.querySelectorAll('.strip')].map(e => [e.dataset.for, e])), strip = (c, w) => { const k = JSON.stringify([c.id, c.src, c.panes, c.in, c.speed, w, vh]); return had.get(k) || h('div.strip', { data: { for: k } }) }          // pictures of clips that stay the same stay too
  P.clips.forEach((c, i) => {
    const w = X(c.end - c.start), a = c.src && asset(c.src), n = c.panes ? `${c.panes.length} panels` : a ? nameOf(c) : 'Black'; const tags = [Array.isArray(c.speed) ? 'ramp' : c.speed && Math.abs(c.speed - 1) > .02 ? Math.round(c.speed * 100) + '%' : null, c.fx && 'fx', c.look && 'look', c.subject && 'cut-out', c.reverse && 'reverse'].filter(Boolean)
    chip('clip', 'clip', c.id, 0, X(c.start), Math.max(2, w - 1), vy, vh, [strip(c, w), w > 34 && h('div.cname', {}, n), w > 60 && tags.length ? h('div.ctags', {}, tags.map(t => h('em', {}, t))) : null, w > 22 && h('b.eg.l'), w > 22 && h('b.eg.r'), ...(c.move?.keys || []).map(k => h('u.kf', { style: { left: k[0] * 100 + '%' } }))], { title: `${n}  ${tc(c.end - c.start, fps())}`, class: `${c.src || c.panes ? '' : 'black'} ${S.sel.kind === 'clip' && S.sel.ids.includes(c.id) ? 'sel' : ''}` })
  })
  for (const c of P.clips) { const s = cutSpan(c); if (!s) continue; const w = Math.max(16, X(s[1] - s[0])), mid = X((s[0] + s[1]) / 2); chip('cutc', 'cut', c.id, 0, w > 16 ? X(s[0]) : mid - 8, w, vy + vh - 21, 19, [icon('trans', 11), w > 62 && h('span', {}, title(c.cut.type)), h('b.eg.l'), h('b.eg.r')], { title: `${title(c.cut.type)}, ${(s[1] - s[0]).toFixed(2)} s` }) }
  ;(P.text || []).forEach((t, i) => chip('textc', 'text', i, 0, X(t.start), Math.max(6, X(t.end - t.start) - 1), tops.text[0] + LO.get(i) % 4 * ROW.text, ROW.text - 2, [h('span', {}, t.text), h('b.eg.l'), h('b.eg.r')], { title: t.text }))
  G.forEach((g, k) => { const q = pics[g.i], a = asset(q.src), n = g.n > 1 ? `${title(q.group)}, ${g.n} pictures` : a ? nameOf(q) : fileName(q.src); chip('picc', 'pic', g.i, 0, X(g.start), Math.max(6, X(g.end - g.start) - 1), tops.pic[0] + PO.get(k) % 4 * ROW.pic, ROW.pic - 2, [h('span', {}, n), h('b.eg.l'), h('b.eg.r')], { title: n }) })
  ;(P.hits || []).forEach((x, i) => { const w = Math.max(8, X(x.dur || .15)); chip('hitc', 'hit', i, 0, X(x.t), w, tops.fx[0], ROW.fx - 1, [h('i'), w > 40 && h('span', {}, title(x.type))], { title: title(x.type) + ' ' + tc(x.t, fps()), style: { left: X(x.t) + 'px', width: w + 'px', top: tops.fx[0] + 'px', height: ROW.fx - 1 + 'px', opacity: clamp(.35 + Math.abs(x.amount ?? 1) * .65, .35, 1) } }) })
  ;(P.sfx || []).forEach((x, i) => { const back = ['riser', 'reverse', 'whoosh'].includes(x.type), d = x.dur || .6; chip('sfxc', 'sfx', i, 0, X(back ? Math.max(0, x.t - d) : x.t), Math.max(10, X(d)), tops.sfx[0], ROW.sfx - 1, [h('span', {}, soundName(x))], { title: soundName(x), class: x.type === 'source' ? 'own' : '' }) })
  body.replaceChildren(...O)
  head.replaceChildren(h('div', { style: { height: ROW.ruler + 'px' } }), ...[['fx', 'Accents', 'fx'], ['text', 'Text', 'text'], ...(floors ? [['pic', 'Pictures', 'image']] : []), ['video', 'Video', 'film'], ['song', 'Song', 'music'], ['sfx', 'Sounds', 'sound']].map(([k, n, i]) => h('div.th', { style: { height: tops[k][1] + 2 + 'px' } }, icon(i, 14), n)))
  scroll.parentElement.parentElement.querySelector('.tlinfo').textContent = `${P.clips.length} clip${P.clips.length > 1 ? 's' : ''}  ${S.song ? S.song.bpm.toFixed(0) + ' BPM  ' + S.song.key : ''}`; paint()
}

let later = 0
/** While something is dragged or a slider moves, once per picture on screen is enough. */
const rebuild = live => { if (!live) { cancelAnimationFrame(later); later = 0; build() } else later ||= requestAnimationFrame(() => { later = 0; build() }) }
let raf = 0
export function paint() { if (!raf) raf = requestAnimationFrame(() => { raf = 0; ink() }) }
function ink() {
  if (!cv?.isConnected) return; const k = devicePixelRatio, g = cv.getContext('2d'), W = cv.width / k, Hh = cv.height / k, x0 = scroll.scrollLeft, D = dur(); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, W, Hh); if (!S.plan) { bigtc.textContent = tc(0, 24); return }
  const t0 = x0 / pps, t1 = (x0 + W) / pps, a = songStart(), css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim()
  for (const r of ['fx', 'text', ...(tops.pic ? ['pic'] : []), 'video', 'song', 'sfx']) { g.fillStyle = r === 'video' ? '#1f2125' : '#1a1b1f'; g.fillRect(0, tops[r][0], W, tops[r][1]) }
  // sections of the song, under the ruler
  g.font = '500 10px Archivo'; const C = { drop: '#e5392f', peak: '#c4553a', build: '#b98a2f', verse: '#4a6a8f', breakdown: '#3f5f63', intro: '#4b4f58', outro: '#4b4f58' }
  for (const s of S.song?.sections || []) { const x = (s.start - a) * pps - x0, w = (s.end - s.start) * pps; if (x + w < 0 || x > W || s.end - a < 0) continue; g.fillStyle = C[s.label] || '#4b4f58'; g.globalAlpha = .9; g.fillRect(x, ROW.ruler - 5, Math.min(w, (D - (s.start - a)) * pps) - 1, 3); g.globalAlpha = 1 }
  // time
  const st = [.1, .25, .5, 1, 2, 5, 10, 15, 30, 60, 120].find(v => v * pps > 76) || 300, sub = st / 5; g.strokeStyle = '#3a3d44'; g.fillStyle = '#9a9ea6'; g.beginPath()
  for (let t = Math.floor(t0 / sub) * sub; t < t1; t += sub) { const x = Math.round(t * pps - x0) + .5, big = Math.abs(t / st - Math.round(t / st)) < .01; g.moveTo(x, big ? 14 : 20); g.lineTo(x, 27); if (big && t >= 0) g.fillText(st < 1 ? t.toFixed(2).replace(/0$/, '') + 's' : tc(t, fps(), true), x + 4, 13) } g.stroke()
  // beats and bars, through the tracks
  const line = (L, c, y0, y1) => { g.strokeStyle = c; g.beginPath(); for (const b of L) { const t = b - a; if (t < t0 - .1 || t > Math.min(t1, D + .01) || t < 0) continue; const x = Math.round(t * pps - x0) + .5; g.moveTo(x, y0); g.lineTo(x, y1) } g.stroke() }
  if (S.song) { if (pps > 26) line(S.song.beats, 'rgba(255,255,255,.055)', ROW.ruler, Hh); line(S.song.bars, pps > 12 ? 'rgba(255,255,255,.13)' : 'rgba(255,255,255,.05)', ROW.ruler, Hh)
    // the song: level in front, bass inside, drum hits on top
    const [y, hh] = tops.song, r = S.song.rate, end = Math.min(t1, D), mid = y + hh * .56, amp = hh * .5; const wave = (L, c, m) => { g.fillStyle = c; for (let x = Math.max(0, -x0); x < (end - t0) * pps; x += 2) { const i = (t0 + x / pps + a) * r, n = Math.max(1, 2 / pps * r); let v = 0; for (let j = Math.floor(i); j < i + n; j++) v = Math.max(v, L[j] || 0); const q = Math.max(1, v * amp * m); g.fillRect(x, mid - q, 1.4, q * 1.7) } }
    g.fillStyle = 'rgba(46,125,107,.16)'; g.fillRect(Math.max(0, -x0), y + 1, (D - t0) * pps, hh - 2); wave(S.song.level, '#3f9a85', 1); wave(S.song.bass, '#8fdcc6', .55)
    if (pps > 34) for (const [t, kd, s] of S.song.hits) { const x = (t - a) * pps - x0; if (x < 0 || x > W || t - a > D || s < .4) continue; g.fillStyle = kd === 'kick' ? '#ffb454' : kd === 'snare' ? '#f2f3f5' : 'rgba(255,255,255,.35)'; g.fillRect(x - 1, y + hh - 6, 2, 5) }
    for (const d of S.song.drops) { const x = (d.t - a) * pps - x0; if (x > 0 && x < W && d.t - a < D) { g.fillStyle = '#e5392f'; g.fillRect(x, y, 1.5, hh); g.fillText('DROP', x + 5, y + 11) } }
  } else { g.fillStyle = '#6a6e77'; g.fillText('No song yet', 12, tops.song[0] + 34) }
  g.fillStyle = 'rgba(0,0,0,.42)'; g.fillRect(D * pps - x0, ROW.ruler, W, Hh); head_(); strips()
}
function head_() { const x = X(S.t); line.style.transform = `translateX(${x}px)`; bigtc.textContent = tc(S.t, fps()) }
function strips() {                                                 // pictures only for clips on screen
  const x0 = scroll.scrollLeft - 100, x1 = scroll.scrollLeft + scroll.clientWidth + 100, vh = ROW.video - 20
  for (const e of body.querySelectorAll('.clip')) {
    const x = parseFloat(e.style.left), w = parseFloat(e.style.width), s = e.firstChild; if (x + w < x0 || x > x1 || s.dataset.done === pps + '') continue; const c = clip(e.dataset.id); if (!c) continue; s.dataset.done = pps
    const cell = c.src ? [c] : c.panes || [], a = cell[0] && asset(cell[0].src); if (!a) continue; const tw = Math.max(20, vh * a.w / a.h), n = c.panes ? cell.length : clamp(Math.ceil(w / tw), 1, 40)
    s.replaceChildren(...Array.from({ length: n }, (_, i) => { const q = c.panes ? cell[i] : c, t = c.panes ? q.in || 0 : a.kind === 'image' ? 0 : srcTime(c, c.start + Math.min(c.end - c.start, (i + .5) * tw / pps)); return h('img', { src: url('thumb', { src: q.src, t: (Math.round(t * 5) / 5).toFixed(1), h: 72 }), loading: 'lazy', draggable: false, alt: '', style: c.panes ? { width: 100 / n + '%' } : { width: (n === 1 ? w : tw) + 'px' } }) }))
  }
}

// ---- hands
const drag = (e, move, done, tap) => {
  let on = false; const x = e.clientX, y = e.clientY
  const mv = m => { if (!on && Math.hypot(m.clientX - x, m.clientY - y) < 4) return; on = true; move(m) }, end = m => { off(); on ? done?.(m) : tap?.(m); say() }, esc = k => { if (k.key === 'Escape') { off(); cancel(); build(); say() } }, off = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', end); removeEventListener('keydown', esc, true) }
  addEventListener('pointermove', mv); addEventListener('pointerup', end); addEventListener('keydown', esc, true)
}
function say(t, s) { if (t == null) { tip.style.display = 'none'; return } tip.style.display = ''; tip.style.left = X(t) + 'px'; tip.textContent = s }
const label = s => s.why ? `${tc(s.t, fps())}  ${s.why}` : tc(s.t, fps())

function down(e) {
  if (!S.plan || e.button > 0) return; const el = e.target.closest('[data-kind]'), y = e.clientY - scroll.getBoundingClientRect().top + scroll.scrollTop, t = at(e.clientX)
  if (y < ROW.ruler) { stop(); const go = m => seek(snapTo(at(m.clientX), pps, null, m.shiftKey ? 0 : 6).t); seek(t); return drag(e, go) }
  if (!el) { if (!e.shiftKey) select(null); return marquee(e) }
  const kind = el.dataset.kind, id = kind === 'clip' || kind === 'cut' ? el.dataset.id : +el.dataset.id, edge = e.target.classList.contains('eg') ? (e.target.classList.contains('l') ? 'l' : 'r') : null
  if (kind === 'clip' && S.tool === 'razor') return ops.split(snapTo(t, pps).t, [id])
  if (edge || !S.sel.ids.includes(id) || S.sel.kind !== kind || e.shiftKey) { if (!(edge && S.sel.kind === kind && S.sel.ids.includes(id))) select(kind, id, e.shiftKey || e.ctrlKey) }
  const x0 = t, tap = () => { if (!e.shiftKey && !e.ctrlKey) { select(kind, id); if (kind === 'clip' && S.tool === 'select') seek(t); else if (kind !== 'clip') ops.look(S.plan[LIST[kind]][id]) } }
  if (kind === 'clip' && S.tool === 'slip') { const c = clip(id); if (!c.src) return; const i0 = c.in || 0, s = Array.isArray(c.speed) ? 1 : +(c.speed ?? 1); const go = (m, live) => edit('slip', P => { P.clips.find(c => c.id === id).in = round(Math.max(0, i0 - (at(m.clientX) - x0) * s)) }, live); return drag(e, m => go(m, true), m => go(m), tap) }
  if (kind === 'clip' && edge) {
    const i = clips().findIndex(c => c.id === id), rip = S.tool === 'ripple' || e.altKey, who = edge === 'l' && !rip ? id : edge === 'l' ? clips()[i - 1]?.id : rip ? id : clips()[i + 1]?.id; if (edge === 'l' && !i) return; const last = edge === 'r' && i === clips().length - 1
    const go = (m, live) => { const s = snapTo(at(m.clientX), pps, c => c.id === id || c.id === who); redrag(); edit(rip || last ? 'trim' : 'move cut', P => { rip || last ? ops.ripple(P, last ? id : who, s.t) : ops.roll(P, who, s.t) }, live); say(s.t, label(s)) }; return drag(e, m => go(m, true), m => go(m), tap)
  }
  if (kind === 'clip') {
    const ids = S.sel.kind === 'clip' && S.sel.ids.includes(id) ? S.sel.ids : [id]; let to; const mark = body.appendChild(h('div.drop')); mark.style.display = 'none'; ids.forEach(i => body.querySelector(`.clip[data-id="${i}"]`)?.classList.add('lift'))
    return drag(e, m => { const p = at(m.clientX), L = clips().filter(c => !ids.includes(c.id)); to = L.find(c => p < (c.start + c.end) / 2)?.id ?? null; const n = to ? clip(to).start : dur(); mark.style.cssText = `left:${X(n) - 1}px;top:${tops.video[0] - 3}px;height:${ROW.video + 6}px`; body.querySelectorAll('.lift').forEach(q => q.style.transform = `translateX(${m.clientX - e.clientX}px)`) }, () => { mark.remove(); ops.reorder(ids, to); build() }, m => { mark.remove(); body.querySelectorAll('.lift').forEach(q => q.classList.remove('lift')); tap(m) })
  }
  if (kind === 'cut') { if (!edge) return drag(e, () => { }, null, () => { select('cut', id, e.shiftKey); seek(clip(id).start) }); const c = clip(id), i = S.catalog.cuts.find(k => k.name === c.cut.type) || { before: .5 }; const go = (m, live) => { const d = clamp(edge === 'l' ? (c.start - at(m.clientX)) / Math.max(.05, i.before) : (at(m.clientX) - c.start) / Math.max(.05, 1 - i.before), .08, 2.5); edit('transition length', P => { P.clips.find(c => c.id === id).cut.dur = round(d, 2) }, live); say(c.start, d.toFixed(2) + ' s') }; return drag(e, m => go(m, true), m => go(m)) }
  if (kind === 'text') {
    const o = { ...S.plan.text[id] }; const go = (m, live) => { const d = at(m.clientX) - x0; let a = o.start, b = o.end, s; if (edge === 'r') { s = snapTo(b + d, pps); b = Math.max(a + .1, s.t) } else if (edge === 'l') { s = snapTo(a + d, pps); a = clamp(s.t, 0, b - .1) } else { s = snapTo(a + d, pps); a = Math.max(0, s.t); b = a + o.end - o.start } edit(edge ? 'trim text' : 'move text', P => { const q = P.text[id]; q.start = round(a); q.end = round(b); if (o.words && !edge) q.words = o.words.map(w => round(w + a - o.start)) }, live); say(s.t, label(s)) }; return drag(e, m => go(m, true), m => go(m), tap)
  }
  if (kind === 'pic') {
    const L = mates(id), o = L.map(k => ({ ...S.plan.pictures[k] })), A = Math.min(...o.map(q => q.start)), B = Math.max(...o.map(q => q.end)); const go = (m, live) => { const d = at(m.clientX) - x0, s = snapTo((edge === 'r' ? B : A) + d, pps); edit(edge ? 'trim picture' : 'move picture', P => { if (!edge) return ops.slidePic(P, id, Math.max(0, s.t) - Math.min(...L.map(k => P.pictures[k].start))); L.forEach((k, n) => { const q = P.pictures[k]; if (edge === 'r') { if (o[n].end >= B - .002 || o[n].end > s.t) q.end = round(Math.max(q.start + .1, s.t), 3) } else if (o[n].start <= A + .002 || o[n].start < s.t) q.start = round(clamp(s.t, 0, q.end - .1), 3) }) }, live); say(s.t, label(s)) }; return drag(e, m => go(m, true), m => go(m), tap)
  }
  const key = LIST[kind], o = S.plan[key][id].t; const go = (m, live) => { const s = snapTo(Math.max(0, o + at(m.clientX) - x0), pps); edit('move ' + kind, P => { P[key][id].t = round(s.t) }, live); say(s.t, label(s)) }; drag(e, m => go(m, true), m => go(m), tap)
}
function marquee(e) {
  const r = scroll.getBoundingClientRect(), bx = () => e.clientX - r.left + scroll.scrollLeft, by = e.clientY - r.top + scroll.scrollTop, x0 = bx(), q = body.appendChild(h('div.marq')); q.style.display = 'none'
  drag(e, m => { const x = m.clientX - r.left + scroll.scrollLeft, y = m.clientY - r.top + scroll.scrollTop, a = Math.min(x, x0), b = Math.max(x, x0), c = Math.min(y, by), d = Math.max(y, by); q.style.cssText = `left:${a}px;top:${c}px;width:${b - a}px;height:${d - c}px`; const hit = [...body.querySelectorAll('[data-kind]')].filter(n => { const l = parseFloat(n.style.left), t = parseFloat(n.style.top); return l < b && l + parseFloat(n.style.width) > a && t < d && t + parseFloat(n.style.height) > c && n.dataset.kind !== 'cut' }); const k = ['clip', 'text', 'pic', 'hit', 'sfx'].find(k => hit.some(n => n.dataset.kind === k)); S.sel = k ? { kind: k, ids: hit.filter(n => n.dataset.kind === k).map(n => k === 'clip' ? n.dataset.id : +n.dataset.id) } : { kind: null, ids: [] }; body.querySelectorAll('[data-kind]').forEach(n => n.classList.toggle('sel', S.sel.kind === n.dataset.kind && S.sel.ids.some(i => String(i) === n.dataset.id))) }, () => { q.remove(); emit('select') }, () => { q.remove(); stop(); seek(at(e.clientX)) })
}
function hover(e) { if (S.tool === 'razor') { const y = e.clientY - scroll.getBoundingClientRect().top + scroll.scrollTop, [vy, vh] = tops.video || [0, 0]; if (y > vy && y < vy + vh) { const s = snapTo(at(e.clientX), pps); say(s.t, label(s)) } else say() } }

function context(e) {
  e.preventDefault(); if (!S.plan) return; const el = e.target.closest('[data-kind]'), t = at(e.clientX)
  if (!el) return menu(e.clientX, e.clientY, [{ label: 'Add text here', icon: 'text', do: () => ops.addText(snapTo(t, pps).t) }, { label: 'Add flash here', icon: 'fx', do: () => ops.addHit('flash', snapTo(t, pps).t) }, null, { label: 'Move every cut onto the beat', icon: 'music', do: ops.quantize }, { label: 'Show everything', icon: 'fit', key: '\\', do: fitAll }])
  const k = el.dataset.kind, id = k === 'clip' || k === 'cut' ? el.dataset.id : +el.dataset.id; if (!(S.sel.kind === k && S.sel.ids.includes(id))) select(k, id)
  const c = k === 'clip' && clip(id), first = c && clips()[0].id === id
  if (k === 'clip') menu(e.clientX, e.clientY, [{ label: 'Split here', icon: 'razor', do: () => ops.split(snapTo(t, pps).t, [id]) }, { label: 'Copy attributes', key: 'Ctrl C', do: ops.copySel }, { label: 'Paste attributes', key: 'Ctrl V', do: ops.paste }, null, { label: 'Random transition', icon: 'dice', off: first, do: () => { const L = S.catalog.cuts; ops.setCut(S.sel.ids, L[Math.random() * L.length | 0].name) } }, { label: 'Plain cut', off: first || !c.cut, do: () => ops.setCut(S.sel.ids, 'cut') }, null, { label: 'Delete, keep the timing', icon: 'trash', key: 'Del', do: () => ops.remove() }, { label: 'Delete and close the gap', key: 'Shift Del', do: () => ops.remove(true) }])
  else if (k === 'cut') menu(e.clientX, e.clientY, [{ label: 'Try another at random', icon: 'dice', do: () => { const L = S.catalog.cuts; ops.setCut(S.sel.ids, L[Math.random() * L.length | 0].name) } }, { label: 'Use on every cut', do: () => { const q = clip(id).cut; ops.setCut(clips().slice(1).map(c => c.id), q.type) } }, { label: 'Copy', key: 'Ctrl C', do: ops.copySel }, null, { label: 'Remove transition', icon: 'trash', key: 'Del', do: () => ops.remove() }])
  else menu(e.clientX, e.clientY, [{ label: 'Copy', key: 'Ctrl C', do: ops.copySel }, null, { label: 'Delete', icon: 'trash', key: 'Del', do: () => ops.remove() }])
}

// ---- things dragged in from the library
/** Where a library item would land under the pointer. Returns a function that does it, or null. */
export function landing(x, y, it) {
  body.querySelectorAll('.over').forEach(e => e.classList.remove('over')); body.querySelectorAll('.drop').forEach(e => e.remove()); say(); const r = scroll.getBoundingClientRect(); if (!it || !S.plan || x < r.left || x > r.right || y < r.top || y > r.bottom) return null
  const t = at(x), c = clips().find(c => c.start <= t && t < c.end), over = q => body.querySelector(`.clip[data-id="${q.id}"]`)?.classList.add('over'), mark = (p, s) => { body.append(h('div.drop', { style: { left: X(p) - 1 + 'px', top: tops.video[0] - 3 + 'px', height: ROW.video + 6 + 'px' } })); say(p, s) }, s = snapTo(clamp(t, 0, dur()), pps)
  if (it.kind === 'shot' && !ops.isEmpty() && t < dur() - .1) { const v = y - r.top + scroll.scrollTop; if (v > tops.text[0] && v < tops.video[0]) { mark(s.t, 'Float over the edit'); return () => ops.addPicture(it.shot, it.asset, s.t) } }
  if (it.kind === 'shot') { if (ops.isEmpty()) { over(clips()[0]); return () => ops.placeShot(it.shot, it.asset, 'replace', clips()[0]) } if (!c) { mark(dur(), 'Add at the end'); return () => ops.placeShot(it.shot, it.asset, 'insert', dur()) } const w = X(c.end - c.start), q = (t - c.start) * pps, z = Math.min(14, w * .25); if (q > z && q < w - z) { over(c); say(c.start, 'Replace'); return () => ops.placeShot(it.shot, it.asset, 'replace', c) } const p = q <= z ? c.start : c.end; mark(p, 'Insert'); return () => ops.placeShot(it.shot, it.asset, 'insert', p) }
  if (it.kind === 'cut') { const n = ops.nearestCut(t); if (!n) return null; mark(n.start, title(it.name)); return () => ops.setCut([n.id], it.name) }
  if (it.kind === 'fx' || it.kind === 'look') { if (!c) return null; const L = S.sel.kind === 'clip' && S.sel.ids.includes(c.id) ? S.sel.ids : [c.id]; L.forEach(i => over({ id: i })); say(c.start, title(it.name)); return () => { it.kind === 'fx' ? ops.addFx(L, it.name) : ops.setLook(L, it.name); select('clip', L) } }
  mark(s.t, label(s)); return () => it.kind === 'hit' ? ops.addHit(it.name, s.t) : it.kind === 'sfx' ? ops.addSound(it.name, s.t, it.values) : it.kind === 'text' ? ops.addText(s.t, it.values) : 0
}

on('plan', rebuild); on('select', () => { if (body) body.querySelectorAll('[data-kind]').forEach(n => n.classList.toggle('sel', S.sel.kind === n.dataset.kind && S.sel.ids.some(i => String(i) === n.dataset.id))) })
on('project', same => { if (scroll && !same) requestAnimationFrame(fitAll) })
on('time', from => { if (!line) return; head_(); const x = X(S.t) - scroll.scrollLeft, w = scroll.clientWidth; if (from === 'play' ? x > w - 60 || x < 0 : x < 0 || x > w) scroll.scrollLeft = X(S.t) - (from === 'play' ? 60 : w / 2) })
