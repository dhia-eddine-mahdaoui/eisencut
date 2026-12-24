// The export window: ready-made choices on the left, every setting on the right, and what will come out of it at the bottom.
import { h, icon, api, job, dialog, fail, toast, pick, seg, slider, toggle, tc, clamp } from './core.js'
import { S, flush, dur, fps } from './store.js'
import { stop } from './monitor.js'

const EXT = { h264: '.mp4', h265: '.mp4', prores: '.mov', webm: '.webm', gif: '.gif', wav: '.wav', mp3: '.mp3' }
const TYPES = [['h264', 'MP4, H.264 (plays everywhere)'], ['h265', 'MP4, H.265 (smaller files)'], ['prores', 'MOV, ProRes (for editing)'], ['webm', 'WebM, VP9 (for websites)'], ['gif', 'GIF (no sound)'], ['wav', 'WAV, sound only'], ['mp3', 'MP3, sound only']]
const SHAPES = [['wide', 'Wide 16:9', 16 / 9], ['phone', 'Phone 9:16', 9 / 16], ['portrait', 'Portrait 4:5', .8], ['square', 'Square 1:1', 1], ['cinema', 'Cinema 21:9', 64 / 27]]
const LOUD = [['', 'As set in the project'], ['-14', 'Online, −14 LUFS'], ['-16', 'Podcast, −16 LUFS'], ['-9', 'Loud, −9 LUFS'], ['-23', 'Television, −23 LUFS']]
const base = { format: 'h264', shapes: ['same'], size: 0, fps: 0, rate: 'quality', quality: 85, mbps: 20, fit_mb: 16, speed: 'balanced', sound: true, sound_kbps: 256, loudness: '' }
const PRESETS = [
  ['The edit as it is', 'High quality MP4', {}],
  ['YouTube', 'Wide, extra quality', { shapes: ['wide'], quality: 92, sound_kbps: 320, loudness: '-14' }],
  ['TikTok, Reels, Shorts', 'Phone, 1080 × 1920', { shapes: ['phone'], size: 1080, rate: 'mbps', mbps: 16, loudness: '-14' }],
  ['Instagram post', 'Portrait, 1080 × 1350', { shapes: ['portrait'], size: 1080, rate: 'mbps', mbps: 12, loudness: '-14' }],
  ['WhatsApp', 'Fits in 16 MB', { size: 720, rate: 'fit', fit_mb: 16, speed: 'small', sound_kbps: 128 }],
  ['Discord', 'Fits in 10 MB', { size: 720, rate: 'fit', fit_mb: 10, speed: 'small', sound_kbps: 128 }],
  ['Another editor', 'ProRes, light to edit', { format: 'prores', quality: 90 }],
  ['GIF', '480p, 15 a second', { format: 'gif', size: 480, fps: 15 }],
  ['Sound only', 'WAV', { format: 'wav' }]]
const even = v => Math.round(v / 2) * 2
const secs = v => { const p = String(v).trim().replace(',', '.').split(':').map(Number); return p.some(isNaN) ? NaN : p.reduce((a, b) => a * 60 + b, 0) }
const clock = t => `${Math.floor(t / 60)}:${(t % 60).toFixed(2).padStart(5, '0')}`
const mb = b => b >= 1000 ? (b / 1000).toFixed(1) + ' GB' : b >= 10 ? Math.round(b) + ' MB' : b.toFixed(1) + ' MB'

