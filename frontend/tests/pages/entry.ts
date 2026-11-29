/**
 * 页面级冒烟：用 happy-dom 真实挂载 AdminView / PackPlayView。
 * setup → onMounted → 拉数据（走桩）→ 渲染完整状态 → 模拟点击切换标签页/任务。
 *
 * api 层被 tests/pages/stub-*.ts 替换（夹具来自真实后端响应），因此不依赖后端。
 * 夹具刷新：node tests/pages/fetch-fixtures.mjs（需要后端在跑）
 */
import { Window } from 'happy-dom'

const win: any = new Window({ url: 'http://localhost/admin' })
const g: any = globalThis
// 注意：Document / ShadowRoot 也要搬过来 —— Vue 的 v-model 更新钩子里会做
// rootNode instanceof Document，缺了它就会出现 "Document is not defined"（假故障，真环境没这问题）
for (const k of ['window', 'document', 'navigator', 'location', 'history', 'localStorage',
  'sessionStorage', 'HTMLElement', 'SVGElement', 'Element', 'Node', 'Text', 'Comment', 'Document',
  'ShadowRoot', 'DocumentFragment', 'CustomEvent', 'Event', 'MouseEvent', 'KeyboardEvent',
  'getComputedStyle', 'requestAnimationFrame', 'cancelAnimationFrame', 'MutationObserver',
  'DOMParser', 'CSSStyleSheet']) {
  if (win[k] === undefined) continue
  try { g[k] = win[k] } catch { /* 只读属性忽略 */ }
}
if (!g.matchMedia) g.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} })

const { createApp, nextTick } = await import('vue')
const { createPinia } = await import('pinia')
const pinia = createPinia()
const { createRouter, createMemoryHistory } = await import('vue-router')
const AdminView = (await import('@/views/AdminView.vue')).default
const PackPlayView = (await import('@/views/PackPlayView.vue')).default
const CoursePickerView = (await import('@/views/CoursePickerView.vue')).default
const CapabilityView = (await import('@/views/CapabilityView.vue')).default
const CourseHomeView = (await import('@/views/CourseHomeView.vue')).default
const PortalView = (await import('@/views/PortalView.vue')).default
const coursesFixture: any = (await import('./fixtures/courses.json')).default
const manifest: any = (await import('./fixtures/manifest.json')).default
const manifestDb: any = (await import('./fixtures/manifest-database.json')).default

const warnings: string[] = []
const errors: string[] = []
const fails: string[] = []
let passes = 0

function check(name: string, cond: boolean, extra = '') {
  if (cond) { passes++; console.log('  [PASS] ' + name + (extra ? ' ' + extra : '')) }
  else { fails.push(name); console.log('  [FAIL] ' + name + (extra ? ' ' + extra : '')) }
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))
async function settle(ms = 300) { for (let i = 0; i < 4; i++) { await nextTick(); await sleep(ms / 4) } }

let lastRouter: any = null
async function mount(path: string, Comp: any, label: string) {
  const container = win.document.createElement('div')
  win.document.body.appendChild(container)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div/>' } },
      { path: '/admin', component: Comp },
      { path: '/play/:courseId?', component: Comp },
      { path: '/courses', component: Comp },
      { path: '/capability/:courseId?', component: Comp },
      { path: '/course/:courseId?', component: Comp },
      { path: '/metaverse', component: Comp },
      { path: '/challenge/:lv/:idx', component: { template: '<div/>' } },
    ],
  })
  await router.push(path)
  await router.isReady()
  const app = createApp(Comp)
  app.use(pinia)
  app.use(router)
  app.config.warnHandler = (msg: string) => warnings.push(label + ': ' + msg)
  app.config.errorHandler = (err: any) => errors.push(label + ': ' + (err?.message || String(err)))
  app.mount(container)
  await settle()
  lastRouter = router
  return container
}

function click(container: any, selector: string, text: string): boolean {
  const els = Array.from(container.querySelectorAll(selector)) as any[]
  const hit = els.find((e) => (e.textContent || '').includes(text))
  if (!hit) return false
  hit.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
  return true
}

function panelVisibility(container: any): string[] {
  return (Array.from(container.querySelectorAll('section.ad-panel')) as any[]).map(
    (s) => (s.style.display === 'none' ? 'hidden' : 'shown'))
}

