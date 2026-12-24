// Home, Auto edit, Export, versions and shortcuts.
import { h, icon, url, api, job, dialog, fail, toast, pick, seg, slider, title, tc, menu, sleep, color, round } from './core.js'
import { S, on, emit, load, flush, dur, fps, undo } from './store.js'
import { SIZES } from './inspector.js'
import { run, addMedia, addSong } from './library.js'
import { stop } from './monitor.js'
import { settings, pill } from './settings.js'

// ---- home
export function home(root) {
  const R = S.recent || [], f = h('div.home', {}, h('div.hcorner', {}, pill(), h('button.ib', { title: 'Settings', onclick: () => settings() }, icon('gear', 18))), h('div.hl', {}, h('img', { src: 'mark.svg', width: 44, height: 44, alt: '' }), h('h1', {}, 'Eisencut'), h('p', {}, 'Cut pictures to music.'), h('button.btn.main.big', { onclick: create }, icon('plus', 16), 'New project'), h('button.btn.big', { onclick: async () => { try { const p = await api('pick', { kind: 'folder', title: 'Open a project folder' }); if (p[0]) go(p[0]) } catch (e) { fail(e) } } }, icon('folder', 16), 'Open folder…')),
    h('div.hr', {}, h('h2', {}, R.length ? 'Recent' : 'No projects yet'), R.length ? h('div.recent', {}, R.map(r => { const im = h('img', { alt: '', loading: 'lazy', src: r.clips ? url('poster', { dir: r.dir, v: r.time }) : '', onerror: e => e.target.remove() }); return h('button', { onclick: () => go(r.dir), title: r.dir }, h('i.ps', {}, r.clips ? im : icon('film', 22)), h('b', {}, r.name), h('span', {}, r.clips ? `${tc(r.length, 24, true)}  ·  ${r.song || 'no song'}` : 'Not cut yet'), h('small', {}, ago(r.time))) })) : h('p.hint', {}, 'A project is a folder: your song, your footage and every version of the edit.'))); root.replaceChildren(f)
}
const ago = t => { const d = (Date.now() / 1000 - t) / 86400; return d < 1 ? 'today' : d < 2 ? 'yesterday' : d < 30 ? Math.floor(d) + ' days ago' : new Date(t * 1000).toLocaleDateString() }
export async function go(dir) { try { await load(await api('open', { dir })) } catch (e) { fail(e) } }
export function create() {
  let folder = S.prefs?.folder || localStorage.folder || ''; const n = h('input', { value: 'My edit', autofocus: true, 'aria-label': 'Name' }), p = h('input', { value: folder, placeholder: 'Where to keep it', 'aria-label': 'Folder' })
  dialog('New project', h('div.form', {}, h('label', {}, 'Name', n), h('label', {}, 'Folder', h('span.in2', {}, p, h('button.btn', { type: 'button', onclick: async () => { try { const x = await api('pick', { kind: 'folder', title: 'Where to keep the project', start: p.value }); if (x[0]) p.value = x[0] } catch (e) { fail(e) } } }, 'Choose…')))), [{ label: 'Create', main: true, do: async close => { if (!p.value.trim()) return p.focus(); try { localStorage.folder = p.value; const st = await api('new', { folder: p.value.trim(), name: n.value }); close(); await load(st) } catch (e) { fail(e) } } }])
}

