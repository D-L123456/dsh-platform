// 全局数据动效口径探针：验证 fx-* / FxNumber 推广后「只改显示、不改数值」。
// 用法: node tools/fx_probe.mjs <token> <uid> [--only capability,leaderboard]
//                                   [--theme book|cosmos] [--course database]
//                                   [--shot <png>] [--after '<js>']
// 检查每页：FxNumber 的 aria-label（真实值）是否等于落定后的显示文本、
//           有没有 NaN/undefined、有没有 JS 错误、有没有横向溢出、动效元素数量。
import { spawn } from 'node:child_process'
import { writeFileSync } from 'node:fs'

const argv = process.argv.slice(2)
const token = argv[0] || ''
const uid = argv[1] || ''
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const theme = arg('theme', 'book')
const motion = arg('motion', 'on')
const course = arg('course', 'database')
const classId = arg('class', '27')
const swarmSid = arg('sid', 'sw-0f3c6f8a5924')
const only = arg('only', '').split(',').map(s => s.trim()).filter(Boolean)
const shot = arg('shot', '')
const after = arg('after', '')
const afterWait = Number(arg('after-wait', '900'))
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9700 + Math.floor(Math.random() * 200)
const sleep = (ms) => new Promise(r => setTimeout(r, ms))

const ALL = [
  ['capability', `/capability/${course}`],
  ['leaderboard', '/leaderboard'],
  ['abilities', '/abilities'],
  ['courses', '/courses'],
  ['play', `/play/${course}`],
  ['class-stats', `/classes/${classId}`],
  ['class-roster', `/classes/${classId}?tab=roster`],
  ['levels', `/studio/${course}/levels`],
  ['fivec', `/studio/${course}/5c`],
  ['swarm', `/5c/${course}/position?sid=${swarmSid}`],
  ['graph', `/graph/${course}`],
]
const pages = only.length ? ALL.filter(([n]) => only.includes(n)) : ALL