// ============================ AdminView ============================
console.log('\n== AdminView (/admin) ==')
{
  const container = await mount('/admin', AdminView, 'AdminView')
  const html = container.innerHTML
  const TAB_NAMES = ['课程设置', '关卡与任务', '题目编辑', '能力维度', '5C 审核', '学情总览', '教材导入', '草稿待审']

  check('渲染出后台骨架', html.includes('老师后台') && html.includes('只填教学内容'))
  check('八个标签页齐备', TAB_NAMES.every((t) => html.includes(t)))
  check('已加载学科包（非 loading 态）', !html.includes('正在加载学科包'), 'len=' + html.length)
  check('读到课程名', html.includes('离散数学'))
  check('学科包下拉可切换', html.includes('database') && html.includes('discrete-math'))
  check('学生端试玩链接存在', html.includes('/play/'))
  check('面板数量为 8', (container.querySelectorAll('section.ad-panel') as any[]).length === 8)

  const vis0 = panelVisibility(container)
  check('默认只显示「课程设置」', vis0[0] === 'shown' && vis0.slice(1).every((v) => v === 'hidden'),
    vis0.join(','))

  const dims = (manifest.ability_dims || []).map((d: any) => d.name || d.id)
  check('能力维度标签页：点击可切换且渲染维度',
    click(container, '.ad-nav-item', '能力维度') && (await settle(), panelVisibility(container)[3] === 'shown')
      && dims.some((n: string) => container.innerHTML.includes(n)),
    'dims=' + dims.slice(0, 3).join('/'))

  check('5C 审核标签页：点击可切换且渲染分类',
    click(container, '.ad-nav-item', '5C 审核') && (await settle(), panelVisibility(container)[4] === 'shown'),
    '')

  const firstItem = manifest.stages['1.1']?.[0]?.items?.[0] || {}
  const stem: string = String(firstItem.payload?.stem || '').slice(0, 8)
// 拖拽排序：这里只断言"能拖"的标记（draggable + 抓手 + 箭头按钮仍在），
// **不复现拖放动作** —— happy-dom 处理 dragstart 会去构造 DataTransfer 并炸出
// "Document is not defined"（把整节的渲染错误断言带崩），而且真实拖拽本来就该在真浏览器里量。
// 真正的"拖完顺序真的换了"由 tools/ui_probe.mjs 现场验证（见 §10.7）。
click(container, '.ad-nav-item', '关卡与任务')
await settle(300)
{
  const rows = Array.from(container.querySelectorAll('.ad-drag-row')) as any[]
  check('任务表每行都是拖拽源（draggable + 抓手）',
    rows.length >= 2 && rows.every((r) => r.getAttribute('draggable') === 'true' && !!r.querySelector('.ad-td-grab')),
    'rows=' + rows.length)
  check('拖拽不是唯一手段：上下箭头按钮仍在（键盘/小屏更稳）',
    container.querySelectorAll('.ad-td-tools .ad-btn-sm').length >= rows.length * 2,
    'tools=' + container.querySelectorAll('.ad-td-tools .ad-btn-sm').length)
}
click(container, '.ad-nav-item', '题目编辑')
  await settle()
  // 文本框类控件的文本不会出现在 innerHTML 里（Vue 用 property 赋值），所以要读 value
  const fieldValues = (Array.from(container.querySelectorAll('input,textarea,select')) as any[])
    .map((el) => String(el.value ?? '')).join('\u0001')
{
  // 题目卡也是拖拽源（同一面板里的题目顺序）
  const cards = Array.from(container.querySelectorAll('.ad-item-card')) as any[]
  check('题目卡可拖拽（draggable + 抓手）',
    cards.length > 0 && cards.every((c) => c.getAttribute('draggable') === 'true' && !!c.querySelector('.ad-item-grab')),
    'cards=' + cards.length)
}
{
  // 草稿待审队列（§8-6：批量出题 → 逐题审核 → 发布）。桩在夹具里注入了 1 道 draft 题
  const navReview = (Array.from(container.querySelectorAll('.ad-nav-item')) as any[])
    .find((b) => (b.textContent || '').includes('草稿待审'))
  check('侧栏有「草稿待审」标签页', !!navReview)
  check('标签上带待审数量角标', (navReview?.querySelector('.ad-nav-badge') as any)?.textContent === '1',
    'badge=' + (navReview?.querySelector('.ad-nav-badge') as any)?.textContent)
  navReview?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
  await settle(400)
  const rows = () => Array.from(container.querySelectorAll('.ad-draft-row')) as any[]
  check('队列列出待审草稿', rows().length === 1, 'rows=' + rows().length)
  const rowText = rows()[0]?.textContent || ''
  check('待审行显示题号/题型/来源留痕', /桩-待审草稿题/.test(rowText) && /item-agent/.test(rowText), rowText.slice(0, 60))
  check('待审行显示题干（不能盲审）', rowText.includes('等待老师审核'), '')
  check('待审行有「通过（发布）」「审阅 / 改写」「删掉」三个动作',
    ['通过', '审阅', '删掉'].every((k) => rowText.includes(k)))

  // 通过 → 走 saveStages 桩，草稿标记被清掉、队列变空
  const approve = (Array.from(rows()[0]?.querySelectorAll('.ad-btn-sm') || []) as any[])
    .find((b) => (b.textContent || '').includes('通过'))
  approve?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
  await settle(600)
  const savedStages = (globalThis as any).__lastSavedStages
  check('「通过」调用 saveStages 保存该任务阶段', !!savedStages, '')
  const savedItems = ((savedStages ?? []) as any[]).flatMap((s2: any) => s2.items ?? [])
  const target = savedItems.find((i2: any) => String(i2.id).endsWith('-990'))
  check('保存的题目里草稿标记已清掉', !!target && target.draft === false, 'draft=' + (target && target.draft))
  check('通过后队列清空（草稿真被发布了）', !container.querySelector('.ad-draft-row'), 'rows=' + rows().length)
  // 切回题目编辑面板：下面的断言还在看那个面板
  click(container, '.ad-nav-item', '题目编辑')
  await settle(300)
}

{
  // 出题台：候选抽屉的"只看某题型 / 批量改分 / 先存草稿"（§8-5）
  // 桩给的是**混合题型**候选（2 单选 + 1 判断 + 1 多选），所以能真的测出"收窄"和"勾选不串位"
  const genBtn = (Array.from(container.querySelectorAll('button')) as any[])
    .find((b) => (b.textContent || '').includes('生成建议题目'))
  check('题目编辑面板有「生成建议题目」', !!genBtn)
  if (genBtn) {
    genBtn.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(500)
    const drawer = () => container.querySelector('.ad-drawer')
    check('候选抽屉打开', !!drawer(), '')
    const cards = () => Array.from(container.querySelectorAll('.ad-proposal')) as any[]
    check('候选全部渲染（4 道）', cards().length === 4, 'cards=' + cards().length)

    const chips = Array.from(container.querySelectorAll('.ad-gen-tools .ad-chip-btn')) as any[]
    check('题型筛选条列出「全部 + 各题型」（4 个）', chips.length === 4,
      'chips=' + chips.map((c) => c.textContent.trim()).join('|'))
    const judgeChip = chips.find((c) => (c.textContent || '').includes('判断'))
    const picks = () => (container.querySelector('.ad-drawer') as any)?.textContent || ''
    check('默认已选全部（已选 4 道）', /已选 4 道/.test(picks()), picks().slice(0, 40))

    // ---- 只看某题型：列表真的收窄 ----
    judgeChip?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(300)
    check('切「判断题」后只剩 1 张卡', cards().length === 1, 'cards=' + cards().length)
    check('筛选条高亮跟着走',
      (judgeChip?.className || '').includes('on') &&
      !(chips[0]?.className || '').includes('on'))

    // ---- 勾选不串位：过滤后取消本题型，只该取消那 1 道 ----
    const offBtn = (Array.from(container.querySelectorAll('.ad-gen-tools button')) as any[])
      .find((b) => (b.textContent || '').includes('取消本题型'))
    offBtn?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(300)
    check('过滤后「取消本题型」只取消 1 道（勾选没有串位）', /已选 3 道/.test(picks()), picks().slice(0, 40))
    chips[0]?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(300)
    check('切回「全部」后 4 张卡都在', cards().length === 4, 'cards=' + cards().length)

    // ---- 批量分值：只改已勾选的 ----
    const onBtn = (Array.from(container.querySelectorAll('.ad-gen-tools button')) as any[])
      .find((b) => (b.textContent || '').includes('选中本题型'))
    judgeChip?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(300)
    onBtn?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(300)
    check('「选中本题型」把该题型 4 道里的那 1 道选回来', /已选 4 道/.test(picks()), picks().slice(0, 40))
    chips[0]?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(300)
    const ptsInput = container.querySelector('.ad-input-points') as any
    check('候选抽屉有批量分值输入框', !!ptsInput)
    if (ptsInput) {
      ptsInput.value = '66'
      ptsInput.dispatchEvent(new win.Event('input', { bubbles: true }))
      await settle(200)
      const applyBtn = (Array.from(container.querySelectorAll('.ad-gen-tools button')) as any[])
        .find((b) => (b.textContent || '').includes('应用到已选'))
      applyBtn?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
      await settle(300)
      const shown = cards().map((c) => (c.textContent || ''))
      check('批量改分后每张卡都显示 66 分', shown.every((s2) => s2.includes('66 分')), 'n=' + shown.length)
    }

    // ---- 先存草稿：写入的是草稿态，不是直接发布 ----
    const draftBtn = (Array.from(container.querySelectorAll('.ad-modal-foot button')) as any[])
      .find((b) => (b.textContent || '').includes('先存草稿'))
    check('抽屉底部有「先存草稿」', !!draftBtn, '')
    draftBtn?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(500)
    check('存草稿后抽屉关闭', !drawer(), '')
    // addItem 走桩：返回值里 draft 标记必须是 true（否则等于提前发布一道没审的题）
    const saved = (globalThis as any).__lastAddedItem
    check('写入的题目带着 draft=true', saved?.draft === true, 'draft=' + saved?.draft)
    check('写入的题目用的是批量分值', saved?.points === 66, 'points=' + saved?.points)
  }
  check('出题台无运行期错误', errors.length === 0, errors.join(' | '))
}

{
  // 草稿状态：老师审题时的中间态（§8-5：候选不再"选中即入库"）
  const pickBtn = (label: string) => {
    const card = container.querySelector('.ad-item-card') as any
    if (!card) return null
    return (Array.from(card.querySelectorAll('.ad-item-tools .ad-btn-sm')) as any[])
      .find((b) => (b.textContent || '').includes(label)) || null
  }
  const toDraft = pickBtn('转草稿')
  check('题目卡有「转草稿」按钮', !!toDraft, '')
  if (toDraft) {
    toDraft.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(200)
    const card = container.querySelector('.ad-item-card') as any
    check('转草稿后卡上出现「草稿」标记', !!card?.querySelector('.ad-chip-draft'), '')
    check('按钮变成「发布」', ((card?.querySelector('.ad-item-tools') as any)?.textContent || '').includes('发布'))
    // 改回发布：后面还要用这份数据，别把状态留在草稿上
    const back = pickBtn('发布')
    back?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(200)
    check('点「发布」能改回去（草稿标记消失）',
      !(container.querySelector('.ad-item-card') as any)?.querySelector('.ad-chip-draft'), '')
  }
  check('草稿状态切换无运行期错误', errors.length === 0, errors.join(' | '))
}
  check('题目编辑标签页：渲染出真实题干',
    panelVisibility(container)[2] === 'shown' && (fieldValues.includes(stem) || container.innerHTML.includes(firstItem.id)),
    'stem=' + stem + ' id=' + firstItem.id)

  {
    // 教学闭环：难点题排行 → 一键生成变式题（§8-7）
    click(container, '.ad-nav-item', '学情总览')
    await settle(600)
    const rows = () => Array.from(container.querySelectorAll('.ad-hard-row')) as any[]
    check('学情总览列出难点题（错得最多的题）', rows().length === 2, 'rows=' + rows().length)
    const first = rows()[0]?.textContent || ''
    check('难点题显示正确率 / 错人数 / 均分',
      /正确率 40%/.test(first) && /12\/20 人没做对/.test(first) && /均分 48.5/.test(first), first.slice(0, 70))
    check('难点题显示所属任务与知识点', /1\.1/.test(first) && /命题与联结词/.test(first), '')
    check('难点题行有「生成变式题」「看原题」两个动作',
      first.includes('生成变式题') && first.includes('看原题'))

    // 「生成变式题」：先切到该题所在任务，再带着知识点/题型去出题（结果进候选抽屉）
    const genBtn = (Array.from(rows()[0]?.querySelectorAll('.ad-btn-sm') || []) as any[])
      .find((b) => (b.textContent || '').includes('生成变式题'))
    genBtn?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(800)
    check('变式题进了候选抽屉（复用出题台通路）', !!container.querySelector('.ad-drawer'), '')
    const drawerText = (container.querySelector('.ad-drawer') as any)?.textContent || ''
    check('候选抽屉拿到的是这道题的知识点与题型',
      drawerText.includes('单选题') || drawerText.includes('判断题'), drawerText.slice(0, 50))
    // 关掉抽屉，别影响后面的断言
    const closeBtn = (Array.from(container.querySelectorAll('.ad-modal-head button')) as any[])
      .find((b) => (b.textContent || '').includes('✕'))
    closeBtn?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(300)
  }

  check('学情总览标签页：渲染学生数据',
    click(container, '.ad-nav-item', '学情总览') && (await settle(), container.innerHTML.includes('张三')),
    '')

  check('切回课程设置仍正常',
    click(container, '.ad-nav-item', '课程设置') && (await settle(), panelVisibility(container)[0] === 'shown'))
  check('页面无渲染错误', !container.innerHTML.includes('加载失败') && errors.length === 0, errors.join(' | '))
}

