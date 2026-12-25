// The library: footage and everything ready to use. Drag onto the timeline, or press + to use it where you are.
import { h, icon, url, title, tc, api, job, fail, toast, menu, pick, clamp, round } from './core.js'
import { S, on, emit, flush, load, clips, select, seek, asset } from './store.js'
import * as ops from './ops.js'
import { landing } from './timeline.js'

const TABS = [['media', 'Media', 'film'], ['text', 'Text', 'text'], ['cut', 'Transitions', 'trans'], ['fx', 'Effects', 'fx'], ['look', 'Looks', 'look'], ['sfx', 'Sounds', 'sound']]
let tab = 'media', box, tabs, find = '', sort = 'film', file = ''
export const TITLES = [['Behind someone', { text: 'WORD', font: 'anton', fit: 'frame', layer: 'behind', in: 'dive', out: 'zoom', glow: .3, follow: 1, size: undefined, pos: undefined }, 'Huge, behind whoever is on screen, and it moves with the scene'], ['Serif behind', { text: 'Word', font: 'serif-italic', fit: 'width', layer: 'behind', in: 'focus', out: 'blur', glow: .2, follow: 1, size: undefined, pos: undefined }, 'Elegant, behind whoever is on screen'], ['Stack', { text: 'SAY IT\nLOUDER\nTHAN THIS', font: 'heavy', fit: 'block', width: .46, in: 'pop', out: 'burn', styles: { 2: { fill: '#ffd23d' } }, size: undefined }, 'Tight rows of uneven size, the word that matters in colour'], ['Solid', { text: 'SOLID', font: 'anton', size: .3, solid: .08, side: '#5a1210', tilt: [-8, 20, -3], sway: .7, in: 'swing', out: 'blur', glow: .1 }, 'Thick letters standing in space'], ['Into focus', { text: 'say it quietly', font: 'serif-italic', size: .085, in: { type: 'focus', dur: .75 }, out: 'blur', upper: false }, 'A soft ghost that sharpens'], ['Quiet line', { text: 'a quiet line', font: 'serif-italic', size: .085, in: 'fade', out: 'fade', pos: [.5, .78] }, 'Serif, low in the frame'], ['Echo', { text: 'AGAIN', font: 'wide', size: .17, echo: 2, in: 'stretch', out: 'cut' }, 'Outlined copies above and below'], ['Running rows', { text: 'ALL NIGHT   ALL NIGHT   ALL NIGHT   ALL NIGHT\nALL NIGHT   ALL NIGHT   ALL NIGHT   ALL NIGHT\nALL NIGHT   ALL NIGHT   ALL NIGHT   ALL NIGHT', font: 'bebas', size: .2, leading: 1.36, travel: .16, layer: 'behind', in: 'fade', out: 'cut' }, 'Rows running against each other, behind whoever is on screen'], ['Clean title', { text: 'Title', font: 'wide', size: .15, in: 'letters', out: 'blur' }, 'Wide, letter by letter'], ['Impact', { text: 'IMPACT', font: 'bebas', size: .34, in: 'slam', out: 'burn' }, 'Hits on the beat'], ['Glass', { text: 'GLASS', font: 'anton', fit: 'width', blend: 'glass', in: 'blur', out: 'blur', glow: 0, size: undefined }, 'The picture shines through'], ['Neon', { text: 'NEON', font: 'wide-italic', size: .2, fill: '#ff5ad1', glow: 1.2, glow_color: '#ff2ad0', in: 'flicker', out: 'flicker' }, 'Flickers on'], ['Epic', { text: 'EPIC', font: 'roman', size: .16, tracking: .3, spread: .06, sheen: .5, in: 'track', out: 'sink' }, 'Roman capitals, slowly spreading, light running over them'], ['Gothic', { text: 'Gothic', font: 'blackletter', size: .3, in: 'emerge', out: 'burn' }, 'Blackletter'], ['Subtitle', { text: 'Subtitle text', font: 'sans', size: .05, in: 'cut', out: 'cut', pos: [.5, .88], shadow: .9 }, 'Plain and readable']]