/** Width and height of the picture for one shape. */
function px(s, k) {
  const [w, hh] = S.plan.size, short = s.size || Math.min(w, hh), a = k === 'same' ? w / hh : SHAPES.find(x => x[0] === k)[2]
  return a >= 1 ? [even(short * a), even(short)] : [even(short), even(short / a)]
}
const seen = () => +localStorage['weight:' + S.project.dir] || 0                                  // how heavy this project's pictures turned out last time
/** Expected megabytes as [low, high]. Quality mode depends on the picture, so it stays a range. */
function guess(s, len) {
  if (s.format === 'wav') return [len * .192, len * .192]; if (s.format === 'mp3') return [len * Math.min(320, s.sound_kbps) / 8000, len * Math.min(320, s.sound_kbps) / 8000]; if (s.format === 'gif') return null
  const snd = s.sound ? len * (s.format === 'prores' ? 1536 : s.sound_kbps) / 8000 : 0; let lo = 0, hi = 0
  for (const k of s.shapes) {
    const [w, hh] = px(s, k), rate = w * hh * (s.fps || fps()) / 1e6
    if (s.format === 'prores') { const m = rate / 62.2 * [45, 102, 147, 220][s.quality < 40 ? 0 : s.quality < 65 ? 1 : s.quality < 85 ? 2 : 3]; lo += m * len / 8 * .8 + snd; hi += m * len / 8 + snd }
    else if (s.rate === 'mbps') { lo += s.mbps * len / 8 * .85 + snd; hi += s.mbps * len / 8 + snd } else if (s.rate === 'fit') { const m = Math.min(s.fit_mb, Math.max(1, rate * .45) * len / 8 + snd); lo += m * .85; hi += m }
    else { const m = rate * .65 * 2 ** ((s.quality - 85) * .175 / 6) * ({ h265: .7, webm: .5 }[s.format] || 1); if (seen()) { const v = m * seen() * len / 8; lo += v * .85 + snd; hi += v * 1.15 + snd; continue } lo += Math.min(m * .15, 60) * len / 8 + snd; hi += Math.min(m * 1.1, 60 * Math.max(1, w * hh / 2073600)) * len / 8 + snd }
  }
  return [lo, hi]
}