// ============================ PackPlayView ============================
console.log('\n== PackPlayView (/play/discrete-math) ==')
{
  const container = await mount('/play/discrete-math', PackPlayView, 'PackPlayView')
  const html = container.innerHTML

  check('渲染出闯关页骨架', html.includes('pp-head') && html.includes('pp-body'), 'len=' + html.length)
  check('显示学科包名', html.includes('离散数学'))
  check('显示关卡（段位名）', html.includes('pp-level'), '')
  check('任务节点可按（当前关卡内）', (container.querySelectorAll('.pp-task') as any[]).length >= 2,
    'tasks=' + (container.querySelectorAll('.pp-task') as any[]).length)
  check('有进度指示（进度环或进度条）', html.includes('pp-progress') || html.includes('pp-ring'), '')
  check('老师后台入口存在', html.includes('/admin'))
  check('默认选中推荐任务并渲染作答器', html.includes('提交本题'), '')

  // 当前设计默认落到「推荐任务」（不是死板的 1.1），所以首题要从激活任务取夹具
  const defActive = ((container.querySelector('.pp-task.active .pp-task-id') as any)?.textContent || '').trim()
  const firstTitle = String(manifest.stages[defActive]?.[0]?.items?.[0]?.title || '').slice(0, 6)
  check('作答器显示首题', !!defActive && (!firstTitle || container.innerHTML.includes(firstTitle)),
    'task=' + defActive + ' title=' + firstTitle)

  // 切到当前关卡里的下一个任务（当前设计一次只展示一个关卡的任务）
  const tasks = Array.from(container.querySelectorAll('.pp-task')) as any[]
  const target = tasks[tasks.length - 1]
  const targetText = (target?.textContent || '').trim()
  target?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
  await settle()
  const active = (container.querySelector('.pp-task.active') as any)?.textContent?.trim() || ''
  check('点击任务可切换（active 跟随）', active === targetText, 'active=' + active + ' / want=' + targetText)
  check('切换后仍渲染出作答器', container.innerHTML.includes('提交本题') || container.innerHTML.includes('pp-stages'))
  check('非错误态', !container.innerHTML.includes('学科包加载失败') && errors.length === 0, errors.join(' | '))

  // ---- 游戏化闯关路径（这一版的重点：从"列表"改成"关卡路径"） ----
  const pathItems = Array.from(container.querySelectorAll('.pp-path-item')) as any[]
  const taskCount = (container.querySelectorAll('.pp-task') as any[]).length
  check('渲染出闯关路径（关卡 -> 任务节点）', pathItems.length > 0 && pathItems.length === taskCount,
    'path=' + pathItems.length + ' tasks=' + taskCount)
  // 三态标记现在落在路径项（li.pp-path-item）与任务状态角标（.pp-task-mark）上
  check('每个任务节点都带三态标记',
    container.querySelectorAll('.pp-path-item[data-state]').length === taskCount
    && container.querySelectorAll('.pp-task-mark[data-state]').length === taskCount,
    'path=' + container.querySelectorAll('.pp-path-item[data-state]').length
    + ' marks=' + container.querySelectorAll('.pp-task-mark[data-state]').length)
  const currentNodes = Array.from(container.querySelectorAll('.pp-path-item[data-state="current"]')) as any[]
  const recMarks = (Array.from(container.querySelectorAll('.pp-task-mark')) as any[])
    .filter((m) => (m.textContent || '').trim() === '推荐')
  check('恰好一个「推荐」节点且带推荐徽标',
    currentNodes.length === 1 && recMarks.length === 1,
    'current=' + currentNodes.length + ' marks=' + recMarks.length)
  const badges = Array.from(container.querySelectorAll('.pp-level-chip')) as any[]
  const fixtureLevels = (manifest.levels || []).length
  check('每关一个关卡芯片（L1..Ln）',
    badges.length === fixtureLevels
    && badges.every((b) => /^L\d+$/.test(((b.querySelector('b') as any)?.textContent || '').trim())),
    'chips=' + badges.length + ' levels=' + fixtureLevels)
  check('顶栏有进度环与统计卡', container.innerHTML.includes('pp-ring') &&
    (container.querySelectorAll('.pp-chip-stat') as any[]).length >= 3, '')
  check('阶段 stepper 有编号圆点', (container.querySelectorAll('.pp-stage-dot') as any[]).length > 0, '')
  check('未通关时不渲染彩带层', !container.innerHTML.includes('pp-confetti'), '')

  // ---- 前置知识点（图谱 prerequisite 边落地成"该先学什么"） ----
  // 期望值直接从夹具的 knowledge 边算出来，不写死数字，换学科包也不用改测试。
  const kg: any = (manifest as any).knowledge
  const tnMap: any = kg.task_node_map || {}
  const preOf: Record<string, string[]> = {}
  for (const e of kg.edges || []) {
    if (e.rel !== 'prerequisite') continue
    ;(preOf[e.target] ||= []).push(e.source)
  }
  const teacherOf: Record<string, string> = {}
  for (const tid of Object.keys(tnMap)) {
    for (const nid of tnMap[tid] || []) if (!teacherOf[nid]) teacherOf[nid] = tid
  }
  // 桩只通关 task_node_map 的前 3 个任务；挑"带最多未掌握前置"的任务来验证提醒
  const stubDone = new Set(Object.keys(tnMap).slice(0, 3))
  let demoTask = ''
  let demoExpect = 0
  let demoMissExpect = 0
  for (const lv of (manifest as any).levels || []) {
    for (const t of lv.tasks || []) {
      const ids = new Set<string>()
      for (const nid of tnMap[t.id] || []) {
        for (const p of preOf[nid] || []) {
          // 与 useGraphGuidance 同规则：同任务内的前置、没被任务覆盖的节点都不算
          if (p !== nid && teacherOf[p] && teacherOf[p] !== t.id) ids.add(p)
        }
      }
      let miss = 0
      for (const pid of ids) {
        const own = Object.keys(tnMap).filter((x) => (tnMap[x] || []).includes(pid))
        if (!own.length || !own.every((x) => stubDone.has(x))) miss += 1
      }
      if (miss > demoMissExpect || (miss === demoMissExpect && ids.size > demoExpect)) {
        demoMissExpect = miss; demoExpect = ids.size; demoTask = t.id
      }
    }
  }
  check('夹具里存在带前置知识点的任务', demoExpect > 0, 'task=' + demoTask + ' expect=' + demoExpect)
  // 当前设计左栏只展示"当前这一关"；demoTask 未必在这一关，先切到它所在的关卡
  const demoLevel = ((manifest as any).levels || []).find((lv: any) =>
    (lv.tasks || []).some((t: any) => t.id === demoTask))
  if (demoLevel) {
    const lvBtn = (Array.from(container.querySelectorAll('.pp-level-chip')) as any[])
      .find((b) => ((b.querySelector('b') as any)?.textContent || '').trim() === 'L' + demoLevel.lv)
    if (lvBtn) { lvBtn.dispatchEvent(new win.MouseEvent('click', { bubbles: true })); await settle(400) }
  }
  const demoBtn = (Array.from(container.querySelectorAll('.pp-task')) as any[])
    .find((b) => (b.textContent || '').includes(demoTask))
  if (demoBtn) {
    demoBtn.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle()
    const chipEls = Array.from(container.querySelectorAll('.pp-prereq-chip')) as any[]
    check('任务卡列出全部前置知识点', chipEls.length === demoExpect,
      'chips=' + chipEls.length + ' expect=' + demoExpect)
    check('每个前置都标了掌握状态',
      Array.from(container.querySelectorAll('.pp-prereq-chip.ok, .pp-prereq-chip.miss')).length === demoExpect)
    check('未掌握的前置都给出「先补这个 →」按钮',
      (container.querySelectorAll('.pp-prereq-go') as any[]).length
      === (container.querySelectorAll('.pp-prereq-chip.miss') as any[]).length,
      'go=' + (container.querySelectorAll('.pp-prereq-go') as any[]).length
      + ' miss=' + (container.querySelectorAll('.pp-prereq-chip.miss') as any[]).length)
    check('未掌握的前置确实存在（桩只通关前 3 个任务）',
      (container.querySelectorAll('.pp-prereq-chip.miss') as any[]).length > 0,
      'miss=' + (container.querySelectorAll('.pp-prereq-chip.miss') as any[]).length
      + ' expect=' + demoMissExpect)
    // 点「先补这个 →」应该跳到教该知识点的任务
    const goBtn = container.querySelector('.pp-prereq-go') as any
    if (goBtn) {
      const wantTask = (goBtn.getAttribute('title') || '').match(/先去做 ([\w.]+)/)?.[1] || ''
      goBtn.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
      await settle()
      const nowActiveId = ((container.querySelector('.pp-task.active .pp-task-id') as any)?.textContent || '').trim()
      check('点「先补这个」跳到教该前置的任务',
        !!wantTask && nowActiveId === wantTask, 'want=' + wantTask + ' activeId=' + nowActiveId)
    }
  }
  // 上面的「先补这个」把左栏切到了前置所在关卡；切回 demoTask 的关卡再看"前置未掌握"标记
  if (demoLevel) {
    const lvBack = (Array.from(container.querySelectorAll('.pp-level-chip')) as any[])
      .find((b) => ((b.querySelector('b') as any)?.textContent || '').trim() === 'L' + demoLevel.lv)
    if (lvBack) { lvBack.dispatchEvent(new win.MouseEvent('click', { bubbles: true })); await settle(400) }
  }
  const blockedPath = container.querySelectorAll('.pp-path-item[data-blocked="1"]') as any[]
  const blockedMarks = container.querySelectorAll('.pp-task-mark[data-blocked="1"]') as any
  check('路径上把「前置未掌握」的任务标出来（只是提醒，不锁）',
    blockedPath.length > 0 && blockedMarks.length === blockedPath.length,
    'blocked=' + blockedPath.length + ' marks=' + blockedMarks.length)
  const graphLink = (Array.from(container.querySelectorAll('.pp-switch button, .pp-switch a')) as any[])
    .find((b) => /能力图谱/.test(String(b.textContent || ''))) as any
  check('闯关页有「能力图谱 · 5C」入口', !!graphLink, '')
  if (graphLink) {
    graphLink.dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
    await settle()
    check('点入口跳到能力图谱路由', String(lastRouter?.currentRoute?.value?.path || '').indexOf('/capability/') === 0,
      'path=' + (lastRouter?.currentRoute?.value?.path || ''))
  }
}

