// Small building blocks: elements, icons, server calls, menus, dialogs and the draggable number.
export const KEY = new URLSearchParams(location.search).get('k') || sessionStorage.k || ''
if (KEY) sessionStorage.k = KEY

export function h(tag, props, ...kids) {
  const [t, ...cls] = tag.split('.'), e = document.createElement(t || 'div')
  if (cls.length) e.className = cls.join(' ')
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v)
    else if (k === 'style') typeof v === 'string' ? e.style.cssText = v : Object.assign(e.style, v)
    else if (k === 'data') Object.assign(e.dataset, v)
    else if (k === 'class') e.className += ' ' + v
    else if (k in e && k !== 'list') e[k] = v
    else e.setAttribute(k, v === true ? '' : v)
  }
  e.append(...kids.flat(3).filter(x => x != null && x !== false))
  return e
}

const P = {
  gear: 'M3 6h6M13 6h4M3 14h3M10 14h7M11 4a2 2 0 100 4 2 2 0 000-4zM8 12a2 2 0 100 4 2 2 0 000-4z', download: 'M10 3v9M6.500 8.500L10 12l3.500-3.500M4 12v4h12v-4',
  select: 'M5 3l10 8.200-4.600.7 2.700 5-2 1-2.700-5L5 16z', razor: 'M4 13.500L12.500 5l3 3L7 16.500H4zM10.500 7l3 3', slip: 'M3 10h14M6 7l-3 3 3 3M14 7l3 3-3 3M8.500 5v10M11.500 5v10', ripple: 'M4 4v12M7 10h9M13 7l3 3-3 3',
  magnet: 'M5 4v6a5 5 0 0010 0V4M5 7h3M12 7h3M8 4v6a2 2 0 004 0V4M5 4h3M12 4h3', play: 'M6 4l10 6-10 6z', pause: 'M6 4h3v12H6zM11 4h3v12h-3z', prev: 'M5 5v10M15 5l-7 5 7 5z', next: 'M15 5v10M5 5l7 5-7 5z', back: 'M12 5l-6 5 6 5zM15 5v10', fwd: 'M8 5l6 5-6 5zM5 5v10',
  undo: 'M7 5L3.500 8.500 7 12M4 8.500h8a4 4 0 010 8H9', redo: 'M13 5l3.500 3.500L13 12M16 8.500H8a4 4 0 000 8h3', plus: 'M10 4v12M4 10h12', minus: 'M4 10h12', close: 'M5 5l10 10M15 5L5 15', check: 'M4 10.500l4 4 8-9', chev: 'M6 8l4 4 4-4', right: 'M8 5l5 5-5 5', more: 'M5 10h.01M10 10h.01M15 10h.01',
  image: 'M3 4h14v12H3zM3 13l4-4 4 4 2-2 4 4M13 7.500h.010',
  film: 'M3 5h14v10H3zM6 5v10M14 5v10M3 8.300h3M3 11.600h3M14 8.300h3M14 11.600h3', text: 'M4 6V4h12v2M10 4v12M7.500 16h5', trans: 'M3 5h6v10H3zM11 5h6v10h-6zM9 10h2', fx: 'M10 3l1.700 4.600L16.500 9l-4.800 1.500L10 16l-1.700-5.500L3.500 9l4.800-1.400z', look: 'M10 3.500a6.500 6.500 0 100 13zM10 3.500a6.500 6.500 0 010 13', sound: 'M4 8v4h3l4 3.500v-11L7 8zM13.500 7.500a3.500 3.500 0 010 5M15.500 5.500a6.300 6.300 0 010 9', style: 'M4 16l8-8M13 3v3M11.500 4.500h3M16 8v3M14.500 9.500h3M7 4v2M6 5h2',
  music: 'M7 15V5l9-2v10M7 15a2 2 0 11-4 0 2 2 0 014 0zM16 13a2 2 0 11-4 0 2 2 0 014 0z', folder: 'M3 6h5l1.500 2H17v8H3z', export: 'M10 12V3M6.500 6.500L10 3l3.500 3.500M4 11v5h12v-5', history: 'M4 10a6 6 0 101.800-4.300L4 7.500M4 4v3.500h3.500M10 7v3.500l2.500 1.500', trash: 'M4 6h12M8 6V4h4v2M6 6l.700 10h6.600L14 6', reset: 'M5 10a5 5 0 101.500-3.600L5 8M5 5v3h3', clock: 'M10 5v5l3 2M10 3a7 7 0 100 14 7 7 0 000-14z', key: 'M10 5l5 5-5 5-5-5z', eye: 'M2.500 10S5 5.500 10 5.500 17.500 10 17.500 10 15 14.500 10 14.500 2.500 10 2.500 10zM10 8a2 2 0 100 4 2 2 0 000-4z',
  full: 'M4 8V4h4M12 4h4v4M16 12v4h-4M8 16H4v-4', guides: 'M3 5h14v10H3zM5.500 7.500h9v5h-9z', home: 'M3.500 9.500L10 4l6.500 5.500M5.500 8.500V16h9V8.500', search: 'M9 4a5 5 0 100 10A5 5 0 009 4zM13 13l3.500 3.500', link: 'M8 12l4-4M7 9l-2 2a2.800 2.800 0 004 4l2-2M13 11l2-2a2.800 2.800 0 00-4-4L9 7', keys: 'M3 6h14v9H3zM6 9h.01M9 9h.01M12 9h.01M7 12h6', dice: 'M4 4h12v12H4zM7.500 7.500h.01M12.500 12.500h.01M10 10h.01M12.500 7.500h.01M7.500 12.500h.01', loop: 'M5 8a4 4 0 014-3h5M12 3l2 2-2 2M15 12a4 4 0 01-4 3H6M8 17l-2-2 2-2', info: 'M10 9v5M10 6.500h.01M10 3a7 7 0 100 14 7 7 0 000-14z', fit: 'M3 10h14M6 7l-3 3 3 3M14 7l3 3-3 3', warn: 'M10 4l7 12H3zM10 9v3M10 14h.01', move: 'M10 3v14M3 10h14M8 5l2-2 2 2M8 15l2 2 2-2M5 8l-2 2 2 2M15 8l2 2-2 2',
}
const SOLID = new Set(['play', 'pause', 'select', 'key', 'prev', 'next'])
export function icon(n, s = 16) {
  const e = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); e.setAttribute('viewBox', '0 0 20 20'); e.setAttribute('width', s); e.setAttribute('height', s); e.setAttribute('aria-hidden', 'true'); e.classList.add('i')
  e.innerHTML = `<path d="${P[n] || ''}" ${SOLID.has(n) ? 'fill="currentColor" stroke="currentColor" stroke-width="1.2"' : 'fill="none" stroke="currentColor" stroke-width="1.4"'} stroke-linecap="round" stroke-linejoin="round"/>`
  if (n === 'more' || n === 'keys' || n === 'dice') e.firstChild.setAttribute('stroke-width', n === 'more' ? 2.4 : 1.7); return e
}

