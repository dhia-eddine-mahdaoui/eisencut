// Settings, and everything about updates: the alert, what is new, and the restart.
import { h, icon, api, job, dialog, fail, toast, seg, sleep } from './core.js'
import { S, on, flush, load } from './store.js'
import { stop } from './monitor.js'

const MB = n => n > 1e9 ? (n / 1e9).toFixed(1) + ' GB' : n > 1e6 ? Math.round(n / 1e6) + ' MB' : n > 0 ? 'under 1 MB' : 'empty'
const link = (u, t) => h('a', { href: u, target: '_blank', rel: 'noopener noreferrer' }, t)
const when = t => { const m = (Date.now() / 1000 - t) / 60; return !t ? 'Not checked yet' : m < 2 ? 'Checked just now' : m < 90 ? `Checked ${Math.round(m)} minutes ago` : m < 2880 ? `Checked ${Math.round(m / 60)} hours ago` : `Checked ${Math.round(m / 1440)} days ago` }

// ---- the button that appears when there is something new
const pills = new Set(); let U = {}, told = null
export function pill() { const b = h('button.btn.upd', { onclick: () => whatsNew(), hidden: true }); pills.add(b); paint(); return b }
function paint() {
  for (const b of pills) { b.hidden = !U.newer || U.mode === 'off'; b.replaceChildren(h('i'), U.step === 'downloading' ? `Updating ${Math.round((U.part || 0) * 100)}%` : 'Update'); b.title = U.newer ? `Eisencut ${U.latest} is ${U.ready ? 'ready' : 'out'}` : '' }
}
on('update', u => {
  U = u || {}; paint()
  if (U.newer && U.mode !== 'off' && (U.ready || U.source || U.mode === 'tell') && told !== U.latest + U.ready) { told = U.latest + U.ready; toast(U.ready ? `Eisencut ${U.latest} is ready. It will be there the next time you start.` : `Eisencut ${U.latest} is out.`, 'info', [U.ready ? 'Restart now' : 'See what is new', () => U.ready ? install() : whatsNew()], true) }
})