// ---- auto edit
const FEEL = v => v < .2 ? 'Dreamy, long shots' : v < .4 ? 'Calm, cinematic' : v < .6 ? 'Balanced' : v < .8 ? 'Driving' : 'Hard, on every hit'
const FAM = { motion: 'Movement', light: 'Light', graphic: 'Graphic', organic: 'Organic', digital: 'Digital', violent: 'Impact', plain: 'Plain cuts' }, COL = [['', 'Let it choose'], ['natural', 'Natural'], ['rich', 'Rich'], ['faded', 'Faded film'], ['duo', 'Two colours'], ['mono', 'Black and white'], ['wash', 'Tinted']]
let form = null
export function auto() {
  if (!S.assets.length || !S.song) return toast(!S.assets.length ? 'Add footage first.' : 'Add a song first.', 'info', !S.assets.length ? ['Add footage', addMedia] : ['Choose a song', addSong])
  const f = form ||= { mix: '', feel: null, fams: new Set(), colour: '', pal: [], len: Math.min(30, Math.round(S.song.duration)), size: S.plan?.size?.join('x') || '1920x1080', order: 'energy', title: '' }
  const feel = h('span.val'), sl = slider({ value: f.feel ?? .5, min: 0, max: 1, label: 'Feel', set: v => { f.feel = v; feel.textContent = FEEL(v) } }); feel.textContent = f.feel == null ? 'From the song' : FEEL(f.feel)
  const fam = h('div.chips', {}, Object.entries(FAM).map(([k, n]) => h('button', { 'aria-pressed': String(f.fams.has(k)), onclick: e => { f.fams.has(k) ? f.fams.delete(k) : f.fams.add(k); e.currentTarget.setAttribute('aria-pressed', f.fams.has(k)) } }, n)))
  const pal = h('div.pal'), dp = () => pal.replaceChildren(...f.pal.map((c, i) => h('span', {}, color(c, v => f.pal[i] = v), h('button.ib', { title: 'Remove', onclick: () => { f.pal.splice(i, 1); dp() } }, icon('close', 10)))), f.pal.length < 5 && h('button.ib', { title: 'Add a colour', onclick: () => { f.pal.push(['#e5392f', '#f2ece0', '#19c3d9', '#ffd400', '#141414'][f.pal.length]); dp() } }, icon('plus', 14)), !f.pal.length && h('span.dim', {}, 'Let it choose')); dp()
  const len = h('input', { type: 'number', min: 5, max: Math.floor(S.song.duration), value: f.len, onchange: e => f.len = +e.target.value, 'aria-label': 'Length in seconds' }), tt = h('input', { value: f.title, placeholder: 'Optional', oninput: e => f.title = e.target.value, 'aria-label': 'Title on screen' })
  dialog('Auto edit', h('div.form.auto', {}, h('p.lead', {}, 'Listens to the song, picks the moments and cuts them to the beat in a style made for this edit. Every new version comes out different.'),
    h('div.two', {}, h('label', {}, 'Format', pick(f.size, SIZES, v => f.size = v, 'Format')), h('label', {}, 'Length', h('span.in2', {}, len, h('span.dim', {}, `of ${tc(S.song.duration, 24, true)}`)))), h('div.fld', {}, h('span', {}, 'Feel', feel), sl), h('div.fld', {}, h('span', {}, 'Transitions', h('span.val', {}, 'none chosen means any')), fam, seg(f.mix, [['', 'Let it choose'], ['0.08', 'Few'], ['0.28', 'Some'], ['0.6', 'Many']], v => f.mix = v, 'How many transitions')),
    h('div.two', {}, h('label', {}, 'Colour', pick(f.colour, COL, v => f.colour = v, 'Colour')), h('label', {}, 'Order', pick(f.order, [['energy', 'Strongest moments first'], ['story', 'As filmed']], v => f.order = v, 'Order'))), h('div.two', {}, h('div.fld', {}, h('span', {}, 'Palette'), pal), h('label', {}, 'Title on screen', tt))),
    [{ label: 'Working with Claude', side: true, icon: 'link', do: () => claude() }, { label: 'Make the edit', main: true, do: close => { close(); make(f) } }], { class: 'wide' })
}
async function make(f) {
  const st = {}; if (f.feel != null) st.drive = round(f.feel, 2); if (f.mix) st.mix = +f.mix; if (f.fams.size) st.families = [...f.fams]; if (f.colour) st.colour = f.colour; if (f.pal.length) st.palette = f.pal
  await run('Cutting the edit to the music', async () => { await flush(); const had = S.plan; const r = await job('direct', { treatment: { length: f.len, order: f.order, ...(f.title ? { title: f.title } : {}), ...(Object.keys(st).length ? { style: st } : {}) }, size: f.size.split('x').map(Number), seed: Math.random() * 1e6 | 0 }); await load(); if (had) S.undo.push(['auto edit', had]); emit('fit'); toast(`New edit: ${S.plan.clips.length} clips${r.repairs ? `, ${r.repairs} things put right on the way` : ''}.`, 'info', ['Another version', () => make(f)]) })
}
export const again = () => form ? make(form) : auto()
export const claude = () => dialog('Working with Claude', h('div.form', {}, h('p', {}, 'Claude can direct this same project: it listens, looks at your footage, builds the edit and changes it when you ask. What it does appears here while you watch, and every step can be undone.'), h('p', {}, 'Connect it once in a terminal:'), h('pre', {}, 'claude mcp add eisencut -- eisencut mcp'), h('p', {}, 'Then say, for example:'), h('pre', {}, `Open the Eisencut project ${S.project?.dir || '…'} and make\na 30 second edit about someone who comes home too late.`)))