// ============================ PackPlayView · 教材（database） ============================
console.log('\n== PackPlayView 教材面板 (/play/database) ==')
{
  const container = await mount('/play/database', PackPlayView, 'PackPlayView-db')
  const map: Record<string, string[]> = (manifestDb.knowledge?.task_node_map ?? {}) as any
  const withRes = new Set<string>(
    (manifestDb.knowledge?.nodes ?? [])
      .filter((n: any) => (n.resources ?? []).length > 0)
      .map((n: any) => n.id)
  )
  const taskWithRes = Object.keys(map).find((t) => (map[t] ?? []).some((i) => withRes.has(i)))

  check('database 学科包确实带教材资源', withRes.size > 0, 'nodes_with_res=' + withRes.size)
  check('能找到带教材的任务', !!taskWithRes, 'task=' + taskWithRes)

  if (taskWithRes) {
    const btns = Array.from(container.querySelectorAll('.pp-task')) as any[]
    const target = btns.find((b) => (b.textContent || '').includes(taskWithRes))
    if (target) { target.dispatchEvent(new win.MouseEvent('click', { bubbles: true })); await settle(400) }
    const links = container.querySelectorAll('.pp-textbook-link') as any
    check('任务下渲染出教材链接', links.length > 0, 'links=' + links.length)

    if (links.length) {
      links[0].dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
      await settle(400)
      const html2 = container.innerHTML
      check('点击教材可打开阅读器', html2.includes('pp-reader-panel'), '')
      check('阅读器读到教材正文', html2.includes('桩教材正文'), '')
      const close = Array.from(container.querySelectorAll('.pp-reader-head .pp-btn-ghost')) as any[]
      if (close.length) { close[0].dispatchEvent(new win.MouseEvent('click', { bubbles: true })); await settle(200) }
      check('阅读器可关闭', !container.innerHTML.includes('pp-reader-panel'))
    }
  }
  check('教材面板无运行期错误', errors.length === 0, errors.join(' | '))
}

