// Chrome DevTools Protocol 探针：给"看不见界面"的智能体当眼睛用。
//
// 用法:
//   node tools/ui_probe.mjs <url> [--out shot.png] [--wait 4000] [--sel ".pp-task,.qt-sql-exec"]
//       [--width 1600] [--height 1150] [--json report.json]
//
// 它做三件事：
//   1) 用无头 Chrome 打开页面，等数据渲染完；
//   2) 量测关键选择器：个数/位置/尺寸/是否可见/计算样式（背景、圆角、字号、颜色）；
//   3) 截屏并做像素统计（均值色、颜色多样性、暗像素占比），用来发现白屏/黑屏/没上样式。
//
// 只依赖 Node 内置能力（WebSocket / zlib / fetch），不装 Playwright。
import { spawn } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname } from 'node:path'
import zlib from 'node:zlib'

const argv = process.argv.slice(2)
const url = argv[0]
const arg = (k, d) => {
  const i = argv.indexOf('--' + k)
  return i >= 0 ? argv[i + 1] : d
}
const outPng = arg('out', '')
const waitMs = Number(arg('wait', 4500))
const sels = String(arg('sel', '')).split(',').map((s) => s.trim()).filter(Boolean)
const width = Number(arg('width', 1600))
const height = Number(arg('height', 1150))
const jsonOut = arg('json', '')
const token = arg('token', '')
const uid = arg('uid', '')
const clicks = String(arg('click', '')).split(',').map((s) => s.trim()).filter(Boolean)
const afterClick = Number(arg('afterClick', 900))
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')

if (!url) {
  console.error('用法: node tools/ui_probe.mjs <url> [--out shot.png] [--sel ".a,.b"] [--wait 4000]')
  process.exit(2)
}

const PORT = 9000 + Math.floor(Math.random() * 900)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

async function withChrome(fn) {
  const proc = spawn(CHROME, [
    '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
    '--no-default-browser-check', '--disable-extensions', '--mute-audio',
    '--remote-debugging-port=' + PORT,
    '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-ui-probe-' + PORT,
    '--window-size=' + width + ',' + height,
    'about:blank',
  ], { stdio: 'ignore' })

  let wsUrl = ''
  for (let i = 0; i < 80; i++) {
    try {
      const r = await fetch('http://127.0.0.1:' + PORT + '/json/version')
      const j = await r.json()
      wsUrl = j.webSocketDebuggerUrl
      if (wsUrl) break
    } catch { /* 还没起来 */ }
    await sleep(250)
  }
  if (!wsUrl) { proc.kill(); throw new Error('Chrome 未就绪') }

  const ws = new WebSocket(wsUrl)
  const pending = new Map()
  let id = 0
  const send = (method, params, sessionId) =>
    new Promise((resolve, reject) => {
      const msgId = ++id
      pending.set(msgId, { resolve, reject })
      ws.send(JSON.stringify({ id: msgId, method, params: params || {}, sessionId }))
    })

  const consoleLog = []
  const clickLog = []
  let tokenLog = ''
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej })
  ws.onmessage = (ev) => {
    let msg
    try { msg = JSON.parse(ev.data) } catch { return }
    if (msg.id && pending.has(msg.id)) {
      const p = pending.get(msg.id)
      pending.delete(msg.id)
      msg.error ? p.reject(new Error(JSON.stringify(msg.error))) : p.resolve(msg.result)
      return
    }
    const m = msg.method || ''
    if (m === 'Runtime.consoleAPICalled') {
      const args = (msg.params.args || []).map((a) => a.value ?? a.description ?? a.type).join(' ')
      consoleLog.push((msg.params.type || 'log') + ': ' + args.slice(0, 300))
    } else if (m === 'Runtime.exceptionThrown') {
      const d = msg.params.exceptionDetails || {}
      consoleLog.push('EXCEPTION: ' + ((d.exception && (d.exception.description || d.exception.value)) || d.text || '').slice(0, 500))
    } else if (m === 'Network.responseReceived') {
      const r = msg.params.response || {}
      if (r.status >= 400) consoleLog.push('HTTP ' + r.status + ' ' + String(r.url).replace(/^https?:\/\/[^/]+/, '').slice(0, 120))
    } else if (m === 'Log.entryAdded') {
      const e = msg.params.entry || {}
      if (e.level === 'error' || e.level === 'warning') consoleLog.push('LOG ' + e.level + ': ' + String(e.text || '').slice(0, 300))
    }
  };

  const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
  const P = (m, p) => send(m, p, sessionId)
  try {
    await P('Page.enable')
    await P('Runtime.enable')
    await P('Log.enable').catch(() => {})
    await P('Network.enable').catch(() => {})
    await P('Page.navigate', { url })
    if (token) {
      // 先等页面**真的落到目标 origin** 再写 localStorage：Page.navigate 之后马上写，
      // 有可能还写在 about:blank 上（storage 是跟着 origin 走的），重载后就"没登录"了。
      const origin = new URL(url).origin
      let landed = false
      for (let i = 0; i < 80; i++) {
        const r = await P('Runtime.evaluate', { expression: 'location.origin', returnByValue: true })
        if (r.result && r.result.value === origin) { landed = true; break }
        await sleep(250)
      }
      await P('Runtime.evaluate', {
        expression: 'localStorage.setItem("token",' + JSON.stringify(token) +
          '); localStorage.setItem("user_id",' + JSON.stringify(uid) + ');',
      })
      const chk = await P('Runtime.evaluate', {
        expression: '(localStorage.getItem("token")||"").length', returnByValue: true,
      })
      tokenLog = 'landed=' + landed + ' tokenLen=' + (chk.result && chk.result.value)
      await P('Page.reload', { ignoreCache: true })
    }
    await sleep(waitMs)
    for (const c of clicks) {
      const cr = await P('Runtime.evaluate', {
        expression: '(function(){var el=document.querySelector(' + JSON.stringify(c) +
          '); if(el){el.dispatchEvent(new MouseEvent("click",{bubbles:true})); return "clicked";} return "not-found";})()',
        returnByValue: true,
      })
      clickLog.push(c + ' -> ' + (cr.result && cr.result.value))
      await sleep(afterClick)
    }
    // 可选：往输入框里打字（--type ".cap-search|关系"），用来验证搜索这类"输入驱动"的交互
    const typeSpec = arg('type', '')
    if (typeSpec) {
      const parts = typeSpec.split('|')
      const el = parts[0]
      const val = parts.slice(1).join('|')
      const tr = await P('Runtime.evaluate', {
        expression: '(function(){var el=document.querySelector(' + JSON.stringify(el) +
          '); if(!el) return "not-found"; el.focus(); el.value=' + JSON.stringify(val) +
          '; el.dispatchEvent(new Event("input",{bubbles:true})); el.dispatchEvent(new Event("change",{bubbles:true})); return "typed";})()',
        returnByValue: true,
      })
      clickLog.push('type ' + el + '=' + val + ' -> ' + (tr.result && tr.result.value))
      await sleep(afterClick)
    }
    // 可选：执行一段自定义 JS 并记录返回值（用来验证"拖拽后顺序真的换了"这类动作链）
    const evalFile = arg('evalFile', '')
    const evalJs = evalFile ? readFileSync(evalFile, 'utf8') : arg('eval', '')
    if (evalJs) {
      const er = await P('Runtime.evaluate', { expression: evalJs, returnByValue: true, awaitPromise: true })
      const v = er.result && (er.result.value !== undefined ? er.result.value : er.result.description)
      clickLog.push('eval -> ' + String(v).slice(0, 300))
      await sleep(afterClick)
    }
    const out = await fn(P)
    out.console = consoleLog.slice(-25)
    out.storage = { tokenLog }
    out.clicks = tokenLog ? [tokenLog, ...clickLog] : clickLog
    return out
  } finally {
    try { ws.close() } catch { /* ignore */ }
    proc.kill()
  }
}

