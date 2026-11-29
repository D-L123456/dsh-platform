// 变式题「备选 + 答错换题」UI 探针
// 用法: node tools/variant_retry_probe.mjs <teacherToken> <teacherUid> [courseId] [taskId] [--origin] [--out-dir]
// 断言两件事：
//   1) 老师端：备选不占题序（任务题数/题序/独立行都不含变式），原题下有「备选 N」折叠区
//   2) 学生端：答错后原地重交被锁，点「换个情境重做」后题目被换成变式题（有提示条、题干不同）
// 测试学生由脚本自己建（挂在 classId），跑完打印学号，清理走 SQL（不在这里删，避免误删真实数据）
import { spawn } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const argv = process.argv.slice(2)
const token = argv[0]
const uid = argv[1] || ''
const courseId = argv[2] && !argv[2].startsWith('--') ? argv[2] : 'c-xjp59n'
const taskId = argv[3] && !argv[3].startsWith('--') ? argv[3] : '1.1'
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const classId = arg('class', '51')
const ORIGIN = arg('origin', 'http://localhost:5174')
const API = arg('api', 'http://127.0.0.1:8000/api/v1')
const outDir = arg('out-dir', 'D:/DSH/.shots/variant')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9900 + Math.floor(Math.random() * 90)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

mkdirSync(outDir, { recursive: true })
const report = { steps: [], errors: [] }
const log = (name, ok, detail) => {
  report.steps.push({ name, ok, detail })
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail !== undefined ? '  ' + JSON.stringify(detail) : ''}`)
}

// ---------- 先用 HTTP 建测试学生（省去在 UI 里点导入） ----------
const api = async (path, opts = {}) => {
  const r = await fetch(API + path, {
    method: opts.method || 'GET',
    headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + (opts.token || token) },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  })
  const text = await r.text()
  try { return { status: r.status, data: JSON.parse(text) } } catch { return { status: r.status, data: text } }
}

const sno = 'V' + Date.now().toString().slice(-6)
const imp = await api(`/classes/${classId}/roster/import`, {
  method: 'POST',
  body: { rows: [{ student_no: sno, name: '变式UI探针' }], reset_passwords: false },
})
const acc = (imp.data?.accounts || [])[0] || {}
console.log(`测试学生 ${sno} pwd=${acc.password} status=${acc.status}`)
if (!acc.password) { console.log('建号失败', JSON.stringify(imp.data).slice(0, 300)); process.exit(1) }

const slogin = await api('/auth/login', { method: 'POST', body: { username: sno, password: acc.password } })
const stuToken = slogin.data?.token
const stuId = slogin.data?.user_id
if (!stuToken) { console.log('学生登录失败', JSON.stringify(slogin.data)); process.exit(1) }

// ---------- Chrome ----------
const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-variant-' + PORT,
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
    report.errors.push(String(m.params.exceptionDetails?.text || '').slice(0, 200))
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
async function shot(name) {
  const { data } = await P('Page.captureScreenshot', { format: 'png' })
  writeFileSync(join(outDir, name + '.png'), Buffer.from(data, 'base64'))
}
async function waitFor(expr, ms = 20000) {
  const end = Date.now() + ms
  while (Date.now() < end) { if (await evaluate(expr)) return true; await sleep(250) }
  return false
}
async function setSession(tok, id, role) {
  await P('Page.navigate', { url: ORIGIN + '/' })
  await waitFor(`location.origin === ${JSON.stringify(ORIGIN)}`)
  await evaluate(`localStorage.clear();
    localStorage.setItem('token',${JSON.stringify(tok)});
    localStorage.setItem('user_id',${JSON.stringify(String(id))});
    localStorage.setItem('user_role',${JSON.stringify(role)});
    localStorage.setItem('dsh_course_id',${JSON.stringify(courseId)});
    for(const k of ['teacher','studio','classes','class-detail','capability','courses','play','5c','leaderboard']){
      localStorage.setItem('dsh_guide_v2_teacher_'+k,'done');
      localStorage.setItem('dsh_guide_v2_student_'+k,'done')}`)
}
const CLICK = (sel, text) => `(() => {
  const el = [...document.querySelectorAll(${JSON.stringify(sel)})].find(e => (e.textContent||'').includes(${JSON.stringify(text)}));
  if (!el) return false; el.click(); return true })()`

await P('Page.enable'); await P('Runtime.enable')

// ================= 1) 老师端：备选不占题序 =================
await setSession(token, uid, 'teacher')
await P('Page.navigate', { url: `${ORIGIN}/studio/${courseId}/levels` })
const loaded = await waitFor(`document.querySelectorAll('.lv-task').length > 0`, 30000)
log('关卡编辑器加载出任务列表', loaded)

await evaluate(CLICK('.lv-task', taskId))
await waitFor(`document.querySelectorAll('.lv-q').length > 0`)
await sleep(600)

const editor = await evaluate(`(() => {
  const task = [...document.querySelectorAll('.lv-task')].find(e => (e.textContent||'').includes(${JSON.stringify(taskId)}));
  return {
    taskCount: (task?.querySelector('.lv-task-count')?.textContent || '').trim(),
    rows: document.querySelectorAll('.lv-q').length,
    variantBadges: document.querySelectorAll('.lv-q-variant').length,
    altBlocks: document.querySelectorAll('.lv-alts').length,
    altText: (document.querySelector('.lv-alts-tag')?.textContent || '').trim(),
    altTip: (document.querySelector('.lv-alts-tip')?.textContent || '').trim().slice(0, 40),
    firstStem: (document.querySelector('.lv-q .qt-stem')?.textContent || '').trim().slice(0, 30),
    tabSum: [...document.querySelectorAll('.lv-tab-n')].reduce((n, e) => n + (parseInt(e.textContent, 10) || 0), 0),
    firstTab: parseInt(document.querySelector('.lv-tab-n')?.textContent || '0', 10) || 0,
  } })()`)
console.log('  editor:', JSON.stringify(editor))
log(
  '任务卡题数 = 各阶段题数之和',
  editor.taskCount === `${editor.tabSum} 题`,
  `${editor.taskCount} vs 页签合计 ${editor.tabSum}`
)
log('当前阶段行数 = 首个阶段页签数字（备选不占行）', editor.rows === editor.firstTab, `${editor.rows} vs ${editor.firstTab}`)
log('变式题不再占独立行', editor.variantBadges === 0, `独立「变式」徽标 ${editor.variantBadges} 个`)
log('原题下出现备选区', editor.altBlocks > 0 && /备选\s*\d/.test(editor.altText), editor.altText)
log('备选区有换题说明', editor.altTip.includes('做错') || editor.altTip.includes('换成'), editor.altTip)

const expanded = await evaluate(CLICK('.lv-alts-toggle', '查看'))
await sleep(400)
const altRow = await evaluate(`(() => ({
  alts: document.querySelectorAll('.lv-alt').length,
  stem: (document.querySelector('.lv-alt-stem')?.textContent || '').trim().slice(0, 40),
}))()`)
log('展开能看到备选题干', !!expanded && altRow.alts > 0, altRow.stem)
await shot('01-老师端-备选折叠')

// ================= 2) 学生端：答错 → 换题 =================
await setSession(stuToken, stuId, 'student')
await P('Page.navigate', { url: `${ORIGIN}/play/${courseId}?task=${taskId}` })
// 闯关页首屏是"选一个任务开始"的推荐页，不是直接铺题目：深链 ?task= 在
// 缓存命中/闸门未过时不保证自动选中，所以显式点一次"开始这一关"。
await waitFor(`!!document.querySelector('.pp-body')`, 45000)
await sleep(600)
const started = await evaluate(CLICK('button', '开始这一关'))
if (started) await sleep(800)
const playReady = await waitFor(`document.querySelectorAll('.holo-q').length > 0`, 60000)
log('闯关页加载出题目', playReady, started ? '经「开始这一关」进入' : '已在作答态')
await sleep(900)
// 每关首次进入会弹「关卡指引」：遮罩盖住整页，选项点不上（不是 z-index 问题，
// 是遮罩拦住了真实鼠标；程序化 click 虽能穿透，但为贴近真人行为还是先关掉）。
// 弹窗可能在「开始这一关」之后才弹，所以要在这里再关一次。
async function closeGuides() {
  for (let i = 0; i < 3; i++) {
    const hit = await evaluate(`(() => {
      const el = [...document.querySelectorAll('.pp-guide-go')].find(e => (e.textContent||'').includes('开始挑战'));
      if (!el) return false; el.click(); return true })()`)
    if (!hit) break
    await sleep(600)
  }
  return (await evaluate(`document.querySelectorAll('.pp-guide-mask').length`)) === 0
}
const guideClosed = await closeGuides()
log('关卡指引已关闭（无遮罩）', guideClosed)

const before = await evaluate(`(() => ({
  qs: document.querySelectorAll('.holo-q').length,
  notes: document.querySelectorAll('.pp-retry-note').length,
  stem: (document.querySelector('.holo-q .qt-stem')?.textContent || '').trim().slice(0, 40),
}))()`)
log('首次进入是原题（无变式提示条）', before.notes === 0, `题量 ${before.qs}`)
await shot('02-学生-原题')

// 点第 2 个选项（原题答案是 A，选 B → 错），再提交
await evaluate(`(() => {
  const box = document.querySelector('.holo-q');
  const opts = box.querySelectorAll('.qt-option');
  if (opts[1]) opts[1].click();
  return opts.length;
})()`)
await sleep(300)
const submitted = await evaluate(CLICK('.holo-q .qt-btn', '提交本题'))
log('点到了提交本题', !!submitted)
// 判分结果可能先出 .qt-verdict；答错带备选时还会出 .sr-redo-lock
await waitFor(`document.querySelector('.holo-q .qt-verdict') || document.querySelector('.sr-redo-lock')`, 20000)
await sleep(900)
const afterWrong = await evaluate(`(() => ({
  lock: (document.querySelector('.sr-redo-lock')?.textContent || '').trim().slice(0, 30),
  redoBtn: [...document.querySelectorAll('.holo-q .qt-btn-ghost')].length,
  practice: (document.querySelector('.pp-practice')?.textContent || '').trim().slice(0, 40),
  submitDisabled: !!document.querySelector('.holo-q .qt-btn')?.disabled,
}))()`)
console.log('  afterWrong:', JSON.stringify(afterWrong))
log('答错后提示「已记错」', !!afterWrong.lock && afterWrong.lock.includes('记错'), afterWrong.lock)
log('答错后不能再原地重交', afterWrong.submitDisabled === true)
log('出现「换个情境重做」入口', afterWrong.practice.includes('重做'), afterWrong.practice)
await shot('03-学生-答错锁定')

// 点「换个情境重做」
const retried = await evaluate(CLICK('.pp-practice-go', '换个情境重做'))
await waitFor(`document.querySelectorAll('.pp-retry-note').length > 0`, 25000)
await sleep(800)
// 重试后不该再弹关卡指引（否则遮罩盖住刚换好的题）
const guideAgain = await evaluate(`(() => {
  const m = document.querySelector('.pp-guide-mask')
  return {
    n: document.querySelectorAll('.pp-guide-mask').length,
    title: (m?.parentElement?.querySelector('.pp-guide-title')?.textContent || '').trim().slice(0, 20),
  } })()`)
log('重试后没有重复弹关卡指引', guideAgain.n === 0, `遮罩 ${guideAgain.n} 个 ${guideAgain.title}`)
const afterRetry = await evaluate(`(() => ({
  notes: document.querySelectorAll('.pp-retry-note').length,
  noteText: (document.querySelector('.pp-retry-txt')?.textContent || '').trim().slice(0, 40),
  tag: (document.querySelector('.pp-retry-tag')?.textContent || '').trim(),
  qs: document.querySelectorAll('.holo-q').length,
  stem: (document.querySelector('.holo-q .qt-stem')?.textContent || '').trim().slice(0, 40),
  retryOf: document.querySelector('.holo-q')?.id || '',
}))()`)
console.log('  afterRetry:', JSON.stringify(afterRetry))
log('点击后重新拉清单', !!retried)
log('出现「变式题」提示条', afterRetry.notes > 0 && afterRetry.tag.includes('变式'), afterRetry.noteText)
log('题干已换成另一道题', afterRetry.stem !== before.stem && afterRetry.stem.length > 0, `${before.stem} → ${afterRetry.stem}`)
log('题量不变（换题不是加题）', afterRetry.qs === before.qs, `${before.qs} → ${afterRetry.qs}`)
await shot('04-学生-换上变式题')

// ================= 3) 答对变式 → 原题恢复且标「已通过」 =================
// 前端点选项需要知道哪个是正确的，这里直接用 manifest 里的 answer 提交（只验渲染）
const mf = await api(`/courses/${courseId}/manifest`, { token: stuToken })
const retryItem = ((mf.data?.stages || {})[taskId] || [])
  .find((x) => x.stage === 0)?.items?.find((it) => it.retry_of)
if (retryItem) {
  const ans = (retryItem.payload || {}).answer
  await api(`/submit/${courseId}/${taskId}/stage/0`, {
    method: 'POST', token: stuToken, body: { answers: { [retryItem.id]: ans } },
  })
  await P('Page.navigate', { url: `${ORIGIN}/play/${courseId}?task=${taskId}` })
  await waitFor(`document.querySelectorAll('.holo-q').length > 0`, 45000)
  await sleep(900)
  await closeGuides()
  const passed = await evaluate(`(() => ({
    notes: document.querySelectorAll('.pp-passed-note').length,
    tag: (document.querySelector('.pp-passed-tag')?.textContent || '').trim(),
    text: (document.querySelector('.pp-passed-txt')?.textContent || '').trim().slice(0, 30),
    retries: document.querySelectorAll('.pp-retry-note').length,
    firstId: document.querySelector('.holo-q')?.id || '',
  }))()`)
  console.log('  passed:', JSON.stringify(passed))
  log('答对变式后原题恢复下发', passed.retries === 0, passed.firstId)
  log('原题标成「已通过」', passed.notes > 0 && passed.tag.includes('已通过'), passed.text)
  await shot('05-学生-变式答对后原题已通过')
} else {
  log('取到上一轮的变式题（用于验证答对后的回归）', false, 'manifest 里没有 retry_of')
}

writeFileSync(join(outDir, 'report.json'), JSON.stringify({ sno, steps: report.steps, errors: report.errors }, null, 2))
console.log(`\n测试学号：${sno}（userId=${acc.user_id}），截图见 ${outDir}`)
console.log(`异常 ${report.errors.length} 条`)
const failed = report.steps.filter((s) => !s.ok).length
console.log(`结果：${report.steps.length - failed} 通过 / ${failed} 失败`)

ws.close(); proc.kill()
process.exit(failed ? 1 : 0)
