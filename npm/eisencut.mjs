#!/usr/bin/env node
// Starts Eisencut. The first time, it makes a private Python environment and puts the matching build in it.
import { spawn, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'

const REPO = 'dhia-eddine-mahdaoui/eisencut', VERSION = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8')).version
const home = process.env.EISENCUT_HOME || join(homedir(), '.eisencut'), env = join(home, 'env'), win = process.platform === 'win32'
const python = win ? join(env, 'Scripts', 'python.exe') : join(env, 'bin', 'python')
const say = s => process.stderr.write(s + '\n')                         // stdout belongs to the program: it may be an MCP server
const run = (cmd, args, show) => spawnSync(cmd, args, { encoding: 'utf8', windowsHide: true, stdio: show ? ['ignore', 2, 2] : 'pipe' })
const fail = s => { say('eisencut: ' + s); process.exit(1) }
const num = v => { const m = /(\d+)\.(\d+)\.(\d+)/.exec(v || ''); return m ? m.slice(1).reduce((a, b) => a * 1000 + +b, 0) : 0 }

function installed() {
  if (!existsSync(python)) return ''
  const r = run(python, ['-c', 'import eisencut;print(eisencut.__version__)']); return r.status === 0 ? r.stdout.trim() : ''
}
function makeEnv() {
  if (existsSync(python)) return
  rmSync(env, { recursive: true, force: true }); mkdirSync(home, { recursive: true })
  if (run('uv', ['--version']).status === 0) { if (run('uv', ['venv', '--seed', '--python', '3.12', env], true).status === 0) return }
  const V = ['3.12', '3.13', '3.11', '3.14', '3.10']                    // the versions with ready-made packages first
  const tries = win ? [...V.map(v => ['py', ['-' + v]]), ['python', []], ['py', ['-3']], ['python3', []]] : [...V.map(v => ['python' + v, []]), ['python3', []], ['python', []]]
  for (const [c, a] of tries) {
    const r = run(c, [...a, '-c', 'import sys,struct,sysconfig;print(sys.version_info[:2] >= (3, 10) and struct.calcsize("P") == 8 and not sysconfig.get_config_var("Py_GIL_DISABLED"))'])
    if (r.status === 0 && r.stdout.trim() === 'True' && run(c, [...a, '-m', 'venv', env], true).status === 0) return
  }
  rmSync(env, { recursive: true, force: true }); fail('An ordinary 64-bit Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/ or install uv from https://docs.astral.sh/uv/ and run this again.')
}
function mine(name) {
  if (!/^eisencut-[\w.\-]+\.whl$/.test(name)) return false
  const arm = process.arch === 'arm64'
  if (win) return name.endsWith(arm ? 'win_arm64.whl' : 'win_amd64.whl')
  if (process.platform === 'darwin') return name.includes('macosx') && (name.includes('universal2') || name.includes(arm ? 'arm64' : 'x86_64'))
  return name.includes('linux') && name.endsWith(arm ? 'aarch64.whl' : 'x86_64.whl')
}
async function wheel() {
  const get = async u => { const r = await fetch(u, { headers: { 'User-Agent': 'eisencut' } }); if (!r.ok) throw new Error(`${u} answered ${r.status}`); return r }
  const rel = await (await get(`https://api.github.com/repos/${REPO}/releases/tags/v${VERSION}`)).json(), a = rel.assets.find(x => mine(x.name))
  if (!a) throw new Error(`there is no build of ${VERSION} for ${process.platform} ${process.arch}`)
  if (!a.browser_download_url.startsWith(`https://github.com/${REPO}/releases/download/`)) throw new Error('unexpected download address')
  const b = Buffer.from(await (await get(a.browser_download_url)).arrayBuffer()), sum = createHash('sha256').update(b).digest('hex')
  if (a.digest !== 'sha256:' + sum) throw new Error('the download does not match its checksum')
  const f = join(home, a.name); writeFileSync(f, b); return f
}

const have = installed()
if (num(have) < num(VERSION)) {                                         // Eisencut also updates itself, so a newer one is left alone
  say(have ? `Updating Eisencut from ${have} to ${VERSION}...` : 'Setting up Eisencut. This happens once and takes a minute or two.')
  makeEnv(); let f
  try { f = await wheel() } catch (e) { if (!have) fail(e.message); say('eisencut: ' + e.message + '. Starting ' + have + '.') }
  if (f) {
    const r = run(python, ['-m', 'pip', 'install', '--upgrade', '--quiet', '--disable-pip-version-check', f], true); rmSync(f, { force: true })
    if (r.status !== 0 && !have) { rmSync(env, { recursive: true, force: true }); fail('the installation failed. The messages above say why.') }
  }
}
const p = spawn(python, ['-m', 'eisencut', ...process.argv.slice(2)], { stdio: 'inherit' })
for (const s of ['SIGINT', 'SIGTERM']) process.on(s, () => { if (s !== 'SIGINT') p.kill(s) })
p.on('error', e => fail(e.message)); p.on('exit', (c, s) => process.exit(c ?? (s ? 1 : 0)))
