// 全站 UI 走查探针：逐页取「声明结构 × 真实渲染像素」双证据。
// 用法: node tools/audit_probe.mjs <token> <uid> --out-dir <dir> [--theme cosmos|book]
//       [--course database] [--only portal,play,...]
// 输出: <dir>/<name>.png 每页截图 + <dir>/report.jsonl 每页量测结果
import { spawn } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const argv = process.argv.slice(2)
const token = argv[0]
const uid = argv[1] || ''
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const outDir = arg('out-dir', 'D:/DSH/.shots/audit')
const themeArg = arg('theme', 'cosmos')
const course = arg('course', 'database')
const only = arg('only', '').split(',').filter(Boolean)
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
// 截图前要先把页面点开（抽屉、弹层、页签）时用：--after '<js>'
const after = arg('after', '')
// 大 PDF 首页渲染要几秒，点开抽屉后多等一会儿再截（毫秒）
const afterWait = Number(arg('after-wait', '1400'))
const PORT = 9600 + Math.floor(Math.random() * 300)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const ALL = [
  ['portal', '/'],
  ['teacher-login', '/teacher/login'],
  ['teacher-home', '/teacher'],
  ['courses', '/courses'],
  ['capability', `/capability/${course}`],
  ['play', `/play/${course}`],
  ['leaderboard', '/leaderboard'],
  ['book-graph', `/graph/${course}/book`],
  ['knowledge-graph', `/graph/${course}`],
  ['ability-atlas', '/abilities'],
  ['studio', `/studio/${course}`],
  ['levels', `/studio/${course}/levels`],
  ['stats', `/studio/${course}/stats`],
  ['fivec', `/studio/${course}/5c`],
  ['review', `/studio/${course}/review`],
  // 教学运营域：班级列表与班级详情（学情/内容/成员）
  ['classes', '/classes'],
  ['class-detail', `/classes/${arg('class', '27')}`],
  ['class-content', `/classes/${arg('class', '27')}?tab=content`],
  ['class-members', `/classes/${arg('class', '27')}?tab=members`],
]
const pages = only.length ? ALL.filter(([n]) => only.includes(n)) : ALL

