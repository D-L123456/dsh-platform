// 能力/闯关仪表盘（CapabilityView）真实链路探针：
// 1) 页面几何 / 圆角 / 顶部杂项是否清除
// 2) 点击 5C 卡片能否切到详情、返回能否回到四角视图
// 用法: node tools/cap_probe.mjs <token> <uid> [url] --out <png> [--theme cosmos]
import { spawn } from 'node:child_process'
import { writeFileSync } from 'node:fs'

const argv = process.argv.slice(2)
const token = argv[0]
const uid = argv[1] || ''
const url = argv[2] || 'http://localhost:5174/capability/asa'
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const outPng = arg('out', '')
const themeArg = arg('theme', 'cosmos')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9300 + Math.floor(Math.random() * 500)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-cap-probe-' + PORT,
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
const push = (k, v) => console.log(k + ' =', v)
async function clickAt(sel, nth = 0) {
  const box = await evaluate(`(() => { const e=document.querySelectorAll(${JSON.stringify(sel)})[${nth}]; if(!e) return null;
    const r=e.getBoundingClientRect(); return {x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)}; })()`)
  if (!box) return 'not-found:' + sel
  await P('Input.dispatchMouseEvent', { type: 'mouseMoved', x: box.x, y: box.y, button: 'none' })
  await P('Input.dispatchMouseEvent', { type: 'mousePressed', x: box.x, y: box.y, button: 'left', clickCount: 1 })
  await sleep(30)
  await P('Input.dispatchMouseEvent', { type: 'mouseReleased', x: box.x, y: box.y, button: 'left', clickCount: 1 })
  await sleep(400)
  return `ok@${box.x},${box.y}`
}

await P('Page.enable'); await P('Runtime.enable')
await P('Page.navigate', { url })
const origin = new URL(url).origin
for (let i = 0; i < 80; i++) { if (await evaluate('location.origin') === origin) break; await sleep(250) }
await evaluate('localStorage.setItem("token",' + JSON.stringify(token) + ');localStorage.setItem("user_id",' + JSON.stringify(uid) + ');')
await evaluate('localStorage.setItem("dsh_theme",' + JSON.stringify(themeArg) + ')')
// 首访向导/关卡指引会罩一层聚光灯遮罩，量几何与截图前先标记为已读（guide_probe 单独验证它）
const cid = new URL(url).pathname.split('/').filter(Boolean).pop() || ''
await evaluate('for(let i=1;i<=9;i++){try{localStorage.setItem("dsh-guide-' + cid + '-"+i,"1")}catch(e){}}')
await evaluate('for(const k of ["teacher","studio","classes","class-detail","capability","courses"]){try{localStorage.setItem("dsh_guide_v2_teacher_"+k,"done");localStorage.setItem("dsh_guide_v2_student_"+k,"done")}catch(e){}}')
await P('Page.reload', { ignoreCache: true })
await sleep(5200)

push('geom', await evaluate(`(() => {
  const r=(s)=>{const e=document.querySelector(s); if(!e) return null; const b=e.getBoundingClientRect();
    return {x:Math.round(b.left),y:Math.round(b.top),w:Math.round(b.width),h:Math.round(b.height)};};
  const cs=(s,k)=>{const e=document.querySelector(s); return e?getComputedStyle(e)[k]:null;};
  return JSON.stringify({
    win:[innerWidth,innerHeight], scrollW:document.documentElement.scrollWidth,
    theme:document.body.dataset.theme, bodyBgImg:(cs('body','backgroundImage')||'').slice(0,40),
    cap:r('.cap'), capRadius:cs('.cap','borderRadius'), capCardRadius:cs('.cap-card','borderRadius'),
    left:r('.cap-col-left'), stair:r('.cap-stair-card'), rank:r('.cap-rank-card'),
    mid:r('.cap-col-graph'), radar:r('.p-radar'), legend:r('.p-legend'),
    right:r('.cap-col-5c'), mindmap:r('.p-mindmap'), center:r('.p-center'), tl:r('.pos-tl'), br:r('.pos-br'),
    stairCols:document.querySelectorAll('.p-stair').length,
    rankRows:document.querySelectorAll('.p-rank-row').length,
    legendItems:document.querySelectorAll('.p-legend-item').length,
    c5Cards:document.querySelectorAll('.p-5c-card').length,
    oldHead:!!document.querySelector('.cap-head'), oldSheet:!!document.querySelector('.top-sheet'),
    h1:document.querySelector('h1')?.textContent||'none',
    text:document.body.innerText.slice(0,150).replace(/\\n/g,' | ')
  });
})()`))
const shot = await P('Page.captureScreenshot', { format: 'png' })
if (outPng) writeFileSync(outPng, Buffer.from(shot.data, 'base64'))

push('click.5c', await clickAt('.p-5c-card'))
push('detail.show', await evaluate('!!document.querySelector(".p-detail")'))
push('detail.items', await evaluate('document.querySelectorAll(".p-detail-item").length'))
push('mindmap.hidden', await evaluate('!document.querySelector(".p-mindmap")'))
// --recommend 1：点开 5C 智能推荐，等流式文案出来后单独截一张弹窗图
if (arg('recommend', '') === '1') {
  // 右栏可能在首屏之外，真实鼠标点不到；用 DOM 事件切到分类详情（与 measure_once 一致）
  if (!(await evaluate('!!document.querySelector(".p-detail")'))) {
    await evaluate('document.querySelector(".p-5c-card")?.dispatchEvent(new MouseEvent("click", { bubbles: true }))')
    await sleep(500)
  }
  push('recmd.detail', await evaluate('!!document.querySelector(".p-detail")'))
  push('recmd.btn', await evaluate('!!document.querySelector(".p-recmd")'))
  await evaluate('document.querySelector(".p-recmd")?.click()')
  for (let i = 0; i < 70; i++) {
    const ready = await evaluate(`(() => {
      const len = (document.querySelector('.srm-content')?.textContent || '').length;
      const btn = document.querySelector('.srm-refresh')?.textContent || '';
      return len > 150 && btn.includes('换一批');
    })()`)
    if (ready) break
    await sleep(500)
  }
  push('recmd.len', await evaluate('(document.querySelector(".srm-content")?.textContent || "").length'))
  const shot2 = await P('Page.captureScreenshot', { format: 'png' })
  if (outPng) writeFileSync(outPng.replace(/\.png$/, '-recmd.png'), Buffer.from(shot2.data, 'base64'))
  await evaluate('document.querySelector(".srm-close")?.click()')
}
push('click.back', await clickAt('.p-back'))
push('mindmap.restored', await evaluate('!!document.querySelector(".p-mindmap")'))
push('errors', JSON.stringify(errs.slice(0, 5)))
proc.kill()
process.exit(0)