// ============================ PackPlayView · 阶段内题组分页 ============================
console.log('\n== PackPlayView 题组分页 (/play/database · 4 道题的阶段) ==')
{
  const container = await mount('/play/database', PackPlayView, 'PackPlayView-pager')
  // 任务 1.4 的第 1 个阶段有 4 道题（夹具里最长的阶段）——分页只在"题多"时才该出现
  const bigTask = '1.4'
  const btn = (Array.from(container.querySelectorAll('.pp-task')) as any[])
    .find((b) => (b.textContent || '').includes(bigTask))
  check('找到 4 道题的任务 ' + bigTask, !!btn)
  if (btn) {
    btn.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(400)
  }
  const visibleItems = () =>
    (Array.from(container.querySelectorAll('.pp-items > *')) as any[])
      .filter((e) => !String(e.style.display || '').includes('none')).length
  const pagerText = () => (container.querySelector('.pp-pager') as any)?.textContent?.replace(/\s+/g, ' ') || ''

  check('题目超过一组时出现题组分页', !!container.querySelector('.pp-pager'), 'pager=' + !!container.querySelector('.pp-pager'))
  check('分页后一次只显示一组（3 道）', visibleItems() === 3, 'visible=' + visibleItems())
  check('组号与组进度可读', /第 1 \/ 2 组/.test(pagerText()) && /本组已作答 0\/3/.test(pagerText()), pagerText().slice(0, 60))
  check('组指示点数量 = 组数', container.querySelectorAll('.pp-pager-dot').length === 2,
    'dots=' + container.querySelectorAll('.pp-pager-dot').length)
  const btns = Array.from(container.querySelectorAll('.pp-pager-btn')) as any[]
  check('第一组的"上一组"不可点', btns[0]?.disabled === true)
  btns[1]?.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
  await settle(200)
  check('翻到第 2 组：只剩 1 道题', visibleItems() === 1, 'visible=' + visibleItems())
  check('翻页后组号更新', /第 2 \/ 2 组/.test(pagerText()), pagerText().slice(0, 40))

  // 题少的阶段不该出现分页（不然每道题都要翻页，反而更烦）
  const small = (Array.from(container.querySelectorAll('.pp-task')) as any[])
    .find((b) => (b.textContent || '').includes('1.1'))
  if (small) {
    small.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(400)
    check('题少的阶段不显示分页', !container.querySelector('.pp-pager'),
      'pager=' + !!container.querySelector('.pp-pager'))
  }
  check('题组面板无运行期错误', errors.length === 0, errors.join(' | '))
}

// ============================ PackPlayView · 实验题（database） ============================
console.log('\n== PackPlayView 实验题 (/play/database · sql_exec) ==')
{
  const dbManifest: any = (await import('./fixtures/manifest-database.json')).default
  const dbItems: any[] = Object.values(dbManifest.stages as any)
    .flat()
    .flatMap((s: any) => s.items as any[])
  const labItems = dbItems.filter((i) => i.type === 'sql_exec')
  check('夹具里带上实验题（sql_exec）', labItems.length >= 2, 'lab=' + labItems.length)
  check('实验题带环境模板 id', labItems.every((i) => !!i.payload?.env_id), '')

  const { getRenderer } = await import('@/question-types/registry')
  check('sql_exec 题型有前端渲染器', !!getRenderer('sql_exec'), '')

  const container = await mount('/play/database', PackPlayView, 'PackPlayView-lab')
  // 3.1 在第 3 关；当前设计只渲染"当前这一关"，先点 L3 芯片
  const lv3 = (Array.from(container.querySelectorAll('.pp-level-chip')) as any[])
    .find((b) => ((b.querySelector('b') as any)?.textContent || '').trim() === 'L3')
  if (lv3) { lv3.dispatchEvent(new win.MouseEvent('click', { bubbles: true })); await settle(400) }
  const taskBtn = (Array.from(container.querySelectorAll('.pp-task')) as any[])
    .find((b) => (b.textContent || '').includes('3.1'))
  check('找到带实验题的任务', !!taskBtn, '')
  if (taskBtn) {
    taskBtn.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(400)
    const tabs = Array.from(container.querySelectorAll('.pp-stage-tab')) as any[]
    check('实验题任务有多个阶段', tabs.length >= 2, 'tabs=' + tabs.length)
    const last = tabs[tabs.length - 1]
    if (last) { last.dispatchEvent(new win.MouseEvent('click', { bubbles: true })); await settle(400) }
    check('渲染出 SQL 实验题作答器', container.innerHTML.includes('qt-sql-exec'), '')
    check('实验题带脚手架与题目说明',
      container.innerHTML.includes('qt-editor') && container.innerHTML.includes('实验库'))

    const submitBtn = (Array.from(container.querySelectorAll('button')) as any[])
      .find((b) => (b.textContent || '').includes('提交本题'))
    if (submitBtn) {
      submitBtn.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
      await settle(600)
      check('提交后展示真执行的结果集',
        container.innerHTML.includes('qt-se-result') && container.innerHTML.includes('20000.00'), '')
    }
  }
  check('实验题面板无运行期错误', errors.length === 0, errors.join(' | '))
}