export function library() {
  tabs = h('div.ltabs', { role: 'tablist' }); box = h('div.lbody'); const el = h('section.panel.library', { 'aria-label': 'Library' }, tabs, box)
  el.addEventListener('dragover', e => { e.preventDefault(); el.classList.add('hot') }); el.addEventListener('dragleave', e => { if (!el.contains(e.relatedTarget)) el.classList.remove('hot') }); el.addEventListener('drop', e => { e.preventDefault(); el.classList.remove('hot'); if (e.dataTransfer.files.length) upload([...e.dataTransfer.files]) })
  draw(); return el
}
export const openTab = t => { tab = t; find = ''; draw() }

function draw() {
  if (!box) return; const keep = box.querySelector('.lscroll')?.scrollTop || 0, same = box.dataset.tab === tab; box.dataset.tab = tab; tabs.replaceChildren(...TABS.map(([k, n, i]) => h('button', { role: 'tab', 'aria-selected': String(tab === k), class: tab === k ? 'on' : '', onclick: () => openTab(k) }, icon(i, 17), n)))
  const q = h('label.find', {}, icon('search', 14), h('input', { type: 'search', placeholder: 'Search', value: find, 'aria-label': 'Search', oninput: e => { find = e.target.value.toLowerCase(); fill() } })), grid = h('div.lscroll')
  const fill = () => grid.replaceChildren(...content()); box.replaceChildren(h('div.lbar', {}, tab === 'media' && importer(), q, ...extras(fill)), grid); fill(); if (same) grid.scrollTop = keep
}
const hit = (...s) => !find || s.join(' ').toLowerCase().includes(find)
const importer = () => h('button.btn.sm', { onclick: e => menu(0, 0, [{ label: 'Video and images…', icon: 'film', do: addMedia }, { label: S.song ? 'Change the song…' : 'Song…', icon: 'music', do: addSong }, { label: 'Lyrics file…', icon: 'text', off: !S.song, do: addLyrics }], e.currentTarget) }, icon('plus', 13), 'Import')
function extras(fill) {
  if (tab === 'media') return [S.assets.length > 1 && pick(file, [['', 'All files'], ...S.assets.map(a => [a.path, a.name])], v => { file = v; fill() }, 'File'), pick(sort, [['film', 'In order'], ['action', 'Most action'], ['light', 'Brightest'], ['unused', 'Not used yet']], v => { sort = v; fill() }, 'Order')]
  return []
}
function content() {
  if (tab === 'media') return media()
  if (tab === 'text') return [h('div.tgrid', {}, TITLES.filter(t => hit(...t)).map(([n, v, a]) => tile({ kind: 'text', name: n, values: v }, h('div.tprev', { style: { fontFamily: FF[v.font], color: v.fill || '#f1f2f4', letterSpacing: (v.tracking || 0) + 'em', textShadow: v.glow > 1 ? `0 0 12px ${v.glow_color}` : '', fontStyle: /italic/.test(v.font) ? 'italic' : '', fontWeight: { heavy: 860, light: 340 }[v.font] || '' }, class: v.fit && v.fit !== 'block' ? 'big' : '' }, rows(v)), n, a)))]
  if (tab === 'cut') { const G = {}; for (const c of S.catalog?.cuts || []) if (hit(c.name, c.about, c.group)) (G[c.group] ||= []).push(c); return Object.entries(G).sort((a, b) => (b[0] === 'This project') - (a[0] === 'This project')).flatMap(([g, L]) => [h('h3', {}, g), h('div.tgrid', {}, L.map(c => tile({ kind: 'cut', name: c.name }, film('cut', c.name), title(c.name), c.about)))]) }
  if (tab === 'fx') return [h('h3', {}, 'On a clip'), h('div.tgrid', {}, (S.catalog?.fx || []).filter(c => hit(c.name, c.about)).map(c => tile({ kind: 'fx', name: c.name }, film('fx', c.name), title(c.name), c.about))), h('h3', {}, 'On a moment'), h('div.tgrid', {}, (S.catalog?.hits || []).filter(c => hit(c.name)).map(c => tile({ kind: 'hit', name: c.name }, film('hit', c.name), title(c.name), 'Place it on a beat')))]
  if (tab === 'look') return [h('div.tgrid', {}, (S.catalog?.looks || []).filter(c => hit(c.name)).map(c => tile({ kind: 'look', name: c.name }, film('look', c.name, 1), title(c.name), 'On a clip, or the whole edit')))]
  return [...own(), h('h3', {}, 'Ready to use'), h('div.slist', {}, (S.catalog?.sounds || []).filter(n => hit(n)).map(n => tile({ kind: 'sfx', name: n }, h('span.sic', {}, icon('sound', 16)), title(n), ABOUT[n])))]
}
/** The sample of a text of several rows: blocks as wide as each other, running rows cut off at the sides. */
const rows = v => !v.text.includes('\n') ? v.text : h('span.rows', {}, v.text.split('\n').map((r, i) => h('b', { style: v.fit === 'block' ? { fontSize: Math.min(30, 150 / r.length) + 'px', color: i === 1 ? v.styles?.[2]?.fill || '' : '' } : { fontSize: '15px', translate: (i % 2 ? -14 : 0) + 'px' } }, r)))
// Sounds the camera recorded: whole spoken lines and sharp noises, found by listening to the footage.
let sounds = null, askedFor = '', playing = null
const OWN = { lines: ['Spoken lines', 'voice', { gain: 1, duck: .26, echo: .15 }], hits: ['Sounds that fit a picture', 'hit', { gain: .6, duck: .8 }] }
export const HEARD = { shot: 'Gunshot', blade: 'Blade', blow: 'Blow', snap: 'Snap', boom: 'Boom', crash: 'Crash', glass: 'Glass', door: 'Door', horn: 'Horn', wave: 'Wave', thunder: 'Thunder' }
function own() {
  const k = S.assets.map(a => a.path + !!a.shots.length).join('|'), vids = S.assets.some(a => a.kind === 'video' && a.shots.length); if (!vids) return []
  if (k !== askedFor) { askedFor = k; sounds = null; api('heard').then(r => { sounds = r; if (tab === 'sfx') draw() }, () => { sounds = []; if (tab === 'sfx') draw() }) }
  if (!sounds) return [h('h3', {}, 'From your footage'), h('p.hint', {}, 'Listening to the footage…')]
  const L = sounds.flatMap(f => Object.entries(OWN).filter(([w]) => f[w].length && hit(f.name, OWN[w][0], ...f[w].map(x => x.text || HEARD[x.kind]))).map(([w, [n, as, v]]) => [f, w, n, as, v]))
  if (!L.length) return find ? [] : [h('h3', {}, 'From your footage'), h('p.hint', {}, 'No clear voice, and no sound that belongs to something you can see.')]
  return L.flatMap(([f, w, n, as, v]) => [h('h3', { title: f.name }, sounds.length > 1 ? `${n}, ${f.name}` : `${n} from your footage`), h('div.slist', {}, f[w].map(x => tile({ kind: 'sfx', name: 'source', values: { as, src: f.path, in: x.a, dur: x.dur, ...v, ...(x.text ? { says: x.text } : {}), ...(x.kind ? { what: x.kind } : {}) } }, h('button.sic', { title: 'Listen', style: { backgroundImage: `linear-gradient(#0005,#0005),url("${url('thumb', { src: f.path, t: round(x.a + x.dur / 2, 1), h: 72 })}")` }, onclick: e => { e.stopPropagation(); hearIt(f.path, x) } }, icon('play', 14)), x.text || `${x.kind ? (HEARD[x.kind] || title(x.kind)) + ', ' : ''}${tc(x.a, 24, true)}  (${x.dur.toFixed(1)} s)`, 'Press play to listen, plus to add it at the playhead')))])
}
function hearIt(src, x) { const u = url('snippet', { src, a: x.a, d: x.dur }); if (playing && !playing.paused && playing.dataset.u === u) return playing.pause(); playing?.pause(); playing = new Audio(u); playing.dataset.u = u; playing.play().catch(() => toast('This sound could not be played.')) }
const ABOUT = { whoosh: 'Lands as something passes', impact: 'Hard hit', boom: 'Deep hit for a drop', riser: 'Climbs into the moment', reverse: 'Sucks into the cut', tick: 'Clock', heartbeat: 'Two beats', drone: 'Low bed', shutter: 'Camera', glitch: 'Digital break' }
export const FF = { heavy: 'E Archivo', light: 'E Archivo', anton: 'E Anton', bebas: 'E Bebas', narrow: 'E Archivo', wide: 'E ArchivoWide', 'wide-italic': 'E ArchivoWide', sans: 'E Archivo', serif: 'E Playfair', 'serif-italic': 'E Playfair', 'serif-light': 'E Playfair', roman: 'E Cinzel', blackletter: 'E Unifraktur' }

