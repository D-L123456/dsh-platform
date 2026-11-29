// 知识图谱交互探针：无头 Chrome + CDP，验证"点章展开 / 点节出详情 / 背景压暗"。
//
// 用法: node tools/bookgraph_probe.mjs <token> <uid> [url] [--out shot.png]
// 只依赖 Node 内置能力（fetch / WebSocket / zlib），和 tools/ui_probe.mjs 同源思路。
import { spawn } from 'node:child_process'
import { writeFileSync } from 'node:fs'

const argv = process.argv.slice(2)
const token = argv[0]
const uid = argv[1] || ''
const url = argv[2] || 'http://localhost:5174/graph/c-xjp59n/book'
const arg = (k, d) => {
  const i = argv.indexOf('--' + k)
  return i >= 0 ? argv[i + 1] : d
}
const outPng = arg('out', '')
// 要点的章 / 节（按节点上显示的文字找）
// file:// 页面（离线生成的图谱）用的是 .node，平台页面用 .rt-node
const NODE = url.startsWith('file:') ? '.node' : '.rt-node'
const chapKey = arg('chapter', '第十五章')
const childKey = arg('child', '鸭球虫病')
// 模拟"上一门课还记在 localStorage 里"的情形（--course asa 就是数据结构）
const storedCourse = arg('course', '')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9100 + Math.floor(Math.random() * 800)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-bg-probe-' + PORT,
  '--window-size=1440,860',
  'about:blank',
], { stdio: 'ignore' })

let wsUrl = ''
for (let i = 0; i < 80; i++) {
  try {
    const r = await fetch(`http://127.0.0.1:${PORT}/json/version`)
    wsUrl = (await r.json()).webSocketDebuggerUrl
    if (wsUrl) break
  } catch { /* 还没起来 */ }
  await sleep(250)
}
if (!wsUrl) { proc.kill(); throw new Error('Chrome 未就绪') }

const ws = new WebSocket(wsUrl)
const pending = new Map()
let seq = 0
const send = (method, params, sessionId) =>
  new Promise((resolve, reject) => {
    const id = ++seq
    pending.set(id, { resolve, reject })
    ws.send(JSON.stringify({ id, method, params: params || {}, sessionId }))
  })

const logs = []
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej })
ws.onmessage = (ev) => {
  let m
  try { m = JSON.parse(ev.data) } catch { return }
  if (m.id && pending.has(m.id)) {
    const p = pending.get(m.id)
    pending.delete(m.id)
    m.error ? p.reject(new Error(JSON.stringify(m.error))) : p.resolve(m.result)
    return
  }
  const method = m.method || ''
  if (method === 'Runtime.exceptionThrown') {
    const d = m.params.exceptionDetails || {}
    logs.push('EXCEPTION ' + ((d.exception && (d.exception.description || d.exception.value)) || d.text || '').slice(0, 300))
  } else if (method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
    logs.push('CONSOLE ' + (m.params.args || []).map((a) => a.value ?? a.description ?? '').join(' ').slice(0, 300))
  } else if (method === 'Log.entryAdded') {
    const e = m.params.entry || {}
    if (e.level === 'error') logs.push('LOG ' + String(e.text || '').slice(0, 200))
  }
}

