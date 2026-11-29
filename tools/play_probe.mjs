// 闯关页（PackPlayView）真实链路探针：
// 1) 全息屏圆角 / 顶栏 / 左栏四宫格 / 右栏题区几何与配色
// 2) 三阶段页签、任务切换、卡片库、底部导航是否可交互
// 用法: node tools/play_probe.mjs <token> <uid> [url] --out <png> [--theme cosmos]
import { spawn } from 'node:child_process'
import { writeFileSync } from 'node:fs'

const argv = process.argv.slice(2)
const token = argv[0]
const uid = argv[1] || ''
const url = argv[2] || 'http://localhost:5174/play/database'
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const outPng = arg('out', '')
const themeArg = arg('theme', 'cosmos')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 8400 + Math.floor(Math.random() * 500)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-play-probe-' + PORT,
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
// 每关首次进入会弹「关卡指引」，遮罩会吃掉后面所有点击：先关掉再量测
const guideVisible = await evaluate(`(() => { const e=document.querySelector('.pp-guide .pp-guide-go');
  if(!e) return false; const r=e.getBoundingClientRect(); return r.width>0 && r.height>0; })()`)
if (guideVisible) { push('close.guide', await clickAt('.pp-guide .pp-guide-go')); await sleep(700) }
// --task <n>：截图前先切到第 n 个任务，用来验证「有题」状态而不是默认空任务
const taskArg = arg('task', '')
if (taskArg !== '') {
  push('pick.task', await clickAt('.pp-path .pp-task', Number(taskArg)))
  await sleep(1000)
}