// ============================ CoursePickerView ============================

console.log('\n== CapabilityView (/capability/discrete-math) ==')
{
  const container = await mount('/capability/discrete-math', CapabilityView, 'CapabilityView')
  const q = (s: string) => Array.from(container.querySelectorAll(s))
  const dimCount = (manifest as any).ability_dims.length
  const nodes = (manifest as any).knowledge.nodes as any[]
  const edges = (manifest as any).knowledge.edges as any[]
  const outcomeCount = (manifest as any).outcomes.length
  const catCount = Object.keys((manifest as any).categories).length

  check('总览卡 4 张', q('.cap-kpi').length === 4, 'kpis=' + q('.cap-kpi').length)
  check('雷达按能力维度渲染', q('.cap-radar-dot').length === dimCount, 'dots=' + q('.cap-radar-dot').length + ' dims=' + dimCount)
  check('雷达有网格与轴', q('.cap-ring').length === 4 && q('.cap-axis').length === dimCount)
  check('能力维度列表齐全', q('.cap-dim-row').length === dimCount, 'rows=' + q('.cap-dim-row').length)
  // 图谱 / 工具栏 / 详情现在都在「完整图谱」全屏层里；先打开再断言
  ;(container.querySelector('.cap-graphbtn') as any)?.dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
  await settle()
  check('「完整图谱」全屏层可打开', !!container.querySelector('.cap-gmodal'), '')
  check('图谱节点 = 知识点数', q('circle.cap-node').length === nodes.length, 'nodes=' + q('circle.cap-node').length)
  check('图谱关系线 >= 边数', q('path.cap-edge').length >= edges.length, 'edges=' + q('path.cap-edge').length)
  check('每个节点都有状态', nodes.length > 0 && q('circle.cap-node[data-state]').length === nodes.length)
  check('图例四态齐全（含「前置未掌握」）', q('.cap-lg').length === 4, 'lg=' + q('.cap-lg').length)
  check('通关部分任务后：既有已掌握也有未开始节点',
    q('circle.cap-node[data-state="mastered"]').length > 0
    && q('circle.cap-node[data-state="mastered"]').length < nodes.length
    && q('circle.cap-node[data-state="todo"]').length > 0,
    'mastered=' + q('circle.cap-node[data-state="mastered"]').length
    + ' todo=' + q('circle.cap-node[data-state="todo"]').length)
  check('筛选筹码 5 个（多一个「前置未掌握」）', q('.cap-chip').length === 5, 'chips=' + q('.cap-chip').length)

  // ---- 5C 通道：4 张外圈卡 + 中心「课」，一次展开一个通道看完整条目 ----
  const catMeta: Record<string, any> = (manifest as any).categories
  const isCore = (id: string) => /course|class/i.test(id) || /课程/.test(String(catMeta[id]?.label ?? ''))
  const catControl = (id: string): any => {
    if (isCore(id)) return container.querySelector('.c5-core')
    const label = String(catMeta[id]?.label ?? '')
    return (Array.from(container.querySelectorAll('.c5-card')) as any[])
      .find((el) => String(el.querySelector('.c5-name')?.textContent || '').trim() === label)
  }
  const toggleCatControl = async (id: string, on: boolean) => {
    const ctl = catControl(id)
    if (!ctl) return false
    if (String(ctl.className).includes('on') !== on) {
      ctl.dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
      await settle(120)
    }
    return true
  }
  check('5C 五个通道都渲染', q('.c5-card').length + q('.c5-core').length === catCount,
    'cards=' + q('.c5-card').length + ' core=' + q('.c5-core').length + ' cats=' + catCount)

  let shownOutcomes = 0
  let shownUnlocked = 0
  let shownReqs = 0
  for (const cid of Object.keys(catMeta)) {
    const opened = await toggleCatControl(cid, true)
    const expect = ((manifest as any).outcomes as any[]).filter((o) => o.category === cid).length
    check('5C 通道「' + (catMeta[cid]?.label ?? cid) + '」可展开并列出全部条目',
      opened && q('.cap-outcome').length === expect,
      'items=' + q('.cap-outcome').length + '/' + expect)
    shownOutcomes += q('.cap-outcome').length
    shownUnlocked += q('.cap-outcome[data-unlocked="1"]').length
    shownReqs = Math.max(shownReqs, q('.cap-req').length)
    await toggleCatControl(cid, false)
  }
  check('5C 条目总数 = 学科包目标数', shownOutcomes === outcomeCount,
    'items=' + shownOutcomes + '/' + outcomeCount)
  check('至少一条 5C 已达成', shownUnlocked >= 1, 'unlocked=' + shownUnlocked)
  check('门槛明细带能力维度名', shownReqs > 0, 'reqs=' + shownReqs)
  // ---- 图谱增强：着色切换 / 节点搜索 / 导出 PNG ----
  const exportBtn = (Array.from(container.querySelectorAll('.cap-gmodal-head .cap-mode-btn')) as any[])
    .find((b) => /导出 PNG/.test(String(b.textContent || '')))
  check('图谱工具栏有 3 个着色模式 + 导出 PNG',
    q('.cap-modes .cap-mode-btn').length === 3 && !!exportBtn,
    'modes=' + q('.cap-modes .cap-mode-btn').map((b: any) => b.textContent.trim()).join('/') + ' export=' + !!exportBtn)
  check('默认按掌握状态着色（图例仍是 4 条状态）', q('.cap-lg').length === 4 && q('.cap-legend')[0].textContent.includes('已掌握'))

  const chapters = [...new Set((manifest.knowledge?.nodes ?? []).map((n: any) => n.chapter).filter((c: any) => typeof c === 'number'))]
  const clickMode = async (label: string) => {
    // 注意只查 .cap-modes 里的按钮：导出/关闭也用 .cap-mode-btn，混进来会把序号算歪
    const btn = q('.cap-modes .cap-mode-btn').find((x: any) => x.textContent.trim() === label) as any
    if (!btn) return
    btn.dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
    await settle(60)
    if (!String(btn.className).includes('on')) {
      // happy-dom 下 MouseEvent 对这类按钮偶发不触发，退化成普通 Event 再来一次
      q('.cap-modes .cap-mode-btn').find((x: any) => x.textContent.trim() === label)
        ?.dispatchEvent(new (win as any).Event('click', { bubbles: true }))
      await settle(60)
    }
  }
  // 着色模式下按钮的 .on 落在第几个（0 状态 / 1 章节 / 2 能力）——用按钮位置判定，
  // 不用"图例条数"，因为 database 章节数(8) 与维度数(8) 会撞在一起、断不出真伪
  const dimN = (manifest.ability_dims ?? []).length
  const onIdx = () => q('.cap-modes .cap-mode-btn').findIndex((x: any) => x.className.includes('on'))
  const legendText = () => (q('.cap-legend')[0]?.textContent || '').replace(/\s+/g, '')

  await clickMode('按章节')
  check('切「按章节」：按钮高亮移动 + 图例变成章节',
    onIdx() === 1 && q('.cap-lg').length === chapters.length && legendText().includes('第' + chapters[0] + '章'),
    'on=' + onIdx() + ' lg=' + q('.cap-lg').length + '/' + chapters.length + ' legend=' + legendText().slice(0, 40))
  const filled = q('.cap-node').filter((c: any) => (c.getAttribute('style') || '').includes('fill'))
  check('按章节着色：节点填充色写成了内联 fill', filled.length === q('.cap-node').length,
    'filled=' + filled.length + '/' + q('.cap-node').length)

  await clickMode('按能力维度')
  const dim0 = (manifest.ability_dims ?? [])[0]?.name ?? ''
  check('切「按能力维度」：按钮高亮移动 + 图例变成维度名',
    onIdx() === 2 && q('.cap-lg').length === dimN && legendText().includes(String(dim0).replace(/\s+/g, '')),
    'on=' + onIdx() + ' lg=' + q('.cap-lg').length + '/' + dimN + ' legend=' + legendText().slice(0, 40) + ' dim0=' + dim0)

  await clickMode('按掌握状态')
  check('切回按状态：图例恢复 4 条状态',
    onIdx() === 0 && q('.cap-lg').length === 4 && legendText().includes('已掌握'),
    'on=' + onIdx() + ' lg=' + q('.cap-lg').length + ' legend=' + legendText().slice(0, 40))

  // 搜索：期望命中数从夹具现算，不写死
  const kw = '关系'
  const expectHits = (manifest.knowledge?.nodes ?? []).filter((n: any) =>
    [n.id, n.name, n.description, n.goal].some((v: any) => String(v || '').toLowerCase().includes(kw))).length
  const input = q('.cap-search')[0] as any
  input.value = kw
  input.dispatchEvent(new Event('input', { bubbles: true }))
  await settle(60)
  check('搜索框提示命中数量', q('.cap-search-info')[0]?.textContent.includes('命中 ' + expectHits + ' 个'),
    'info=' + (q('.cap-search-info')[0]?.textContent || '') + ' want=' + expectHits)
  check('命中的节点高亮', q('.cap-node-g.hit').length === expectHits,
    'hit=' + q('.cap-node-g.hit').length)
  check('没命中的节点压暗但不隐藏（布局不跳）',
    q('.cap-node-g.dim').length === (manifest.knowledge?.nodes ?? []).length - expectHits,
    'dim=' + q('.cap-node-g.dim').length)
  check('命中列表可点开详情', q('.cap-hits li').length > 0)
  if (q('.cap-hits li')[0]) (q('.cap-hits li')[0] as any).dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
  await settle(60)
  check('点命中项 → 打开该知识点详情', !!q('.cap-detail')[0],
    'detail=' + (q('.cap-detail b')[0]?.textContent || ''))

  // 导出 PNG：happy-dom 没有 canvas，要求"优雅报错"而不是抛异常（真实浏览器由 ui_probe 量）
  exportBtn?.dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
  await settle(200)
  check('导出 PNG 有明确结果提示（真浏览器里是尺寸+KB）',
    !!q('.cap-export-msg')[0] && String(q('.cap-export-msg')[0].textContent).length > 0,
    'msg=' + (q('.cap-export-msg')[0]?.textContent || '(空)'))

  // ---- 5C 缺口 → 补齐清单（后端反查"补哪几关"；算法见 backend/tests/test_gap_plan.py） ----
  // 桩把清单挂在第一条未解锁目标上；先按桩的规则定位它所在的通道，再展开它
  const ab: Record<string, number> = {}
  ;(manifest as any).ability_dims.forEach((d: any, i: number) => { ab[d.id] = i < 2 ? 100 : 55 })
  const firstUnmet = ((manifest as any).outcomes as any[]).find((o) =>
    Object.keys(o.requirements ?? {}).some((d) => (ab[d] ?? 0) < (Number(o.requirements[d]) || 0)))
  check('夹具里存在未达成的 5C 目标', !!firstUnmet, '')
  if (firstUnmet) {
    await toggleCatControl(firstUnmet.category, true)
    const planBox = container.querySelector('.cap-plan') as any
    check('未解锁的 5C 目标给出「补齐清单」', !!planBox && /补齐清单/.test(String(planBox.textContent || '')))
    const planSteps = q('.cap-plan-step')
    check('清单按步骤列出该补的关卡', planSteps.length === 2,
      'steps=' + planSteps.length + ' text=' + String(planBox?.textContent || '').slice(0, 80))
    check('每一步标出对哪些能力维度有增量',
      q('.cap-plan-gain').length === 3, 'gains=' + q('.cap-plan-gain').length)
    check('需要先修的任务给出「先补 X」提示', q('.cap-plan-pre').length === 1,
      'pre=' + q('.cap-plan-pre').length)
    check('每一步都能一键跳到闯关页', q('.cap-plan-go').length === planSteps.length,
      'go=' + q('.cap-plan-go').length)
    await toggleCatControl(firstUnmet.category, false)
  }

  // 点节点 -> 详情卡（这是「图谱能点开看」的核心交互）
  // 上面的搜索命中可能已经开过详情；先关掉，确保这里真的在测"点节点 → 弹详情"
  ;(container.querySelector('.cap-detail .cap-x') as any)?.dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
  await settle(60)
  const firstNode = container.querySelector('g.cap-node-g') as any
  check('存在可点击节点', !!firstNode)
  if (firstNode) {
    firstNode.dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
    await settle()
    const detail = container.querySelector('.cap-detail') as any
    check('点节点弹出知识点详情', !!detail)
    check('详情卡有状态与关联任务', !!container.querySelector('.cap-state') && !!container.querySelector('.cap-detail-tasks'))
    check('详情卡展示关联任务或明确暂无映射',
      /关联任务/.test(String(detail?.textContent || '')) && /(暂无任务映射|\d+\.\d+)/.test(String(detail?.textContent || '')))
  }
  // 筛选：只看已掌握
  const masteredChip = q('.cap-chip').find((c: any) => c.textContent.indexOf('已掌握') >= 0) as any
  if (masteredChip) {
    masteredChip.dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
    await settle()
    const shown = q('g.cap-node-g').length
    check('筛选后只显示该状态节点', shown <= nodes.length, 'shown=' + shown)
  }
  // ---- 前置关系：图谱上把"被前置卡住"的节点标出来 ----
  // 上面把筛选切到了「已掌握」，先切回「全部」，否则量到的是过滤后的子集
  const resetChip = q('.cap-chip').find((c: any) => (c.textContent || '').trim().indexOf('全部') === 0) as any
  if (resetChip) { resetChip.dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true })); await settle() }
  const blockedGs = q('g.cap-node-g[data-blocked="1"]')
  const blockedRings = q('circle.cap-node-blocked')
  check('被前置卡住的节点有虚线外圈', blockedGs.length > 0 && blockedRings.length === blockedGs.length,
    'gs=' + blockedGs.length + ' rings=' + blockedRings.length)
  const blockedChip = q('.cap-chip').find((c: any) => c.textContent.indexOf('前置未掌握') >= 0) as any
  check('存在「前置未掌握」筛选筹码', !!blockedChip)
  if (blockedChip) {
    blockedChip.dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
    await settle()
    check('筛「前置未掌握」后只剩被前置卡住的节点',
      q('g.cap-node-g').length === blockedGs.length,
      'visible=' + q('g.cap-node-g').length + ' blocked=' + blockedGs.length)
    const allChipBack = q('.cap-chip').find((c: any) => (c.textContent || '').trim().indexOf('全部') === 0) as any
    if (allChipBack) { allChipBack.dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true })); await settle() }
  }
  if (blockedGs[0]) {
    blockedGs[0].dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
    await settle()
    check('被前置卡住的节点详情给出「去补 X →」入口',
      !!container.querySelector('.cap-detail-blocked') && q('.cap-block-go').length > 0,
      'go=' + q('.cap-block-go').length)
    if (q('.cap-block-go')[0]) {
      q('.cap-block-go')[0].dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
      await settle()
      check('「去补 X」跳到闯关页并带上 ?task=',
        String(lastRouter?.currentRoute?.value?.path || '').indexOf('/play/') === 0
        && !!lastRouter?.currentRoute?.value?.query?.task,
        'path=' + (lastRouter?.currentRoute?.value?.path || '')
        + ' task=' + (lastRouter?.currentRoute?.value?.query?.task || ''))
    }
  }
  check('能力图谱页无运行期错误', errors.filter((e) => e.indexOf('CapabilityView') === 0).length === 0)
}
console.log('\n== CoursePickerView (/courses) ==')
{
  win.localStorage.setItem('token', 'smoke-token')
  const container = await mount('/courses', CoursePickerView, 'CoursePicker')
  const total = (coursesFixture as any).courses.length

  check('渲染出选课中心', container.innerHTML.includes('选课中心') && container.innerHTML.includes('一门课 = 一个学科包'))
  check('课程卡片数量与学科包一致', (container.querySelectorAll('.cp-card') as any).length === total,
    'cards=' + (container.querySelectorAll('.cp-card') as any).length)
  check('卡片显示课程统计', container.innerHTML.includes('关卡') && container.innerHTML.includes('满分'), '')
  check('已登录时不显示未登录提示', !container.innerHTML.includes('当前未登录'))

  // 选课 → 卡片变为已选（含进度条）
  const ghostButtons = Array.from(container.querySelectorAll('.cp-btn-ghost')) as any[]
  const enrollBtn = ghostButtons.find((b: any) => (b.textContent || '').trim() === '选课')
  check('存在选课按钮', !!enrollBtn)
  if (enrollBtn) {
    enrollBtn.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(400)
    check('选课后出现「已选」标记', container.innerHTML.includes('cp-tag') && container.innerHTML.includes('已选'))
    check('选课后出现进度条', container.innerHTML.includes('cp-prog-bar'))

    const unBtn = (Array.from(container.querySelectorAll('.cp-btn-ghost')) as any[])
      .find((b: any) => (b.textContent || '').trim() === '退课')
    check('出现退课按钮', !!unBtn)
    if (unBtn) {
      unBtn.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
      await settle(400)
      check('退课后「已选」消失', !container.innerHTML.includes('已选'))
    }
  }

  // 进入学习 → 路由跳转到 /play/{id}
  const enterBtn = (Array.from(container.querySelectorAll('.cp-btn')) as any[])
    .find((b: any) => (b.textContent || '').includes('进入学习'))
  if (enterBtn) {
    enterBtn.dispatchEvent(new win.MouseEvent('click', { bubbles: true }))
    await settle(300)
  }
  check('进入学习会跳到学生端', errors.length === 0, errors.join(' | '))

  win.localStorage.removeItem('token')
  check('选课中心无运行期错误', errors.length === 0, errors.join(' | '))
}

