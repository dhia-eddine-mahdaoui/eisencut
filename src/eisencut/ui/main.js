import { h, icon, api, menu, fail, toast, tc } from './core.js'
import { S, on, emit, load, watch, undo, redo, seek, dur, select, flush, chosen } from './store.js'
import { monitor, play, stop, step, full, settled } from './monitor.js'
import { timeline, tool, bar, fitAll, zoom, build } from './timeline.js'
import { library, addMedia, addSong, openTab, upload } from './library.js'
import { inspector } from './inspector.js'
import * as ops from './ops.js'
import * as D from './dialogs.js'
import { mirror } from './mirror.js'
import { settings, pill, greet } from './settings.js'

const app = document.getElementById('app'); let shell, state, title_, work, un, re, veil, bz = null

function make() {
  un = h('button.ib', { title: 'Undo (Ctrl+Z)', onclick: undo }, icon('undo')); re = h('button.ib', { title: 'Redo (Ctrl+Y)', onclick: redo }, icon('redo')); state = h('span.state'); title_ = h('b'); work = h('div.work', { role: 'status' })
  const m = (n, items) => h('button.mb', { onclick: e => menu(0, 0, items(), e.currentTarget) }, n)
  const top = h('header.top', {}, h('button.logo', { title: 'All projects', onclick: async () => { stop(); await flush().catch(() => { }); S.project = null; S.recent = await api('recent'); view() } }, h('img', { src: 'mark.svg', width: 22, height: 22, alt: 'Eisencut' })),
    m('File', () => [{ label: 'New project…', icon: 'plus', do: D.create }, { label: 'Open folder…', icon: 'folder', do: async () => { try { const p = await api('pick', { kind: 'folder', title: 'Open a project folder' }); if (p[0]) D.go(p[0]) } catch (e) { fail(e) } } }, null, { label: 'Import footage…', icon: 'film', do: addMedia }, { label: S.song ? 'Change the song…' : 'Choose the song…', icon: 'music', do: addSong }, null, { label: 'Make one like another video…', icon: 'style', do: mirror }, { label: 'Export…', icon: 'export', key: 'Ctrl E', off: !S.plan, do: D.exporting }]),
    m('Edit', () => [{ label: 'Undo' + (S.undo.length ? ': ' + S.undo.at(-1)[0] : ''), icon: 'undo', key: 'Ctrl Z', off: !S.undo.length, do: undo }, { label: 'Redo', icon: 'redo', key: 'Ctrl Y', off: !S.redo.length, do: redo }, null, { label: 'Split at playhead', icon: 'razor', key: 'Ctrl K', off: !S.plan, do: () => ops.split() }, { label: 'Copy', key: 'Ctrl C', off: !chosen().length, do: ops.copySel }, { label: 'Paste', key: 'Ctrl V', do: ops.paste }, { label: 'Delete', icon: 'trash', key: 'Del', off: !S.sel.kind, do: () => ops.remove() }, null, { label: 'Move every cut onto the beat', icon: 'music', off: !S.plan || !S.song, do: ops.quantize }]),
    m('Help', () => [{ label: 'Shortcuts', icon: 'keys', key: '?', do: D.keys }, { label: 'Working with Claude', icon: 'link', do: D.claude }, null, { label: 'Check for updates', icon: 'download', do: () => settings('check') }, { label: 'Settings…', icon: 'gear', key: 'Ctrl ,', do: () => settings() }]),
    h('div.pt', {}, title_, state), work, pill(), un, re, h('button.ib', { title: 'Versions', onclick: D.versions }, icon('history')), h('button.btn', { onclick: D.critic, title: 'Check rhythm, light, words and safety' }, icon('check', 14), 'Review'), h('button.btn.auto', { onclick: D.auto }, icon('style', 15), 'Auto edit'), h('button.btn.main', { onclick: D.exporting }, icon('export', 14), 'Export'))
  const L = library(), M = monitor(), I = inspector(), T = timeline(), up = h('div.up', {}, L, split('x', 'lib', 340, 250, 620, 1), M, split('x', 'ins', 320, 270, 480, -1), I)
  shell = h('div.shell', {}, top, up, split('y', 'tl', 330, 200, 620, -1), T); veil = h('div.start'); M.querySelector('.stage').append(veil)
}
/** A bar between panels that can be dragged; sizes are remembered. */
function split(ax, k, d, a, b, dir) {
  const set = v => document.documentElement.style.setProperty('--' + k, v + 'px'); let v = +(localStorage['w' + k] || d); set(v)
  return h('div.split.' + ax, { role: 'separator', ondblclick: () => { set(v = d); localStorage['w' + k] = d }, onpointerdown: e => { e.preventDefault(); const s = ax === 'x' ? e.clientX : e.clientY, v0 = v; const mv = m => { v = Math.min(b, Math.max(a, v0 + ((ax === 'x' ? m.clientX : m.clientY) - s) * dir)); set(v) }, up = () => { removeEventListener('pointermove', mv); localStorage['w' + k] = v }; addEventListener('pointermove', mv); addEventListener('pointerup', up, { once: true }) } })
}
function view() {
  if (!S.project) { document.title = 'Eisencut'; D.home(app); return } if (!shell) make(); if (app.firstChild !== shell) { app.replaceChildren(shell); build(); requestAnimationFrame(fitAll) } head(); start()
}
function head() { if (!title_ || !S.project) return; title_.textContent = S.project.name; document.title = S.project.name + ' - Eisencut'; state.textContent = !S.plan ? '' : S.dirty ? 'Saving…' : 'Saved, version ' + S.version; un.disabled = !S.undo.length; re.disabled = !S.redo.length; const lo = S.loading?.name && S.loading.total, w = lo ? `Getting the figure model, once: ${Math.round(100 * S.loading.done / S.loading.total)}%` : bz || S.busy ? (bz || S.busy) + (S.part ? ` ${Math.round(S.part * 100)}%` : '') : ''; work.replaceChildren(...(w ? [h('span.spin.on'), w] : [])); work.classList.toggle('on', !!w); shell.classList.toggle('busy', !!w) }
/** What is still missing before there is an edit, one step at a time. */
function start() {
  veil.style.display = S.plan ? 'none' : ''; if (S.plan) return; const a = S.assets.filter(x => x.shots.length).length, s = !!S.song, st = (n, ok, t, sub, b) => h('li', { class: ok ? 'ok' : '' }, h('i', {}, ok ? icon('check', 13) : n), h('div', {}, h('b', {}, t), h('span', {}, sub)), b)
  veil.replaceChildren(h('ol', {}, st(1, a, 'Footage', a ? `${a} ${a > 1 ? 'files' : 'file'}, ${S.assets.reduce((n, x) => n + x.shots.length, 0)} shots found` : S.assets.length ? 'Studying it now, this happens once' : 'Drop video or images anywhere', h('button.btn', { onclick: addMedia }, a ? 'Add more' : 'Choose…')), st(2, s, 'Song', s ? `${S.song.name}, ${S.song.bpm.toFixed(0)} BPM, ${S.song.mood.slice(0, 2).join(', ')}` : 'The edit follows its beats and drops', h('button.btn', { onclick: addSong }, s ? 'Change' : 'Choose…')), st(3, false, 'First cut', 'Let Eisencut make one, or build it yourself', h('span.pair', {}, h('button.btn.main', { disabled: !a || !s, onclick: D.auto }, 'Auto edit'), h('button.btn', { disabled: !s, onclick: async () => { try { await api('blank', {}); await load() } catch (e) { fail(e) } } }, 'Empty timeline')))))
}

