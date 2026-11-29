// 单页几何量测：给一个 URL 和一段表达式，返回真实 DOM 的计算样式。
// 用法: node tools/measure_once.mjs <token> <uid> <path> "<js表达式>" [--theme book] [--course math-g1]
// 例:   node tools/measure_once.mjs "$TOK" 24 /classes/27 "document.querySelector('.cd-pol-grid').getBoundingClientRect().toJSON()"
import { spawn } from 'node:child_process'

const argv = process.argv.slice(2)
const token = argv[0] || ''
const uid = argv[1] || ''
const path = '/' + String(argv[2] || '').replace(/^\/+/, '')
const expr = argv[3] || 'document.body.innerText.slice(0,300)'
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const theme = arg('theme', 'book')
const course = arg('course', 'math-g1')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9900 + Math.floor(Math.random() * 90)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-measure-' + PORT,
  '--window-size=1440,900', 'about:blank',
], { stdio: 'ignore' })

let wsUrl = ''
for (let i = 0; i < 80; i++) {
  try { const r = await fetch(`http://127.0.0.1:${PORT}/json/version`); wsUrl = (await r.json()).webSocketDebuggerUrl; if (wsUrl) break } catch {}
  await sleep(250)
}
if (!wsUrl) { proc.kill(); throw new Error('Chrome 未就绪') }

const ws = new WebSocket(wsUrl)
const pending = new Map()
let seq = 0
const send = (method, params, sessionId) => new Promise((resolve, reject) => {
  const id = ++seq; pending.set(id, { resolve, reject })
  ws.send(JSON.stringify({ id, method, params: params || {}, sessionId }))
})
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej })
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data)
  if (m.id && pending.has(m.id)) {
    const p = pending.get(m.id); pending.delete(m.id)
    m.error ? p.reject(new Error(JSON.stringify(m.error))) : p.resolve(m.result)
  }
}
const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
const P = (m, p) => send(m, p, sessionId)
const evaluate = async (e) => {
  const r = await P('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true })
  if (r.exceptionDetails) return { error: String(r.exceptionDetails.text).slice(0, 300) }
  return r.result?.value
}
await P('Page.enable'); await P('Runtime.enable')

// 2026-11-16: 允许用 DSH_ORIGIN 指向远端（部署后验收用），默认仍是本地 dev server
const origin = process.env.DSH_ORIGIN || 'http://localhost:5174'
await P('Page.navigate', { url: origin + '/courses' })
for (let i = 0; i < 80; i++) { if (await evaluate('location.origin') === origin) break; await sleep(250) }
await evaluate('localStorage.setItem("token",' + JSON.stringify(token) + ');localStorage.setItem("user_id",' + JSON.stringify(uid) + ');')
// 可选 --role teacher/student：不传保持旧行为（缺省 student）。
// 2026-11-07 加的：BookGraphView 等页按 user_role 判定老师工具条，不设就量不到
const role = arg('role', '')
if (role) await evaluate('localStorage.setItem("user_role",' + JSON.stringify(role) + ');')
// 首访向导会盖住页面（.og-scrim + 挖洞），量测前先标记为已读，与 audit_probe 保持一致
await evaluate('for(const k of ["teacher","studio","classes","class-detail","capability","courses"]){try{localStorage.setItem("dsh_guide_v2_teacher_"+k,"done");localStorage.setItem("dsh_guide_v2_student_"+k,"done")}catch(e){}}')
await evaluate('localStorage.setItem("dsh_theme",' + JSON.stringify(theme) + ');localStorage.setItem("dsh_course_id",' + JSON.stringify(course) + ');')

await P('Page.navigate', { url: origin + path })
await sleep(4200)
console.log(JSON.stringify(await evaluate(expr), null, 2))
proc.kill()