// Two at a time: the browser keeps only a few connections open, and the picture in the viewer must never wait for a sample.
const queue = []; let loading = 0
function next() {
  while (loading < 2 && queue.length) {
    const t = queue.shift(); if (!t.isConnected) { seen.observe(t); continue }
    const i = new Image(), done = () => { loading--; next() }; loading++
    i.onload = () => { t.style.backgroundImage = `url("${i.src}")`; t.classList.add('ok'); done() }; i.onerror = done; i.src = t.dataset.u
  }
}
const seen = new IntersectionObserver(L => { for (const e of L) if (e.isIntersecting) { seen.unobserve(e.target); queue.push(e.target) } next() }, { rootMargin: '160px' })
function film(kind, name, n = 14) { const e = h('div.film', { class: n > 1 ? 'anim' : '', data: { u: S.assets.some(a => a.shots.length) ? url('tile', { kind, name }) : '' } }); if (e.dataset.u) seen.observe(e); return e }

function tile(it, pic, name, about) {
  const e = h('div.tile', { class: it.kind, tabIndex: 0, role: 'button', title: about || name, 'aria-label': `${name}. ${about || ''}` }, h('div.pic', {}, pic, h('button.use', { tabIndex: -1, title: 'Use it here', onclick: ev => { ev.stopPropagation(); use(it) } }, icon('plus', 14))), h('span.tn', {}, name))
  e.addEventListener('dblclick', () => use(it)); e.addEventListener('keydown', k => { if (k.key === 'Enter') use(it) }); grab(e, it, name); return e
}
/** Put a library item where the selection or the playhead is. */
function use(it) {
  if (!S.plan) return toast('Make an edit first: press Auto edit, or start an empty timeline.'); const T = ops.target()
  if (it.kind === 'cut') { const n = S.sel.kind === 'clip' || S.sel.kind === 'cut' ? S.sel.ids : [ops.nearestCut(S.t)?.id].filter(Boolean); return ops.setCut(n, it.name) }
  if (it.kind === 'fx') { ops.addFx(T, it.name); return select('clip', T) } if (it.kind === 'look') { if (S.sel.kind === 'clip') ops.setLook(S.sel.ids, it.name); else ops.setLook(null, it.name); return }
  if (it.kind === 'hit') return ops.addHit(it.name); if (it.kind === 'sfx') return ops.addSound(it.name, S.t, it.values); if (it.kind === 'text') return ops.addText(S.t, it.values)
  if (it.kind === 'shot') { const c = S.sel.kind === 'clip' ? S.sel.ids[0] : null; ops.isEmpty() ? ops.placeShot(it.shot, it.asset, 'replace', clips()[0]) : c ? ops.placeShot(it.shot, it.asset, 'replace', clips().find(x => x.id === c)) : ops.placeShot(it.shot, it.asset, 'insert', ops.nearestCut(S.t)?.start ?? clips().at(-1).end) }
}
function grab(e, it, name) {
  e.addEventListener('pointerdown', d => {
    if (d.button || d.target.closest('.use')) return; let g = null, act = null
    const mv = m => { if (!g) { if (Math.hypot(m.clientX - d.clientX, m.clientY - d.clientY) < 6) return; g = document.body.appendChild(h('div.ghost', {}, icon(TABS.find(t => t[0] === (it.kind === 'shot' ? 'media' : it.kind === 'hit' ? 'fx' : it.kind))?.[2] || 'film', 14), name)); document.body.classList.add('dragging') } m.preventDefault(); g.style.transform = `translate(${m.clientX + 12}px,${m.clientY + 10}px)`; act = landing(m.clientX, m.clientY, it); g.classList.toggle('can', !!act) }
    const up = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); if (!g) return; g.remove(); document.body.classList.remove('dragging'); landing(0, 0, null); act?.() }
    addEventListener('pointermove', mv); addEventListener('pointerup', up)
  })
}