function probeJs(sels) {
  return [
    '(function(){',
    '  var sels = ' + JSON.stringify(sels) + ';',
    '  function css(el, p) { return getComputedStyle(el).getPropertyValue(p).trim(); }',
    '  function box(el) { var r = el.getBoundingClientRect();',
    '    return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) }; }',
    '  var out = { url: location.href, title: document.title,',
    '    viewport: { w: innerWidth, h: innerHeight },',
    '    doc: { scrollW: document.documentElement.scrollWidth, scrollH: document.documentElement.scrollHeight,',
    '      bodyBg: css(document.body, "background-color"), bodyColor: css(document.body, "color"),',
    '      bodyFont: css(document.body, "font-family").slice(0, 70) },',
    '    zeroSized: 0, probes: {},',
    '    storage: { tokenLen: (localStorage.getItem("token") || "").length, tokenHead: (localStorage.getItem("token") || "").slice(0, 18), userId: localStorage.getItem("user_id") },',
    '    errorText: (document.querySelector(".ad-state-msg") || {}).textContent || (document.querySelector(".pp-error") || {}).textContent || "",',
    '    textLen: (document.body.innerText || "").length,',
    '    sampleText: (document.body.innerText || "").replace(/\\s+/g, " ").slice(0, 500) };',
    '  var all = document.querySelectorAll("*");',
    '  for (var i = 0; i < all.length; i++) { var b = all[i].getBoundingClientRect();',
    '    if (b.width === 0 && b.height === 0) out.zeroSized++; }',
    '  for (var s = 0; s < sels.length; s++) {',
    '    var els = document.querySelectorAll(sels[s]); var first = els[0];',
    '    out.probes[sels[s]] = {',
    '      count: els.length,',
    '      first: first ? box(first) : null,',
    '      visible: first ? (css(first, "display") !== "none" && css(first, "visibility") !== "hidden" && Number(css(first, "opacity")) > 0.05) : false,',
    '      style: first ? { bg: css(first, "background-color"),',
    '        bgImage: css(first, "background-image").slice(0, 90),',
    '        color: css(first, "color"), radius: css(first, "border-radius"),',
    '        fontSize: css(first, "font-size"),',
    '        border: css(first, "border-top-width") + " " + css(first, "border-top-color"),',
    '        shadow: css(first, "box-shadow").slice(0, 70),',
    '        fill: css(first, "fill"), stroke: css(first, "stroke") } : null,',
    '      cls: first ? String((first.className && first.className.baseVal) || first.className || \'\') : \'\',',
    '      text: first ? String(first.textContent || \'\').replace(/\\s+/g, \' \').trim().slice(0, 160) : \'\',',
    '      rects: [].slice.call(els, 0, 12).map(box) };',
    '  }',
    '  return JSON.stringify(out);',
    '})()',
  ].join('\n')
}

