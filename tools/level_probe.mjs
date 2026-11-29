// 教师端「关卡任务 / 编辑闯关题目」真实链路探针
// 用法: node tools/level_probe.mjs <token> <uid> [url] --out <png> [--theme cosmos]
import { spawn } from 'node:child_process'
import { writeFileSync } from 'node:fs'

const argv = process.argv.slice(2)
const token = argv[0]
const uid = argv[1] || ''
const url = argv[2] || 'http://localhost:5174/studio/database/levels'
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const outPng = arg('out', '')
const themeArg = arg('theme', 'cosmos')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 8600 + Math.floor(Math.random() * 400)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-level-probe-' + PORT,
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
    errs.push(String(m.params.exceptionDetails?.text || '').slice(0, 200))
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
const push = (k, v) => console.log(k + ' =', JSON.stringify(v))
async function clickAt(sel, nth = 0) {
  const box = await evaluate(`(() => { const e=document.querySelectorAll(${JSON.stringify(sel)})[${nth}]; if(!e) return null;
    const r=e.getBoundingClientRect(); return {x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)}; })()`)
  if (!box) return 'not-found:' + sel
  await P('Input.dispatchMouseEvent', { type: 'mouseMoved', x: box.x, y: box.y, button: 'none' })
  await P('Input.dispatchMouseEvent', { type: 'mousePressed', x: box.x, y: box.y, button: 'left', clickCount: 1 })
  await sleep(30)
  await P('Input.dispatchMouseEvent', { type: 'mouseReleased', x: box.x, y: box.y, button: 'left', clickCount: 1 })
  await sleep(500)
  return `ok@${box.x},${box.y}`
}

await P('Page.enable'); await P('Runtime.enable')
await P('Page.navigate', { url })
const origin = new URL(url).origin
for (let i = 0; i < 80; i++) { if (await evaluate('location.origin') === origin) break; await sleep(250) }
await evaluate('localStorage.setItem("token",' + JSON.stringify(token) + ');localStorage.setItem("user_id",' + JSON.stringify(uid) + ');')
await evaluate('localStorage.setItem("dsh_theme",' + JSON.stringify(themeArg) + ')')
await P('Page.reload', { ignoreCache: true })
await sleep(6000)

// 默认可能停在「关卡介绍」侧 tab；题目预览在右栏，不受影响
push('geom', await evaluate(`(() => {
  const r = (s) => { const e=document.querySelector(s); if(!e) return null;
    const b=e.getBoundingClientRect(); const c=getComputedStyle(e);
    return {w:Math.round(b.width),h:Math.round(b.height),x:Math.round(b.left),y:Math.round(b.top),
      bg:c.backgroundColor,radius:c.borderRadius,color:c.color}; };
  const t = (s) => document.querySelector(s)?.textContent?.trim().slice(0,40)||'none';
  return {
    theme: document.body.dataset.theme||'none',
    page: r('.lv-page'), body: r('.lv-body'), side: r('.lv-side'), main: r('.lv-main'),
    tabs: r('.lv-tabs'), tabOn: r('.lv-tab.on'), q: r('.lv-q'), qHead: r('.lv-q-head'),
    qView: r('.lv-q-view'), qt: r('.lv-q-view .qt'),
    qtOption: r('.lv-q-view .qt-option'), qtStem: r('.lv-q-view .qt-stem'),
    blank: r('.lv-q-view .qt-input.blank'),
    qCount: document.querySelectorAll('.lv-q').length,
    optionCount: document.querySelectorAll('.lv-q-view .qt-option').length,
    tabTexts: [...document.querySelectorAll('.lv-tab')].map(e=>e.textContent.trim().slice(0,24)),
    // 顶栏跳转是否已清空、阶段导航是否由 FlowSteps 承担、草稿放行是否就地可用
    lvLinks: document.querySelectorAll('.lv-link').length,
    headOps: [...document.querySelectorAll('.lv-ops > *')].map(e=>e.textContent.trim().slice(0,18)),
    flowSteps: [...document.querySelectorAll('.fs-label')].map(e=>e.textContent.trim()),
    flowLinks: document.querySelectorAll('.fs-link').length,
    draftBtn: t('.lv-draft-btn'),
    draftBadges: document.querySelectorAll('.lv-q-draft-btn').length,
    qViewBg: (()=>{const e=document.querySelector('.lv-q-view');return e?getComputedStyle(e).backgroundColor:null})(),
    qtBg: (()=>{const e=document.querySelector('.lv-q-view .qt');return e?getComputedStyle(e).backgroundColor:null})(),
    optionBg: (()=>{const e=document.querySelector('.lv-q-view .qt-option');return e?getComputedStyle(e).backgroundColor:null})(),
    bodyBg: (()=>getComputedStyle(document.body).backgroundColor)(),
    overflowX: document.documentElement.scrollWidth>innerWidth+2,
    firstQTitle: t('.lv-q-type'),
  };
})()`))

// --approve 1：真点一次「待审 N 道 · 一键放行」，验证草稿不跳页面也能放行
if (arg('approve', '') === '1') {
  push('click.draft', await clickAt('.lv-draft-btn'))
  await sleep(1400)
  push('afterApprove', await evaluate(`(() => ({
    draftBtn: document.querySelector('.lv-draft-btn')?.textContent?.trim()||'none',
    draftBadges: document.querySelectorAll('.lv-q-draft-btn').length,
    toast: document.querySelector('.lv-toast')?.textContent?.trim()||'none',
  }))()`))
}

if (outPng) {
  const shot = await P('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false })
  writeFileSync(outPng, Buffer.from(shot.data, 'base64'))
  push('screenshot', outPng)
}
// 就地编辑入口仍可用；--edit-out 可再截一张「点编辑后」的表单态
push('click.edit', await clickAt('.lv-q-ops button:first-child'))
push('inlineForm', await evaluate('!!document.querySelector(".lv-inline")'))
if (arg('edit-out', '')) {
  const shot2 = await P('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false })
  writeFileSync(arg('edit-out', ''), Buffer.from(shot2.data, 'base64'))
  push('editScreenshot', arg('edit-out', ''))
}
push('errors', errs.slice(0, 8))
proc.kill()
