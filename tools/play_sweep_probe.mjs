// 闯关页全量走查探针（sweep）：把每个关卡 × 每个任务 × 每个阶段都点一遍，
// 逐阶段量测「题号 / 分隔 / 横向溢出 / 深色板低对比 / 题区裁切 / 控制台报错」。
// 与 tools/play_probe.mjs（单页几何/配色校验）互补，不改变它。
// 用法: node tools/play_sweep_probe.mjs <token> <uid> [--course c-xjp59n] [--role student] [--only L1]
//      DSH_ORIGIN=http://121.36.61.216:4399 可指向远端。
import { spawn } from 'node:child_process'

const argv = process.argv.slice(2)
const token = argv[0] || ''
const uid = argv[1] || ''
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const course = arg('course', 'c-xjp59n')
const role = arg('role', 'student')
const only = arg('only', '')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9900 + Math.floor(Math.random() * 90)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const origin = process.env.DSH_ORIGIN || 'http://localhost:5174'
const errors = []

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-playsweep-' + PORT,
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
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej })
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data)
  if (m.id && pending.has(m.id)) {
    const p = pending.get(m.id); pending.delete(m.id)
    m.error ? p.reject(new Error(JSON.stringify(m.error))) : p.resolve(m.result)
  } else if (m.method === 'Runtime.exceptionThrown') {
    errors.push(String(m.params?.exceptionDetails?.exception?.description || m.params?.exceptionDetails?.text).slice(0, 200))
  } else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
    errors.push((m.params.args || []).map((a) => a.value ?? a.description ?? '').join(' ').slice(0, 200))
  }
}