addEventListener('keydown', e => {
  if (!S.project || document.querySelector('dialog[open]') || e.target.closest('input,textarea,select')) return; const c = e.ctrlKey || e.metaKey, k = e.key.toLowerCase(); let u = true
  if (c) { if (k === 'z') e.shiftKey ? redo() : undo(); else if (k === 'y') redo(); else if (k === 'k') ops.split(); else if (k === 'c') ops.copySel(); else if (k === 'v') ops.paste(); else if (k === 'e') D.exporting(); else if (k === ',') settings(); else if (k === 's') flush().then(() => toast('Saved. Eisencut also saves on its own.')); else if (k === 'i') addMedia(); else if (k === 'a') select('clip', S.plan?.clips.map(x => x.id) || []); else u = false }
  else if (e.target.closest('.menu')) u = false
  else if (k === ' ' || k === 'k') play(); else if (k === 'arrowleft') step(e.shiftKey ? -10 : -1); else if (k === 'arrowright') step(e.shiftKey ? 10 : 1); else if (k === 'arrowup') { stop(); ops.jump(-1) } else if (k === 'arrowdown') { stop(); ops.jump(1) } else if (k === 'home') { stop(); seek(0) } else if (k === 'end') { stop(); seek(dur()) }
  else if (k === 'delete' || k === 'backspace') ops.remove(e.shiftKey); else if (k === 'v') tool('select'); else if (k === 'c') tool('razor'); else if (k === 'b') tool('ripple'); else if (k === 'y') tool('slip'); else if (k === 's') { S.snap = !S.snap; bar() } else if (k === 't') { if (S.plan) ops.addText() } else if (k === 'f') full(); else if (k === '+' || k === '=') zoom(+localStorage.pps * 1.4 || 80); else if (k === '-') zoom(+localStorage.pps / 1.4 || 40); else if (k === '\\') fitAll(); else if (k === '?') D.keys(); else if (k === 'escape') select(null); else u = false
  if (u) { e.preventDefault(); e.stopPropagation() }
}, true)
addEventListener('dragover', e => e.preventDefault()); addEventListener('drop', e => { e.preventDefault(); if (e.dataTransfer?.files.length && !e.defaultPrevented) upload([...e.dataTransfer.files]) })
app.addEventListener('drop', e => { if (e.target.closest('.library')) return; e.preventDefault(); e.stopPropagation(); if (e.dataTransfer?.files.length) upload([...e.dataTransfer.files]) })
addEventListener('beforeunload', e => { if (S.dirty) { flush(); e.preventDefault() } })
on('project', view); on('plan', () => { if (shell && S.project) { head(); start() } }); on('saved', head); on('busy', head); on('working', w => { bz = w; head() }); on('fit', () => requestAnimationFrame(fitAll)); on('goto', t => { stop(); seek(t || 0) })
load().catch(e => { app.replaceChildren(h('div.home', {}, h('div.hl', {}, h('h1', {}, 'Eisencut'), h('p', {}, e.message)))) }); watch(); greet()
if (new URLSearchParams(location.search).has('debug')) window.E = { S, ops, emit, seek, play, stop, settled }