// ---- 极简 PNG 解码（只处理 Chrome 截屏的 8bit truecolor/alpha）----
function decodePng(buf) {
  let pos = 8
  let w = 0, h = 0, bitDepth = 0, colorType = 0
  const idat = []
  while (pos < buf.length) {
    const len = buf.readUInt32BE(pos)
    const type = buf.toString('ascii', pos + 4, pos + 8)
    const data = buf.subarray(pos + 8, pos + 8 + len)
    if (type === 'IHDR') {
      w = data.readUInt32BE(0); h = data.readUInt32BE(4)
      bitDepth = data[8]; colorType = data[9]
    } else if (type === 'IDAT') idat.push(data)
    else if (type === 'IEND') break
    pos += 12 + len
  }
  if (bitDepth !== 8 || (colorType !== 6 && colorType !== 2)) throw new Error('不支持的 PNG 格式')
  const bpp = colorType === 6 ? 4 : 3
  const raw = zlib.inflateSync(Buffer.concat(idat))
  const stride = w * bpp
  const out = Buffer.alloc(h * stride)
  let rp = 0
  for (let y = 0; y < h; y++) {
    const filter = raw[rp++]
    const line = raw.subarray(rp, rp + stride); rp += stride
    const prev = y === 0 ? null : out.subarray((y - 1) * stride, y * stride)
    const cur = out.subarray(y * stride, (y + 1) * stride)
    for (let x = 0; x < stride; x++) {
      const a = x >= bpp ? cur[x - bpp] : 0
      const b = prev ? prev[x] : 0
      const c = prev && x >= bpp ? prev[x - bpp] : 0
      let v = line[x]
      if (filter === 1) v += a
      else if (filter === 2) v += b
      else if (filter === 3) v += (a + b) >> 1
      else if (filter === 4) {
        const p = a + b - c, pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c)
        v += pa <= pb && pa <= pc ? a : pb <= pc ? b : c
      }
      cur[x] = v & 0xff
    }
  }
  return { w, h, bpp, data: out }
}

function pixelStats(png) {
  const { w, h, bpp, data } = png
  let n = 0, r = 0, g = 0, b = 0, dark = 0
  const colors = new Set()
  const rowNonBg = []
  for (let y = 0; y < h; y += 3) {
    let cnt = 0
    for (let x = 0; x < w; x += 3) {
      const i = (y * w + x) * bpp
      const R = data[i], G = data[i + 1], B = data[i + 2]
      r += R; g += G; b += B; n++
      if (R + G + B < 120) dark++
      colors.add((R >> 4) + '-' + (G >> 4) + '-' + (B >> 4))
      if (R + G + B > 150) cnt++
    }
    if (cnt > w / 3 / 20) rowNonBg.push(y)
  }
  return {
    size: [w, h],
    mean: [Math.round(r / n), Math.round(g / n), Math.round(b / n)],
    darkRatio: +(dark / n).toFixed(3),
    palette: colors.size,
    contentRows: { first: rowNonBg[0] ?? null, last: rowNonBg[rowNonBg.length - 1] ?? null, count: rowNonBg.length },
  }
}

const report = await withChrome(async (P) => {
  const { result } = await P('Runtime.evaluate', { expression: probeJs(sels), returnByValue: true })
  const dom = JSON.parse(result.value)
  dom.overflowX = dom.doc.scrollW > dom.viewport.w + 2
  let pixels = null
  if (outPng) {
    const shot = await P('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true })
    const buf = Buffer.from(shot.data, 'base64')
    mkdirSync(dirname(outPng), { recursive: true })
    writeFileSync(outPng, buf)
    try { pixels = pixelStats(decodePng(buf)) } catch (e) { pixels = { error: String(e.message) } }
  }
  return { dom, pixels }
})

console.log(JSON.stringify(report, null, 1))
if (jsonOut) writeFileSync(jsonOut, JSON.stringify(report, null, 1))