push('geom', await evaluate(`(() => {
  const r=(s)=>{const e=document.querySelector(s); if(!e) return null; const b=e.getBoundingClientRect();
    return {x:Math.round(b.left),y:Math.round(b.top),w:Math.round(b.width),h:Math.round(b.height)};};
  const cs=(s,k)=>{const e=document.querySelector(s); return e?getComputedStyle(e)[k]:null;};
  const n=(s)=>document.querySelectorAll(s).length;
  const t=(s)=>document.querySelector(s)?.textContent?.trim().slice(0,60)||'';
  return JSON.stringify({
    win:[innerWidth,innerHeight], scrollW:document.documentElement.scrollWidth,
    theme:document.body.dataset.theme, afterFrame:cs('body','::after') ? '' : '',
    frame:getComputedStyle(document.body,'::after').display,
    screen:r('.pack-play'), screenRadius:cs('.pack-play','borderRadius'),
    bar:r('.holo-bar'), barDisplay:cs('.holo-bar','display'), barTitle:t('.holo-bar-title'),
    side:r('.pp-side'), main:r('.pp-main'),
    tabsRadius:cs('.pp-tabs','borderRadius'), tabOnBg:cs('.pp-tab.on','backgroundColor'),
    levelTitle:t('.pp-level-title'), taskRows:n('.pp-path .pp-task'),
    matchCards:n('.pp-match-card'), matchBars:n('.pp-match-bar'), reportRows:n('.pp-report-row'),
    scene:t('.holo-scene-text'), stageTabs:n('.holo-stages .pp-stage-tab'), stageTitle:t('.holo-stage-title'),
    arena:r('.holo-arena'), arenaBg:cs('.holo-arena','backgroundColor'),
    arenaEmpty:n('.holo-arena-empty'), bankCards:n('.holo-bank-card'),
    bankLabel:t('.holo-bank-label'), bankVisible:(() => { const e=document.querySelector('.holo-bank');
      return !!e && e.getBoundingClientRect().height>0; })(),
    submitVisible:!!document.querySelector('.holo-submit'),
    kgButtons:document.querySelectorAll('.holo-bar-kg, .holo-kg-btn, .pp-kg-btn').length,
    kgVisible:[...document.querySelectorAll('.holo-bar-kg, .holo-kg-btn, .pp-kg-btn')]
      .filter(e=>e.getBoundingClientRect().height>0).length,
    barBtns:(() => [...document.querySelectorAll('.holo-bar-back, .holo-bar-kg')].map(e=>{
      const b=e.getBoundingClientRect(); return {t:e.textContent.trim(),x:Math.round(b.left),y:Math.round(b.top),h:Math.round(b.height)}; }))(),
    titleBg:(() => { const e=document.querySelector('.holo-bar-title');
      return e?getComputedStyle(e).backgroundColor:null; })(),
    sideTail:(() => { const e=document.querySelector('.pp-side'); if(!e) return null;
      return [...e.children].slice(-3).map(c=>({t:c.textContent.trim().slice(0,42),
        y:Math.round(c.getBoundingClientRect().top),h:Math.round(c.getBoundingClientRect().height)}));
    })(),
    items:r('.pp-items'), overflowX:document.documentElement.scrollWidth>innerWidth+2,
    topChain:(() => { const out=[]; let p=document.querySelector('.holo-bar-title');
      for(let i=0;p&&i<5;i++,p=p.parentElement){const c=getComputedStyle(p),b=p.getBoundingClientRect();
        out.push({el:(p.tagName+'.'+String(p.className||'')).slice(0,46),y:Math.round(b.top),h:Math.round(b.height),
          bg:c.backgroundColor,bgImg:c.backgroundImage.slice(0,70),bt:c.borderTopWidth+' '+c.borderTopColor,
          pt:c.paddingTop,radius:c.borderTopLeftRadius});} return out; })(),
    titleCS:(() => { const e=document.querySelector('.holo-bar-title'); if(!e) return null; const c=getComputedStyle(e);
      return {bg:c.backgroundColor,border:c.border,shadow:c.boxShadow,color:c.color,font:c.fontSize+'/'+c.fontWeight,pad:c.padding,radius:c.borderRadius}; })(),
    firstKids:(() => [...(document.querySelector('.pack-play')?.children||[])].slice(0,4).map(e=>{
      const b=e.getBoundingClientRect(),c=getComputedStyle(e);
      return (e.tagName+'.'+String(e.className||'')).slice(0,40)+' y='+Math.round(b.top)+' h='+Math.round(b.height)+' bg='+c.backgroundColor+' bt='+c.borderTopWidth; }))(),
    arenaKids:(() => { const out=[]; document.querySelectorAll('.holo-arena *').forEach(e=>{
      const bg=getComputedStyle(e).backgroundColor;
      if(bg && !/rgba\\(0, 0, 0, 0\\)|transparent/.test(bg)) out.push((e.tagName+'.'+String(e.className||'')).slice(0,48)+' => '+bg);
    }); return out.slice(0,10); })(),
    text:document.body.innerText.slice(0,220).replace(/\\n/g,' | ')
  });
})()`))

const shot = await P('Page.captureScreenshot', { format: 'png' })
if (outPng) writeFileSync(outPng, Buffer.from(shot.data, 'base64'))

push('click.stage2', await clickAt('.holo-stages .pp-stage-tab', 1))
push('stageTitle.after', await evaluate('document.querySelector(".holo-stage-title")?.textContent?.trim().slice(0,60)||"none"'))
push('click.task1', await clickAt('.pp-path .pp-task', 0))
push('taskTitle.after', await evaluate('document.querySelector(".pp-task-title")?.textContent?.trim()||"none"'))
// 底部常驻导航条已按设计移除；阶段切换改由三档页签承担，这里验证页签仍可用
push('next.bar.removed', String(await evaluate('!document.querySelector(".holo-submit-btn")')))
push('click.stage1', await clickAt('.holo-stages .pp-stage-tab', 0))
push('stageTitle.afterStage1', await evaluate('document.querySelector(".holo-stage-title")?.textContent?.trim().slice(0,60)||"none"'))
push('errors', JSON.stringify(errs.slice(0, 6)))
proc.kill()
process.exit(0)