function media() {
  if (!S.assets.length) return [h('div.empty', {}, icon('film', 28), h('p', {}, 'Drop video or images here'), h('button.btn', { onclick: addMedia }, 'Choose files…'))]
  const used = {}; for (const c of clips()) { if (c.shot) used[c.shot] = (used[c.shot] || 0) + 1; for (const p of c.panes || []) used[p.shot] = 1 }
  let L = S.assets.filter(a => !file || a.path === file).flatMap(a => a.shots.map(s => ({ s, a }))).filter(({ s, a }) => hit(s.id, a.name, s.camera)); if (sort === 'action') L.sort((x, y) => y.s.action - x.s.action); if (sort === 'light') L.sort((x, y) => y.s.light - x.s.light); if (sort === 'unused') L = L.filter(q => !used[q.s.id])
  const miss = S.assets.filter(a => a.missing), wait = S.assets.filter(a => a.pending)
  return [...wait.map(a => h('div.pend', { data: { path: a.path } }, h('span', {}, a.name), h('div.prog', {}, h('i', { style: { width: (S.progress?.[a.path] || 0) * 100 + '%' } })))), ...miss.map(a => h('div.miss', {}, icon('warn', 14), `${a.name} was moved or deleted`)), h('div.tgrid.shots', {}, L.map(({ s, a }) => { const img = h('img', { loading: 'lazy', draggable: false, alt: '', src: url('thumb', { src: a.path, t: a.kind === 'image' ? 0 : (s.start + Math.min(s.peak || 0, (s.end - s.start) * .8)).toFixed(1), h: 108, ...(a.kind === 'image' ? {} : { shot: s.id }) }) }); const e = tile({ kind: 'shot', shot: s, asset: a, name: s.id }, img, a.kind === 'image' ? a.name.replace(/\.\w+$/, '') : tc(s.start, a.fps, true), a.kind === 'image' ? 'Image' : `${a.name}, ${(s.end - s.start).toFixed(1)} s, ${s.camera}`)
    if (a.kind !== 'image') { e.querySelector('.pic').append(h('i.len', {}, (s.end - s.start).toFixed(1) + 's')); e.querySelector('.pic').addEventListener('pointermove', m => { const r = m.currentTarget.getBoundingClientRect(), u = clamp((m.clientX - r.left) / r.width, 0, .97), t = (Math.round((s.start + u * (s.end - s.start)) * 2) / 2).toFixed(1); if (img.dataset.t !== t && !img.dataset.busy && t >= s.start) { img.dataset.t = t; img.dataset.busy = 1; const n = new Image(); n.onload = n.onerror = () => { delete img.dataset.busy; if (n.width) img.src = n.src }; n.src = url('thumb', { src: a.path, t, h: 108 }) } }) }
    if (used[s.id]) e.querySelector('.pic').append(h('i.used', { title: `Used ${used[s.id]} times` }, icon('check', 10))); return e }))]
}