const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
const P = (m, p) => send(m, p, sessionId)
const evaluate = async (expression) => {
  const r = await P('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  return r.result ? r.result.value : undefined
}

await P('Page.enable')
await P('Runtime.enable')
await P('Log.enable').catch(() => {})
await P('Page.navigate', { url })

const origin = new URL(url).origin
for (let i = 0; i < 80; i++) {
  if (await evaluate('location.origin') === origin) break
  await sleep(250)
}
await evaluate(
  'localStorage.setItem("token",' + JSON.stringify(token) + ');' +
  'localStorage.setItem("user_id",' + JSON.stringify(uid) + ');',
)
if (storedCourse) {
  await evaluate('localStorage.setItem("dsh_course_id",' + JSON.stringify(storedCourse) + ');' +
    'localStorage.setItem("dsh_course_id",' + JSON.stringify(storedCourse) + ')')
}
await P('Page.reload', { ignoreCache: true })
await sleep(5000)

const lines = []
const push = (k, v) => { lines.push(k + ' = ' + v); console.log(k + ' = ', v) }

push('nodes.total', await evaluate('document.querySelectorAll(' + JSON.stringify(NODE) + ').length'))
push('has.detail.before', await evaluate('!!document.querySelector(".bg-detail")'))
push('geom', await evaluate(`(() => {
  const r = (s) => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return [Math.round(b.left),Math.round(b.top),Math.round(b.width),Math.round(b.height)]; };
  return JSON.stringify({ win:[innerWidth,innerHeight], rt:r('.rt'), svg:r('.rt-svg'), stage:r('.bg-stage'), body:r('.bg-body'), zoom:r('.rt-zoom'), vb:(document.querySelector('.rt-svg')||{}).getAttribute ? document.querySelector('.rt-svg').getAttribute('viewBox') : '' });
})()`))
push('hud.percent', await evaluate('(document.querySelector(".rt-zoom-val")||{}).textContent'))
push('h1', await evaluate('(document.querySelector(".bg-title h1")||{}).textContent'))
push('center.text', await evaluate('(document.querySelector(".rt-center")||{textContent:""}).textContent.trim()'))

// 1) 点第十五章 → 就地展开
await evaluate(`(() => {
  const g = [...document.querySelectorAll(${JSON.stringify(NODE)})].find(e => (e.textContent||'').includes(${JSON.stringify(chapKey)}));
  if (!g) return 'no-chapter';
  g.dispatchEvent(new MouseEvent('click', { bubbles: true }));
  return 'ok';
})()`)
await sleep(1200)
push('after.chapter.nodes', await evaluate('document.querySelectorAll(' + JSON.stringify(NODE) + ').length'))
push('after.chapter.dim', await evaluate('document.querySelectorAll(' + JSON.stringify(NODE + '.dim') + ').length'))
push('after.chapter.zoom', await evaluate('(document.querySelector(".rt-zoom-val")||{}).textContent'))
push('dim.opacity', await evaluate(`(() => {
  const d = document.querySelector(NODE+'.dim');
  if (!d) return 'none';
  const s = getComputedStyle(d);
  return s.opacity + ' | ' + s.filter;
})()`))
push('center.opacity', await evaluate(`(() => {
  const c = document.querySelector('.rt-center');
  return c ? getComputedStyle(c).opacity + ' | ' + getComputedStyle(c).filter : 'none';
})()`))

// 2) 点其中一个节 → 右侧详情
push('child.click', await evaluate(`(() => {
  const kids = [...document.querySelectorAll(${JSON.stringify(NODE)})].filter(e => !e.classList.contains('dim'));
  const s = kids.find(e => (e.textContent||'').includes(${JSON.stringify(childKey)}));
  if (!s) return 'no-child: ' + kids.map(e => [...e.querySelectorAll('text')].slice(1).map(t=>t.textContent).join('/')).join(' | ');
  s.dispatchEvent(new MouseEvent('click', { bubbles: true }));
  return 'clicked';
})()`))
await sleep(700)
push('has.detail.after', await evaluate('!!document.querySelector(".bg-detail")'))
push('detail.text', await evaluate('(document.querySelector(".bg-detail")||{innerText:""}).innerText.replace(/\\n+/g," | ")'))
push('detail.meta.rows', await evaluate('document.querySelectorAll(".bg-detail .bg-d-meta div").length'))

// 滚轮语义：普通滚轮不缩放，Ctrl+滚轮才缩放
if (process.argv.includes('--wheel')) {
  const z0 = await evaluate('(document.querySelector(".rt-zoom-val")||{}).textContent')
  await evaluate(`(() => {
    const svg = document.querySelector('.rt-svg');
    const r = svg.getBoundingClientRect();
    const opt = { deltaY: -120, clientX: r.left + r.width/2, clientY: r.top + r.height/2, bubbles: true, cancelable: true };
    svg.dispatchEvent(new WheelEvent('wheel', opt));
    return 1;
  })()`)
  await sleep(200)
  const z1 = await evaluate('(document.querySelector(".rt-zoom-val")||{}).textContent')
  await evaluate(`(() => {
    const svg = document.querySelector('.rt-svg');
    const r = svg.getBoundingClientRect();
    const opt = { deltaY: -120, clientX: r.left + r.width/2, clientY: r.top + r.height/2, bubbles: true, cancelable: true, ctrlKey: true };
    svg.dispatchEvent(new WheelEvent('wheel', opt));
    return 1;
  })()`)
  await sleep(200)
  const z2 = await evaluate('(document.querySelector(".rt-zoom-val")||{}).textContent')
  push('wheel.plain', z0 + ' -> ' + z1)
  push('wheel.ctrl', z1 + ' -> ' + z2)
}

// 复现用户截图：连点 5 次「放大」
if (process.argv.includes('--zoom5')) {
  for (let i = 0; i < 5; i++) {
    await evaluate(`(() => { const b = document.querySelector('.rt-zoom button[title="放大"]'); if (b) b.dispatchEvent(new MouseEvent('click',{bubbles:true})); return 1 })()`)
    await sleep(120)
  }
  await sleep(400)
  push('zoom.after5', await evaluate('(document.querySelector(".rt-zoom-val")||{}).textContent'))
  push('lost.hint', await evaluate('(document.querySelector(".rt-lost")||{}).textContent || "none"'))
  push('visible.nodes', await evaluate(`(() => {
    const svg = document.querySelector('.rt-svg').getBoundingClientRect();
    let inView = 0, total = 0;
    for (const g of document.querySelectorAll(NODE)) {
      total++;
      const b = g.getBoundingClientRect();
      if (b.bottom > svg.top && b.top < svg.bottom && b.right > svg.left && b.left < svg.right) inView++;
    }
    return inView + '/' + total;
  })()`))
}

if (outPng) {
  const shot = await P('Page.captureScreenshot', { format: 'png' })
  writeFileSync(outPng, Buffer.from(shot.data, 'base64'))
  lines.push('shot = ' + outPng)
}
if (logs.length) push('errors', JSON.stringify(logs.slice(0, 6)))

proc.kill()
console.log('\n' + lines.join('\n'))
process.exit(0)