/** Release notes as plain elements, never as HTML. */
function notes(t) {
  const out = []; let ul = null; const clean = s => s.replace(/\*\*|`/g, '').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').replace(/ (by @\S+ )?in https:\S+$/, '')
  for (const l of (t || '').split(/\r?\n/)) {
    const s = l.trim(); if (!s || /^\*\*Full Changelog/.test(s)) { ul = null; continue }
    if (/^#+ /.test(s)) { ul = null; out.push(h('h3', {}, clean(s.replace(/^#+ /, '')))) } else if (/^[-*] /.test(s)) { if (!ul) out.push(ul = h('ul')); ul.append(h('li', {}, clean(s.slice(2)))) } else { ul = null; out.push(h('p', {}, clean(s))) }
  }
  return out
}
async function whatsNew() {
  let s; try { s = (await api('settings')).update } catch (e) { return fail(e) }
  if (!s.newer) return toast(`You have the newest version, ${s.current}.`)
  dialog(`Eisencut ${s.latest}`, h('div.form.news', {}, h('p.dim', {}, `You have ${s.current}.` + (s.date ? ` Published ${new Date(s.date).toLocaleDateString()}.` : '')), s.failed && h('p.warn', {}, s.failed), notes(s.notes), s.source && h('p', {}, 'This copy runs from source, so update it with git pull.')),
    s.source ? [{ label: 'Close', main: true, do: c => c() }] : [{ label: 'Later', side: true, do: c => c() }, { label: s.ready ? 'Restart and update' : `Update${s.size ? ', ' + MB(s.size) : ''}`, main: true, do: c => { c(); install() } }])
}
async function install() {
  const bar = h('i'), txt = h('p', { role: 'status' }, 'Downloading the new version'), was = S.app; let d, gone = false
  try {
    stop(); await flush(); d = dialog('Updating', h('div.form', {}, h('div.prog.big', {}, bar), txt), [], { lock: true })
    const tick = setInterval(() => { if (U.part) bar.style.width = U.part * 80 + '%' }, 300)
    try { await job('update-install', {}) } catch (e) { if (!/not running/.test(e.message)) throw e } finally { clearInterval(tick) }
    bar.style.width = '85%'; txt.textContent = 'Putting it in place. Your project is saved, and this window comes back on its own.'
    for (let i = 0; i < 400; i++) { await sleep(1000); bar.style.width = Math.min(98, 85 + i / 3) + '%'; try { const r = await api('rev'); if (r.app && (gone || r.app !== was)) return location.reload() } catch { gone = true } }
    throw new Error('Eisencut did not come back. Start it again from where you usually do.')
  } catch (e) { d?.close(); fail(e) }
}
/** After a restart: say what happened, once. */
export async function greet() {
  try { const n = await api('news'); if (n.error) toast(n.error, 'error'); else if (n.to) toast(`Eisencut is now version ${n.to}.`) } catch { }
}

// ---- the window
export async function settings(at) {
  let D; try { D = await api('settings') } catch (e) { return fail(e) }
  const set = async (k, v) => { try { D.prefs = await api('settings', { [k]: v }); S.prefs = D.prefs } catch (e) { fail(e) } }
  const line = h('span', { role: 'status' }), act = h('button.btn', {}), folder = h('span.path', {}), used = h('span.dim'), clear = h('button.btn', { disabled: !D.cache.size, onclick: async () => { clear.disabled = true; try { D = await api('clear', {}); show(); toast('Cleared. Previews are made again when you need them.') } catch (e) { fail(e); clear.disabled = false } } }, 'Clear')
  const show = () => {
    const u = D.update; line.textContent = u.newer ? `Version ${u.latest} is ${u.ready ? 'ready to install' : 'out'}` : 'This is the newest version'; line.className = u.newer ? 'new' : 'dim'
    act.replaceChildren(u.newer ? (u.ready ? 'Restart and update' : 'See what is new') : 'Check for updates'); act.className = 'btn' + (u.newer ? ' main' : ''); ago.textContent = when(u.checked)
    folder.textContent = D.prefs.folder || 'Wherever you last chose'; used.textContent = D.cache.name ? MB(D.cache.size) : 'No project open'
  }, ago = h('span.dim')
  act.onclick = async () => { const u = D.update; if (u.newer) { box.close(); return u.ready ? install() : whatsNew() } act.disabled = true; line.textContent = 'Looking…'; try { D.update = await api('update-check', {}) } catch (e) { fail(e) } act.disabled = false; show() }
  const row = (n, ...k) => h('div.setr', {}, h('span', {}, n), h('div', {}, ...k)), sec = (t, ...k) => h('section', {}, h('h3', {}, t), ...k)
  const box = dialog('Settings', h('div.form.settings', {},
    sec('Updates', row(`Version ${D.update.current}`, line, act), row('New versions', seg(D.prefs.updates, [['auto', 'Install'], ['tell', 'Tell me'], ['off', 'Never look']], v => set('updates', v), 'New versions')), h('p.dim', {}, D.update.source ? 'This copy runs from source, so updates come with git pull. ' : 'Eisencut asks GitHub once a day. New versions are downloaded in the background and installed when you restart, never while you work. ', ago)),
    sec('Files', row('New projects go in', folder, h('button.btn', { onclick: async () => { try { const x = await api('pick', { kind: 'folder', title: 'Where to keep new projects', start: D.prefs.folder }); if (x[0]) { await set('folder', x[0]); show() } } catch (e) { fail(e) } } }, 'Choose…')), row('Previews of this project', used, clear), row('Models for people and faces', h('span.dim', {}, D.models.size ? MB(D.models.size) : 'Downloaded when first needed'), D.models.size > 0 && h('button.btn', { onclick: () => api('reveal', { path: D.models.path }).catch(fail) }, 'Show'))),
    sec('This computer', row('Eisencut may use', seg(D.prefs.power, [['quiet', 'A little'], ['balanced', 'Half'], ['full', 'Everything']], v => set('power', v), 'How much of the processor')), h('p.dim', {}, 'How much of the processor long work may take: studying footage, automatic edits, previews. The programs you are using always go first.'), row('Graphics', h('span', {}, D.graphics)), row('Python', h('span', {}, D.python))),
    sec('About', h('p', {}, 'Eisencut is free and open source, made by Dhia Eddine Mahdaoui. ', link('https://github.com/dhia-eddine-mahdaoui/eisencut', 'Project page'), ' and ', link('https://github.com/dhia-eddine-mahdaoui/eisencut/issues', 'problem reports'), '.'))), [{ label: 'Done', main: true, do: c => c() }], { class: 'wide' })
  show(); if (at === 'check') act.click()
}