const CHECK = `(() => {
  const nums = [...document.querySelectorAll('.fx-num')];
  const label = (e) => String(e.getAttribute('aria-label') ?? '');
  const bad = nums.filter(e => e.textContent.trim() !== label(e));
  const nan = nums.filter(e => /NaN|undefined|Infinity/.test(e.textContent));
  return {
    path: location.pathname,
    theme: document.body.dataset.theme || 'none',
    fxOff: document.documentElement.dataset.fx === 'off',
    fxNum: nums.length,
    bad: bad.length,
    badSample: bad.slice(0, 3).map(e => [e.textContent.trim(), label(e)]),
    nan: nan.length,
    bars: document.querySelectorAll('.fx-bar').length,
    enter: document.querySelectorAll('.fx-rise,.fx-fade,.fx-pop').length,
    db: !!document.querySelector('.db-page'),
    bind: !!document.querySelector('.cd-bind'),
    graphCap: document.querySelectorAll('.st-node.is-cap').length,
    graphCard: !!document.querySelector('.st-wcard'),
    graphDim: document.querySelectorAll('.st-node.st-dim,.st-link.dim').length,
    graphHot: document.querySelectorAll('.st-wlabel.hot').length,
    radarLabels: document.querySelectorAll('.p-axis-label').length,
    radarRoots: document.querySelectorAll('.p-root').length,
    radarFruits: document.querySelectorAll('.p-fruit').length,
    fruitSample: [...document.querySelectorAll('.p-fruit')].slice(0, 4).map(e => e.textContent.trim().replace(/\s+/g, ' ')),
    radarDim: document.querySelectorAll('.p-axis-label.dim,.p-legend-item.dim,.p-radar-dot.dim').length,
    swarmSeats: document.querySelectorAll('.sw-seat').length,
    swarmChain: document.querySelectorAll('.sw-ev').length,
    // 完整事件流默认折叠，隐藏元素的 innerText 为空 —— 用 textContent 才能断言回放内容
    swarmNewTags: (() => {
      const want = ['分派', '意见', '汇总'];
      const got = [...document.querySelectorAll('.sw-ev-tag')].map(e => (e.textContent || '').trim());
      return want.filter(w => got.includes(w));
    })(),
    // 同一张拓扑也会出现在入场页，节点/连线断言要限定右栏，避免双实例计数
    swarmNodes: document.querySelectorAll('.sw-chain .sf-node').length,
    swarmWires: document.querySelectorAll('.sw-chain .sf-wire').length,
    swarmMarch: document.querySelectorAll('.sw-chain .sf-march').length,
    swarmPacket: document.querySelectorAll('.sw-chain .sf-packet').length,
    swarmPhases: document.querySelectorAll('.sf-phase').length,
    swarmLatest: !!document.querySelector('.sf-latest'),
    seatPills: document.querySelectorAll('.sw-seat-pill').length,
    // 入场页是「时间维度」：席位签到 + 阶段时间轴，不再复制右栏拓扑
    bootSeats: document.querySelectorAll('.sb-seat').length,
    bootSeated: document.querySelectorAll('.sb-seat.on').length,
    bootSteps: document.querySelectorAll('.sb-step').length,
    bootStage: document.querySelector('.sb-kicker')?.textContent || '',
    bootScan: document.querySelectorAll('.sb-scan').length,
    bootElapsed: document.querySelector('.sb-pctline small')?.textContent || '',
    bootTopology: document.querySelectorAll('.sw-boot .sf-canvas').length,
    badges: document.querySelectorAll('.bd').length,
    nmB: (() => { const e = document.querySelector('.bd .nm'); return e ? Math.round(e.getBoundingClientRect().bottom) : 0 })(),
    rlT: (() => { const e = document.querySelector('.bd .rl'); return e ? Math.round(e.getBoundingClientRect().top) : 0 })(),
    rlText: document.querySelector('.bd .rl')?.innerText || '',
    rosterOverlap: (() => {
      const nm = document.querySelector('.bd .nm'); const rl = document.querySelector('.bd .rl');
      if (!nm || !rl) return 0;
      return rl.getBoundingClientRect().top < nm.getBoundingClientRect().bottom ? 1 : 0;
    })(),
    badgeW: (() => { const e = document.querySelector('.bd'); return e ? Math.round(e.getBoundingClientRect().width) : 0 })(),
    rosterTag: document.querySelector('.sx-tag')?.innerText || '',
    plates: document.querySelectorAll('.plate').length,
    fsOnLabel: (() => { const e = document.querySelector('.fs-item.on .fs-label'); return e ? getComputedStyle(e).color : null })(),
    fsOnBg: (() => { const e = document.querySelector('.fs-item.on .fs-link'); return e ? getComputedStyle(e).backgroundColor : null })(),
    overflowX: document.documentElement.scrollWidth > innerWidth + 2,
    labels: nums.slice(0, 6).map(label),
  };
})()`

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-fx-' + PORT,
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
await P('Page.enable'); await P('Runtime.enable')
const origin = 'http://localhost:5174'
await P('Page.navigate', { url: origin + '/courses' })
for (let i = 0; i < 80; i++) { if (await evaluate('location.origin') === origin) break; await sleep(250) }
await evaluate('localStorage.setItem("token",' + JSON.stringify(token) + ');localStorage.setItem("user_id",' + JSON.stringify(uid) + ');')
await evaluate('localStorage.setItem("dsh_theme",' + JSON.stringify(theme) + ');localStorage.setItem("dsh_course_id",' + JSON.stringify(course) + ');localStorage.setItem("dsh_motion",' + JSON.stringify(motion) + ');')
await evaluate('for(let i=1;i<=9;i++){try{localStorage.setItem("dsh-guide-' + course + '-"+i,"1")}catch(e){}}')
await evaluate('for(const k of ["teacher","studio","classes","class-detail","capability","courses"]){try{localStorage.setItem("dsh_guide_v2_teacher_"+k,"done");localStorage.setItem("dsh_guide_v2_student_"+k,"done")}catch(e){}}')

let failed = 0
for (const [name, path] of pages) {
  errs = []
  await P('Page.navigate', { url: origin + path })
  await sleep(3800)
  await evaluate('(()=>{const s=document.querySelector(".og-scrim"); if(s) s.click();})()')
  if (after) { try { await evaluate(after) } catch {} ; await sleep(afterWait) }
  const r = await evaluate(CHECK) || {}
  // 快速连续导航时 App.vue 的全局用户请求会被取消，拦截器统一报「后端服务未启动」，与动效无关
  const realErrs = errs.filter(e => !/获取用户(信息|偏好)失败/.test(e))
  const ok = !r.bad && !r.nan && !realErrs.length && !r.overflowX && !r.rosterOverlap
  if (!ok) failed++
  console.log((ok ? 'PASS ' : 'FAIL ') + name, JSON.stringify({ ...r, errs: realErrs.slice(0, 3) }))
  if (shot) {
    const s = await P('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false })
    writeFileSync(shot.replace(/\{name\}/g, name), Buffer.from(s.data, 'base64'))
  }
}
proc.kill()
console.log(failed ? `FX_PROBE_FAIL ${failed}/${pages.length}` : `FX_PROBE_OK ${pages.length}/${pages.length}`)