export const url = (p, q = {}) => `/api/${p}?` + new URLSearchParams({ ...q, k: KEY })
export async function api(p, body, q) {
  let r
  try { r = await fetch(url(p, q), body === undefined ? {} : { method: 'POST', body: JSON.stringify(body) }) } catch { throw new Error('Eisencut is not running any more. Start it again to continue.') }
  const j = await r.json(); if (!r.ok) throw new Error(j.error || 'Something went wrong'); return j
}
export async function job(p, body, tick) {
  const { job: id } = await api(p, body)
  for (;;) { await sleep(350); const j = await api('job', undefined, { id }); tick?.(j); if (j.state === 'failed') throw new Error(j.error); if (j.state === 'done') return j.result }
}
export const sleep = ms => new Promise(r => setTimeout(r, ms))
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v))
export const round = (v, n = 3) => +(+v).toFixed(n)
const CAPS = { crt: 'CRT', vhs: 'VHS', rgb: 'RGB', iris: 'Iris' }
export const title = s => CAPS[s] || String(s).replace(/[-_]/g, ' ').replace(/^./, c => c.toUpperCase())
export function tc(t, fps = 24, short) {
  t = Math.max(0, t); const f = Math.floor(t * fps + 1e-4), F = Math.round(fps), s = Math.floor(f / fps + 1e-6), q = Math.min(F - 1, Math.round(f - s * fps)), z = n => String(n).padStart(2, '0')
  return short ? `${Math.floor(s / 60)}:${z(s % 60)}` : `${z(Math.floor(s / 3600))}:${z(Math.floor(s / 60) % 60)}:${z(s % 60)}:${z(Math.max(0, q))}`
}