const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
const P = (m, p) => send(m, p, sessionId)
const evaluate = async (e) => {
  const r = await P('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true })
  if (r.exceptionDetails) return { __error: String(r.exceptionDetails.text).slice(0, 300) }
  return r.result?.value
}
await P('Page.enable'); await P('Runtime.enable')

await P('Page.navigate', { url: origin + '/courses' })
for (let i = 0; i < 80; i++) { if (await evaluate('location.origin') === origin) break; await sleep(250) }
await evaluate('localStorage.setItem("token",' + JSON.stringify(token) + ');localStorage.setItem("user_id",' + JSON.stringify(uid) + ');localStorage.setItem("user_role",' + JSON.stringify(role) + ');')
await evaluate('for(const k of ["teacher","studio","classes","class-detail","capability","courses"]){try{localStorage.setItem("dsh_guide_v2_teacher_"+k,"done");localStorage.setItem("dsh_guide_v2_student_"+k,"done")}catch(e){}}')
await evaluate('localStorage.setItem("dsh_theme","sx");localStorage.setItem("dsh_course_id",' + JSON.stringify(course) + ');')

await P('Page.navigate', { url: origin + '/play/' + course })
const waitFor = async (sel, timeout = 15000) => {
  const t0 = Date.now()
  while (Date.now() - t0 < timeout) {
    if (await evaluate(`!!document.querySelector(${JSON.stringify(sel)})`)) return true
    await sleep(200)
  }
  return false
}
if (!(await waitFor('.pp-task, .pp-empty'))) { console.log('页面未就绪'); proc.kill(); process.exit(1) }
await sleep(900)

const MEASURE = `(() => {
  const board = document.querySelector('.holo-arena');
  const qs = [...document.querySelectorAll('.holo-q')];
  const labels = [...document.querySelectorAll('.holo-q-no')].map(e => e.textContent.trim());
  const dividers = qs.filter((q, i) => i > 0 && parseFloat(getComputedStyle(q).borderTopWidth) > 0).length;
  const overflow = board ? [...board.querySelectorAll('*')]
    .filter(e => e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).overflowX === 'visible')
    .slice(0, 5).map(e => ({ cls: String(e.className).slice(0, 40), sw: e.scrollWidth, cw: e.clientWidth })) : [];
  const lum = (c) => { const m = c.match(/[\\d.]+/g) || []; if (m.length < 3) return null;
    const [r, g, b] = m.slice(0, 3).map(Number); return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255; };
  const bgOf = (el) => { let n = el; while (n) { const bg = getComputedStyle(n).backgroundColor;
      const m = bg.match(/[\\d.]+/g); if (m && (m.length < 4 || Number(m[3]) > 0.55)) return bg; n = n.parentElement; }
    return 'rgb(255, 255, 255)'; };
  const lowContrast = board ? [...board.querySelectorAll('*')].filter(e => {
      const own = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      if (!own) return false;
      const tl = lum(getComputedStyle(e).color); const bl = lum(bgOf(e));
      if (tl === null || bl === null) return false;
      return Math.abs(tl - bl) < 0.22;
    }).slice(0, 6).map(e => ({ cls: String(e.className).slice(0, 38), color: getComputedStyle(e).color,
      bg: bgOf(e), txt: e.textContent.trim().slice(0, 12) })) : [];
  const clipped = board ? (board.scrollHeight - board.clientHeight) : 0;
  return {
    items: qs.length, labels, dividers, overflow, lowContrast, clipped,
    boardH: board ? Math.round(board.getBoundingClientRect().height) : 0,
    arenaFlex: board ? getComputedStyle(board).flex : '',
  };
})()`

const result = { course, levels: [] }
const levelCount = await evaluate('document.querySelectorAll(".pp-level-chip").length')

for (let li = 0; li < levelCount; li++) {
  if (only && only.toUpperCase() !== 'L' + (li + 1)) continue
  const lvInfo = await evaluate(`(() => {
    const chip = document.querySelectorAll('.pp-level-chip')[${li}]; if (!chip) return null;
    const out = { chip: chip.innerText.replace(/\\n/g, ' '), locked: chip.classList.contains('locked') };
    chip.click(); return out;
  })()`)
  await sleep(700)
  const lv = { index: li, chip: lvInfo?.chip, locked: lvInfo?.locked, tasks: [] }
  const taskCount = await evaluate('document.querySelectorAll(".pp-task").length')
  for (let ti = 0; ti < taskCount; ti++) {
    const tInfo = await evaluate(`(() => {
      const t = document.querySelectorAll('.pp-task')[${ti}]; if (!t) return null;
      t.click(); return { id: t.querySelector('.pp-task-id')?.textContent?.trim() || '',
        name: t.querySelector('.pp-task-name')?.textContent?.trim() || '' };
    })()`)
    await sleep(1000)
    const stages = []
    const stageCount = await evaluate('document.querySelectorAll(".pp-stage-tab").length')
    for (let si = 0; si < stageCount; si++) {
      const label = await evaluate(`(() => {
        const b = document.querySelectorAll('.pp-stage-tab')[${si}]; if (!b) return '';
        b.click(); return b.innerText.replace(/\\n/g, ' ').trim();
      })()`)
      await sleep(700)
      const m = await evaluate(MEASURE)
      stages.push({ label, ...m })
    }
    lv.tasks.push({ ...tInfo, stages })
  }
  result.levels.push(lv)
}

const problems = []
for (const lv of result.levels) {
  for (const t of lv.tasks) {
    for (const s of t.stages || []) {
      const tag = `L${lv.index + 1} ${t.id} / ${s.label}`
      if (!s.items) problems.push(`${tag}: 没渲染出题目`)
      if (s.labels.length && s.labels[0] !== '第 1 题') problems.push(`${tag}: 题号不是从第 1 题开始（${s.labels[0]}）`)
      if (s.items > 1 && s.dividers !== s.items - 1) problems.push(`${tag}: 分隔线 ${s.dividers}/${s.items - 1}`)
      if (s.overflow?.length) problems.push(`${tag}: 横向溢出 ${s.overflow.map((o) => o.cls).join(',')}`)
      if (s.lowContrast?.length) problems.push(`${tag}: 低对比 ${s.lowContrast.map((o) => o.cls + '=' + o.txt).join(',')}`)
      if (s.clipped > 4) problems.push(`${tag}: 题区被裁 ${s.clipped}px (flex=${s.arenaFlex})`)
    }
  }
}
if (errors.length) problems.push('控制台报错: ' + [...new Set(errors)].slice(0, 5).join(' || '))

console.log(JSON.stringify({
  summary: result.levels.map((lv) => ({
    chip: lv.chip, locked: lv.locked,
    tasks: lv.tasks.map((t) => `${t.id} ${t.name}: ` + t.stages.map((s) => `${s.label}[${s.items}题]`).join(' / ')),
  })),
  problems,
  detail: result.levels,
}, null, 2))
proc.kill()