export function exporting() {
  if (!S.plan) return toast('There is nothing to export yet.'); stop()
  let s = { ...base }, on = 0; try { const m = JSON.parse(localStorage.exports || 'null'); if (m) { s = { ...s, ...m.s }; on = m.on } } catch { /* first time */ }
  let name = `${S.project.name || 'edit'}-v${String(S.version).padStart(3, '0')}`, folder = localStorage['exportTo:' + S.project.dir] || S.project.dir, part = false, from = 0, to = dur()
  const side = h('div.exl', { role: 'radiogroup', 'aria-label': 'Ready-made settings' }), main = h('div.exr'), sum = h('div.exsum', { role: 'status' })
  const set = (k, v, quiet) => { s[k] = v; on = -1; quiet ? foot() : draw() }
  const row = (n, ...x) => h('div.exrow', {}, h('span.exn', {}, n), h('span.exv', {}, x)), num = (v, o, f) => h('input.num', { value: v, inputmode: 'decimal', 'aria-label': o, onchange: e => f(e.target) })
  const len = () => part ? Math.max(0, to - from) : dur()

  function foot() {
    const g = guess(s, len()), audio = s.format === 'wav' || s.format === 'mp3', q = s.shapes.map(k => px(s, k).join(' × ')).join(',  ')
    sum.replaceChildren(h('b', {}, g ? g[1] - g[0] < g[1] * .3 ? 'About ' + mb((g[0] + g[1]) / 2) : `${mb(g[0])} to ${mb(g[1])}` : 'GIF'), h('span', {}, [audio ? 'Sound only' : q, audio ? '' : `${s.fps || fps()} a second`, clock(len())].filter(Boolean).join('  ·  ')))
  }
  function draw() {
    const audio = s.format === 'wav' || s.format === 'mp3', gif = s.format === 'gif', [w, hh] = S.plan.size, short = Math.min(w, hh), here = SHAPES.find(x => Math.abs(x[2] - w / hh) < .01)
    side.replaceChildren(h('span.exh', {}, 'Ready-made'), ...PRESETS.map(([n, d, v], i) => h('button', { role: 'radio', 'aria-checked': String(on === i), onclick: () => { s = { ...base, ...v, shapes: [...(v.shapes || ['same'])].map(k => k === here?.[0] ? 'same' : k) }; on = i; draw() } }, h('b', {}, n), h('small', {}, d))))
    const q = s.rate === 'quality' || s.format === 'prores', val = h('span.val', {}, s.quality + '%')
    const more = [['same', here ? here[1] : `${w} × ${hh}`], ...SHAPES.filter(x => x !== here).map(x => x.slice(0, 2))]
    const time = (v, n, f) => h('span.in2', {}, h('input.num', { value: clock(v), 'aria-label': n, onchange: e => { const t = secs(e.target.value); if (!isNaN(t)) f(clamp(t, 0, dur())); draw() } }), h('button.btn.mini', { title: `${n} at the playhead`, onclick: () => { f(clamp(S.t, 0, dur())); draw() } }, 'Playhead'))
    main.replaceChildren(
      h('section', {}, row('Name', h('input', { value: name, 'aria-label': 'File name', oninput: e => name = e.target.value }), h('span.dim', {}, EXT[s.format])),
        row('Folder', h('span.path.one', { title: folder }, folder), h('button.btn.mini', { onclick: async () => { try { const x = await api('pick', { kind: 'folder', title: 'Where to save the video', start: folder }); if (x[0]) { folder = x[0]; localStorage['exportTo:' + S.project.dir] = folder; draw() } } catch (e) { fail(e) } } }, 'Choose…'))),
      h('section', {}, h('h3', {}, 'Picture'), row('File type', pick(s.format, TYPES, v => set('format', v), 'File type')),
        !audio && row('Formats', h('div.chips', {}, more.map(([k, n]) => h('button', { 'aria-pressed': String(s.shapes.includes(k)), onclick: () => { const x = s.shapes.includes(k) ? s.shapes.filter(y => y !== k) : [...s.shapes, k]; if (x.length) set('shapes', x) } }, n)))),
        !audio && h('div.two', {}, row('Size', pick(String(s.size || short), [...new Set([2160, 1440, 1080, 720, 480, 360, short])].sort((a, b) => b - a).map(v => [String(v), (v === 2160 ? '4K' : v + 'p') + (v === short ? ' (as edited)' : '')]), v => set('size', +v === short ? 0 : +v), 'Size')),
          row('Frames', pick(String(s.fps || fps()), [...new Set([12, 15, 24, 25, 30, 50, 60, fps()])].sort((a, b) => a - b).map(v => [String(v), `${v} a second` + (v === fps() ? ' (as edited)' : '')]), v => set('fps', +v === fps() ? 0 : +v), 'Frames per second'))),
        !audio && !gif && s.format !== 'prores' && row('Aim for', seg(s.rate, [['quality', 'Quality'], ['mbps', 'Bitrate'], ['fit', 'File size']], v => set('rate', v), 'Aim for')),
        !audio && (q || gif ? row('Quality', slider({ value: s.quality, min: 20, max: 100, set: v => { s.quality = Math.round(v); on = -1; val.textContent = s.quality + '%'; foot() }, label: 'Quality' }), val)
          : s.rate === 'mbps' ? row('Bitrate', num(s.mbps, 'Megabits a second', e => { const v = +e.value.replace(',', '.'); set('mbps', v >= .1 && v <= 400 ? v : s.mbps) }), h('span.dim', {}, 'megabits a second'))
            : row('Largest file', num(s.fit_mb, 'Megabytes', e => { const v = +e.value.replace(',', '.'); set('fit_mb', v >= .5 && v <= 1e5 ? v : s.fit_mb) }), h('span.dim', {}, s.shapes.length > 1 ? 'megabytes each' : 'megabytes'))),
        !audio && !gif && s.format !== 'prores' && row('Encoding', seg(s.speed, [['fast', 'Fastest'], ['balanced', 'Balanced'], ['small', 'Best']], v => set('speed', v), 'Encoding'), s.speed !== 'balanced' && h('span.dim', {}, s.speed === 'fast' ? 'larger files' : 'slower, smaller files'))),
      h('section', {}, h('h3', {}, 'Length'), row('Export', seg(part ? 'part' : 'all', [['all', 'Whole edit'], ['part', 'A part']], v => { part = v === 'part'; draw() }, 'Export')), part && h('div.two', {}, row('From', time(from, 'Start', v => from = Math.min(v, to))), row('To', time(to, 'End', v => to = Math.max(v, from))))),
      !gif && h('section', {}, h('h3', {}, 'Sound'), !audio && row('Include', toggle(s.sound, v => set('sound', v), 'Include sound')),
        (s.sound || audio) && h('div.two', {}, s.format !== 'prores' && s.format !== 'wav' ? row('Quality', pick(String(s.sound_kbps), [['128', '128 kbps'], ['192', '192 kbps'], ['256', '256 kbps'], ['320', '320 kbps']], v => set('sound_kbps', +v), 'Sound quality')) : row('Quality', h('span.dim', {}, 'Uncompressed')), row('Loudness', pick(String(s.loudness), LOUD, v => set('loudness', v), 'Loudness')))))
    foot()
  }
  draw()
  const d = dialog('Export', h('div.exg', {}, side, main), [{ label: 'Export', main: true, icon: 'export', do: async close => {
    if (len() < .05) return toast('The part to export is empty. Check the start and the end.')
    const clean = (name.replace(/[<>:"/\\|?*]/g, '').trim() || 'edit'), many = s.shapes.length > 1 && !['wav', 'mp3'].includes(s.format), names = many ? s.shapes.map(k => `${clean}-${k === 'same' ? 'original' : k}${EXT[s.format]}`) : [clean + EXT[s.format]]
    const go = () => { localStorage.exports = JSON.stringify({ s, on }); close(); const { size, loudness, fps: f, ...rest } = s, [w, hh] = S.plan.size; send(folder, clean, { ...rest, height: size ? even(hh * size / Math.min(w, hh)) : null, fps: f || null, loudness: loudness === '' ? null : +loudness, from: part ? from : 0, to: part ? to : null }) }
    try { if (await api('exists', { folder, names })) dialog('Replace the file?', h('div.form', {}, h('p.lead', {}, `${names.length > 1 ? 'Some of these files are' : `${names[0]} is`} already in this folder.`)), [{ label: 'Keep it', do: c => c() }, { label: 'Replace', main: true, do: c => { c(); go() } }]); else go() } catch (e) { fail(e) }
  } }], { class: 'exp' })
  d.el.querySelector('footer').prepend(sum)
}

async function send(folder, name, settings) {
  let off = false; const short = Math.min(...S.plan.size) * (settings.height ? settings.height / S.plan.size[1] : 1); const bar = h('i'), txt = h('p', {}, 'Preparing…'), d = dialog('Exporting', h('div.form', {}, h('div.prog', {}, bar), txt), [{ label: 'Stop', do: () => { off = true; txt.textContent = 'Stopping…'; api('export-stop', {}).catch(fail) } }], { lock: true })
  try {
    await flush()
    const r = await job('export', { folder, name, settings }, j => { const p = j.progress; if (!off && p?.total) { bar.style.width = p.done / p.total * 100 + '%'; txt.textContent = (p.parts > 1 ? `Video ${p.part} of ${p.parts}  ·  ` : '') + (p.done >= p.total ? 'Finishing the file…' : `${Math.round(p.done / p.total * 100)}%  ·  ${p.fps.toFixed(0)} frames per second  ·  ${tc((p.total - p.done) / Math.max(1, p.fps), 24, true)} left`) } })
    if (!r.stopped && settings.rate === 'quality' && settings.format[0] === 'h') { const len = (settings.to || dur()) - settings.from, snd = settings.sound ? settings.sound_kbps / 8000 * len : 0, x = r.files.reduce((n, f) => n + f.size / 1e6 - snd, 0), y = settings.shapes.reduce((n, k) => { const [w, hh] = px({ size: short }, k); return n + w * hh * (settings.fps || fps()) / 1e6 * .65 * 2 ** ((settings.quality - 85) * .175 / 6) * (settings.format === 'h265' ? .7 : 1) * len / 8 }, 0); if (len > 5 && x > 0) localStorage['weight:' + S.project.dir] = (x / y).toFixed(3) }
    d.close(); if (r.stopped) return toast('Export stopped. Nothing was saved.')
    dialog('Exported', h('div.form', {}, h('div.exf', {}, r.files.map(f => h('p', {}, h('span.path', {}, f.path), h('span.dim', {}, mb(f.size / 1e6))))), h('p.dim', {}, `Finished in ${r.seconds} seconds`)), [{ label: 'Show in folder', main: true, icon: 'folder', do: () => api('reveal', { path: r.out }).catch(fail) }])
  } catch (e) { d.close(); fail(e) }
}