mkdirSync(outDir, { recursive: true })
const reportPath = join(outDir, 'report.json')
const rows = []

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-audit-' + PORT,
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
let errs = []
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej })
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data)
  if (m.id && pending.has(m.id)) {
    const p = pending.get(m.id); pending.delete(m.id)
    m.error ? p.reject(new Error(JSON.stringify(m.error))) : p.resolve(m.result)
  } else if (m.method === 'Runtime.exceptionThrown') {
    errs.push(String(m.params.exceptionDetails?.text || '').slice(0, 160))
  } else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
    errs.push((m.params.args || []).map((a) => a.value ?? a.description ?? '').join(' ').slice(0, 160))
  }
}
const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
const P = (m, p) => send(m, p, sessionId)
const evaluate = async (expression) => {
  const r = await P('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  if (r.exceptionDetails) return { __evalError: String(r.exceptionDetails.text).slice(0, 200) }
  return r.result?.value
}

await P('Page.enable'); await P('Runtime.enable')
const origin = 'http://localhost:5174'
await P('Page.navigate', { url: origin + '/courses' })
for (let i = 0; i < 80; i++) { if (await evaluate('location.origin') === origin) break; await sleep(250) }
await evaluate('localStorage.setItem("token",' + JSON.stringify(token) + ');localStorage.setItem("user_id",' + JSON.stringify(uid) + ');')
await evaluate('localStorage.setItem("dsh_theme",' + JSON.stringify(themeArg) + ');localStorage.setItem("dsh_course_id",' + JSON.stringify(course) + ');')
// 关卡指引弹窗每个浏览器 profile 首次都会弹；截图走查看主体，先标记为已读（专门的 guide_probe 负责它）
await evaluate('for(let i=1;i<=9;i++){try{localStorage.setItem("dsh-guide-' + course + '-"+i,"1")}catch(e){}}')
// 首访聚光灯向导：截图看页面主体时先标记为已读（guide_probe 单独验证它）
await evaluate('for(const k of ["teacher","studio","classes","class-detail","capability","courses"]){try{localStorage.setItem("dsh_guide_v2_teacher_"+k,"done");localStorage.setItem("dsh_guide_v2_student_"+k,"done")}catch(e){}}')

const MEASURE = `(() => {
  const vis = (e) => { const r=e.getBoundingClientRect(); const c=getComputedStyle(e);
    return r.width>2 && r.height>2 && c.display!=='none' && c.visibility!=='hidden' && +c.opacity>0.05; };
  const txt = (e) => (e.textContent||'').replace(/\\s+/g,' ').trim();
  const bgOf = (e) => { let n=e; while(n && n!==document.documentElement){ const c=getComputedStyle(n); const b=c.backgroundColor;
      if(c.backgroundImage && c.backgroundImage!=='none') return 'GRADIENT';
      const m=String(b).match(/[\\d.]+/g); const a=m&&m.length>3?+m[3]:1;
      if(b && a>0.6 && b!=='rgba(0, 0, 0, 0)' && b!=='transparent') return b; n=n.parentElement; } return 'rgb(255,255,255)'; };
  const lum = (s) => { const str=String(s); const m=str.match(/[\\d.]+/g); if(!m||m.length<3) return 1;
    let [r,g,b]=m.slice(0,3).map(Number);
    // Chrome 计算样式常返回 color(srgb 1 1 1 / .86)（0-1 浮点），
    // 直接当 0-255 解析会得到"接近黑"，把白底深字误判成低对比度。
    if(str.includes('color(') && r<=1 && g<=1 && b<=1){ r*=255; g*=255; b*=255; }
    return (0.2126*r+0.7152*g+0.0722*b)/255; };
  const rect = (e) => { const r=e.getBoundingClientRect(); return {x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height)}; };

  // 1) 重复的可点文案（同一功能多入口 / 导航重复）
  const clickable = [...document.querySelectorAll('button,a,[role="button"],.btn')].filter(vis);
  const freq = {};
  for (const e of clickable) { const t=txt(e).slice(0,24); if(t.length>=2 && t.length<=24) freq[t]=(freq[t]||0)+1; }
  const dupButtons = Object.entries(freq).filter(([,n])=>n>1).sort((a,b)=>b[1]-a[1]).slice(0,10);

  // 2) 可见文本里的高频重复短语（重复标题 / 说明）
  const words = {};
  for (const e of document.querySelectorAll('h1,h2,h3,h4,.title,.label,.lv-q-type,.pp-title')) {
    if(!vis(e)) continue; const t=txt(e).slice(0,30); if(t.length>=4) words[t]=(words[t]||0)+1;
  }
  const dupTitles = Object.entries(words).filter(([,n])=>n>1).slice(0,8);

  // 3) 卡片容器底部的大块空白
  const gaps = [];
  for (const e of document.querySelectorAll('[class*="card"],[class*="panel"],[class*="main"],[class*="body"],[class*="content"],section,aside')) {
    if(!vis(e)) continue; const r=e.getBoundingClientRect(); if(r.height<180) continue;
    const kids=[...e.children].filter(vis); if(!kids.length) continue;
    const last=Math.max(...kids.map(k=>k.getBoundingClientRect().bottom));
    const gap=Math.round(r.bottom-last);
    if(gap>110) gaps.push({cls:(e.className||'').toString().slice(0,50), gap, ...rect(e)});
  }
  gaps.sort((a,b)=>b.gap-a.gap);

  // 4) 被裁切的文字容器
  const clipped = [];
  for (const e of document.querySelectorAll('*')) {
    if(!vis(e)) continue; const c=getComputedStyle(e);
    if((c.overflowY==='hidden'||c.overflow==='hidden') && e.scrollHeight>e.clientHeight+10 && e.clientHeight>24) {
      const t=txt(e); if(t.length>4 && t.length<90) clipped.push({cls:(e.className||'').toString().slice(0,44), text:t.slice(0,40), over:e.scrollHeight-e.clientHeight});
    }
  }

  // 5) 低对比度文本（颜色 × 实际背景）
  const lowContrast = [];
  for (const e of [...document.querySelectorAll('p,span,div,button,h1,h2,h3,label,li,a')].slice(0,900)) {
    if(!vis(e)) continue;
    const own=[...e.childNodes].some(n=>n.nodeType===3 && n.textContent.trim().length>2);
    if(!own) continue;
    const bg=bgOf(e); if(bg==='GRADIENT') continue;
    const c=getComputedStyle(e).color; const d=Math.abs(lum(c)-lum(bg));
    if(d<0.18) lowContrast.push({cls:(e.className||'').toString().slice(0,40), text:txt(e).slice(0,34), color:c, bg, delta:+d.toFixed(2)});
  }
  lowContrast.sort((a,b)=>a.delta-b.delta);

  // 6) fixed 覆盖层（直角边框 / 悬浮球 / 重复导航）
  const fixed = [...document.querySelectorAll('body *')].filter(e=>{ const c=getComputedStyle(e);
    return c.position==='fixed' && vis(e); }).slice(0,12).map(e=>({cls:(e.className||'').toString().slice(0,44), ...rect(e)}));

  // 7) 空态 / 占位文字
  const emptyTexts=[...document.querySelectorAll('*')].filter(e=>vis(e) &&
    [...e.childNodes].some(n=>n.nodeType===3 && /暂无|还没有|无数据|加载中|空空|未找到|敬请期待/.test(n.textContent)))
    .map(e=>txt(e).slice(0,46)).filter(Boolean).slice(0,10);

  // 超出视口右边界的可见元素（横向溢出真凶）
  const offscreen=[...document.querySelectorAll('body *')].filter(e=>{
    if(!vis(e)) return false; const r=e.getBoundingClientRect();
    return r.right>innerWidth+2 && r.width<innerWidth*0.9;
  }).slice(0,8).map(e=>({cls:(e.className||'').toString().slice(0,44), text:txt(e).slice(0,32), right:Math.round(e.getBoundingClientRect().right)}));

  const main=document.querySelector('#app > *') || document.querySelector('#app');
  return {
    url:location.pathname, theme:document.body.dataset.theme||'none',
    vp:{w:innerWidth,h:innerHeight}, doc:{w:document.documentElement.scrollWidth,h:document.documentElement.scrollHeight},
    overflowX:document.documentElement.scrollWidth>innerWidth+2,
    rootClass:(main?.className||'').toString().slice(0,80),
    rootRadius:main?getComputedStyle(main).borderRadius:null,
    textHead:txt(document.body).slice(0,150),
    dupButtons, dupTitles, bigBottomGaps:gaps.slice(0,6), clipped:clipped.slice(0,8),
    lowContrast:lowContrast.slice(0,8), fixed, emptyTexts, offscreen,
    h1:[...document.querySelectorAll('h1,h2')].map(txt).filter(Boolean).slice(0,6),
  };
})()`

for (const [name, path] of pages) {
  errs = []
  await P('Page.navigate', { url: origin + path })
  await sleep(3800)
  // 首访向导的遮罩是 fixed 全屏，会在截图里盖住页面（看起来像"页面崩了"）。
  // 走查看的是页面主体，这里直接关掉；向导本身由 guide_probe 单独验证。
  await evaluate('(()=>{const s=document.querySelector(".og-scrim"); if(s) s.click();})()')
  await sleep(220)
  if (after) {
    // 打开抽屉/切页签之类的准备动作；失败不该让整页走查中断
    try { await evaluate(after) } catch (e) { console.log('after failed', String(e).slice(0, 120)) }
    await sleep(afterWait)
  }
  const geom = await evaluate(MEASURE)
  const shot = await P('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false })
  writeFileSync(join(outDir, name + '.png'), Buffer.from(shot.data, 'base64'))
  const row = { name, path, errors: errs.slice(0, 6), ...(geom || {}) }
  rows.push(row)
  console.log(name, JSON.stringify({
    url: row.url, errs: row.errors?.length, overflowX: row.overflowX,
    dup: row.dupButtons?.slice(0, 4), gaps: row.bigBottomGaps?.slice(0, 2).map(g => g.gap),
    clipped: row.clipped?.length, low: row.lowContrast?.slice(0, 2).map(x => x.delta),
    empty: row.emptyTexts?.slice(0, 3),
  }))
}
writeFileSync(reportPath, JSON.stringify(rows, null, 2))
proc.kill()
console.log('REPORT', reportPath)
