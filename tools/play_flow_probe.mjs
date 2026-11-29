// 闯关页功能链路探针：真点题、真提交，验证
//   1) 逐题提交后阶段分按整阶段重算（不再"最后一题对就 100"）
//   2) 阶段完成弹窗的 分数 / 答对 / 题数 / 任务总分 与后端一致
//   3) 弹窗主按钮与次要按钮文案、是否可用
// 用法: node tools/play_flow_probe.mjs <token> <uid> <taskId> <stageIdx>
//   例: node tools/play_flow_probe.mjs "$TOK" 2335 1.2 2
import { spawn } from 'node:child_process'

const argv = process.argv.slice(2)
const token = argv[0] || ''
const uid = argv[1] || ''
const taskId = argv[2] || '1.1'
const stageIdx = Number(argv[3] || 0)
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const course = arg('course', 'c-xjp59n')
const role = arg('role', 'student')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9500 + Math.floor(Math.random() * 90)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const origin = process.env.DSH_ORIGIN || 'http://localhost:5174'

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-playflow-' + PORT,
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
  if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(JSON.stringify(m.error))) : p.resolve(m.result) }
}
const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
const P = (m, p) => send(m, p, sessionId)
const evaluate = async (e) => {
  const r = await P('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true })
  if (r.exceptionDetails) return { __error: String(r.exceptionDetails.exception?.description || r.exceptionDetails.text).slice(0, 400) }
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
  while (Date.now() - t0 < timeout) { if (await evaluate(`!!document.querySelector(${JSON.stringify(sel)})`)) return true; await sleep(200) }
  return false
}
await waitFor('.pp-task')
await sleep(800)

// 1) 选任务（按 id 文本找按钮，找不到就按顺序点）
const picked = await evaluate(`(() => {
  const btns = [...document.querySelectorAll('.pp-task')];
  const hit = btns.find(b => (b.querySelector('.pp-task-id')?.textContent || '').trim() === ${JSON.stringify(taskId)});
  if (!hit) return { ok: false, ids: btns.map(b => b.querySelector('.pp-task-id')?.textContent?.trim()) };
  hit.click(); return { ok: true, name: hit.querySelector('.pp-task-name')?.textContent?.trim() || '' };
})()`)
if (!picked?.ok) {
  // 任务不在当前关卡：先按 id 前缀切关卡（1.x → L1）
  const lvNo = Number(String(taskId).split('.')[0]) - 1
  await evaluate(`document.querySelectorAll('.pp-level-chip')[${lvNo}]?.click()`)
  await sleep(800)
  const again = await evaluate(`(() => {
    const hit = [...document.querySelectorAll('.pp-task')].find(b => (b.querySelector('.pp-task-id')?.textContent || '').trim() === ${JSON.stringify(taskId)});
    if (hit) { hit.click(); return true } return false;
  })()`)
  if (!again) { console.log(JSON.stringify({ error: '找不到任务', taskId, picked })); proc.kill(); process.exit(1) }
}
await sleep(900)

// 2) 切阶段
const stageLabel = await evaluate(`(() => {
  const b = document.querySelectorAll('.pp-stage-tab')[${stageIdx}];
  if (!b) return ''; b.click(); return b.innerText.replace(/\\n/g, ' ').trim();
})()`)
await sleep(700)

const closeGuides = async () => {
  for (let i = 0; i < 6; i++) {
    const n = await evaluate(`(() => {
      const btn = [...document.querySelectorAll('button')].find(b => /知道了|开始吧|下一步|关闭|明白了/.test(b.textContent) && b.offsetParent);
      if (btn) { btn.click(); return 1 } return 0;
    })()`)
    if (!n) break
    await sleep(250)
  }
}
await closeGuides()

// 3) 逐题作答并提交（两步：先作答等 Vue 更新，再点提交）
const submitState = []
const count = await evaluate('document.querySelectorAll(".holo-q").length')
const answerOne = (i) => `(() => {
  const q = document.querySelectorAll('.holo-q')[${i}]; if (!q) return { ok: false, why: 'no-q' };
  if (q.querySelector('.sr-score')) return { ok: true, skip: 'already-graded' };
  let acted = 'none';
  const opt = q.querySelector('.qt-option:not(:disabled)');
  if (opt) { opt.click(); acted = 'option' }
  if (acted === 'none') {
    const lefts = q.querySelectorAll('.qt-lm-col')[0];
    const rights = q.querySelectorAll('.qt-lm-col')[1];
    const l = lefts && lefts.querySelector('.qt-lm-item:not(:disabled)');
    const r = rights && rights.querySelector('.qt-lm-item:not(:disabled)');
    if (l && r) { l.click(); r.click(); acted = 'line' }
  }
  if (acted === 'none') {
    const inputs = [...q.querySelectorAll('input.qt-input, textarea')].filter(e => !e.disabled);
    if (inputs.length) {
      for (const inp of inputs) {
        const proto = inp.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
        Object.getOwnPropertyDescriptor(proto, 'value').set.call(inp, '测试作答内容用于验证判分与提交链路');
        inp.dispatchEvent(new Event('input', { bubbles: true }));
      }
      acted = 'text'
    }
  }
  return { ok: true, acted };
})()`
const clickSubmit = (i) => `(() => {
  const q = document.querySelectorAll('.holo-q')[${i}]; if (!q) return { submitted: false, why: 'no-q' };
  const btn = [...q.querySelectorAll('button')].find(b => /提交本题|换个情境/.test(b.textContent));
  if (!btn) return { submitted: false, why: 'no-submit-btn' };
  if (btn.disabled) return { submitted: false, why: 'disabled' };
  btn.click(); return { submitted: true, text: btn.textContent.trim() };
})()`

for (let i = 0; i < count; i++) {
  const a = await evaluate(answerOne(i))
  await sleep(260)
  const b = await evaluate(clickSubmit(i))
  submitState.push({ ...a, ...b })
  await sleep(650)
}

// 4) 轮询完成弹窗（它可能开了又被"阶段重置"关掉，所以要抓出现时刻）
let firstSeen = -1
for (let i = 0; i < 24; i++) {
  const ok = await evaluate('!!document.querySelector(".pp-done-card")')
  if (ok) { firstSeen = i * 150; break }
  await sleep(150)
}
const arenaStatus = await evaluate('document.querySelector(".holo-arena-status")?.innerText?.trim() || ""')
// FxNumber 是 rAF 数字滚动，弹窗刚出现时读到的是中间值（曾误读成 71），
// 必须等它落定再取分，否则会把动画帧当成分数。
await sleep(1600)
const dialog = await evaluate(`(() => {
  const card = document.querySelector('.pp-done-card');
  if (!card) return { shown: false };
  const num = card.querySelector('.pp-done-num')?.innerText?.trim();
  const unit = card.querySelector('.pp-done-unit')?.innerText?.trim();
  const facts = [...card.querySelectorAll('.pp-done-facts div')].map(d => ({ v: d.querySelector('b')?.innerText?.trim(), k: d.querySelector('span')?.innerText?.trim() }));
  const title = card.querySelector('.pp-guide-title')?.innerText?.trim();
  const primary = card.querySelector('.pp-done-primary');
  const links = [...card.querySelectorAll('.pp-done-links button')].map(b => b.innerText.trim());
  return { shown: true, title, score: num, unit, facts, sub: card.querySelector('.pp-done-sub')?.innerText?.trim(),
    primary: primary ? { text: primary.innerText.trim(), disabled: primary.disabled } : null, links,
    stageScoreAttr: document.querySelector('.holo-stages')?.innerText?.replace(/\\n/g, ' ') };
})()`)

// 5) 可选：点「重试本关」，验证错题被换成变式题（不是原地重答）
let retry = null
if (arg('retry', '')) {
  const clicked = await evaluate(`(() => {
    const btn = [...document.querySelectorAll('.pp-done-links button')].find(b => /重试本关/.test(b.textContent));
    if (!btn) return { ok: false, links: [...document.querySelectorAll('.pp-done-links button')].map(b => b.innerText.trim()) };
    btn.click(); return { ok: true };
  })()`)
  await sleep(2500)
  retry = await evaluate(`(() => {
    const ids = [...document.querySelectorAll('.holo-q')].map(q => q.id.replace('q-', ''));
    const note = document.querySelector('.pp-retry-note')?.innerText?.trim() || '';
    const locks = [...document.querySelectorAll('.sr-redo-lock')].map(e => e.innerText.trim().slice(0, 30));
    const graded = document.querySelectorAll('.sr-score').length;
    return { ids, note, locks, graded, arenaStatus: document.querySelector('.holo-arena-status')?.innerText?.trim() || '',
      stageTab: [...document.querySelectorAll('.pp-stage-tab')].find(b => b.classList.contains('active'))?.innerText.replace(/\\n/g, ' ').trim() };
  })()`)
  retry.clicked = clicked
}

console.log(JSON.stringify({ taskId, stageIdx, stageLabel, count, arenaStatus, firstSeen, submitState, dialog, retry }, null, 2))
proc.kill()