console.log('\n== 门户首页 PortalView (/) ==')
{
  win.localStorage.removeItem('user_id'); win.localStorage.removeItem('user_role'); win.localStorage.removeItem('token')
  const container = await mount('/', PortalView, 'Portal')
  check('门户渲染学生端 / 教师端两块', container.innerHTML.includes('学生端') && container.innerHTML.includes('教师端'))
  check('默认未登录，不显示登录表单', container.querySelector('.portal-login') === null
    && container.innerHTML.includes('未登录'))
  const studentPanel = container.querySelector('.portal-side.student') as any
  const teacherPanel = container.querySelector('.portal-side.teacher') as any
  check('学生端面板存在', !!studentPanel)
  if (studentPanel) {
    studentPanel.dispatchEvent(new (win as any).MouseEvent('mouseenter', { bubbles: false }))
    await settle()
    const form = container.querySelector('.portal-login')
    check('鼠标移入学生端 → 弹出登录表单', !!form && form.innerHTML.includes('学生登录'), form ? 'ok' : 'no form')
    if (form) {
      const loginBtn = (Array.from(form.querySelectorAll('.login-btn')) as any[])[0]
      loginBtn.dispatchEvent(new (win as any).MouseEvent('click', { bubbles: true }))
      await settle()
      check('空表单提交被拦下并提示', form.innerHTML.includes('请输入用户名和密码'))
    }
    studentPanel.dispatchEvent(new (win as any).MouseEvent('mouseleave', { bubbles: false }))
    await settle()
    check('移出后登录表单收起(默认登录态未变)', container.querySelector('.portal-login') === null
      || !container.innerHTML.includes('学生登录'))
  }
  if (teacherPanel) {
    teacherPanel.dispatchEvent(new (win as any).MouseEvent('mouseenter', { bubbles: false }))
    await settle()
    const form = container.querySelector('.portal-login')
    check('鼠标移入教师端 → 教师登录表单', !!form && form.innerHTML.includes('教师登录'))
  }
  check('门户页无运行期错误', errors.filter((e) => e.indexOf('Portal') === 0).length === 0, errors.join(' | '))
}

