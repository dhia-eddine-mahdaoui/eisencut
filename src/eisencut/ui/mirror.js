// Make one like this: choose a finished video, see how it is built, make it again from your own footage.
import { h, icon, api, job, dialog, fail, toast, pick, seg, tc } from './core.js'
import { S, emit, load, flush } from './store.js'
import { SIZES } from './inspector.js'
import { run } from './library.js'

const FEEL = ['Sadder', 'Happier', 'Darker', 'Brighter', 'Calmer', 'Wilder', 'Warmer', 'Colder', 'Softer', 'Harder', 'Dreamier', 'Monochrome'], AGAINST = [['Sadder', 'Happier'], ['Darker', 'Brighter'], ['Calmer', 'Wilder'], ['Warmer', 'Colder'], ['Softer', 'Harder']]
const f = { path: '', seen: null, dir: '', missing: '', sound: 'reference', size: '', feel: new Set() }

export function mirror() {
  if (f.dir !== S.project?.dir) Object.assign(f, { path: '', seen: null, dir: S.project?.dir, sound: 'reference', missing: S.assets.length ? 'closest' : 'reference', feel: new Set() })
  const board = h('div.board'), go = () => { const b = board.closest('dialog')?.querySelector('footer .btn.main, .btn.main'); if (b) b.disabled = !f.seen }
  const show = () => {
    const s = f.seen; board.replaceChildren(...(s ? [h('div.stats', {}, [[s.shots, 'shots'], [tc(s.duration, 24, true), 'long'], [s.typical_shot.toFixed(2) + ' s', 'typical shot'], [s.bpm ? Math.round(s.bpm) : 'none', s.bpm ? 'beats a minute' : 'music']].map(([a, b]) => h('div', {}, h('b', {}, a), h('span', {}, b)))), h('div.sheet', { tabindex: 0, role: 'img', 'aria-label': 'Every shot of the video' }, h('img', { src: s.sheet, alt: '' }))]
      : [h('button.drop', { onclick: choose }, icon('film', 22), h('b', {}, 'Choose the finished video'), h('span', {}, 'Its shots, cuts, camera, colours and music are read in a few seconds.'))])); go()
  }
  const choose = async () => { try { const p = await api('pick', { kind: 'media', title: 'The finished video to follow' }); if (!p.length) return; board.replaceChildren(h('p.hint', { role: 'status' }, 'Reading the video…')); f.path = p[0]; f.seen = await job('study', { path: p[0] }) } catch (e) { f.seen = null; fail(e) } show() }
  const chips = h('div.chips'), draw = () => chips.replaceChildren(...FEEL.map(n => h('button', { 'aria-pressed': String(f.feel.has(n)), onclick: () => { if (f.feel.has(n)) f.feel.delete(n); else { for (const p of AGAINST) if (p.includes(n)) p.forEach(x => f.feel.delete(x)); f.feel.add(n) } draw() } }, n))); draw()
  dialog('Make one like this', h('div.form.mirror', {}, board,
    h('div.two', {}, h('label', {}, 'Pictures', pick(f.missing, [...(S.assets.length ? [['closest', 'Your footage']] : []), ['reference', S.assets.length ? 'Your footage, the rest from the video' : 'From the video itself']], v => f.missing = v, 'Pictures')), h('label', {}, 'Format', pick(f.size, [['', 'Same as the video'], ...SIZES], v => f.size = v, 'Format'))),
    h('div.fld', {}, h('span', {}, 'Sound'), seg(f.sound, [['reference', "The video's own"], ...(S.song ? [['song', "This project's song"]] : [])], v => f.sound = v, 'Sound')), h('div.fld', {}, h('span', {}, 'Change the feeling', h('span.val', {}, 'none chosen keeps it the same')), chips),
    h('p.hint', {}, 'Shots that are in your footage are found by themselves. Words on the screen are not read here: add them from Text, or ask Claude to do it.')),
    [{ label: 'Choose a video', side: true, icon: 'film', do: choose }, { label: 'Make it', main: true, do: close => { if (!f.seen) return choose(); close(); make() } }], { class: 'wide' }); show()
}
async function make() {
  await run('Making it like the reference', async () => { await flush(); const had = S.plan, r = await job('recreate', { path: f.path, missing: f.missing, sound: f.sound, feeling: [...f.feel].join(', ').toLowerCase() || null, size: f.size ? f.size.split('x').map(Number) : null }); await load(); if (had) S.undo.push(['make one like this', had]); emit('fit'); toast(r.missing === 'reference' ? `${S.plan.clips.length} shots, ${r.exact.length} of them from your footage.` : `${S.plan.clips.length} shots: ${r.exact.length} found exactly, ${Object.keys(r.replaced).length} chosen to fit.`, 'info', ['Change something', mirror]) })
}
