// 首次使用向导 + 关卡徽章 真实链路探针
// 用法: node tools/guide_probe.mjs <token> <uid> <url> --role teacher|student
//       --out <png> --out2 <png> [--theme cosmos]
import { spawn } from 'node:child_process'
import { writeFileSync } from 'node:fs'

const argv = process.argv.slice(2)
const token = argv[0]
const uid = argv[1] || ''
const url = argv[2] || 'http://localhost:5174/teacher'
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const role = arg('role', 'teacher')
const outPng = arg('out', '')
const outPng2 = arg('out2', '')
const themeArg = arg('theme', 'cosmos')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9700 + Math.floor(Math.random() * 250)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-guide-' + PORT,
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
    errs.push(String(m.params.exceptionDetails?.text || '').slice(0, 180))
  } else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
    errs.push((m.params.args || []).map((a) => a.value ?? a.description ?? '').join(' ').slice(0, 180))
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
async function clickAt(sel) {
  const box = await evaluate(`(() => { const e=document.querySelector(${JSON.stringify(sel)}); if(!e) return null;
    const r=e.getBoundingClientRect(); return {x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)}; })()`)
  if (!box) return 'not-found:' + sel
  await P('Input.dispatchMouseEvent', { type: 'mouseMoved', x: box.x, y: box.y, button: 'none' })
  await P('Input.dispatchMouseEvent', { type: 'mousePressed', x: box.x, y: box.y, button: 'left', clickCount: 1 })
  await sleep(30)
  await P('Input.dispatchMouseEvent', { type: 'mouseReleased', x: box.x, y: box.y, button: 'left', clickCount: 1 })
  await sleep(450)
  return `ok@${box.x},${box.y}`
}
const shot = async (path) => {
  if (!path) return
  const r = await P('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false })
  writeFileSync(path, Buffer.from(r.data, 'base64'))
}

await P('Page.enable'); await P('Runtime.enable')
await P('Page.navigate', { url })
const origin = new URL(url).origin
for (let i = 0; i < 80; i++) { if (await evaluate('location.origin') === origin) break; await sleep(250) }
await evaluate(`(() => {
  localStorage.setItem('token', ${JSON.stringify(token)});
  localStorage.setItem('user_id', ${JSON.stringify(uid)});
  localStorage.setItem('dsh_theme', ${JSON.stringify(themeArg)});
  localStorage.setItem('dsh_course_id', 'database');
  Object.keys(localStorage).filter(k => k.startsWith('dsh_guide_v2_' + ${JSON.stringify(role)} + '_')).forEach(k => localStorage.removeItem(k));
})()`)
await P('Page.reload', { ignoreCache: true })
await sleep(4200)

const probe = `(() => {
  const t = (s) => document.querySelector(s)?.textContent?.trim() || 'none';
  const realms = [...document.querySelectorAll('.p-stair-realm')].map(e => e.textContent.trim());
  const imgs = [...document.querySelectorAll('.p-stair-badge img')].map(e => ({
    src: (e.getAttribute('src') || '').slice(0, 70), w: e.naturalWidth, h: e.naturalHeight,
  }));
  return {
    role: document.querySelector('.og-badge')?.textContent?.trim() || 'none',
    guideVisible: !!document.querySelector('.og'),
    title: t('.og-title'), eyebrow: t('.og-eyebrow'),
    items: document.querySelectorAll('.og-list li').length,
    dots: document.querySelectorAll('.og-dots i').length,
    helpBtn: !!document.querySelector('.og-help'),
    holeTarget: document.querySelector('.og-hole')?.dataset.target || null,
    diag: (() => {
      const R = (e) => { if (!e) return null; const r = e.getBoundingClientRect();
        return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height),
          right: Math.round(r.right), bottom: Math.round(r.bottom) }; };
      const hole = document.querySelector('.og-hole');
      const sel = hole?.dataset.selector || '__none__';
      const c = getComputedStyle(document.body, '::after');
      return {
        vw: innerWidth, vh: innerHeight, theme: document.body.dataset.theme || 'none',
        app: R(document.querySelector('#app')), og: R(document.querySelector('.og')),
        hole: R(hole), targetSel: sel, target: R(document.querySelector(sel)),
        afterBorder: { l: c.borderLeftWidth, t: c.borderTopWidth, r: c.borderRightWidth, b: c.borderBottomWidth },
      };
    })(),
    holeRect: (() => { const e = document.querySelector('.og-hole'); if (!e) return null;
      const r = e.getBoundingClientRect();
      return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) }; })(),
    realms, imgs,
    overflowX: document.documentElement.scrollWidth > innerWidth + 2,
  };
})()`
push('first', await evaluate(probe))
await shot(outPng)

// 逐步走完整个导览，记录每一步圈中的是哪一块
const total = (await evaluate('document.querySelectorAll(".og-dots i").length')) || 1
const tour = []
for (let i = 1; i < total; i++) {
  push('click.next.' + i, await clickAt('.og-next'))
  tour.push(await evaluate(`({target:document.querySelector('.og-hole')?.dataset.target||null,
    title:document.querySelector('.og-title')?.textContent?.trim(),
    rect:(()=>{const e=document.querySelector('.og-hole');if(!e)return null;const r=e.getBoundingClientRect();
      return {x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height)}})()})`))
}
push('tour', tour)
await shot(outPng2)

// 重新载入一次（此时还没写 done），单独验证跳过 / 不再弹 / ? 重开链路
await P('Page.reload', { ignoreCache: true })
await sleep(3400)
push('click.skip', await clickAt('.og-skip'))
push('afterSkip', await evaluate(`({open:!!document.querySelector('.og'),
  keys:Object.keys(localStorage).filter(k=>k.startsWith('dsh_guide_v2_')).map(k=>k+'='+localStorage.getItem(k)),
  help:!!document.querySelector('.og-help')})`))
await P('Page.reload', { ignoreCache: true })
await sleep(3600)
push('afterReload', await evaluate(`({open:!!document.querySelector('.og'),
  help:!!document.querySelector('.og-help')})`))
push('click.reopen', await clickAt('.og-help'))
push('reopened', await evaluate(`({open:!!document.querySelector('.og'),
  title:document.querySelector('.og-title')?.textContent?.trim()})`))
push('errors', errs.slice(0, 6))
proc.kill()
