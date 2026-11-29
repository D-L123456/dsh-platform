// 能力图谱（StudioView）交互探针：验证"中心节点不再压住空态文字"、"节点上的 + / ✕ 能点"。
//
// 用法: node tools/studio_probe.mjs <token> <uid> [url]
// 关键点：用 CDP 的 Input.dispatchMouseEvent 发**真实鼠标事件**，
// 而不是 element.dispatchEvent(new MouseEvent('click')) ——
// 后者绕过了 pointerdown → setPointerCapture 的整个过程，恰好测不出这个 bug。
import { spawn } from 'node:child_process'
import { writeFileSync } from 'node:fs'

const argv = process.argv.slice(2)
const token = argv[0]
const uid = argv[1] || ''
const url = argv[2] || 'http://localhost:5174/studio/c-xjp59n'
const arg = (k, d) => {
  const i = argv.indexOf('--' + k)
  return i >= 0 ? argv[i + 1] : d
}
const outPng = arg('out', '')
const themeArg = arg('theme', '')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9200 + Math.floor(Math.random() * 700)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-studio-probe-' + PORT,
  '--window-size=1440,900',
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
  }
}

const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
const P = (m, p) => send(m, p, sessionId)
const evaluate = async (expression) => {
  const r = await P('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  return r.result ? r.result.value : undefined
}
const lines = []
const push = (k, v) => { lines.push(k + ' = ' + v); console.log(k + ' = ', v) }

/** 真实鼠标点击某个选择器的中心点 */
async function clickAt(sel, nth = 0) {
  const box = await evaluate(`(() => {
    const els = document.querySelectorAll(${JSON.stringify(sel)});
    const el = els[${nth}];
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2), w: Math.round(r.width), h: Math.round(r.height) };
  })()`)
  if (!box) return 'not-found:' + sel
  await P('Input.dispatchMouseEvent', { type: 'mouseMoved', x: box.x, y: box.y, button: 'none' })
  await P('Input.dispatchMouseEvent', { type: 'mousePressed', x: box.x, y: box.y, button: 'left', clickCount: 1 })
  await sleep(30)
  await P('Input.dispatchMouseEvent', { type: 'mouseReleased', x: box.x, y: box.y, button: 'left', clickCount: 1 })
  await sleep(320)
  return `ok(${box.w}x${box.h}@${box.x},${box.y})`
}

await P('Page.enable')
await P('Runtime.enable')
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
if (themeArg) {
  await evaluate('localStorage.setItem("dsh_theme",' + JSON.stringify(themeArg) + ')')
}
await P('Page.reload', { ignoreCache: true })
await sleep(5200)
// 删除会弹 confirm：这里直接放行，否则 CDP 会一直等对话框
await evaluate('window.confirm = () => true')

// ---------- 5C 专区（--fivec）----------
if (process.argv.includes('--fivec')) {
  push('cols', await evaluate('[...document.querySelectorAll(".fc-col")].map(c=>c.querySelector(".fc-col-label").textContent+":"+c.querySelectorAll(".fc-card").length).join(" | ")'))
  push('click.card', await clickAt('.fc-card'))
  push('editor.title', await evaluate('(document.querySelector(".fc-side .fc-input")||{}).value || "none"'))
  push('save.disabled.before', await evaluate('!!document.querySelector(".fc-head .fc-primary").disabled'))
  // 改一个门槛值
  await evaluate(`(() => {
    const inp = document.querySelector('.fc-req .fc-num');
    if (!inp) return 0;
    inp.value = String(Number(inp.value) + 1);
    inp.dispatchEvent(new Event('input', { bubbles: true }));
    return 1;
  })()`)
  await sleep(200)
  push('save.disabled.after', await evaluate('!!document.querySelector(".fc-head .fc-primary").disabled'))
  push('click.save', await clickAt('.fc-head .fc-primary'))
  await sleep(1200)
  push('toast', await evaluate('(document.querySelector(".fc-toast")||{}).textContent || "none"'))
  push('dirty.label', await evaluate('(document.querySelector(".fc-head .fc-primary")||{}).textContent.trim()'))
}

// ---------- 建课弹窗（--newcourse）----------
if (process.argv.includes('--newcourse')) {
  push('click.new', await clickAt('.th-btn.th-primary'))
  await sleep(600)
  push('modal', await evaluate('(document.querySelector(".th-modal-body")||{}).innerText || "none"'))
  push('radio.on', await evaluate('[...document.querySelectorAll(".th-radio")].map(b=>b.className.includes("on")?"on":"off").join(",")'))
  push('click.copy', await clickAt('.th-radio', 1))
  await sleep(400)
  push('select.options', await evaluate('document.querySelectorAll(".th-select option").length'))
  push('select.first', await evaluate('(document.querySelector(".th-select option")||{}).textContent || "none"'))
  const s7 = await P('Page.captureScreenshot', { format: 'png' })
  if (outPng) writeFileSync(outPng, Buffer.from(s7.data, 'base64'))
  if (logs.length) push('errors', JSON.stringify(logs.slice(0, 3)))
  proc.kill()
  process.exit(0)
}

// ---------- AI 助学：引用角标 + 点开教材（--ai）----------
if (process.argv.includes('--ai')) {
  push('click.task', await clickAt('.pp-task'))
  await sleep(1500)
  push('click.tab', await evaluate(`(() => {
    const b = [...document.querySelectorAll('.pp-tab')].find(x => (x.textContent || '').includes('AI助学'));
    if (!b) return 'no-tab';
    b.click();
    return 'ok';
  })()`))
  await sleep(1500)

  // 等提示 + 引用出来（模型 20~60 秒）
  let chips = 0
  for (let i = 0; i < 70; i++) {
    chips = await evaluate('document.querySelectorAll(".ai-src-chip").length')
    const n = await evaluate('((document.querySelector(".ai-hint")||{}).textContent||"").length')
    if (chips > 0 && n > 40) break
    await sleep(2000)
  }
  push('hint.len', await evaluate('((document.querySelector(".ai-hint")||{}).textContent||"").length'))
  push('hint.cites', await evaluate('((document.querySelector(".ai-hint")||{}).textContent||"").match(/\\[\\d+\\]/g)||[]'))
  push('srcs', await evaluate('[...document.querySelectorAll(".ai-src-chip")].map(e=>e.textContent.trim()).join(" | ") || "none"'))
  const s5 = await P('Page.captureScreenshot', { format: 'png' })
  if (outPng) writeFileSync(outPng.replace(/\.png$/, '') + '-hint.png', Buffer.from(s5.data, 'base64'))

  // 点第一个「教材 pN」角标 → 应该打开教材阅读器并停在那页
  const firstTextbook = await evaluate(`(() => {
    const i = [...document.querySelectorAll('.ai-src-chip')].findIndex(e => (e.className||'').includes('is-textbook'));
    return i;
  })()`)
  push('click.src', await clickAt('.ai-src-chip', firstTextbook >= 0 ? firstTextbook : 0))
  await sleep(3000)
  push('reader.open', await evaluate('!!document.querySelector(".br")'))
  push('reader.page', await evaluate('(document.querySelector(".br-input")||{}).value || "none"'))
  const s6 = await P('Page.captureScreenshot', { format: 'png' })
  if (outPng) writeFileSync(outPng.replace(/\.png$/, '') + '-reader.png', Buffer.from(s6.data, 'base64'))

  if (logs.length) push('errors', JSON.stringify(logs.slice(0, 4)))
  proc.kill()
  process.exit(0)
}

// ---------- 5C 调研：只看前 40 秒（--flow）----------
if (process.argv.includes('--flow')) {
  await evaluate(`(() => {
    const inp = document.querySelector('.fc-flow-input');
    if (!inp) return 0;
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
    setter.call(inp, '兽医寄生虫学');
    inp.dispatchEvent(new Event('input', { bubbles: true }));
    return 1;
  })()`)
  push('click.start', await clickAt('.fc-flow .fc-btn.fc-primary'))
  await sleep(38000)
  push('pct', await evaluate('(document.querySelector(".fc-flow-pct")||{}).textContent || "none"'))
  push('bar.width', await evaluate('getComputedStyle(document.querySelector(".fc-flow-bar i")).width'))
  push('dot.color', await evaluate('getComputedStyle(document.querySelector(".fc-step.active .fc-step-dot")).backgroundColor'))
  push('logs', await evaluate('document.querySelectorAll(".fc-logs li.is-ok").length + "/" + document.querySelectorAll(".fc-logs li").length'))
  push('links', await evaluate('document.querySelectorAll(".fc-links li:not(.is-idle)").length'))
  const s4 = await P('Page.captureScreenshot', { format: 'png' })
  if (outPng) writeFileSync(outPng, Buffer.from(s4.data, 'base64'))
  if (logs.length) push('errors', JSON.stringify(logs.slice(0, 3)))
  proc.kill()
  process.exit(0)
}

// ---------- 样式体检（--css）----------
if (process.argv.includes('--css')) {
  push('css', await evaluate(`(() => {
    const cs = (sel, prop) => { const e = document.querySelector(sel); return e ? getComputedStyle(e)[prop] : 'none'; };
    return JSON.stringify({
      bodyTheme: document.body.dataset.theme,
      bodyBg: cs('body', 'backgroundColor'),
      bodyBgImg: (cs('body', 'backgroundImage') || '').slice(0, 60),
      htmlBg: cs('html', 'backgroundColor'),
      appBg: cs('#app', 'backgroundColor'),
      rootBg: cs('.pack-play', 'backgroundColor'),
      rootVarPaper: getComputedStyle(document.body).getPropertyValue('--paper').trim(),
      rootVarPaper200: getComputedStyle(document.body).getPropertyValue('--paper-200').trim(),
      inkRgb: getComputedStyle(document.body).getPropertyValue('--ink-rgb').trim(),
    });
  })()`))
  const pre = arg('preclick', '')
  if (pre) {
    push('preclick', await clickAt(pre))
    await sleep(1200)
  }
  const s8 = await P('Page.captureScreenshot', { format: 'png' })
  if (outPng) writeFileSync(outPng, Buffer.from(s8.data, 'base64'))
  proc.kill()
  process.exit(0)
}

// ---------- 通用几何量测（--rect）----------
if (process.argv.includes('--rect')) {
  push('rect', await evaluate(`(() => {
    const r = (s) => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect();
      return { t: Math.round(b.top), l: Math.round(b.left), w: Math.round(b.width), h: Math.round(b.height), st: e.scrollTop, sh: e.scrollHeight, ch: e.clientHeight }; };
    return JSON.stringify({ win: [innerWidth, innerHeight], cap: r('.cap'), head: r('.cap-head'), body: r('.cap-body'),
      left: r('.cap-col-left'), stair: r('.cap-stair-card'), rank: r('.cap-rank-card'), graph: r('.cap-col-graph'), c5: r('.cap-col-5c'),
      card: r('.cap-card'), h2: r('.cap-h2'),
      c5grid: r('.cap-col-5c .c5'), c5card: r('.c5-card'), c5list: r('.c5-list'), c5sum: r('.c5-sum'), c5core: r('.c5-core') });
  })()`))
  const s9 = await P('Page.captureScreenshot', { format: 'png' })
  if (outPng) writeFileSync(outPng, Buffer.from(s9.data, 'base64'))
  proc.kill()
  process.exit(0)
}

// ---------- 5C 布局量测（--geom）----------
if (process.argv.includes('--geom')) {
  push('scroll.idle', await evaluate('document.documentElement.scrollWidth + "/" + innerWidth'))
  push('click.card', await clickAt('.fc-card'))
  await sleep(400)
  push('geom', await evaluate(`(() => {
    const r = (s) => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.width)]; };
    const cs = (s, k) => { const e = document.querySelector(s); return e ? getComputedStyle(e)[k] : null; };
    return JSON.stringify({
      scroll: [document.documentElement.scrollWidth, innerWidth],
      body: r('.fc-body'), board: r('.fc-board'), side: r('.fc-side'), flow: r('.fc-flow'),
      n: cs('.fc-board', 'gridTemplateColumns'),
      sideBox: [cs('.fc-side', 'width'), cs('.fc-side', 'paddingLeft'), cs('.fc-side', 'boxSizing')],
      bodyBox: [cs('.fc-body', 'display'), cs('.fc-body', 'paddingRight')],
        fc: r('.fc'),
    });
  })()`))
  const s3 = await P('Page.captureScreenshot', { format: 'png' })
  if (outPng) writeFileSync(outPng, Buffer.from(s3.data, 'base64'))
  proc.kill()
  process.exit(0)
}

// ---------- 5C 联网调研（--discover）----------
if (process.argv.includes('--discover')) {
  const shot = async (name) => {
    if (!outPng) return
    const s2 = await P('Page.captureScreenshot', { format: 'png' })
    writeFileSync(outPng.replace(/\.png$/, '') + '-' + name + '.png', Buffer.from(s2.data, 'base64'))
  }
  push('idle.hint', await evaluate('(document.querySelector(".fc-flow-t span")||{}).textContent || "none"'))
  await shot('idle')

  // 调研对象改成教材名（默认是课程名"寄生虫研究课"，检索质量差）
  push('set.subject', await evaluate(`(() => {
    const inp = document.querySelector('.fc-flow-input');
    if (!inp) return 'no-input';
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
    setter.call(inp, '兽医寄生虫学');
    inp.dispatchEvent(new Event('input', { bubbles: true }));
    return inp.value;
  })()`))
  push('click.start', await clickAt('.fc-flow .fc-btn.fc-primary'))
  await sleep(7000)
  push('run.pct', await evaluate('(document.querySelector(".fc-flow-pct")||{}).textContent || "none"'))
  push('run.steps', await evaluate('[...document.querySelectorAll(".fc-step")].map(e=>e.className.replace("fc-step ","").trim()).join(",")'))
  push('run.logs', await evaluate('document.querySelectorAll(".fc-logs li").length'))
  push('run.links', await evaluate('document.querySelectorAll(".fc-links li").length'))
  await shot('run')

  // 等它跑完（每类约 35 秒，四类 + 映射 ≈ 3 分钟；给 8 分钟余量）
  let pct = ''
  for (let i = 0; i < 160; i++) {
    pct = await evaluate('(document.querySelector(".fc-flow-pct")||{}).textContent || ""')
    if (!pct) break
    await sleep(3000)
  }
  await sleep(2000)
  push('done.status', await evaluate('(document.querySelector(".fc-flow-t span")||{}).textContent || "none"'))
  push('done.cols', await evaluate('[...document.querySelectorAll(".fc-col")].map(c=>c.querySelector(".fc-col-label").textContent.replace(/\\s+/g,"")+":"+c.querySelectorAll(".fc-card").length).join(" | ")'))
  push('done.new', await evaluate('document.querySelectorAll(".fc-new").length'))
  push('done.links', await evaluate('document.querySelectorAll(".fc-links li").length'))
  push('done.saveEnabled', await evaluate('!document.querySelector(".fc-head .fc-primary").disabled'))
  push('done.chips', await evaluate('[...document.querySelectorAll(".fc-card")].slice(0,3).map(c=>[...c.querySelectorAll(".fc-chip")].map(x=>x.textContent).join("/")).join(" | ")'))
  await shot('done')

  // 点第一张新卡片，确认来源链接进编辑器
  push('click.card', await clickAt('.fc-card'))
  await sleep(400)
  push('editor.sources', await evaluate('[...document.querySelectorAll(".fc-srcs a")].map(a=>a.textContent.trim()).join(" | ") || "none"'))
  await shot('editor')

  if (logs.length) push('errors', JSON.stringify(logs.slice(0, 4)))
  proc.kill()
  process.exit(0)
}

push('nodes.initial', await evaluate('document.querySelectorAll(".st-node").length'))
push('empty.exists', await evaluate('!!document.querySelector(".st-empty")'))

// 中心块 vs 空态文字是否重叠
push('overlap', await evaluate(`(() => {
  const c = document.querySelector('.st-center');
  const e = document.querySelector('.st-empty');
  if (!c || !e) return 'missing';
  const a = c.getBoundingClientRect(), b = e.getBoundingClientRect();
  const v = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
  return 'centerBottom=' + Math.round(a.bottom) + ' emptyTop=' + Math.round(b.top) + ' overlapY=' + Math.round(v);
})()`))

if (outPng) {
  const shot = await P('Page.captureScreenshot', { format: 'png' })
  writeFileSync(outPng, Buffer.from(shot.data, 'base64'))
}

// 1) 中心 + → 加一个一级能力
push('click.center+', await clickAt('.st-center-add'))
push('nodes.after.center+', await evaluate('document.querySelectorAll(".st-node").length'))

// 2) 一级节点上的 + → 加一个二级知识点
push('click.node+', await clickAt('.st-node .st-plus'))
push('nodes.after.node+', await evaluate('document.querySelectorAll(".st-node").length'))
push('names.after', await evaluate('[...document.querySelectorAll(".st-node-name")].map(e=>e.textContent).join(" / ")'))

// 3) 二级节点上的 ✕ → 删掉它
push('click.node×', await clickAt('.st-node.d2 .st-del'))
push('nodes.after.node×', await evaluate('document.querySelectorAll(".st-node").length'))

// 4) 一级节点上的 ✕ → 删掉它（带子节点）
push('click.node×.d1', await clickAt('.st-node.d1 .st-del'))
push('nodes.after.d1×', await evaluate('document.querySelectorAll(".st-node").length'))

push('dirty', await evaluate('(document.querySelector(".st-dirty")||{}).textContent || "none"'))
if (logs.length) push('errors', JSON.stringify(logs.slice(0, 5)))

proc.kill()
console.log('\n' + lines.join('\n'))
process.exit(0)
