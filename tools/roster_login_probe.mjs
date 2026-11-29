// 名单导入 + 学生登录直达的端到端探针
// 用法: node tools/roster_login_probe.mjs <teacherToken> <teacherUid> [classId] [--out-dir D:/DSH/.shots/roster]
// 做的事：
//   1) 老师端：班级详情 → 导入名单 → 粘贴两行 → 解析 → 生成账号，断言预览与初始密码
//   2) 学生端：门户页断言"没有注册入口"，用刚生成的学号+密码登录，断言落到该班课程
// 清理不在这里做：脚本最后打印测试学号，用 SQL 删掉即可（避免误删真实数据）
import { spawn } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const argv = process.argv.slice(2)
const token = argv[0]
const uid = argv[1] || ''
const classId = argv[2] && !argv[2].startsWith('--') ? argv[2] : '55'
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d }
const outDir = arg('out-dir', 'D:/DSH/.shots/roster')
const CHROME = arg('chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
const PORT = 9800 + Math.floor(Math.random() * 150)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const ORIGIN = arg('origin', 'http://localhost:5174')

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
  '--user-data-dir=' + (process.env.TEMP || '/tmp') + '/dsh-roster-' + PORT,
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
async function setSession(tok, id) {
  await P('Page.navigate', { url: ORIGIN + '/' })
  await waitFor(`location.origin === ${JSON.stringify(ORIGIN)}`)
  await evaluate(`localStorage.setItem('token',${JSON.stringify(tok)});localStorage.setItem('user_id',${JSON.stringify(String(id))});`)
  await evaluate(`for(const k of ['teacher','studio','classes','class-detail','capability','courses']){localStorage.setItem('dsh_guide_v2_teacher_'+k,'done');localStorage.setItem('dsh_guide_v2_student_'+k,'done')}`)
}
const CLICK_BY_TEXT = (sel, text) => `(() => {
  const el = [...document.querySelectorAll(${JSON.stringify(sel)})].find(e => (e.textContent||'').includes(${JSON.stringify(text)}));
  if (!el) return false; el.click(); return true })()`

await P('Page.enable'); await P('Runtime.enable')

// ---------------- 1) 老师端：导入名单 ----------------
await setSession(token, uid)
await P('Page.navigate', { url: `${ORIGIN}/classes/${classId}?tab=members` })
await waitFor(`document.body.innerText.includes('班级成员')`)
const opened = await evaluate(CLICK_BY_TEXT('button', '导入名单'))
log('成员页有「导入名单」入口', !!opened)
await sleep(600)
const panelOn = await evaluate(`document.body.innerText.includes('导入班级名单')`)
log('导入面板打开', panelOn)

const no1 = '2024888', no2 = '2024889'
await evaluate(`(() => {
  const ta = document.querySelector('.ri-text');
  const s = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,'value').set;
  s.call(ta, ${JSON.stringify(`${no1},探针甲\n${no2} 探针乙\nbad!,坏行`)});
  ta.dispatchEvent(new Event('input', { bubbles: true }));
  return ta.value.length })()`)
await evaluate(CLICK_BY_TEXT('.ri-btn', '解析名单'))
await waitFor(`document.querySelectorAll('.ri-table tbody tr').length >= 2`)
const preview = await evaluate(`({
  rows: document.querySelectorAll('.ri-table tbody tr').length,
  issues: document.body.innerText.includes('未导入'),
  text: document.querySelector('.ri-table')?.innerText || ''
})`)
log('解析预览只保留 2 个合法学号', preview.rows === 2, preview.rows)
log('非法行给出提示', !!preview.issues)
await shot('01-老师-预览')

await evaluate(CLICK_BY_TEXT('.ri-btn', '生成'))
await waitFor(`document.body.innerText.includes('初始密码只显示这一次')`, 60000)
const done = await evaluate(`({
  text: document.querySelector('.ri-table')?.innerText || '',
  pwds: [...document.querySelectorAll('.ri-table tbody tr')].map(tr => tr.children[3]?.innerText || '')
})`)
const pwd1 = (done.pwds[0] || '').trim()
log('生成结果出现初始密码', /^[a-z2-9]{8}$/.test(pwd1), { pwd1, rows: done.pwds.length })
await shot('02-老师-账号密码')

// ---------------- 2) 学生端：无注册 + 登录直达 ----------------
await evaluate('localStorage.clear()')
await P('Page.navigate', { url: ORIGIN + '/' })
await waitFor(`document.body.innerText.includes('学生登录')`)
const portal = await evaluate(`({
  hasRegister: document.body.innerText.includes('去注册') || document.body.innerText.includes('注册账号'),
  hint: (document.querySelector('.pt-card-foot')?.innerText || '').slice(0, 60),
  placeholders: [...document.querySelectorAll('.login-input')].map(i => i.placeholder)
})`)
log('学生登录页没有注册入口', portal.hasRegister === false)
log('账号输入框提示学号', (portal.placeholders[0] || '').includes('学号'), portal.placeholders)
await shot('03-学生-登录页')

await evaluate(`(() => {
  const inputs = document.querySelectorAll('.login-input');
  const set = (el, v) => { const s = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;
    s.call(el, v); el.dispatchEvent(new Event('input', { bubbles: true })); };
  set(inputs[0], ${JSON.stringify(no1)}); set(inputs[1], ${JSON.stringify(pwd1)});
  return true })()`)
await evaluate(CLICK_BY_TEXT('.login-btn', '登'))
const landed = await waitFor(`location.pathname.startsWith('/capability/')`, 25000)
const where = await evaluate(`({ path: location.pathname, text: document.body.innerText.slice(0, 80) })`)
log('学生登录后直达本班课程', landed && where.path.includes('c-xjp59n'), where.path)
await sleep(1500)
await shot('04-学生-直达课程')

report.cleanup = { student_nos: [no1, no2], class_id: classId }
writeFileSync(join(outDir, 'report.json'), JSON.stringify(report, null, 2))
console.log('\n清理 SQL:')
console.log(`  DELETE FROM users WHERE username IN ('${no1}','${no2}');`)
console.log('报告与截图目录:', outDir)
proc.kill()
process.exit(report.steps.every((s) => s.ok) ? 0 : 1)