// ---- messages
let shelf
export function toast(msg, kind = 'info', act, stay) {
  shelf ||= document.body.appendChild(h('div.toasts', { role: 'status', 'aria-live': 'polite' }))
  const e = h('div.toast', { class: kind }, icon(kind === 'error' ? 'warn' : 'info'), h('span', {}, msg), act && h('button.link', { onclick: () => { act[1](); e.remove() } }, act[0]), h('button.ib', { title: 'Dismiss', onclick: () => e.remove() }, icon('close', 12)))
  shelf.append(e); setTimeout(() => e.remove(), stay ? 30000 : kind === 'error' ? 9000 : 4500); return e
}
export const fail = e => toast(e.message || String(e), 'error')

// ---- menus
let open
export function menu(x, y, items, anchor) {
  closeMenu(); const m = h('div.menu', { role: 'menu' })
  for (const i of items) {
    if (!i) { m.append(h('hr')); continue }
    if (i.head) { m.append(h('div.mh', {}, i.head)); continue }
    m.append(h('button', { role: 'menuitem', disabled: i.off, onclick: () => { closeMenu(); i.do() } }, h('span.mi', {}, i.icon && icon(i.icon, 14), i.on && icon('check', 14)), h('span', {}, i.label), i.key && h('kbd', {}, i.key)))
  }
  document.body.append(m); if (anchor) { const r = anchor.getBoundingClientRect(); x = r.left; y = r.bottom + 4 }
  const b = m.getBoundingClientRect(); m.style.left = clamp(x, 6, innerWidth - b.width - 6) + 'px'; m.style.top = (y + b.height > innerHeight - 6 ? Math.max(6, (anchor ? anchor.getBoundingClientRect().top - 4 : y) - b.height) : y) + 'px'; open = m
  m.querySelector('button:not(:disabled)')?.focus({ preventScroll: true })
  m.addEventListener('keydown', e => { const B = [...m.querySelectorAll('button:not(:disabled)')], i = B.indexOf(document.activeElement); if (e.key === 'ArrowDown') B[(i + 1) % B.length].focus(); else if (e.key === 'ArrowUp') B[(i - 1 + B.length) % B.length].focus(); else if (e.key === 'Escape') closeMenu(); else return; e.preventDefault(); e.stopPropagation() })
}
export function closeMenu() { open?.remove(); open = null }
addEventListener('pointerdown', e => { if (open && !open.contains(e.target)) closeMenu() }, true)
addEventListener('blur', closeMenu)

// ---- dialogs
export function dialog(name, body, buttons = [], opt = {}) {
  const was = document.activeElement, close = v => { d.close(); d.remove(); opt.onclose?.(v); was?.focus?.({ preventScroll: true }) }
  const d = h('dialog.dlg', { class: opt.class || '', oncancel: e => { e.preventDefault(); if (!opt.lock) close() } }, h('header', {}, h('h2', {}, name), !opt.lock && h('button.ib', { title: 'Close', onclick: () => close() }, icon('close', 14))), h('div.dbody', {}, body), buttons.length ? h('footer', {}, buttons.map(b => h('button.btn', { class: b.main ? 'main' : b.side ? 'side' : '', onclick: () => b.do(close) }, b.icon && icon(b.icon, 14), b.label))) : null)
  document.body.append(d); d.showModal(); (d.querySelector('[autofocus]') || d.querySelector('.main'))?.focus(); return { el: d, close }
}

