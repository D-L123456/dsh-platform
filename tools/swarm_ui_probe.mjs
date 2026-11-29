// 5C 专家团 UI 真实链路探针：
//  1) /capability 的 5C 卡片仍可本模块内展开；「专家团详情」按钮能跳新页
//  2) 专家团三栏回放：思考链 / 情报来源 / 评审报告，且无 JS 错误、无横向溢出
// 用法: node tools/swarm_ui_probe.mjs <token> <uid> <sid> [baseUrl] --out <png> [--theme book|cosmos]
import { spawn } from 'node:child_process'
import { writeFileSync } from 'node:fs'

const argv = process.argv.slice(2)
const token = argv[0]
const uid = argv[1] || '1'
const sid = argv[2] || ''
const base = argv[3] || 'http://localhost:5174'
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const outPng = arg('out', '')
const themeArg = arg('theme', 'book')
const shotTab = arg('shot-tab', 'chain')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9300 + Math.floor(Math.random() * 500)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-swarm-probe-' + PORT,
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
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej })
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data)
  if (m.id && pending.has(m.id)) {
    const p = pending.get(m.id); pending.delete(m.id)
    m.error ? p.reject(new Error(JSON.stringify(m.error))) : p.resolve(m.result)
  } else if (m.method === 'Runtime.exceptionThrown') {
    const d = m.params.exceptionDetails || {}
    errs.push(String(d.text || '') + ' :: ' + String(d.exception?.description || d.stackTrace?.callFrames?.[0]?.functionName || '').slice(0, 500))
  } else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
    errs.push((m.params.args || []).map((a) => a.value ?? a.description ?? '').join(' ').slice(0, 200))
  }
}
const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
const P = (m, p) => send(m, p, sessionId)
const evaluate = async (expression) => {
  const r = await P('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  return r.result?.value
}
const push = (k, v) => console.log(k + ' =', v)
async function clickAt(sel, nth = 0) {
  const box = await evaluate(`(() => { const e=document.querySelectorAll(${JSON.stringify(sel)})[${nth}]; if(!e) return null;
    const r=e.getBoundingClientRect(); return {x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)}; })()`)
  if (!box) return 'not-found:' + sel
  await P('Input.dispatchMouseEvent', { type: 'mouseMoved', x: box.x, y: box.y, button: 'none' })
  await P('Input.dispatchMouseEvent', { type: 'mousePressed', x: box.x, y: box.y, button: 'left', clickCount: 1 })
  await sleep(30)
  await P('Input.dispatchMouseEvent', { type: 'mouseReleased', x: box.x, y: box.y, button: 'left', clickCount: 1 })
  await sleep(450)
  return `ok@${box.x},${box.y}`
}
async function navigate(url, wait = 3200) {
  await P('Page.navigate', { url })
  await sleep(wait)
}
async function waitFor(sel, timeout = 25000) {
  for (let i = 0; i < Math.ceil(timeout / 300); i++) {
    if (await evaluate(`!!document.querySelector(${JSON.stringify(sel)})`)) return true
    await sleep(300)
  }
  return false
}
async function installAuth(origin) {
  await evaluate('localStorage.setItem("token",' + JSON.stringify(token) + ');localStorage.setItem("user_id",' + JSON.stringify(uid) + ');')
  await evaluate('localStorage.setItem("dsh_theme",' + JSON.stringify(themeArg) + ')')
  await evaluate('for(const k of ["teacher","studio","classes","class-detail","capability","courses"]){try{localStorage.setItem("dsh_guide_v2_student_"+k,"done")}catch(e){}}')
}

await P('Page.enable'); await P('Runtime.enable')
const course = arg('course', 'asa')
const detailCourse = arg('detail-course', 'database')
const capUrl = `${base}/capability/${course}`
await navigate(capUrl, 1200)
await installAuth(base)
await P('Page.reload', { ignoreCache: true })
await sleep(900)
push('cap_ready', await waitFor('.p-panel-head'))
await sleep(700)

push('cap_diag', await evaluate("document.body.innerText.slice(0, 180).replace(/\\n+/g, ' | ')"))
push('cap_5c_cards', await evaluate("document.querySelectorAll('.p-5c-card').length"))
push('cap_head_link', await evaluate("document.querySelector('.p-swarm-link')?.innerText.trim() || 'MISSING'"))
push('cap_expand_before', await evaluate("!!document.querySelector('.p-mindmap')"))
push('cap_expand_click', await clickAt('.p-5c-card', 0))
push('cap_detail_after', await evaluate("!!document.querySelector('.p-detail')"))
push('cap_detail_btn', await evaluate("document.querySelector('.p-swarm-in')?.innerText.trim() || 'MISSING'"))
push('cap_head_nav', await clickAt('.p-swarm-in', 0))
// cosmos 主题有 8px 画布偏移，坐标点击偶尔落在按钮边缘；补一次 DOM click 验证路由本身
if (await evaluate('location.pathname') === '/capability/' + course) {
  push('cap_head_nav_retry', await evaluate("document.querySelector('.p-swarm-in')?.click(); 'js-click'"))
  await sleep(900)
}
push('cap_url_after', await evaluate('location.pathname'))
// 新流程：从 5C 卡片进来先停在「会诊设置」页，选目标与方式后才入场
await waitFor('.sw-setup', 12000)
push('setup_visible', await evaluate('!!document.querySelector(".sw-setup")'))
push('setup_modes', await evaluate('document.querySelectorAll(".sw-mode").length'))
push('setup_target_input', await evaluate('!!document.querySelector(".sw-target-input")'))
push('setup_target_chips', await evaluate('document.querySelectorAll(".sw-setup-chips button").length'))
push('setup_pick_interview', await clickAt('.sw-mode', 1))
push('setup_interview_on', await evaluate('document.querySelectorAll(".sw-mode")[1]?.classList.contains("on")'))
push('setup_dims', await evaluate('document.querySelectorAll(".sw-dim-preview b").length'))
// 先彻底离开页面，再独立进回放页，避免两条流抢同一个组件实例。
await navigate('about:blank', 1200)

const detailUrl = sid
  ? `${base}/5c/${detailCourse}/position?sid=${encodeURIComponent(sid)}`
  : `${base}/5c/${detailCourse}/position`
await navigate(detailUrl, 900)
push('detail_url', await evaluate('location.href'))
// 快速连续导航会取消上一页在途请求，这类噪声单独记，不算详情页错误
const navErrs = errs.splice(0, errs.length)
push('nav_errs_count', navErrs.length)
await waitFor('.sw-topbar')
push('detail_ready', await waitFor('.sw-team'))
if (sid) await waitFor('.sw-msg, .sw-iv', 15000)
await sleep(900)
push('detail_diag', await evaluate("document.body.innerText.slice(0, 260).replace(/\\n+/g, ' | ')"))
push('detail_err', await evaluate("document.querySelector('.sw-error')?.innerText || ''"))
if (sid) push('api_check', await evaluate(`(async()=>{try{const t=localStorage.getItem('token');const r=await fetch('/api/v1/swarm/sessions/${sid}',{headers:{Authorization:'Bearer '+t}});let d={};try{d=await r.json()}catch(e){};return r.status+'|events='+((d.events||[]).length)+'|detail='+String(d.detail||'').slice(0,90)}catch(e){return 'FETCH_ERR '+e}})()`))

push('geom', await evaluate(`(() => {
  const r=(s)=>{const e=document.querySelector(s); if(!e) return null; const b=e.getBoundingClientRect();
    return [Math.round(b.left),Math.round(b.top),Math.round(b.width),Math.round(b.height)];};
  return JSON.stringify({
    win:[innerWidth,innerHeight], scrollW:document.documentElement.scrollWidth,
    theme:document.body.dataset.theme, topbar:r('.sw-topbar'), left:r('.sw-left'),
    center:r('.sw-center'), right:r('.sw-right'),
    teams:document.querySelectorAll('.sw-team').length,
    seats:document.querySelectorAll('.sw-seat').length,
    msgs:document.querySelectorAll('.sw-msg').length,
    chain:document.querySelectorAll('.sw-ev').length,
    setup:!!document.querySelector('.sw-setup'),
    iv:!!document.querySelector('.sw-iv'),
    iv_records:document.querySelectorAll('.sw-iv-record').length,
    iv_current:document.querySelector('.sw-iv-current h3')?.innerText.slice(0,60) || null,
    brief:document.querySelector('.sw-brief')?.innerText.slice(0,70) || null
  });
})()`))

if (sid) {
  push('replay_mode', await evaluate('document.querySelector(".sw-iv") ? "interview" : "chat"'))
  push('iv_head', await evaluate('document.querySelector(".sw-iv-title")?.innerText.replace(/\\n/g," | ") || "MISSING"'))
  push('iv_records', await evaluate('document.querySelectorAll(".sw-iv-record").length'))
  push('iv_finished', await evaluate('!!document.querySelector(".sw-iv-finish")'))
  push('tab_sources_click', await clickAt('.sw-tabs button', 1))
  push('sources_count', await evaluate("document.querySelectorAll('.sw-sources a').length"))
  push('tab_report_click', await clickAt('.sw-tabs button', 2))
  // FxNumber 滚动期间 innerText 是中间帧；aria-label 始终等于真实分值
  push('report_score', await evaluate("document.querySelector('.sw-score-num .fx-num')?.getAttribute('aria-label') || document.querySelector('.sw-score-num')?.innerText.trim() || 'MISSING'"))
  push('report_rubric', await evaluate("document.querySelectorAll('.sw-rub').length"))
  push('report_transcript', await evaluate('document.querySelectorAll(".sw-rep-q").length'))
  push('report_disclaimer', await evaluate("document.querySelector('.sw-disclaimer')?.innerText.slice(0,60) || 'MISSING'"))
  push('tab_chain_back', shotTab === 'report' ? 'kept-report' : await clickAt('.sw-tabs button', 0))
}
if (outPng) {
  // 等数字滚动与错峰入场跑完再截图，避免拍到动画中间态
  await sleep(900)
  const shot = await P('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false })
  writeFileSync(outPng, Buffer.from(shot.data, 'base64'))
  push('screenshot', outPng)
}
// App.vue 的全局用户信息请求会在快速连续导航时被取消，拦截器统一报成
// 「后端服务未启动」。它与专家团链路无关，单列出来不算页面错误。
const realErrs = errs.filter((e) => !/获取用户(信息|偏好)失败/.test(e))
push('errs', JSON.stringify(errs.slice(0, 8)))
push('errs_count', errs.length)
push('real_errs_count', realErrs.length)
proc.kill()
console.log(realErrs.length ? 'SWARM_UI_PROBE_ERRS' : 'SWARM_UI_PROBE_OK')