// ---- export
export { exporting } from './export.js'

// ---- versions, review, keys
export async function versions() {
  try { await flush(); const all = await api('versions'), now = S.version, L = []; for (const v of all) { const q = L.at(-1), hand = /^by hand/.test(v.note || ''); if (hand && q?.hand && q.time.slice(0, 13) === v.time.slice(0, 13)) q.n++; else L.push({ ...v, hand, n: 1 }) } const d = dialog('Versions', h('div.vers', {}, L.map(v => h('button', { class: v.v === now ? 'on' : '', onclick: async () => { d.close(); if (v.v !== now) { try { const had = S.plan; await api('restore', { version: v.v }); await load(); S.undo.push(['restore', had]); toast('Back to version ' + v.v) } catch (e) { fail(e) } } } }, h('b', {}, v.v), h('span', {}, v.hand ? (v.n > 1 ? `${v.n} changes by hand` : v.note.replace('by hand: ', '')) : v.note || 'edit'), h('small', {}, `${v.clips} clips · ${v.time}`))))) } catch (e) { fail(e) }
}
export const critic = () => run('Reviewing the edit', async () => { await flush(); const c = await job('critique', {}); dialog('Review', h('div.form', {}, h('div.stats', {}, [[Math.round(c.cuts_on_music * 100) + '%', 'cuts on the music'], [c.average_shot.toFixed(2) + ' s', 'average shot'], [Math.round(c.brightness * 100) + '%', 'brightness']].map(([a, b]) => h('div', {}, h('b', {}, a), h('span', {}, b)))), c.issues.length ? h('div.issues', {}, c.issues.map(i => h('button', { onclick: e => { e.target.closest('dialog').close(); emit('goto', i.t) } }, h('em', { class: i.severity }, i.severity), h('span', {}, h('b', {}, tc(i.t || 0, fps(), true) + '  '), i.problem, h('small', {}, i.fix))))) : h('p', {}, 'No problems found.'))) })
export const keys = () => dialog('Shortcuts', h('div.keysl', {}, [['Space', 'Play and pause'], ['← →', 'One frame'], ['↑ ↓', 'Previous and next cut'], ['Home End', 'Start and end'], ['V  C  B  Y', 'Select, razor, ripple trim, slip'], ['Ctrl K', 'Split at the playhead'], ['Del', 'Delete, later cuts keep their beat'], ['Shift Del', 'Delete and close the gap'], ['S', 'Snap on and off'], ['T', 'Add text'], ['Ctrl C, Ctrl V', 'Copy and paste attributes'], ['Ctrl Z, Ctrl Y', 'Undo and redo'], ['+  -  \\', 'Zoom, show everything'], ['Ctrl wheel', 'Zoom at the pointer'], ['F', 'Full screen'], ['Alt while trimming', 'Ripple trim'], ['Shift while dragging', 'Coarse values, no snapping'], ['Ctrl E', 'Export']].map(([a, b]) => h('div', {}, h('kbd', {}, a), h('span', {}, b)))))