export async function run(what, f) { emit('working', what); try { return await f() } catch (e) { fail(e) } finally { emit('working', null) } }
export const addMedia = async () => { try { const p = await api('pick', { kind: 'media', title: 'Add video and images' }); if (p.length) await take(p) } catch (e) { fail(e) } }
export const take = p => run('Watching the footage', async () => { await flush(); await job('assets', { paths: p }); await load() })
export const addSong = async () => { try { const p = await api('pick', { kind: 'audio', title: 'Choose the song' }); if (p.length) await run('Listening to the song', async () => { await flush(); await job('song', { path: p[0] }); await load() }) } catch (e) { fail(e) } }
export const addLyrics = async () => { try { const p = await api('pick', { kind: 'lyrics', title: 'Lyrics with times (.lrc or .srt)' }); if (p.length) await run('Reading the lyrics', async () => { await job('song', { path: S.plan?.song?.path || (await api('rev')).song, lyrics: p[0] }); await load(); toast('Lyrics added. Auto edit can sprinkle a few, or make a lyric video.') }) } catch (e) { fail(e) } }
const AUD = /\.(mp3|wav|flac|m4a|ogg|aac)$/i
export async function upload(files) {
  if (!S.project) return; await run('Copying into the project', async () => { const V = []; let song = null; for (const f of files) { const r = await fetch(url('upload', { name: f.name }), { method: 'POST', body: f }), j = await r.json(); if (!r.ok) throw new Error(j.error); AUD.test(f.name) ? song = j.path : V.push(j.path) } if (song) { emit('working', 'Listening to the song'); await job('song', { path: song }) } if (V.length) { emit('working', 'Watching the footage'); await job('assets', { paths: V }) } await load() })
}
on('busy', () => box?.querySelectorAll('.pend').forEach(e => { e.querySelector('i').style.width = (S.progress?.[e.dataset.path] || 0) * 100 + '%' })); on('project', () => draw()); let last = ''
on('plan', live => { if (live || tab !== 'media') return; const k = clips().map(c => c.shot).join(); if (k !== last) { last = k; draw() } })
