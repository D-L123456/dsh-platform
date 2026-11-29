// 单人补录 + 学生自助改密 端到端探针
// 用法: node tools/account_add_probe.mjs <teacherToken> <teacherUid> [classId] [--origin http://localhost:5174]
// 做的事：
//   1) 老师端：班级详情 → 成员 → 单独添加（学号+姓名）→ 直接拿到初始密码
//   2) 学生端：用该学号登录 → 能力页右下角账号浮标 → 修改密码 → 成功提示
// 清理不在这里做：脚本最后打印学号，用 SQL 删掉即可（避免误删真实数据）
import { spawn } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const argv = process.argv.slice(2)
const token = argv[0]
const uid = argv[1] || ''
const classId = argv[2] && !argv[2].startsWith('--') ? argv[2] : '55'
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const outDir = arg('out-dir', 'D:/DSH/.shots/account')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const ORIGIN = arg('origin', 'http://localhost:5174')
const API = arg('api', 'http://127.0.0.1:8000/api/v1')
const COURSE = arg('course', 'c-xjp59n')
const PORT = 9950 + Math.floor(Math.random() * 40)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

mkdirSync(outDir, { recursive: true })
const report = { steps: [], errors: [] }
const log = (name, ok, detail) => {
  report.steps.push({ name, ok, detail })
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail !== undefined ? '  ' + JSON.stringify(detail) : ''}`)
}

const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  '--no-default-browser-check', '--disable-extensions', '--mute-audio',
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-account-' + PORT,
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
async function waitFor(expr, ms = 15000) {
  const end = Date.now() + ms
  while (Date.now() < end) { if (await evaluate(expr)) return true; await sleep(200) }
  return false
}
const CLICK_BY_TEXT = (sel, text) => `(() => {
  const el = [...document.querySelectorAll(${JSON.stringify(sel)})].find(e => (e.textContent||'').includes(${JSON.stringify(text)}));
  if (!el) return false; el.click(); return true })()`
/** 给受控 input 赋值：直接改 .value 不会触发 Vue 的 v-model */
const SET_INPUT = (sel, idx, val) => `(() => {
  const el = document.querySelectorAll(${JSON.stringify(sel)})[${idx}];
  if (!el) return false;
  const s = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
  s.call(el, ${JSON.stringify(val)});
  el.dispatchEvent(new Event('input', { bubbles: true }));
  return true })()`

await P('Page.enable'); await P('Runtime.enable')

const stamp = String(Date.now()).slice(-5)
const sno = 'T' + stamp          // 探针学号：T + 5 位时间戳，跑完必须删
const sname = '补录探针'
const NEW_PWD = 'probe1234'

// ---------------- 1) 老师端：单独添加一个学生 ----------------
await P('Page.navigate', { url: ORIGIN + '/' })
await waitFor(`location.origin === ${JSON.stringify(ORIGIN)}`)
await evaluate(`localStorage.setItem('token',${JSON.stringify(token)});localStorage.setItem('user_id',${JSON.stringify(String(uid))});`)
await evaluate(`for(const k of ['teacher','studio','classes','class-detail','capability','courses']){localStorage.setItem('dsh_guide_v2_teacher_'+k,'done');localStorage.setItem('dsh_guide_v2_student_'+k,'done')}`)

await P('Page.navigate', { url: `${ORIGIN}/classes/${classId}?tab=members` })
await waitFor(`document.body.innerText.includes('班级成员')`)
const bar = await evaluate(`({
  on: !!document.querySelector('.cd-add-one'),
  placeholderS: [...document.querySelectorAll('.cd-add-input')].map(i => i.placeholder),
  hasBtn: [...document.querySelectorAll('.cd-add-one button')].some(b => (b.textContent||'').includes('添加学生'))
})`)
log('成员页有「单独添加」一行', bar.on === true, bar.placeholderS)
log('补录行有「添加学生」按钮', bar.hasBtn === true)

await evaluate(SET_INPUT('.cd-add-input', 0, sno))
await evaluate(SET_INPUT('.cd-add-input', 1, sname))
await evaluate(CLICK_BY_TEXT('.cd-add-one button', '添加学生'))
await waitFor(`!!document.querySelector('.cd-add-msg')`, 30000)
const added = await evaluate(`({
  msg: document.querySelector('.cd-add-msg')?.innerText || '',
  bad: !!document.querySelector('.cd-add-msg.bad'),
  pwd: (document.querySelector('.cd-add-msg b')?.innerText || '').trim(),
  inTable: document.body.innerText.includes(${JSON.stringify(sname)})
})`)
log('补录成功并显示初始密码', !added.bad && /^[a-z2-9]{8}$/.test(added.pwd), { pwd: added.pwd, msg: added.msg.slice(0, 60) })
log('新学生出现在成员表里', added.inTable === true)
await shot('01-老师-单人补录')

// 重复添加同一个学号 → 应提示"已经在本班"
await evaluate(SET_INPUT('.cd-add-input', 0, sno))
await evaluate(SET_INPUT('.cd-add-input', 1, sname))
await evaluate(CLICK_BY_TEXT('.cd-add-one button', '添加学生'))
await waitFor(`(document.querySelector('.cd-add-msg')?.innerText || '').includes('已经在本班')`, 20000)
const dup = await evaluate(`({
  msg: document.querySelector('.cd-add-msg')?.innerText || '',
  bad: !!document.querySelector('.cd-add-msg.bad')
})`)
log('重复补录提示已在本班', dup.bad === true && dup.msg.includes('已经在本班'), dup.msg.slice(0, 40))
await shot('02-老师-重复补录')

// ---------------- 2) 学生端：浮标 + 改密 ----------------
const lr = await (await fetch(`${API}/auth/login`, {
  method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ username: sno, password: added.pwd }),
})).json()
log('学生用初始密码能登录', lr.success === true)
if (!lr.success) { proc.kill(); process.exit(1) }

await evaluate('localStorage.clear()')
await evaluate(`localStorage.setItem('token',${JSON.stringify(lr.token)});localStorage.setItem('user_id','${lr.user_id}');localStorage.setItem('user_name',${JSON.stringify(sname)});localStorage.setItem('user_username',${JSON.stringify(sno)});localStorage.setItem('user_role','student');`)
// clear() 会连"导览已读"标记一起清掉，不清干净入场导读会盖住页面（曾把账号面板挡掉半屏）
await evaluate(`for(const k of ['teacher','studio','classes','class-detail','capability','courses','play','5c','leaderboard']){localStorage.setItem('dsh_guide_v2_teacher_'+k,'done');localStorage.setItem('dsh_guide_v2_student_'+k,'done')}`)
await P('Page.navigate', { url: `${ORIGIN}/capability/${COURSE}` })
await waitFor(`!!document.querySelector('.ac-fab')`, 20000)
const dock = await evaluate(`({
  on: !!document.querySelector('.ac-fab'),
  label: (document.querySelector('.ac-fab')?.innerText || '').trim()
})`)
log('能力页出现账号浮标', dock.on === true, dock.label)
await sleep(500)
await shot('03-学生-账号浮标')

await evaluate(`document.querySelector('.ac-fab').click()`)
await waitFor(`!!document.querySelector('.ac-card')`)
const modal = await evaluate(`({
  on: !!document.querySelector('.ac-card'),
  fields: document.querySelectorAll('.ac-line input').length,
  account: document.querySelector('.ac-card')?.innerText.includes(${JSON.stringify(sno)}) || false,
  hasLogout: (document.querySelector('.ac-link')?.textContent || '').includes('退出登录')
})`)
log('点开账号面板有 3 个密码输入框', modal.fields === 3, modal.fields)
log('面板显示学号与退出登录', modal.account === true && modal.hasLogout === true)
await sleep(500)
await shot('04-学生-账号面板')

// 旧密码填错 → 应报错而不是静默成功
await evaluate(SET_INPUT('.ac-line input', 0, 'wrongpwd'))
await evaluate(SET_INPUT('.ac-line input', 1, NEW_PWD))
await evaluate(SET_INPUT('.ac-line input', 2, NEW_PWD))
await evaluate(CLICK_BY_TEXT('.ac-btn', '保存新密码'))
await waitFor(`(document.querySelector('.ac-msg')?.innerText || '').includes('当前密码不正确')`, 20000)
const wrong = await evaluate(`(document.querySelector('.ac-msg')?.innerText || '')`)
log('旧密码错误时给出提示', wrong.includes('当前密码不正确'), wrong.slice(0, 40))

// 正确密码 → 改密成功
const tokenBefore = await evaluate(`localStorage.getItem('token')`)
await evaluate(SET_INPUT('.ac-line input', 0, added.pwd))
await evaluate(SET_INPUT('.ac-line input', 1, NEW_PWD))
await evaluate(SET_INPUT('.ac-line input', 2, NEW_PWD))
await evaluate(CLICK_BY_TEXT('.ac-btn', '保存新密码'))
await waitFor(`(document.querySelector('.ac-msg')?.innerText || '').includes('密码已更新')`, 30000)
const okMsg = await evaluate(`({
  msg: document.querySelector('.ac-msg')?.innerText || '',
  ok: !!document.querySelector('.ac-msg.ok'),
  token: localStorage.getItem('token')
})`)
log('改密成功并提示其他设备失效', okMsg.ok === true && okMsg.msg.includes('其他设备'), okMsg.msg.slice(0, 40))
log('本地 token 已换成新签发的', !!okMsg.token && okMsg.token !== tokenBefore)
await sleep(400)
await shot('05-学生-改密成功')

// 新密码能登录，旧密码不能
const newLogin = await (await fetch(`${API}/auth/login`, {
  method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ username: sno, password: NEW_PWD }),
})).json()
const oldLogin = await (await fetch(`${API}/auth/login`, {
  method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ username: sno, password: added.pwd }),
})).json()
log('新密码可登录 / 旧密码失效', newLogin.success === true && oldLogin.success === false)

// 改密后新 token 仍然有效（页面没被踢出去）
const meOk = await evaluate(`fetch('/api/v1/auth/me',{headers:{Authorization:'Bearer '+localStorage.getItem('token')}}).then(r=>r.ok)`)
log('改密后当前设备仍在线', meOk === true)

report.cleanup = { student_no: sno, note: '跑完用 SQL 删掉这个探针学号' }
writeFileSync(join(outDir, 'report.json'), JSON.stringify(report, null, 2))
const failed = report.steps.filter((s) => !s.ok)
console.log(`\n${failed.length ? 'FAILED' : 'ALL PASS'}  ${report.steps.length - failed.length}/${report.steps.length}`)
console.log('清理学号:', sno)
if (report.errors.length) console.log('页面异常:', report.errors.slice(0, 3))
proc.kill()
process.exit(failed.length ? 1 : 0)
