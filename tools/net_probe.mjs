// 用无头 Chrome 抓某个页面发出的所有网络请求（CDP Network domain），
// 只打印去重后的 URL + 状态码，用来看"这个站的数据是怎么来的"。
import { spawn } from 'node:child_process'

const url = process.argv[2]
const waitMs = Number(process.argv[3] || 8000)
const CLICK = process.argv[4] || ''
const PORT = 9200 + Math.floor(Math.random() * 500)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
  '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/net-probe-' + PORT,
  '--window-size=1600,1000', 'about:blank',
], { stdio: 'ignore' })

let wsUrl = ''
for (let i = 0; i < 80; i++) {
  try {
    const r = await fetch('http://127.0.0.1:' + PORT + '/json/version')
    const j = await r.json()
    wsUrl = j.webSocketDebuggerUrl
    if (wsUrl) break
  } catch {}
  await sleep(250)
}
if (!wsUrl) { proc.kill(); throw new Error('chrome not ready') }

const ws = new WebSocket(wsUrl)
const pending = new Map()
let id = 0
const send = (method, params, sessionId) =>
  new Promise((res, rej) => {
    const mid = ++id
    pending.set(mid, { res, rej })
    ws.send(JSON.stringify({ id: mid, method, params: params || {}, sessionId }))
  })

const reqs = new Map()   // requestId -> {url, type}
const done = new Map()   // url -> status
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej })
ws.onmessage = (ev) => {
  let m
  try { m = JSON.parse(ev.data) } catch { return }
  if (m.id && pending.has(m.id)) {
    const p = pending.get(m.id); pending.delete(m.id)
    m.error ? p.rej(new Error(JSON.stringify(m.error))) : p.res(m.result)
    return
  }
  if (m.method === 'Network.requestWillBeSent') {
    const r = m.params.request
    reqs.set(m.params.requestId, { url: r.url, type: m.params.type })
  } else if (m.method === 'Network.responseReceived') {
    const p = m.params.response
    const rec = reqs.get(m.params.requestId)
    if (rec) done.set(rec.url + '|' + rec.type, p.status)
  }
}

const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
const P = (m, p) => send(m, p, sessionId)
await P('Page.enable'); await P('Network.enable'); await P('Runtime.enable')
await P('Page.navigate', { url })
await sleep(waitMs)

if (CLICK) {
  await P('Runtime.evaluate', {
    expression: '(function(){var el=document.querySelector(' + JSON.stringify(CLICK) + ');if(el){el.click();return 1}return 0})()',
    returnByValue: true,
  })
  await sleep(4000)
}

const rows = [...done.entries()].map(([k, s]) => {
  const [u, t] = k.split('|')
  return { u, t, s }
})
const api = rows.filter((r) => /\/api|\/api\/|graphql|\/v1\//.test(r.u) && r.t !== 'Image')
const other = rows.filter((r) => !/\/api|graphql/.test(r.u) && /XHR|Fetch/.test(r.t))

console.log('=== API / XHR ===')
for (const r of api.sort((a, b) => a.u.localeCompare(b.u))) console.log(r.s, r.t, r.u.replace(/^https?:\/\/[^/]+/, ''))
console.log('=== 其他 XHR/Fetch ===')
for (const r of other.sort((a, b) => a.u.localeCompare(b.u))) console.log(r.s, r.t, r.u.replace(/^https?:\/\/[^/]+/, ''))
console.log('=== 站点资源域名 ===')
const hosts = [...new Set(rows.map((r) => { try { return new URL(r.u).host } catch { return '' } }))].filter(Boolean)
console.log(hosts.join(', '))
proc.kill()
process.exit(0)
