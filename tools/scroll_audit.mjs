// tools/scroll_audit.mjs —— 纵向滚动体检（给"看不见界面"的智能体量数据用）
//
// 回答四个问题：
//   1) 文档本身能不能上下滚？（html/body 是否被 overflow:hidden 锁死）
//   2) 页面上有哪些内部滚动容器？它们各自能滚多少？
//   3) 有没有"内容被裁在视口下方、却没有任何可滚祖先"的死角（=真正的上下滑缺陷）
//   4) 视口尺寸与根元素 overflow 取值
//
// 用法:
//   node tools/scroll_audit.mjs <url> [--wait 7000] [--width 1600] [--height 1150]
//        [--json out.json] [--token <jwt> --uid 1]
import { spawn } from 'node:child_process'
import { writeFileSync, mkdirSync } from 'node:fs'
import { dirname } from 'node:path'

const argv = process.argv.slice(2)
const url = argv[0]
const arg = (k, d) => {
  const i = argv.indexOf('--' + k)
  return i >= 0 ? argv[i + 1] : d
}
const waitMs = Number(arg('wait', 6000))
const width = Number(arg('width', 1600))
const height = Number(arg('height', 1150))
const jsonOut = arg('json', '')
const clicks = String(arg('click', '')).split(',').map((s) => s.trim()).filter(Boolean)
const afterClick = Number(arg('afterClick', 2500))
const token = arg('token', '')
const uid = arg('uid', '')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')

if (!url) {
  console.error('用法: node tools/scroll_audit.mjs <url> [--wait 7000] [--json out.json]')
  process.exit(2)
}

const PORT = 9100 + Math.floor(Math.random() * 700)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const AUDIT_JS = [
  '(function(){',
  '  function css(el,p){ return getComputedStyle(el).getPropertyValue(p).trim(); }',
  '  function box(el){ var r=el.getBoundingClientRect();',
  '    return { x:Math.round(r.x), y:Math.round(r.y), w:Math.round(r.width), h:Math.round(r.height), bottom:Math.round(r.bottom) }; }',
  '  function sel(el){ var s=el.tagName.toLowerCase(); if(el.id) s+="#"+el.id;',
  '    var c=String(el.className||"").trim().split(" ").filter(Boolean).slice(0,3);',
  '    for(var i=0;i<c.length;i++) s+="."+c[i]; return s; }',
  '  var vh=innerHeight;',
  '  var keep=window.scrollY; window.scrollTo(0,1000000); var maxY=window.scrollY; window.scrollTo(0,keep);',
  '  function isScrollY(el){ var oy=css(el,"overflow-y"); return (oy==="auto"||oy==="scroll"||oy==="overlay"); }',
  '  var all=document.querySelectorAll("*"), scrollables=[];',
  '  for(var i=0;i<all.length;i++){ var el=all[i];',
  '    if(isScrollY(el) && el.scrollHeight>el.clientHeight+2){',
  '      var prev=el.scrollTop; el.scrollTop=el.scrollHeight; var got=el.scrollTop; el.scrollTop=prev;',
  '      scrollables.push({ el:sel(el), box:box(el), clientH:el.clientHeight, scrollH:el.scrollHeight,',
  '        maxScrollTop:got, hiddenPx:el.scrollHeight-el.clientHeight, overflowY:css(el,"overflow-y") }); } }',
  '  function scrollAncestor(el){ var p=el.parentElement;',
  '    while(p){ if(isScrollY(p) && p.scrollHeight>p.clientHeight+2) return p; p=p.parentElement; } return null; }',
  '  // 真正"看不到"只有两种：1) 被 overflow:hidden 的祖先裁掉（没有滚动条能把它拉回来）；',
  '  // 2) 文档本身不能滚、又不在任何可滚容器里。文档能滚时，视口下方的内容其实滚一下就能看到。',
  '  function clippingHidden(el){ var p=el.parentElement;',
  '    while(p){ var o=css(p,"overflow");',
  '      if(o.indexOf("hidden")>=0||o.indexOf("clip")>=0){',
  '        return p.getBoundingClientRect().bottom < el.getBoundingClientRect().bottom-2 ? p : null; }',
  '      if(isScrollY(p)) return null;',
  '      p=p.parentElement; } return null; }',
  '  var docScrolls = maxY>0;',
  '  var clipped=[];',
  '  for(var j=0;j<all.length;j++){ var e=all[j];',
  '    if(e.childElementCount===0 && (e.textContent||"").trim()){ var r=e.getBoundingClientRect();',
  '      if(r.height>0 && r.bottom>vh+2){',
  '        var uc=clippingHidden(e);',
  '        var reason = uc ? "clipped-by-ancestor" : (!docScrolls && !scrollAncestor(e) ? "below-fold-doc-locked" : null);',
  '        if(reason){ clipped.push({ el:sel(e), bottom:Math.round(r.bottom), reason:reason, text:(e.textContent||"").trim().slice(0,50) }); } } } }',
  '  var deadEnds={}; for(var k=0;k<clipped.length;k++){ deadEnds[clipped[k].el]=(deadEnds[clipped[k].el]||0)+1; }',
  '  return JSON.stringify({ url:location.href, viewport:{ w:innerWidth, h:vh },',
  '    doc:{ scrollH:document.documentElement.scrollHeight, bodyScrollH:document.body.scrollHeight,',
  '      canScrollY: maxY>0, maxScrollY: maxY,',
  '      rootOverflow: css(document.documentElement,"overflow")+" / "+css(document.body,"overflow")+" / "+css(document.querySelector("#app")||document.body,"overflow") },',
  '    scrollables: scrollables,',
  '    clippedCount: clipped.length, clippedTopClasses: deadEnds, clipped: clipped.slice(0,20),',
  '    bodyTextLen:(document.body.innerText||"").length });',
  '})()',
].join('\n')