// ---- fields
/** A value you drag sideways to change, click to type into, double-click to reset. */
export function scrub({ value, min = -1e9, max = 1e9, step = .01, unit = '', show, reset, set, label }) {
  let v = value; const dec = step >= 1 ? 0 : step >= .1 ? 1 : 2, fmt = x => (show ? show(x) : (+x).toFixed(dec)) + unit
  const e = h('span.scrub', { tabIndex: 0, role: 'spinbutton', 'aria-label': label, 'aria-valuenow': v, title: 'Drag to change, click to type' }, fmt(v))
  const put = (x, end) => { v = clamp(round(x, 4), min, max); e.textContent = fmt(v); e.setAttribute('aria-valuenow', v); set(v, end) }
  e.addEventListener('pointerdown', d => {
    if (d.button) return; d.preventDefault(); e.focus(); e.setPointerCapture(d.pointerId); let x = d.clientX, moved = 0, cur = v
    const mv = m => { const dx = m.clientX - x; x = m.clientX; moved += Math.abs(dx); if (moved < 3) return; cur += dx * step * (m.shiftKey ? 10 : m.ctrlKey ? .1 : 1); cur = clamp(cur, min, max); put(cur, false) }
    const up = () => { e.removeEventListener('pointermove', mv); e.removeEventListener('pointerup', up); e.removeEventListener('pointercancel', up); moved >= 3 ? put(cur, true) : type() }
    e.addEventListener('pointermove', mv); e.addEventListener('pointerup', up); e.addEventListener('pointercancel', up)
  })
  const type = () => { const i = h('input.scrubin', { value: show ? parseFloat(show(v)) : +(+v).toFixed(dec), onblur: () => done(true), onkeydown: k => { if (k.key === 'Enter') done(true); if (k.key === 'Escape') done(false); k.stopPropagation() } }); let on = 1; const done = ok => { if (!on) return; on = 0; const n = parseFloat(i.value.replace(',', '.')); i.replaceWith(e); if (ok && !isNaN(n)) put(show ? n / (parseFloat(show(1)) || 1) : n, true); e.focus() }; e.replaceWith(i); i.focus(); i.select() }
  e.addEventListener('keydown', k => { const s = step * (k.shiftKey ? 10 : 1); if (k.key === 'ArrowUp' || k.key === 'ArrowRight') put(v + s, true); else if (k.key === 'ArrowDown' || k.key === 'ArrowLeft') put(v - s, true); else if (k.key === 'Enter') type(); else return; k.preventDefault(); k.stopPropagation() })
  if (reset != null) e.addEventListener('dblclick', () => put(reset, true)); e.update = x => { v = x; e.textContent = fmt(x) }; return e
}
export function slider({ value, min, max, step = .01, mid, set, label }) {
  const bar = h('span.track', {}, h('span.fill')), e = h('span.slider', { 'aria-hidden': 'true' }, bar, h('span.knob')); let v = value
  const draw = () => { const p = (v - min) / (max - min) * 100, m = mid == null ? 0 : (mid - min) / (max - min) * 100; bar.firstChild.style.left = Math.min(p, m) + '%'; bar.firstChild.style.width = Math.abs(p - m) + '%'; e.lastChild.style.left = p + '%' }
  e.addEventListener('pointerdown', d => { d.preventDefault(); e.setPointerCapture(d.pointerId); const go = (m, end) => { const r = e.getBoundingClientRect(); v = clamp(min + (m.clientX - r.left) / r.width * (max - min), min, max); if (mid != null && Math.abs(v - mid) < (max - min) * .015) v = mid; v = round(v, 3); draw(); set(v, end) }; go(d, false); const mv = m => go(m, false), up = m => { e.removeEventListener('pointermove', mv); go(m, true) }; e.addEventListener('pointermove', mv); e.addEventListener('pointerup', up, { once: true }) })
  e.update = x => { v = x; draw() }; draw(); return e
}
export const pick = (value, options, set, label) => h('span.selwrap', {}, h('select', { 'aria-label': label, onchange: e => set(e.target.value) }, options.map(o => { const [v, n] = Array.isArray(o) ? o : [o, title(o)]; return h('option', { value: v, selected: v === value }, n) })), icon('chev', 12))
export const seg = (value, options, set, label) => { const e = h('span.seg', { role: 'radiogroup', 'aria-label': label }); const draw = v => e.replaceChildren(...options.map(([k, n, ic]) => h('button', { role: 'radio', 'aria-checked': String(k === v), title: n, class: k === v ? 'on' : '', onclick: () => { draw(k); set(k) } }, ic ? icon(ic, 14) : n))); draw(value); return e }
export const toggle = (value, set, label) => { const e = h('button.tog', { role: 'switch', 'aria-checked': String(!!value), 'aria-label': label, onclick: () => { value = !value; e.setAttribute('aria-checked', value); set(value) } }); return e }
export const color = (value, set, label) => { const i = h('input', { type: 'color', value: /^#[0-9a-f]{6}$/i.test(value) ? value : '#ffffff', 'aria-label': label, oninput: e => { w.style.background = e.target.value; set(e.target.value, false) }, onchange: e => set(e.target.value, true) }), w = h('label.swatch', { style: { background: value || '#ffffff' } }, i); return w }