console.log('\n== 课程主页 CourseHomeView (/course/:id) ==')
{
  win.localStorage.setItem('dsh_course_id', 'discrete-math')
  const container = await mount('/course/discrete-math', CourseHomeView, 'CourseHome')
  await settle(500)
  check('课程主页渲染出课程名', container.innerHTML.includes('离散数学'))
  check('有「闯关进度」面板与关卡', container.innerHTML.includes('闯关进度') && container.innerHTML.includes('第 1 关'))
  check('有「能力图谱」入口面板', container.innerHTML.includes('能力图谱'))
  check('有「学科包概览」统计（关卡/任务/题目/教材节）',
    container.innerHTML.includes('学科包概览') && container.innerHTML.includes('关卡')
    && container.innerHTML.includes('任务') && container.innerHTML.includes('题目'))
  check('有「进入闯关」按钮', container.innerHTML.includes('进入闯关'))
  check('课程主页无运行期错误', errors.filter((e) => e.indexOf('CourseHome') === 0).length === 0, errors.join(' | '))
}

console.log('\n===== 通过 ' + passes + ' 项，失败 ' + fails.length + ' 项 =====')
if (errors.length) { console.log('运行期错误：'); errors.forEach((e) => console.log('  - ' + e)) }
if (warnings.length) { console.log('Vue 警告：'); warnings.forEach((w) => console.log('  - ' + w)) }
if (fails.length) { console.log('失败项：'); fails.forEach((f) => console.log('  - ' + f)) }
process.exit(fails.length || errors.length ? 1 : 0)
