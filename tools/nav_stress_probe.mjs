// 快速切换页面压力探针：复现「连续切页卡顿 / 卡死加载不出来」。
// 用法: node tools/nav_stress_probe.mjs <token> <uid> [--rounds 2] [--dwell 500] [--theme sx] [--course database]
// 模拟用户高频切换：navigate 后只等 dwell 毫秒就切下一页，不等加载完成；
// 统计每页「可用内容出现时间」、console 错误、被取消的请求数、
// 以及是否长时间停留在「正在连接系统...」（App.vue ready 未完成）。
import { spawn } from 'node:child_process'

const argv = process.argv.slice(2)
const token = argv[0] || ''
const uid = argv[1] || ''
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const rounds = Number(arg('rounds', '2'))
const dwell = Number(arg('dwell', '500'))
const spa = arg('spa', '1') === '1'
const theme = arg('theme', 'sx')
const course = arg('course', 'database')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9800 + Math.floor(Math.random() * 90)
const sleep = (ms) => new Promise(r => setTimeout(r, ms))

const ROUTES = [
  ['capability', `/capability/${course}`, '.p-panel-head'],
  ['play', `/play/${course}`, '.pp-levels'],
  ['leaderboard', '/leaderboard', '.user-row'],
  ['courses', '/courses', '.row'],
  ['abilities', '/abilities', '.dc-die'],
  ['book-graph', `/graph/${course}/book`, '.bg-stage'],
  ['swarm', `/5c/${course}/position`, '.sw-topbar'],
]

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-nav-' + PORT,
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
let errs = []
let netReq = 0
let netFail = 0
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
  } else if (m.method === 'Runtime.exceptionThrown') {
    errs.push(String(m.params.exceptionDetails?.text || '').slice(0, 160))
  } else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
    errs.push((m.params.args || []).map(a => a.value ?? a.description ?? '').join(' ').slice(0, 160))
  } else if (m.method === 'Network.requestWillBeSent') {
    netReq++
  } else if (m.method === 'Network.loadingFailed') {
    netFail++
  }
}
const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
const P = (m, p) => send(m, p, sessionId)
const evaluate = async (expression) => {
  const r = await P('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  if (r.exceptionDetails) return { __evalError: String(r.exceptionDetails.text).slice(0, 200) }
  return r.result?.value
}
await P('Page.enable'); await P('Runtime.enable'); await P('Network.enable')
const origin = 'http://localhost:5174'
await P('Page.navigate', { url: origin + '/courses' })
for (let i = 0; i < 80; i++) { if (await evaluate('location.origin') === origin) break; await sleep(250) }
await evaluate('localStorage.setItem("token",' + JSON.stringify(token) + ');localStorage.setItem("user_id",' + JSON.stringify(uid) + ');')
await evaluate('localStorage.setItem("dsh_theme",' + JSON.stringify(theme) + ');localStorage.setItem("dsh_course_id",' + JSON.stringify(course) + ');')
await evaluate('for(const k of ["teacher","studio","classes","class-detail","capability","courses"]){try{localStorage.setItem("dsh_guide_v2_teacher_"+k,"done");localStorage.setItem("dsh_guide_v2_student_"+k,"done")}catch(e){}}')

// 预热一轮（正常节奏访问一遍，触发 Vite 编译与依赖预打包），之后的快速切换才是用户日常
for (const [, path] of ROUTES) {
  await P('Page.navigate', { url: origin + path })
  await sleep(2600)
}

const results = []
for (let r = 0; r < rounds; r++) {
  for (const [name, path, sel] of ROUTES) {
    errs = []
    const t0 = Date.now()
    if (spa) {
      // 真实 SPA 导航：不整页刷新，走 vue-router.push（与用户点站内链接一致）
      await evaluate(`(async () => {
        const app = document.querySelector('#app').__vue_app__;
        const router = app && app.config.globalProperties.$router;
        if (!router) throw new Error('no router instance');
        await router.push(${JSON.stringify(path)}).catch(() => {});
      })()`)
    } else {
      await P('Page.navigate', { url: origin + path })
    }
    await sleep(dwell)
    // 之后每 300ms 检查一次：页面是否可用（关键选择器出现 or 正文足够长且不在连接态）
    let readyMs = -1
    const deadline = Date.now() + 20000
    while (Date.now() < deadline) {
      const s = await evaluate(`(() => {
        const t = document.body.innerText || '';
        const connecting = t.includes('正在连接系统');
        const hit = !!document.querySelector(${JSON.stringify(sel)});
        const mem = performance.memory ? performance.memory.usedJSHeapSize : 0;
        return JSON.stringify({ hit, connecting, len: t.length, mem });
      })()`)
      const v = typeof s === 'string' ? JSON.parse(s) : s
      if (v && (v.hit || (v.len > 220 && !v.connecting))) {
        readyMs = Date.now() - t0
        results.push({ round: r + 1, name, readyMs, mem: v.mem, errs: errs.length, lastErr: errs[0] || '' })
        break
      }
      await sleep(300)
    }
    if (readyMs < 0) results.push({ round: r + 1, name, readyMs, mem: 0, errs: errs.length, lastErr: errs[0] || '' })
    console.log(
      `r${r + 1} ${name.padEnd(11)} ready=${String(readyMs).padStart(5)}ms errs=${errs.length}` +
      (errs[0] ? ' :: ' + errs[0].slice(0, 90) : ''),
    )
    await sleep(dwell)
  }
}
console.log('NET req=' + netReq + ' failed=' + netFail)
const slow = results.filter(x => x.readyMs < 0 || x.readyMs > 6000)
console.log('SLOW/STUCK pages: ' + slow.length + '/' + results.length)
for (const s of slow) console.log('  STUCK', s.round, s.name, s.readyMs, s.lastErr)
proc.kill()
console.log(slow.length ? 'NAV_STRESS_FAIL' : 'NAV_STRESS_OK')
