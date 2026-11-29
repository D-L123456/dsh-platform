// 教材导入进度面板的 UI 探针：真实上传一个文件，边跑边截图，验证步骤/百分比/日志的渲染。
// 用法: node tools/import_ui_probe.mjs <token> <uid> <pdf路径> [--course zz-impjob] [--theme book]
// 输出: .shots/import/<n>-<秒>.png + 每帧的面板文本
import { spawn } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const argv = process.argv.slice(2)
const token = argv[0]
const uid = argv[1] || ''
const file = argv[2]
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const course = arg('course', 'zz-impjob')
const theme = arg('theme', 'book')
const dur = Number(arg('dur', '30'))
const noShot = arg('no-shot', '') === '1'
const outDir = arg('out-dir', 'D:/DSH/.shots/import')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9900 + Math.floor(Math.random() * 90)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

mkdirSync(outDir, { recursive: true })

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-imp-' + PORT,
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
const errs = []
const logs = []
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej })
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data)
  if (m.id && pending.has(m.id)) {
    const p = pending.get(m.id); pending.delete(m.id)
    m.error ? p.reject(new Error(JSON.stringify(m.error))) : p.resolve(m.result)
  } else if (m.method === 'Runtime.exceptionThrown') {
    errs.push(String(m.params.exceptionDetails?.text || '').slice(0, 200))
  } else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'log') {
    logs.push((m.params.args || []).map((a) => a.value ?? a.description ?? '').join(' ').slice(0, 200))
  } else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
    errs.push((m.params.args || []).map((a) => a.value ?? a.description ?? '').join(' ').slice(0, 200))
  }
}

const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
const P = (m, p) => send(m, p, sessionId)
const evaluate = async (expression) => {
  const r = await P('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  if (r.exceptionDetails) return { __evalError: String(r.exceptionDetails.text).slice(0, 240) }
  return r.result?.value
}

await P('Page.enable'); await P('Runtime.enable'); await P('DOM.enable')
const origin = 'http://localhost:5174'
await P('Page.navigate', { url: origin + '/courses' })
for (let i = 0; i < 80; i++) { if (await evaluate('location.origin') === origin) break; await sleep(250) }
await evaluate('localStorage.setItem("token",' + JSON.stringify(token) + ');localStorage.setItem("user_id",' + JSON.stringify(uid) + ');')
await evaluate('localStorage.setItem("dsh_theme",' + JSON.stringify(theme) + ');localStorage.setItem("dsh_course_id",' + JSON.stringify(course) + ');')
await evaluate('for(const k of ["teacher","studio","classes","class-detail","capability","courses"]){try{localStorage.setItem("dsh_guide_v2_teacher_"+k,"done");localStorage.setItem("dsh_guide_v2_student_"+k,"done")}catch(e){}}')

await P('Page.navigate', { url: `${origin}/graph/${course}/book` })
await sleep(3500)
// 首访聚光灯可能盖住页面，先点掉
await evaluate(`(() => { const s=document.querySelector('.og-scrim'); if(s) s.click(); return !!s })()`)

await evaluate(`window.__lt=[];try{new PerformanceObserver(l=>{for(const e of l.getEntries())window.__lt.push([Math.round(e.duration),Math.round(e.startTime)])}).observe({entryTypes:['longtask']})}catch(e){}`)

// --no-pick 1：不选文件，只观察页面自己接管的作业（验证刷新后能否接着看进度）
if (arg('no-pick', '') !== '1') {
  const doc = await P('DOM.getDocument', { depth: -1 })
  const node = await P('DOM.querySelector', { nodeId: doc.root.nodeId, selector: 'input[type=file]' })
  if (!node.nodeId) throw new Error('没找到文件输入框')
  await P('DOM.setFileInputFiles', { files: [file], nodeId: node.nodeId })
}

const frames = []
const t0 = Date.now()
for (let i = 0; i < dur; i++) {
  await sleep(1000)
  const txt = await evaluate(`(() => { const el=document.querySelector('.ip'); return el ? el.innerText : '' })()`)
  const head = await evaluate(`(() => { const el=document.querySelector('.bg-title p'); return el ? el.innerText.replace(/\\s+/g,' ') : '' })()`)
  const name = `${String(i + 1).padStart(2, '0')}-${Math.round((Date.now() - t0) / 1000)}s.png`
  if (!noShot) {
    const shot = await P('Page.captureScreenshot', { format: 'png' })
    writeFileSync(join(outDir, name), Buffer.from(shot.data, 'base64'))
  }
  frames.push({ name, head, text: txt })
}

writeFileSync(join(outDir, 'frames.json'), JSON.stringify(frames, null, 1), 'utf-8')
console.log('frames:', frames.length)
for (const f of frames) console.log('---', f.name, '| 页头:', f.head, '---\n' + f.text.slice(0, 60))
const lt = await evaluate('JSON.stringify(window.__lt||[])')
console.log('longtasks(ms,start):', lt)
console.log('errors:', errs.slice(0, 5))
console.log('client logs:')
for (const l of logs.slice(0, 40)) console.log('  ', l)
proc.kill()