async function withChrome(fn) {
  const proc = spawn(CHROME, [
    '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
    '--no-default-browser-check', '--disable-extensions', '--mute-audio',
    '--remote-debugging-port=' + PORT,
    '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-scroll-audit-' + PORT,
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
    } catch { /* not up yet */ }
    await sleep(250)
  }
  if (!wsUrl) { proc.kill(); throw new Error('Chrome 未就绪') }

  const ws = new WebSocket(wsUrl)
  const pending = new Map()
  let id = 0
  const send = (method, params, sessionId) => new Promise((resolve, reject) => {
    const msgId = ++id
    pending.set(msgId, { resolve, reject })
    ws.send(JSON.stringify({ id: msgId, method, params: params || {}, sessionId }))
  })
  const consoleLog = []
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej })
  ws.onmessage = (ev) => {
    let msg
    try { msg = JSON.parse(ev.data) } catch { return }
    if (msg.id && pending.has(msg.id)) {
      const p = pending.get(msg.id); pending.delete(msg.id)
      msg.error ? p.reject(new Error(JSON.stringify(msg.error))) : p.resolve(msg.result)
      return
    }
    if ((msg.method || '') === 'Runtime.exceptionThrown') {
      const d = msg.params.exceptionDetails || {}
      consoleLog.push('EXCEPTION: ' + String((d.exception && (d.exception.description || d.exception.value)) || d.text || '').slice(0, 300))
    } else if ((msg.method || '') === 'Network.responseReceived') {
      const r = msg.params.response || {}
      if (r.status >= 400) consoleLog.push('HTTP ' + r.status + ' ' + String(r.url).replace(/^https?:\/\/[^/]+/, '').slice(0, 120))
    }
  }
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
  const P = (m, p) => send(m, p, sessionId)
  try {
    await P('Page.enable')
    await P('Runtime.enable')
    await P('Network.enable').catch(() => {})
    await P('Page.navigate', { url })
    if (token) {
      await sleep(1200)
      await P('Runtime.evaluate', { expression: 'localStorage.setItem("token","' + token + '"); localStorage.setItem("user_id","' + uid + '");' })
      await P('Page.reload', { ignoreCache: true })
    }
    await sleep(waitMs)
    for (const c of clicks) {
      await P('Runtime.evaluate', {
        expression: '(function(){var el=document.querySelector(' + JSON.stringify(c) +
          '); if(el){el.dispatchEvent(new MouseEvent("click",{bubbles:true})); return "clicked";} return "not-found";})()',
        returnByValue: true,
      })
      await sleep(afterClick)
    }
    const out = await fn(P)
    out.console = consoleLog.slice(-15)
    return out
  } finally {
    try { ws.close() } catch { /* ignore */ }
    proc.kill()
  }
}

const report = await withChrome(async (P) => {
  const res = await P('Runtime.evaluate', { expression: AUDIT_JS, returnByValue: true })
  return JSON.parse(res.result.value)
})

const line = (t, x) => console.log(t.padEnd(34) + x)
line('URL', report.url)
line('viewport', report.viewport.w + ' x ' + report.viewport.h)
line('doc.scrollH', report.doc.scrollH + '  (body ' + report.doc.bodyScrollH + ')')
line('document can scroll Y', String(report.doc.canScrollY) + '  maxScrollY=' + report.doc.maxScrollY)
line('overflow html/body/#app', report.doc.rootOverflow)
line('scroll containers', report.scrollables.length)
for (const s of report.scrollables) {
  line('  - ' + s.el.slice(0, 30), 'clientH=' + s.clientH + ' scrollH=' + s.scrollH + ' hidden=' + s.hiddenPx + 'px canScrollTop=' + s.maxScrollTop + ' boxY=' + s.box.y + '-' + s.box.bottom)
}
line('CLIPPED below fold (no scrollable ancestor)', report.clippedCount)
for (const c of report.clipped.slice(0, 12)) line('   * ' + c.el.slice(0, 30), 'bottom=' + c.bottom + ' "' + c.text.slice(0, 34) + '"')
if (report.console.length) console.log('console(4xx/异常):', JSON.stringify(report.console))
if (jsonOut) {
  mkdirSync(dirname(jsonOut), { recursive: true })
  writeFileSync(jsonOut, JSON.stringify(report, null, 1))
  console.log('json ->', jsonOut)
}
