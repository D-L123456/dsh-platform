<script setup lang="ts">
import FxNumber from '@/components/common/FxNumber.vue'
/**
 * 关卡与任务可视化编辑器。
 *
 * 布局对齐老师习惯：左边是"这一关教什么"（目标 + 任务清单），右边是"这一关练什么"
 * （阶段 tab + 题目预览）。点任务即切换右栏，点题目就地编辑，不必在表单页签之间来回跳。
 */
import { agentGenerateVariants } from '@/api/admin'
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave } from 'vue-router'
import api from '@/api/http'
import {
  addItem,
  agentGenerateItems,
  approveDrafts,
  deleteItem,
  getAdminPack,
  fillVariants,
  getVariantStatus,
  saveLevels,
  saveStages,
  type PackLevel,
} from '@/api/admin'
// 题型清单与题目/阶段类型都在 course.ts —— 从 admin 导会解析失败，整页白屏
import {
  getFitnessStats,
  getQuestionTypes,
  type FitnessItemStats,
  type QuestionItem,
  type StageDef,
} from '@/api/course'
import { getRenderer } from '@/question-types'
import AIAssistantPanel from '@/components/challenge/AIAssistantPanel.vue'
import ItemForm from '@/components/studio/ItemForm.vue'
import { generateTaskReport, listCourseReports, type TaskReport } from '@/api/report'
import FlowSteps from '@/components/studio/FlowSteps.vue'

const route = useRoute()
const router = useRouter()
const courseId = computed(() => String(route.params.courseId || ''))

const loading = ref(true)
const error = ref('')
const toast = ref('')
const courseName = ref('')

const levels = ref<PackLevel[]>([])
const abilityDims = ref<any[]>([])
const outcomes = ref<any[]>([])
const taskAbility = ref<Record<string, Record<string, number>>>({})
const categories = ref<Record<string, any>>({})
const stages = ref<Record<string, StageDef[]>>({})

/**
 * 还是草稿的题（AI 出的题默认落草稿，要放行才进学生端）。
 * 顶栏不再放「审核中心」跳转：放行动作就在题目列表里就地完成，
 * 阶段导航统一交给 FlowSteps。
 */
const draftCount = computed(() => {
  let n = 0
  for (const sts of Object.values(stages.value)) {
    for (const st of sts || []) {
      for (const it of st.items || []) {
        const x = it as any
        if (x.draft && !x.deleted) n += 1
      }
    }
  }
  return n
})
const types = ref<{ id: string; label: string }[]>([])

const activeLevelIdx = ref(0)
const activeTaskId = ref('')
const activeStage = ref(0)

/** 题目编辑弹窗 */
const editing = ref<QuestionItem | null>(null)
const editJson = ref('')
const editMode = ref<'form' | 'json'>('form')
const saving = ref(false)
/** true = 弹窗处于「新建」状态（还没落库） */
const isCreating = ref(false)
/** 正在就地编辑的题目 id（所见即所得：不弹窗，卡片原地变表单） */
const inlineEditId = ref('')
const inlineBusy = ref(false)
/** 进入就地编辑后的保护期：textarea 刚渲染时浏览器会先触发一次 blur，
 *  不加这个会"刚进去就被自己的 blur 踢出来" */
let inlineGuardUntil = 0
/** 保存后高亮刚建的那道题，帮老师一眼看到它落在哪 */
const highlightId = ref('')

/** AI 生成 */
const aiOpen = ref(false)
const aiType = ref('choice')
const aiCount = ref(2)
const aiDifficulty = ref(3)
const aiBusy = ref(false)

/** 左栏页签：关卡介绍 / AI 助学（对齐学生端那套信息架构） */
const sideTab = ref<'intro' | 'ai'>('intro')
/** 顶部「添加题目」的题型菜单 */
const showTypeMenu = ref(false)
/** 各任务的 AI 闯关报告（有就显示分数，没有显示"待生成"） */
const reports = ref<Record<string, TaskReport>>({})
const reportBusy = ref('')
const reportOpen = ref<TaskReport | null>(null)

function flash(msg: string) {
  toast.value = msg
  setTimeout(() => {
    if (toast.value === msg) toast.value = ''
  }, 2400)
}

/** 草稿就地放行：不传 itemIds = 本课的待审题一次全部放行 */
const approveBusy = ref(false)
async function approveDraftsNow(itemIds?: string[]) {
  if (approveBusy.value) return
  approveBusy.value = true
  try {
    const r = await approveDrafts(courseId.value, itemIds)
    await load()
    flash(r.approved ? `已放行 ${r.approved} 道题，学生现在可见` : '没有待放行的题')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '放行失败')
  } finally {
    approveBusy.value = false
  }
}

const activeLevel = computed(() => levels.value[activeLevelIdx.value] || null)
const tasks = computed(() => activeLevel.value?.tasks || [])
const activeTask = computed(() => tasks.value.find((t) => t.id === activeTaskId.value) || null)
const taskStages = computed<StageDef[]>(() => stages.value[activeTaskId.value] || [])
const stageTabs = computed(() => {
  const list = taskStages.value.map((s) => ({ stage: s.stage, title: s.title || ['基础', '进阶', '挑战'][s.stage] || `阶段${s.stage}` }))
  return list.length ? list : [0, 1, 2].map((i) => ({ stage: i, title: ['基础', '进阶', '挑战'][i] }))
})
const currentStage = computed<StageDef | null>(
  () => taskStages.value.find((s) => s.stage === activeStage.value) || null
)
// 排除被软删除的题（deleteItem 只打标记，不过滤会出现"删了还在"）；
// 变式题也不占题序 —— 它是某道原题的「备选」，挂在原题卡片下面（见 variantMap）。
const stageItems = computed<QuestionItem[]>(
  () => (currentStage.value?.items || []).filter(
    (it: any) => !it.deleted && !(it.tags || []).includes('variant')
  )
)

/** 原题 id → 它的备选（变式）题。学生做错这道题、重进本关时会被换上其中一道。 */
const variantMap = computed<Record<string, QuestionItem[]>>(() => {
  const out: Record<string, QuestionItem[]> = {}
  for (const it of (currentStage.value?.items || []) as any[]) {
    if (it.deleted) continue
    const tags: string[] = it.tags || []
    if (!tags.includes('variant')) continue
    const fromTag = tags.find((t) => t.startsWith('from:'))
    if (!fromTag) continue
    const from = fromTag.slice(5)
    ;(out[from] ||= []).push(it)
  }
  return out
})

/** 展开查看备选的题目 id（默认折叠：备选题干比原题还长，全展开会把题序冲散） */
const openAlts = ref<string[]>([])
function toggleAlts(id: string) {
  openAlts.value = openAlts.value.includes(id)
    ? openAlts.value.filter((x) => x !== id)
    : [...openAlts.value, id]
}
/** 备选卡片里只露题干首行，点「查看全文」才展开——避免把原题挤出屏幕 */
function altStem(it: any): string {
  const s = String(it?.payload?.stem || it?.payload?.question || '')
  return s.length > 90 ? s.slice(0, 90) + '…' : s
}
/** 任务题数：同样只数参与闯关的题 —— 备选不占题序，
 *  否则任务卡上写着 "7 题"、学生只见到 5 道，老师会以为题丢了。 */
function taskLiveCount(taskId: string): number {
  return (stages.value[taskId] || []).reduce(
    (n, st: any) =>
      n + (st.items || []).filter((it: any) => !it.deleted && !(it.tags || []).includes('variant')).length,
    0
  )
}

/** 阶段题数：只数真正参与闯关的题（备选不占题序） */
function liveItemCount(stage: number): number {
  const st = taskStages.value.find((x) => x.stage === stage)
  return ((st?.items || []) as any[]).filter(
    (it) => !it.deleted && !(it.tags || []).includes('variant')
  ).length
}

/** 备选自动生成：item_id -> queued|generating|done|failed。
 *  保存接口在题目内容变化时会删除旧备选并入队，这里轮询进度、完成后自动刷新。 */
const variantPending = ref<Record<string, string>>({})
let variantPolling = false

function handleVariantQueued(ids?: string[]): void {
  if (!ids?.length) return
  for (const id of ids) variantPending.value[id] = 'queued'
  void pollVariantStatus()
}

async function pollVariantStatus(): Promise<void> {
  if (variantPolling) return
  variantPolling = true
  try {
    while (Object.keys(variantPending.value).length) {
      await new Promise((r) => setTimeout(r, 4000))
      if (!Object.keys(variantPending.value).length) break
      const { statuses } = await getVariantStatus(courseId.value)
      let active = 0
      for (const id of Object.keys(variantPending.value)) {
        const st = statuses[id] || 'done'
        if (st === 'queued' || st === 'generating') {
          variantPending.value[id] = st
          active += 1
        } else {
          variantPending.value[id] = st
        }
      }
      if (!active) {
        const failed = Object.entries(variantPending.value)
          .filter(([, st]) => st === 'failed')
          .map(([id]) => id)
        variantPending.value = {}
        await load()
        flash(
          failed.length
            ? `${failed.length} 道题的备选生成失败，可点「一键补齐备选」重试`
            : '备选已生成：学生答错即可「换题重做」'
        )
        break
      }
    }
  } catch {
    /* 网络抖动：下一轮再查 */
  } finally {
    variantPolling = false
  }
}

const fillBusy = ref(false)

async function fillVariantsNow(): Promise<void> {
  if (!activeTaskId.value || fillBusy.value) return
  fillBusy.value = true
  try {
    const res = await fillVariants(courseId.value, activeTaskId.value)
    if (res.queued?.length) {
      handleVariantQueued(res.queued)
      flash(`已排队生成 ${res.queued.length} 道题的备选，完成后学生会拿到「换题重做」`)
    } else {
      flash('这个任务的题都已经有备选了')
    }
  } catch (e: any) {
    flash(e?.response?.data?.detail || e?.message || '补齐失败')
  } finally {
    fillBusy.value = false
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const p = await getAdminPack(courseId.value)
    courseName.value = p.course?.name || ''
    levels.value = JSON.parse(JSON.stringify(p.levels || []))
    stages.value = JSON.parse(JSON.stringify(p.stages || {}))
    abilityDims.value = (p as any).ability_dims || []
    outcomes.value = JSON.parse(JSON.stringify((p as any).outcomes || []))
    taskAbility.value = (p as any).task_ability || {}
    categories.value = (p as any).categories || {}
    if (!activeTaskId.value && tasks.value.length) activeTaskId.value = tasks.value[0].id
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '加载失败'
  } finally {
    loading.value = false
  }
}

async function loadReports() {
  try {
    const list = await listCourseReports(courseId.value)
    const map: Record<string, TaskReport> = {}
    for (const r of list || []) map[r.task_id] = r
    reports.value = map
  } catch {
    reports.value = {}
  }
}

// ---------------- 题目适应度（进化徽章，只读展示） ----------------
/** item_id -> 适应度统计。拉取失败就保持空：徽章与汇总条整体不渲染，编辑流程零影响 */
const fitnessMap = ref<Record<string, FitnessItemStats>>({})

/** 需变异题数：后端给了建议（suggestion 非空）的题 */
const mutationNeeded = computed(
  () => Object.values(fitnessMap.value).filter((s) => s.suggestion).length
)

/** band → 徽章文案与色调。untested / 无数据返回 null：不显示，不干扰未开考的题 */
function fitBadge(id: string): { label: string; cls: string; tip: string } | null {
  const s = fitnessMap.value[id]
  if (!s) return null
  const accPct = Math.round((Number(s.acc) || 0) * 100)
  const tip = `正确率 ${accPct}%（${s.attempts} 次作答）`
  if (s.band === 'too_easy') return { label: '淡出中', cls: 'lv-fit-easy', tip: `${tip} · 无区分度，已在选题时降权淡出` }
  if (s.band === 'too_hard') return { label: '建议简化变式', cls: 'lv-fit-hard', tip: `${tip} · 过难，可点「+ 备选」出更简单的变式` }
  if (s.band === 'healthy') return { label: '健康', cls: 'lv-fit-ok', tip: `${tip} · 区分度良好` }
  return null
}

async function loadFitness() {
  try {
    const r = await getFitnessStats(courseId.value)
    const map: Record<string, FitnessItemStats> = {}
    for (const it of r.items || []) map[it.item_id] = it
    fitnessMap.value = map
  } catch {
    fitnessMap.value = {} // 静默：适应度是只读参考，不能因为接口失败挡住编辑
  }
}

/** 生成 / 查看某个任务的 AI 学习报告 */
async function openReport(taskId: string) {
  const exist = reports.value[taskId]
  if (exist) {
    reportOpen.value = exist
    return
  }
  reportBusy.value = taskId
  try {
    const r = await generateTaskReport(courseId.value, taskId, true)
    if (r) {
      reports.value = { ...reports.value, [taskId]: r }
      reportOpen.value = r
    } else {
      flash('报告生成失败，可能这个任务还没有作答数据')
    }
  } catch (e: any) {
    flash(e?.response?.data?.detail || '报告生成失败')
  } finally {
    reportBusy.value = ''
  }
}

async function loadTypes() {
  try {
    const res = await getQuestionTypes()
    const list = (res as any).types || (res as any) || []
    types.value = list.map((t: any) => ({ id: t.id, label: t.label }))
  } catch {
    types.value = [
      { id: 'choice', label: '单选题' },
      { id: 'multi_choice', label: '多选题' },
      { id: 'judge', label: '判断题' },
      { id: 'fill_blank', label: '填空题' },
      { id: 'order', label: '排序题' },
      { id: 'line_match', label: '连线题' },
      { id: 'short_answer', label: '简答题' },
    ]
  }
}

function selectLevel(i: number) {
  activeLevelIdx.value = i
  const first = levels.value[i]?.tasks?.[0]
  if (first) {
    activeTaskId.value = first.id
    activeStage.value = 0
  }
}

/** 新增关卡：序号接在最后一位之后 */
async function addLevel() {
  const nextLv = levels.value.length ? Math.max(...levels.value.map((l) => l.lv)) + 1 : 1
  levels.value.push({
    lv: nextLv,
    title: `第 ${nextLv} 关`,
    description: '',
    goal: '',
    badge: '',
    stars: Math.min(5, nextLv),
    tasks: [],
  } as any)
  activeLevelIdx.value = levels.value.length - 1
  activeTaskId.value = ''
  try {
    await saveLevels(courseId.value, levels.value)
    flash(`已添加第 ${nextLv} 关，点上方名称可以改`)
  } catch (e: any) {
    flash(e?.response?.data?.detail || '保存失败')
  }
}

/** 改关卡名（失焦或回车时触发） */
async function renameLevel(name: string) {
  if (!activeLevel.value) return
  const t = String(name || '').trim()
  if (!t) return
  activeLevel.value.title = t
  try {
    await saveLevels(courseId.value, levels.value)
    flash('关卡名称已保存')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '保存失败')
  }
}

/** 删关卡：连同其下任务 */
async function removeLevel() {
  const lv = activeLevel.value
  if (!lv) return
  const taskIds = (lv.tasks || []).map((t) => t.id)
  // 最后一关也允许删：空课程是合法状态（学生端有空态引导）。
  // 旧实现用 `levels.length <= 1` 挡住，老师想清空重排时只能先加一关再删，很别扭。
  const last = levels.value.length <= 1
  if (!confirm(
    last
      ? `这是最后一关，删除后本课将没有任何关卡（学生端会显示空态）。\n\n「${lv.title}」及其下 ${taskIds.length} 个任务会一并移除，确定？`
      : `删除「${lv.title}」及其下 ${taskIds.length} 个任务？`
  )) return
  levels.value.splice(activeLevelIdx.value, 1)
  for (const tid of taskIds) delete stages.value[tid]
  activeLevelIdx.value = Math.max(0, activeLevelIdx.value - 1)
  const first = levels.value[activeLevelIdx.value]?.tasks?.[0]
  activeTaskId.value = first ? first.id : ''
  try {
    // 只保存 levels：后端 update_levels 会同步清掉这些任务的 stages / task_ability。
    // 原来这里再对已删除的任务逐个调 saveStages，接口 404「任务不存在」，
    // 界面就会在删除成功后弹「删除失败」，老师以为没删掉。
    await saveLevels(courseId.value, levels.value)
    flash('关卡已删除')
    await load()
  } catch (e: any) {
    flash(e?.response?.data?.detail || '删除失败')
  }
}

function selectTask(id: string) {
  activeTaskId.value = id
  const st = stages.value[id] || []
  activeStage.value = st.length ? st[0].stage : 0
}

/** 本关任务涉及到的能力维度（口径与学生端一致：覆盖了要求的维度就算命中） */
const levelDims = computed(() => {
  const set = new Set<string>()
  for (const t of tasks.value) {
    for (const d of Object.keys(taskAbility.value[t.id] || {})) set.add(d)
  }
  return set
})

/** 按 5C 分类汇总：每个目标被本关覆盖的百分比 */
const matchByCategory = computed(() => {
  const catMap = categories.value || {}
  // 只展示赛/证/研/岗四类。course（课程目标）在教师端没有决策价值，先不显示
  const HIDDEN = ['course']
  const order = (Object.keys(catMap).length
    ? Object.keys(catMap)
    : ['competition', 'certificate', 'research', 'position']
  ).filter((id) => !HIDDEN.includes(id))
  return order
    .map((id) => {
      const items = outcomes.value
        .filter((o) => (o.category || 'course') === id)
        .map((o) => {
          const req = Object.keys(o.requirements || {})
          const hit = req.filter((d) => levelDims.value.has(d)).length
          return { id: o.id, title: o.title, match: req.length ? Math.round((hit / req.length) * 100) : 0 }
        })
        .filter((o) => o.match > 0)
        .sort((a, b) => b.match - a.match)
        .slice(0, 2)
      return {
        id,
        label: catMap[id]?.label || id,
        icon: catMap[id]?.icon || '•',
        items,
      }
    })
    .filter((c) => c.items.length)
})

const dirtyGoal = ref(false)
function onGoalInput() {
  dirtyGoal.value = true
}

async function saveGoal() {
  if (!dirtyGoal.value) return
  try {
    await saveLevels(courseId.value, levels.value)
    dirtyGoal.value = false
    flash('目标已保存')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '保存失败')
  }
}

function newTaskId(): string {
  const lv = activeLevel.value
  if (!lv) return '1.1'
  const base = lv.lv
  let i = 1
  while (tasks.value.some((t) => t.id === `${base}.${i}`)) i += 1
  return `${base}.${i}`
}

/** 变式题：老师出一道，AI 生成同考点的变体（先预览，确认后才写入） */
const variantState = ref({
  open: false,
  itemId: '',
  srcStem: '',
  loading: false,
  items: [] as any[],
})

async function genVariants(it: any) {
  const stem = String(it?.payload?.stem || it?.payload?.question || '')
  variantState.value = { open: true, itemId: it.id, srcStem: stem, loading: true, items: [] }
  try {
    const r = await agentGenerateVariants(courseId.value, {
      task_id: activeTaskId.value,
      item_id: it.id,
      count: 2,
      difficulty: 0,
      apply: false,
    })
    variantState.value.items = r.variants || []
    if (!variantState.value.items.length) flash('模型没有生成可用变式，请重试')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '生成失败')
    variantState.value.open = false
  } finally {
    variantState.value.loading = false
  }
}

async function acceptVariants() {
  if (!variantState.value.items.length) return
  try {
    await agentGenerateVariants(courseId.value, {
      task_id: activeTaskId.value,
      item_id: variantState.value.itemId,
      accept: variantState.value.items,
      apply: true,
    })
    const n = variantState.value.items.length
    variantState.value.open = false
    await load()
    flash(`已存为这道题的 ${n} 道备选：学生做错后重进本关会自动换上`)
  } catch (e: any) {
    flash(e?.response?.data?.detail || '写入失败')
  }
}

async function addTask() {
  // 新课程 levels 是空的，原来这里直接 return —— 老师点 + 毫无反应且没有提示。
  // 先自动补一关，再加任务。
  if (!levels.value.length) {
    levels.value.push({
      lv: 1,
      title: '第一关',
      description: '',
      goal: '',
      badge: '',
      stars: 1,
      tasks: [],
    } as any)
    activeLevelIdx.value = 0
    flash('已自动创建第一关')
  }
  const lv = activeLevel.value
  if (!lv) return
  const id = newTaskId()
  lv.tasks = [
    ...(lv.tasks || []),
    {
      id,
      name: '新任务',
      description: '',
      reward: { base: 100, bonus: 0 },
      estimate_minutes: 15,
      knowledge_nodes: [],
    } as any,
  ]
  try {
    await saveLevels(courseId.value, levels.value)
    activeTaskId.value = id
    activeStage.value = 0
    flash('任务已添加，可在右上角改名字')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '添加失败')
  }
}

/** 任务上下移动：只交换数组顺序，不改 id（stages / 节点映射都按 id 挂） */
async function moveTask(idx: number, dir: -1 | 1) {
  const lv = activeLevel.value
  if (!lv) return
  const arr = [...(lv.tasks || [])]
  const j = idx + dir
  if (j < 0 || j >= arr.length) return
  const tmp = arr[idx]
  arr[idx] = arr[j]
  arr[j] = tmp
  lv.tasks = arr
  try {
    await saveLevels(courseId.value, levels.value)
    flash('顺序已保存')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '保存失败')
  }
}

async function removeTask(id: string) {
  const lv = activeLevel.value
  if (!lv) return
  if (!confirm(`删除任务 ${id}？该任务下的题目会一并移除。`)) return
  lv.tasks = (lv.tasks || []).filter((t) => t.id !== id)
  delete stages.value[id]
  try {
    // 同上：levels 保存后后端已清掉该任务的 stages，再调 saveStages 只会 404
    await saveLevels(courseId.value, levels.value)
    if (activeTaskId.value === id) activeTaskId.value = lv.tasks?.[0]?.id || ''
    flash('任务已删除')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '删除失败')
  }
}

async function renameTask(t: any, name: string) {
  t.name = name
  try {
    await saveLevels(courseId.value, levels.value)
  } catch {
    flash('重命名保存失败')
  }
}

// ---------------- 题目 ----------------
const PLACEHOLDER_STEM = '（待填写题干，点「编辑」修改）'

function blankPayload(type: string): any {
  // 题干必须非空：后端 validate_item 会拦空题干，导致点「添加题目」直接 422
  switch (type) {
    case 'choice':
      return { stem: PLACEHOLDER_STEM, options: ['选项一', '选项二'], answer: 0, explain: '' }
    case 'multi_choice':
      return { stem: PLACEHOLDER_STEM, options: ['选项一', '选项二'], answers: [0], explain: '' }
    case 'judge':
      return { stem: PLACEHOLDER_STEM, answer: true, explain: '' }
    case 'fill_blank':
      return { stem: PLACEHOLDER_STEM, blanks: [{ accept: ['答案'] }], explain: '' }
    case 'order':
      return { stem: PLACEHOLDER_STEM, items: ['第一步', '第二步'] }
    case 'line_match':
      return { stem: PLACEHOLDER_STEM, pairs: [{ left: '左项一', right: '右项一' }] }
    case 'short_answer':
      return { stem: PLACEHOLDER_STEM, rubric: [{ point: '要点一', score: 50 }], reference: '' }
    case 'table_design':
      return { stem: PLACEHOLDER_STEM, expected_columns: [{ name: 'id', type: 'bigint', pk: true, nullable: false }] }
    default:
      return { stem: PLACEHOLDER_STEM }
  }
}

/** 点题型 → 直接开弹窗编辑，保存后才落库（避免"列表下面悄悄多一条"没人发现） */
function createItem(type: string) {
  if (!activeTaskId.value) {
    flash('先选一个任务')
    return
  }
  isCreating.value = true
  editing.value = {
    id: '',
    type,
    title: types.value.find((t) => t.id === type)?.label || type,
    points: 100,
    payload: blankPayload(type),
    tags: [],
    draft: true,
  } as any
  editJson.value = JSON.stringify(editing.value.payload, null, 2)
  editMode.value = 'form'
}

/** 新建时预计落在第几题 */
const createIndexHint = computed(() => stageItems.value.length + 1)

/** 进入就地编辑（整题：题干 + 选项 + 答案 + 解析） */
function startInlineEdit(it: QuestionItem) {
  inlineEditId.value = it.id
}

/** 保存当前就地编辑的题目 */
async function saveInline(it: QuestionItem) {
  if (!activeTaskId.value) return
  inlineBusy.value = true
  try {
    const st = JSON.parse(JSON.stringify(stages.value[activeTaskId.value] || []))
    const target = st.find((s: StageDef) => s.stage === activeStage.value)
    const row = (target?.items || []).find((x: any) => x.id === it.id)
    if (!row) throw new Error('题目不存在')
    row.payload = JSON.parse(JSON.stringify(it.payload))
    row.title = it.title
    row.draft = !!it.draft
    const res = await saveStages(courseId.value, activeTaskId.value, st)
    inlineEditId.value = ''
    handleVariantQueued((res as any)?.variant_queued)
    flash('已保存')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '保存失败')
  } finally {
    inlineBusy.value = false
  }
}

/** 滚动到指定题目并短暂高亮 */
function scrollToItem(itemId: string) {
  highlightId.value = itemId
  nextTick(() => {
    const el = document.querySelector(`[data-item-id="${itemId}"]`)
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  })
  setTimeout(() => {
    if (highlightId.value === itemId) highlightId.value = ''
  }, 2600)
}

async function removeItem(it: QuestionItem) {
  if (!confirm('删除这道题？')) return
  try {
    await deleteItem(courseId.value, it.id)
    await load()
    selectTask(activeTaskId.value)
    flash('已删除')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '删除失败')
  }
}

function openEdit(it: QuestionItem) {
  editing.value = JSON.parse(JSON.stringify(it))
  editJson.value = JSON.stringify(editing.value.payload, null, 2)
  editMode.value = 'form'
}

function applyJson() {
  try {
    editing.value!.payload = JSON.parse(editJson.value)
    flash('JSON 已应用，记得保存')
  } catch {
    flash('JSON 格式有误')
  }
}

async function saveEdit() {
  if (!editing.value) return
  saving.value = true
  try {
    // ---- 新建：保存时才落库，落库后告诉老师它排第几 ----
    if (isCreating.value) {
      const tid = activeTaskId.value
      const stage = activeStage.value
      const pos = stageItems.value.length + 1
      const item = {
        ...editing.value,
        id: `${tid}-${stage}-${Date.now().toString(36).slice(-5)}`,
      } as any
      await addItem(courseId.value, tid, stage, item)
      await load()
      activeTaskId.value = tid
      activeStage.value = stage
      editing.value = null
      isCreating.value = false
      flash(`已添加到第 ${pos} 题`)
      scrollToItem(item.id)
      return
    }

    const st = JSON.parse(JSON.stringify(stages.value[activeTaskId.value] || []))
    const target = st.find((s: StageDef) => s.stage === activeStage.value)
    if (!target) throw new Error('阶段不存在')
    const idx = (target.items || []).findIndex((x) => x.id === editing.value!.id)
    if (idx < 0) throw new Error('题目不存在')
    target.items[idx] = { ...target.items[idx], ...editing.value } as QuestionItem
    const res = await saveStages(courseId.value, activeTaskId.value, st)
    handleVariantQueued((res as any)?.variant_queued)
    editing.value = null
    await load()
    selectTask(activeTaskId.value)
    flash('已保存')
  } catch (e: any) {
    flash(e?.response?.data?.detail || e?.message || '保存失败')
  } finally {
    saving.value = false
  }
}

// ---------------- AI 生成 ----------------
async function runAi() {
  if (!activeTask.value) return
  aiBusy.value = true
  try {
    await agentGenerateItems(courseId.value, {
      task_id: activeTaskId.value,
      type_id: aiType.value,
      count: aiCount.value,
      difficulty: aiDifficulty.value,
      knowledge_point: activeTask.value.knowledge_nodes?.[0] || activeTask.value.name,
      extra_hint: '',
      apply: true,
    } as any)
    await load()
    selectTask(activeTaskId.value)
    const last = taskStages.value[taskStages.value.length - 1]
    if (last) activeStage.value = last.stage
    aiOpen.value = false
    flash('AI 已生成题目，点题卡上的「放行」即可让学生看到')
  } catch (e: any) {
    flash(e?.response?.data?.detail || 'AI 生成失败')
  } finally {
    aiBusy.value = false
  }
}

const rendererFor = (type: string) => getRenderer(type)

// 综合目标是手输后单独保存的，离开前拦一下，避免切步骤就丢
onBeforeRouteLeave(() => {
  if (!dirtyGoal.value) return true
  return window.confirm('「综合目标」还有未保存的修改，离开后会丢失。\n\n确定离开吗？')
})

onMounted(async () => {  await loadTypes()
  await load()
  void loadFitness() // 只读展示：并行拉取，不阻塞编辑器加载
  await loadReports()
})
</script>

<template>
  <div class="lv-page theme-book">
    <header class="lv-head">
      <div class="lv-title">
        <button class="lv-back" type="button" @click="router.push(`/studio/${courseId}`)">←</button>
        <div>
          <div class="lv-course">{{ courseName || '未命名课程' }}</div>
          <div class="lv-sub">关卡与任务 · {{ levels.length }} 关</div>
        </div>
      </div>
      <div class="lv-ops">
        <!-- 阶段跳转统一交给下方 FlowSteps；顶栏只放本页操作，不再重复导航 -->
        <div class="lv-add-wrap">
          <button class="lv-btn lv-btn-add" type="button" :disabled="!activeTask" @click="showTypeMenu = !showTypeMenu">
            ＋ 添加题目
          </button>
          <div v-if="showTypeMenu" class="lv-type-menu">
            <div class="lv-type-menu-head">选择题型</div>
            <button
              v-for="t in types"
              :key="'m' + t.id"
              type="button"
              @click="showTypeMenu = false; createItem(t.id)"
            >{{ t.label }}</button>
          </div>
        </div>
        <button class="lv-btn" type="button" @click="aiOpen = true" :disabled="!activeTask">🤖 AI 出题</button>
        <button class="lv-btn lv-primary" type="button" @click="saveGoal" :disabled="!dirtyGoal">
          {{ dirtyGoal ? '保存改动' : '已保存' }}
        </button>
      </div>
    </header>

    <FlowSteps current="levels" />

    <div v-if="loading" class="lv-state">正在加载…</div>
    <div v-else-if="error" class="lv-state lv-err">{{ error }}</div>

    <div v-else class="lv-body">
      <!-- 左：这一关教什么 -->
      <aside class="lv-side">
        <div class="lv-side-tabs">
          <button
            class="lv-side-tab"
            :class="{ on: sideTab === 'intro' }"
            type="button"
            @click="sideTab = 'intro'"
          >关卡介绍</button>
          <button
            class="lv-side-tab"
            :class="{ on: sideTab === 'ai' }"
            type="button"
            @click="sideTab = 'ai'"
          >AI 助学</button>
        </div>

        <div v-show="sideTab === 'ai'" class="lv-ai-panel">
          <AIAssistantPanel
            v-if="activeTaskId"
            :task-id="activeTaskId"
            :course-id="courseId"
            :stage="activeStage"
          />
          <p v-else class="lv-empty">先从左边选一个任务，AI 才能给这一步的提示。</p>
        </div>

        <div v-show="sideTab === 'intro'">
        <div class="lv-level-nav">
          <button
            v-for="(lv, i) in levels"
            :key="lv.lv"
            class="lv-level-chip"
            :class="{ on: i === activeLevelIdx }"
            type="button"
            @click="selectLevel(i)"
          >
            L{{ lv.lv }} {{ lv.title }}
          </button>
          <button class="lv-level-add" type="button" title="添加新关卡" @click="addLevel">+</button>
          <span v-if="!levels.length" class="lv-level-empty">还没有关卡，点 + 新建第一关</span>
        </div>

        <!-- 当前关卡标题：直接改，失焦保存 -->
        <div v-if="activeLevel" class="lv-level-title-row">
          <span class="lv-level-tag">L{{ activeLevel.lv }}</span>
          <input
            class="lv-input lv-level-title"
            :value="activeLevel.title"
            placeholder="关卡名称"
            maxlength="20"
            @change="renameLevel(($event.target as HTMLInputElement).value)"
          />
          <button
            v-if="activeLevel"
            class="lv-level-del"
            type="button"
            title="删除本关（其下任务会一并移除）"
            @click="removeLevel"
          >✕</button>
        </div>

        <section class="lv-block">
          <div class="lv-block-head">
            <span>综合目标</span>
            <span v-if="dirtyGoal" class="lv-dirty">未保存</span>
          </div>
          <textarea
            v-if="activeLevel"
            v-model="activeLevel.goal"
            class="lv-textarea"
            rows="3"
            placeholder="这一关学完应该能做到什么"
            @input="onGoalInput"
          />
        </section>

        <section class="lv-block">
          <div class="lv-block-head">
            <span>本关包含 · {{ tasks.length }} 个任务</span>
            <button class="lv-plus" type="button" title="添加任务" @click="addTask">+</button>
          </div>
          <div class="lv-tasks">
            <div
              v-for="(t, i) in tasks"
              :key="t.id"
              class="lv-task"
              :class="{ on: t.id === activeTaskId }"
              @click="selectTask(t.id)"
            >
              <span class="lv-task-id">{{ t.id }}</span>
              <input
                class="lv-task-name"
                :value="t.name"
                @click.stop
                @change="renameTask(t, ($event.target as HTMLInputElement).value)"
              />
              <span class="lv-task-count">{{ taskLiveCount(t.id) }} 题</span>
              <span class="lv-task-move">
                <button
                  type="button" title="上移"
                  :disabled="i === 0"
                  @click.stop="moveTask(i, -1)"
                >↑</button>
                <button
                  type="button" title="下移"
                  :disabled="i === tasks.length - 1"
                  @click.stop="moveTask(i, 1)"
                >↓</button>
              </span>
              <button class="lv-task-del" type="button" @click.stop="removeTask(t.id)">✕</button>
            </div>
            <p v-if="!tasks.length" class="lv-empty">还没有任务，点右上角 + 添加</p>
          </div>
        </section>

        <!-- 本关能提升的 5C 匹配度（与学生端同一口径：覆盖了目标要求的维度即命中） -->
        <section v-if="matchByCategory.length" class="lv-block lv-match-block">
          <div class="lv-block-head">
            <span>本关卡能提升的匹配度</span>
            <span class="lv-report-hint">{{ levelDims.size }} 个维度</span>
          </div>
          <div class="lv-match-grid">
            <div v-for="c in matchByCategory" :key="'m' + c.id" class="lv-match-card">
              <div class="lv-match-head">{{ c.icon }} {{ c.label }}</div>
              <div v-for="o in c.items" :key="o.id" class="lv-match-row" :title="o.title">
                <span class="lv-match-title">{{ o.title }}</span>
                <b><FxNumber :value="Number(o.match)" suffix="%" /></b>
              </div>
            </div>
          </div>
        </section>

        <!-- AI 学习报告：跟着任务列表走，加一个任务就多一行 -->
        <section class="lv-block lv-report-block">
          <div class="lv-block-head">
            <span>AI 学习报告</span>
            <span class="lv-report-hint">{{ Object.keys(reports).length }} 份已生成</span>
          </div>
          <div class="lv-reports">
            <div
              v-for="t in tasks"
              :key="'rp' + t.id"
              class="lv-report-row"
              :class="{ has: !!reports[t.id] }"
              @click="openReport(t.id)"
            >
              <span class="lv-report-id">{{ t.id }}</span>
              <span class="lv-report-name">{{ t.name }}</span>
              <span v-if="reports[t.id]" class="lv-report-score">
                <FxNumber :value="Number(reports[t.id].composite ?? reports[t.id].score)" /> 分
              </span>
              <span v-else-if="reportBusy === t.id" class="lv-report-pending">生成中…</span>
              <span v-else class="lv-report-none">AI 报告</span>
            </div>
            <p v-if="!tasks.length" class="lv-empty">还没有任务</p>
          </div>
        </section>
        </div>
      </aside>

      <!-- 右：这一关练什么 -->
      <main class="lv-main">
        <div v-if="!activeTask" class="lv-state">左边选一个任务开始</div>
        <template v-else>
          <!-- 进化汇总条：suggestion 非空的题数，最需要老师出手的事放最上面 -->
          <div v-if="mutationNeeded" class="lv-fit-bar">
            <span class="lv-fit-bar-n">🧬 需变异 {{ mutationNeeded }} 题</span>
            <span class="lv-fit-bar-tip">
              正确率过高或过低的题已在选题时降权；点题卡「+ 备选」可人工生成变式
            </span>
          </div>

          <div class="lv-tabs">
            <button
              v-for="t in stageTabs"
              :key="t.stage"
              class="lv-tab"
              :class="{ on: t.stage === activeStage }"
              type="button"
              @click="activeStage = t.stage"
            >
              {{ t.title }}
              <span class="lv-tab-n">{{ liveItemCount(t.stage) }}</span>
            </button>
            <button
              v-if="draftCount"
              class="lv-draft-btn"
              type="button"
              :disabled="approveBusy"
              title="AI 生成的题默认草稿；这里一次放行本课所有阶段的待审题"
              @click="approveDraftsNow()"
            >
              本课待审 {{ draftCount }} 道 · 全部放行
            </button>
            <button
              class="lv-draft-btn"
              type="button"
              :disabled="fillBusy"
              title="给这个任务里还没有备选题的题，各自动生成 3 道变式（后台生成；完成前学生的「换题重做」暂时不可用）"
              @click="fillVariantsNow()"
            >
              {{ fillBusy ? '补齐中…' : '一键补齐备选' }}
            </button>
          </div>

          <div class="lv-question-list">
            <div
              v-for="(it, i) in stageItems"
              :key="it.id"
              class="lv-q"
              :class="{ hit: highlightId === it.id }"
              :data-item-id="it.id"
            >
              <div class="lv-q-head">
                <span class="lv-q-no">{{ i + 1 }}</span>
                <span class="lv-q-type">{{ it.title || it.type }}</span>
                <span class="lv-q-pts">{{ it.points }} 分</span>
                <button
                  v-if="it.draft"
                  class="lv-q-draft lv-q-draft-btn"
                  type="button"
                  :disabled="approveBusy"
                  title="放行这一道，学生端立即可见"
                  @click="approveDraftsNow([it.id])"
                >草稿 · 放行</button>
                <span
                  v-if="(it.tags || []).includes('variant')"
                  class="lv-q-variant"
                  title="变式题：只在学生做错这道题后，从「同类再练」里出现，不占正常闯关题序"
                >变式</span>
                <span
                  v-if="variantPending[it.id] && variantPending[it.id] !== 'done' && variantPending[it.id] !== 'failed'"
                  class="lv-q-ai-pending"
                  title="后台正在生成 3 道备选题，完成后学生答错即可「换题重做」"
                >备选生成中…</span>
                <span
                  v-else-if="variantPending[it.id] === 'failed'"
                  class="lv-q-ai-failed"
                >备选生成失败</span>
                <!-- 进化徽章：真实作答算出来的适应度分带；接口失败或题目无作答时不渲染 -->
                <span
                  v-if="fitBadge(it.id)"
                  class="lv-q-fit"
                  :class="fitBadge(it.id)!.cls"
                  :title="fitBadge(it.id)!.tip"
                >{{ fitBadge(it.id)!.label }}</span>
                <span class="lv-q-ops">
                  <button type="button" @click="startInlineEdit(it)" title="就地编辑，不弹窗">编辑</button>
                  <button type="button" class="variant" @click="genVariants(it)" title="考点不变、情境变。存为这道题的备选，不占闯关题序；学生做错这道题后重进本关会被换成备选，防止照抄上次答案">+ 备选</button>
                  <button type="button" class="danger" @click="removeItem(it)">删除</button>
                </span>
              </div>
              <div class="lv-q-body">
                <!-- 就地编辑：卡片原地变表单，老师就在学生看到的这个位置上改 -->
                <div v-if="inlineEditId === it.id" class="lv-inline">
                  <ItemForm :item="it" />
                  <div class="lv-inline-actions">
                    <button class="lv-btn lv-primary" type="button" :disabled="inlineBusy" @click="saveInline(it)">
                      {{ inlineBusy ? '保存中…' : '保存' }}
                    </button>
                    <button class="lv-btn" type="button" @click="inlineEditId = ''">取消</button>
                  </div>
                </div>
                <div v-else class="lv-q-view q-holo">
                  <component
                    :is="rendererFor(it.type)"
                    v-if="rendererFor(it.type)"
                    :item="it"
                    :model-value="undefined"
                    :disabled="true"
                  />
                  <pre v-else class="lv-q-raw">{{ JSON.stringify(it.payload, null, 2) }}</pre>
                </div>
              </div>

              <!-- 备选：这道题的变式，不占题序，学生答错后重进本关自动换上 -->
              <div v-if="variantMap[it.id]?.length" class="lv-alts">
                <div class="lv-alts-head">
                  <span class="lv-alts-tag">备选 {{ variantMap[it.id].length }}</span>
                  <span class="lv-alts-tip">
                    这道题做错后重进本关，会自动换成其中一道（同考点、换情境，防止照抄上次答案）
                  </span>
                  <button class="lv-alts-toggle" type="button" @click="toggleAlts(it.id)">
                    {{ openAlts.includes(it.id) ? '收起' : '查看' }}
                  </button>
                </div>
                <ul v-if="openAlts.includes(it.id)" class="lv-alts-list">
                  <li v-for="(v, vi) in variantMap[it.id]" :key="v.id" class="lv-alt">
                    <span class="lv-alt-no">备选 {{ vi + 1 }}</span>
                    <span v-if="v.generated_by === 'variant-agent'" class="lv-alt-ai" title="AI 自动生成，可删除后重生成">AI</span>
                    <p class="lv-alt-stem">{{ altStem(v) }}</p>
                    <button class="lv-alt-del" type="button" title="删除这道备选" @click="removeItem(v)">
                      删除
                    </button>
                  </li>
                </ul>
              </div>
            </div>

            <div v-if="!stageItems.length" class="lv-q-empty">
              这个阶段还没有题目
            </div>
          </div>

          <!-- 手动添加只留顶部工具条这一处；这里只保留"不想手写"的 AI 出口 -->
          <div class="lv-add-row">
            <span class="lv-add-label">不想手写？</span>
            <button class="lv-type-btn lv-type-ai" type="button" @click="aiOpen = true">🤖 让 AI 按本关目标出题</button>
          </div>
        </template>
      </main>
    </div>

    <!-- 题目编辑 -->
    <!-- 变式题预览：确认后才写入，避免模型一次生成就污染题库 -->
    <div v-if="variantState.open" class="lv-mask" @click.self="variantState.open = false">
      <div class="lv-modal lv-variant-modal">
        <header class="lv-modal-head">
          <b>变式题预览</b>
          <button class="lv-btn" type="button" @click="variantState.open = false">关闭</button>
        </header>
        <div class="lv-variant-body">
          <p class="lv-variant-src">原题：{{ variantState.srcStem.slice(0, 60) }}{{ variantState.srcStem.length > 60 ? '…' : '' }}</p>
          <p v-if="variantState.loading" class="lv-variant-loading">正在生成同考点的变式…</p>
          <div v-for="(v, i) in variantState.items" :key="v.id" class="lv-variant-one">
            <div class="lv-variant-no">变式 {{ i + 1 }}</div>
            <p class="lv-variant-stem">{{ v.payload.stem }}</p>
            <ul v-if="v.payload.options?.length" class="lv-variant-opts">
              <li v-for="(o, j) in v.payload.options" :key="j">
                <span class="lv-variant-opt-key">{{ String.fromCharCode(65 + j) }}</span>{{ o }}
              </li>
            </ul>
            <p v-if="v.why_variant" class="lv-variant-why">变在哪：{{ v.why_variant }}</p>
          </div>
          <button
            class="lv-btn lv-primary lv-variant-ok"
            type="button"
            :disabled="variantState.loading || !variantState.items.length"
            @click="acceptVariants"
          >保存为这道题的备选（{{ variantState.items.length }} 道）</button>
        </div>
      </div>
    </div>

    <div v-if="editing" class="lv-mask" @click.self="editing = null; isCreating = false">
      <div class="lv-modal">
        <header class="lv-modal-head">
          <div>
            <b>{{ isCreating ? '新建题目 · ' + (editing.title || editing.type) : (editing.title || editing.type) }}</b>
            <span v-if="!isCreating" class="lv-modal-id">{{ editing.id }}</span>
            <span v-else class="lv-modal-id">保存后落在第 {{ createIndexHint }} 题</span>
          </div>
          <div class="lv-modal-ops">
            <button class="lv-btn" type="button" @click="editMode = editMode === 'form' ? 'json' : 'form'">
              {{ editMode === 'form' ? 'JSON 视图' : '表单视图' }}
            </button>
            <button class="lv-btn lv-primary" type="button" :disabled="saving" @click="saveEdit">
              {{ saving ? '保存中…' : isCreating ? '添加到第 ' + createIndexHint + ' 题' : '保存' }}
            </button>
            <button class="lv-btn" type="button" @click="editing = null; isCreating = false">关闭</button>
          </div>
        </header>

        <div class="lv-modal-body">
          <template v-if="editMode === 'form'">
            <label class="lv-field">
              <span>题干</span>
              <textarea v-model="editing.payload.stem" class="lv-input" rows="3" />
            </label>

            <template v-if="editing.type === 'choice' || editing.type === 'multi_choice'">
              <div class="lv-field">
                <span>选项（点圆点设为正确答案）</span>
                <div v-for="(opt, i) in editing.payload.options" :key="i" class="lv-opt">
                  <button
                    class="lv-opt-mark"
                    :class="{ on: editing.type === 'choice' ? editing.payload.answer === i : (editing.payload.answers || []).includes(i) }"
                    type="button"
                    @click="
                      editing.type === 'choice'
                        ? (editing.payload.answer = i)
                        : ((editing.payload.answers = editing.payload.answers || []),
                          editing.payload.answers.includes(i)
                            ? editing.payload.answers.splice(editing.payload.answers.indexOf(i), 1)
                            : editing.payload.answers.push(i))
                    "
                  >{{ 'ABCDEFGH'[i] }}</button>
                  <input v-model="editing.payload.options[i]" class="lv-input" />
                  <button class="lv-opt-del" type="button" @click="editing!.payload.options.splice(i, 1)">✕</button>
                </div>
                <button class="lv-btn lv-btn-sm" type="button" @click="editing!.payload.options.push('')">+ 选项</button>
              </div>
            </template>

            <template v-else-if="editing.type === 'judge'">
              <label class="lv-field">
                <span>正确答案</span>
                <select v-model="editing.payload.answer" class="lv-input">
                  <option :value="true">正确</option>
                  <option :value="false">错误</option>
                </select>
              </label>
            </template>

            <template v-else-if="editing.type === 'fill_blank'">
              <div class="lv-field">
                <span>可接受答案（每空一组，逗号分隔）</span>
                <div v-for="(b, i) in editing.payload.blanks" :key="i" class="lv-opt">
                  <span class="lv-opt-mark on">{{ i + 1 }}</span>
                  <input
                    class="lv-input"
                    :value="(b.accept || []).join(', ')"
                    @change="b.accept = ($event.target as HTMLInputElement).value.split(',').map((x) => x.trim()).filter(Boolean)"
                  />
                  <button class="lv-opt-del" type="button" @click="editing!.payload.blanks.splice(i, 1)">✕</button>
                </div>
                <button class="lv-btn lv-btn-sm" type="button" @click="editing!.payload.blanks.push({ accept: [''] })">+ 空</button>
              </div>
            </template>

            <template v-else-if="editing.type === 'order'">
              <div class="lv-field">
                <span>正确顺序（每行一项）</span>
                <textarea
                  class="lv-input"
                  rows="4"
                  :value="(editing.payload.items || []).join('\n')"
                  @change="editing!.payload.items = ($event.target as HTMLTextAreaElement).value.split('\n').map((x) => x.trim()).filter(Boolean)"
                />
              </div>
            </template>

            <template v-else-if="editing.type === 'short_answer'">
              <label class="lv-field">
                <span>参考答案</span>
                <textarea v-model="editing.payload.reference" class="lv-input" rows="3" />
              </label>
              <div class="lv-field">
                <span>评分点</span>
                <div v-for="(r, i) in editing.payload.rubric" :key="i" class="lv-opt">
                  <input v-model="r.point" class="lv-input" placeholder="评分点描述" />
                  <input v-model.number="r.score" class="lv-input lv-score" type="number" />
                  <button class="lv-opt-del" type="button" @click="editing!.payload.rubric.splice(i, 1)">✕</button>
                </div>
                <button class="lv-btn lv-btn-sm" type="button" @click="editing!.payload.rubric.push({ point: '', score: 25 })">+ 评分点</button>
              </div>
            </template>

            <p v-else class="lv-hint">这个题型用「JSON 视图」编辑最快。</p>

            <label class="lv-field">
              <span>解析</span>
              <textarea v-model="editing.payload.explain" class="lv-input" rows="2" />
            </label>
          </template>

          <template v-else>
            <textarea v-model="editJson" class="lv-input lv-json" rows="18" spellcheck="false" />
            <div class="lv-json-ops">
              <button class="lv-btn" type="button" @click="applyJson">应用到表单</button>
              <span class="lv-hint">保存前记得先应用</span>
            </div>
          </template>
        </div>
      </div>
    </div>

    <!-- AI 学习报告 -->
    <div v-if="reportOpen" class="lv-mask" @click.self="reportOpen = null">
      <div class="lv-modal">
        <header class="lv-modal-head">
          <div>
            <b>AI 学习报告</b>
            <span class="lv-modal-id">{{ reportOpen.task_id }}</span>
          </div>
          <button class="lv-btn" type="button" @click="reportOpen = null">关闭</button>
        </header>
        <div class="lv-modal-body">
          <div class="lv-report-metrics">
            <div class="lv-metric fx-pop" :style="{ '--fx-i': 0 }"><b><FxNumber :value="Number(reportOpen.score)" /></b><span>答题得分</span></div>
            <div class="lv-metric fx-pop" :style="{ '--fx-i': 1 }"><b><FxNumber :value="Number(reportOpen.answered)" />/{{ reportOpen.total }}</b><span>已答/总题</span></div>
            <div class="lv-metric fx-pop" :style="{ '--fx-i': 2 }"><b><FxNumber :value="Number(reportOpen.wrong_count ?? 0)" /></b><span>错误次数</span></div>
            <div class="lv-metric lv-metric-hi fx-pop" :style="{ '--fx-i': 3 }"><b><FxNumber :value="Number(reportOpen.composite ?? reportOpen.score)" /></b><span>综合评分</span></div>
          </div>
          <div class="lv-report-text">{{ reportOpen.report_text || '暂无报告正文' }}</div>
        </div>
      </div>
    </div>

    <!-- AI 出题 -->
    <div v-if="aiOpen" class="lv-mask" @click.self="aiOpen = false">
      <div class="lv-modal lv-modal-sm">
        <header class="lv-modal-head">
          <b>AI 出题</b>
          <button class="lv-btn" type="button" @click="aiOpen = false">关闭</button>
        </header>
        <div class="lv-modal-body">
          <label class="lv-field">
            <span>题型</span>
            <select v-model="aiType" class="lv-input">
              <option v-for="t in types" :key="t.id" :value="t.id">{{ t.label }}</option>
            </select>
          </label>
          <label class="lv-field">
            <span>数量</span>
            <input v-model.number="aiCount" class="lv-input" type="number" min="1" max="10" />
          </label>
          <label class="lv-field">
            <span>难度（1 基础 ~ 5 综合）</span>
            <input v-model.number="aiDifficulty" class="lv-input" type="number" min="1" max="5" />
          </label>
          <p class="lv-hint">
            出题会参考任务「{{ activeTask?.name }}」的知识点。生成的题先进草稿，在题目卡上点「放行」后学生才可见。
          </p>
          <button class="lv-btn lv-primary lv-full" type="button" :disabled="aiBusy" @click="runAi">
            {{ aiBusy ? '生成中，约 15 秒…' : '开始生成' }}
          </button>
        </div>
      </div>
    </div>

    <transition name="lv-fade">
      <div v-if="toast" class="lv-toast">{{ toast }}</div>
    </transition>
  </div>
</template>

<style scoped>
/* P0-7：scoped 蓝青变量 → 全局 token 别名（视觉规范 §2.8.1） */
.lv-page {
  --ink: var(--ink-900);
  --line: var(--paper-400);
  --brand: var(--paper-accent, #0c8599);
  --brand2: var(--paper-500);
  height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--paper-200);
  color: var(--ink);
  font-size: 13px;
  font-family: var(--font-sans);
}
.lv-head {
  display: flex; align-items: center; justify-content: space-between;
  min-height: 56px; padding: 0 var(--sp-6);
  background: var(--paper-50); border-bottom: 1px solid var(--line);
}
.lv-title { display: flex; align-items: center; gap: 10px; }
.lv-back {
  border: 1px solid var(--line); background: var(--paper-50); width: 30px; height: 30px;
  border-radius: var(--r-sm); cursor: pointer; font-size: 15px; color: var(--ink-500);
}
.lv-course { font-size: 17px; font-weight: 700; }
.lv-sub { font-size: 12px; color: var(--ink-400); margin-top: 2px; }
.lv-ops { display: flex; gap: 8px; align-items: center; }
/* 待审草稿：就地放行，不再跳「审核中心」 */
.lv-draft-btn {
  margin-left: auto; flex: 0 0 auto;
  border: 1px solid var(--warn); border-radius: 999px;
  background: var(--warn-soft); color: var(--warn);
  padding: 6px 14px; cursor: pointer; font-size: 12px; font-weight: 600;
}
.lv-draft-btn:hover:not(:disabled) { background: var(--warn); color: #fff; }
.lv-draft-btn:disabled { opacity: 0.5; cursor: default; }
.lv-btn {
  border: 1px solid var(--line); background: var(--paper-100); color: var(--ink);
  padding: 7px 14px; border-radius: var(--r-sm); cursor: pointer; font-size: 13px;
}
.lv-btn:disabled { opacity: 0.5; cursor: default; }
.lv-primary { background: var(--seal); border-color: var(--seal); color: var(--paper-50); font-weight: 600; }
.lv-add-wrap { position: relative; }
.lv-btn-add { font-weight: 600; }
.lv-type-menu {
  position: absolute; right: 0; top: calc(100% + 6px); z-index: 30;
  min-width: 168px; background: var(--paper-50); border: 1px solid var(--paper-400);
  border-radius: var(--r-lg); box-shadow: var(--shadow-3);
  padding: 6px; display: flex; flex-direction: column; gap: 2px;
}
.lv-type-menu-head { font-size: 11px; color: var(--ink-500); padding: 4px 8px 6px; }
.lv-type-menu button {
  border: none; background: transparent; text-align: left; padding: 7px 10px;
  border-radius: var(--r-sm); cursor: pointer; font-size: 12.5px; color: var(--ink-700);
}
.lv-type-menu button:hover { background: var(--brand-soft); color: var(--brand-deep); }
.lv-full { width: 100%; margin-top: 8px; }
.lv-btn-sm { padding: 5px 10px; font-size: 12px; }

.lv-body { flex: 1; display: flex; min-height: 0; }
.lv-state { padding: 40px; text-align: center; color: var(--ink-500); }
.lv-err { color: var(--danger); }

.lv-side {
  width: 320px; flex: 0 0 320px; background: var(--paper-50);
  border-right: 1px solid var(--line); padding: 12px; overflow: auto;
}
.lv-side-tabs { display: flex; gap: 6px; margin-bottom: 12px; }
.lv-side-tab {
  flex: 1; padding: 7px 0; border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: transparent; cursor: pointer; font-size: 12.5px; color: var(--ink-500);
}
.lv-side-tab.on { background: var(--brand-soft); border-color: var(--brand); color: var(--brand-deep); font-weight: 600; }
/* 组件根节点是 height:100%，父容器必须给确定高度，否则输入框被裁掉 */
.lv-ai-panel { height: calc(100vh - 170px); min-height: 420px; display: flex; flex-direction: column; }

.lv-level-nav { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
.lv-level-add {
  width: 30px; height: 30px; border-radius: var(--r-sm); cursor: pointer;
  border: 1px dashed var(--paper-400); background: transparent;
  color: var(--ink-500); font-size: 16px; line-height: 1;
}
.lv-level-add:hover { border-color: var(--brand); color: var(--brand); }
.lv-level-empty { align-self: center; font-size: 12px; color: var(--ink-400); }
.lv-level-title-row { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
/* L1 序号：印章徽记（视觉规范 §2.8.3） */
.lv-level-tag {
  font-size: 11px; color: var(--paper-50); background: var(--seal);
  border-radius: var(--r-seal); padding: 2px 7px; flex: 0 0 auto;
  font-family: var(--font-serif); letter-spacing: 1px;
}
.lv-level-title { flex: 1; min-width: 0; font-weight: 600; }
.lv-level-del {
  border: none; background: transparent; color: var(--danger);
  cursor: pointer; font-size: 12px; flex: 0 0 auto;
}
/* 关卡 chip：未选中 ghost 形制，选中 brand-soft + brand 边（视觉规范 §2.8.3） */
.lv-level-chip {
  border: 1px solid var(--paper-400); background: transparent; border-radius: var(--r-sm);
  padding: 6px 9px; font-size: 12px; cursor: pointer; color: var(--ink-500);
}
.lv-level-chip.on { background: var(--brand-soft); border-color: var(--brand); color: var(--brand-deep); }

.lv-block { margin-bottom: 18px; }
.lv-block-head {
  display: flex; align-items: center; justify-content: space-between;
  font-size: 12px; color: var(--ink-500); margin-bottom: 7px;
}
.lv-dirty { color: var(--warn); }
.lv-plus {
  width: 22px; height: 22px; border-radius: var(--r-sm); border: 1px solid var(--paper-400);
  background: transparent; cursor: pointer; color: var(--brand); font-size: 14px; line-height: 1;
}
.lv-textarea, .lv-input {
  width: 100%; border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  padding: 7px 10px; font-size: 13px; color: var(--ink); background: var(--paper-50);
  outline: none; font-family: inherit;
}
.lv-textarea:focus, .lv-input:focus { border-color: var(--brand); box-shadow: var(--ring-focus); }

.lv-tasks { display: flex; flex-direction: column; gap: 6px; }
.lv-task {
  display: flex; align-items: center; gap: 6px; padding: 7px 8px;
  border: 1px solid var(--line); border-radius: var(--r-sm); cursor: pointer; background: var(--paper-50);
}
/* 选中：brand-soft 底 + 左缘 3px brand（对齐 journey 的左缘线手法，视觉规范 §2.8.4） */
.lv-task.on { border-color: var(--brand); background: var(--brand-soft); border-left-width: 3px; }
.lv-task-id { font-size: 11px; color: var(--brand); flex: 0 0 auto; font-family: var(--font-serif); letter-spacing: 0.5px; }
.lv-task-name {
  flex: 1; min-width: 0; border: none; background: transparent;
  font-size: 12.5px; color: var(--ink); outline: none;
}
.lv-task-count {
  font-size: 11px; color: var(--ink-500); flex: 0 0 auto;
  font-family: var(--font-serif); font-variant-numeric: tabular-nums;
}
.lv-task-move { display: none; gap: 2px; flex: 0 0 auto; }
.lv-task:hover .lv-task-move { display: inline-flex; }
.lv-task-move button {
  width: 18px; height: 18px; padding: 0; line-height: 1;
  border: 1px solid var(--paper-400); background: transparent; border-radius: var(--r-sm);
  font-size: 11px; color: var(--ink-500); cursor: pointer;
}
.lv-task-move button:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); }
.lv-task-move button:disabled { opacity: 0.35; cursor: default; }
.lv-task .lv-task-del {
  border: none; background: transparent; color: var(--danger); cursor: pointer;
  opacity: 1; font-size: 12px;
}
.lv-empty { font-size: 12px; color: var(--ink-400); margin: 4px 0; }

/* 5C 匹配度 */
.lv-match-block { border-top: 1px dashed var(--line); padding-top: 12px; }
.lv-match-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.lv-match-card {
  border: 1px solid var(--paper-400); border-radius: var(--r-md); padding: 8px 9px;
  background: var(--paper-50); min-width: 0;
}
.lv-match-head { font-size: 11.5px; color: var(--ink-500); margin-bottom: 6px; }
.lv-match-row {
  display: flex; align-items: baseline; gap: 6px;
  font-size: 11.5px; color: var(--ink-700); margin-bottom: 4px;
}
.lv-match-title { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lv-match-row b { color: var(--brand); font-variant-numeric: tabular-nums; flex: 0 0 auto; }

/* AI 学习报告 */
.lv-report-block { border-top: 1px dashed var(--line); padding-top: 12px; }
.lv-report-hint { font-size: 11px; color: var(--ink-500); }
.lv-reports { display: flex; flex-direction: column; gap: 4px; }
.lv-report-row {
  display: flex; align-items: center; gap: 6px;
  padding: 6px 8px; border-radius: var(--r-sm); cursor: pointer; font-size: 12px;
  background: var(--paper-100); color: var(--ink-400); border: 1px solid transparent;
}
.lv-report-row:hover { border-color: var(--paper-400); }
.lv-report-row.has { background: var(--paper-100); color: var(--ok); }
.lv-report-id { font-size: 11px; color: var(--ink-500); flex: 0 0 auto; }
.lv-report-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lv-report-none { font-size: 11px; color: var(--ink-500); flex: 0 0 auto; }
.lv-report-score { font-weight: 600; flex: 0 0 auto; font-variant-numeric: tabular-nums; }
.lv-report-pending { font-size: 11px; color: var(--warn); flex: 0 0 auto; }

/* 报告弹窗指标：数字 numeral 衬线（视觉规范 §2.8.8） */
.lv-report-metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 14px; }
.lv-metric { background: var(--paper-100); border: 1px solid var(--paper-400); border-radius: var(--r-md); padding: 10px; text-align: center; }
.lv-metric b { display: block; font-size: 20px; color: var(--brand); font-family: var(--font-serif); font-variant-numeric: tabular-nums; }
.lv-metric span { font-size: 11px; color: var(--ink-400); }
.lv-metric-hi { border-color: var(--seal); }
.lv-metric-hi b { color: var(--seal); }
.lv-report-text { white-space: pre-wrap; line-height: 1.75; font-size: 13px; color: var(--ink-700); }

.lv-main { flex: 1; overflow: auto; padding: 14px 20px 40px; }
.lv-tabs { display: flex; gap: 8px; margin-bottom: 14px; }
.lv-tab {
  border: 1px solid var(--paper-400); background: var(--paper-50); border-radius: var(--r-sm) var(--r-sm) 0 0;
  padding: 8px 18px; cursor: pointer; font-size: 13px; color: var(--ink-500);
  border-bottom-color: transparent;
}
.lv-tab.on { background: var(--paper-50); border-color: var(--brand); color: var(--brand-deep); font-weight: 600; }
/* 颜色对齐全局徽章组件规则（theme-book.css §3.4：ink-500），scoped 旧值 ink-400 本就无效 */
.lv-tab-n { margin-left: 6px; font-size: 11px; color: var(--ink-500); }

.lv-question-list { display: flex; flex-direction: column; gap: 12px; }
.lv-q { background: var(--paper-50); border: 1px solid var(--line); border-radius: var(--r-md); overflow: hidden; }
.lv-q.hit {
  box-shadow: 0 0 0 2px var(--brand), var(--shadow-2);
  transition: box-shadow 0.25s;
}
.lv-q-head {
  display: flex; align-items: center; gap: 8px;
  padding: 8px 12px; background: var(--brand-soft); border-bottom: 1px solid var(--paper-400);
  font-size: 12px;
}
/* 题卡编号：seal 印章（视觉规范 §2.8.6） */
.lv-q-no {
  width: 20px; height: 20px; border-radius: var(--r-seal); background: var(--seal); color: var(--paper-50);
  display: grid; place-items: center; font-size: 11px; font-family: var(--font-serif);
}
.lv-q-type { color: var(--ink-500); }
.lv-q-pts { color: var(--ink-400); }
.lv-q-draft { color: var(--warn); background: var(--warn-soft); padding: 1px 6px; border-radius: var(--r-seal); }
.lv-q-draft-btn { border: 1px dashed var(--warn); cursor: pointer; font: inherit; font-size: 11px; line-height: 1.5; }
.lv-q-draft-btn:hover:not(:disabled) { background: var(--warn); color: #fff; }
.lv-q-draft-btn:disabled { opacity: 0.5; cursor: default; }
.lv-q-variant { color: var(--brand-deep); background: var(--brand-soft); padding: 1px 6px; border-radius: var(--r-seal); }
.lv-q-ops { margin-left: auto; display: flex; gap: 6px; }
.lv-q-ops button {
  border: 1px solid var(--paper-400); background: transparent; border-radius: var(--r-sm);
  padding: 3px 9px; cursor: pointer; font-size: 12px; color: var(--ink-500);
}
.lv-q-ops button:hover { background: var(--brand-soft); border-color: var(--brand); color: var(--brand-deep); }
.lv-q-ops .danger { color: var(--danger); border-color: var(--danger); background: var(--danger-soft); }
.lv-q-ops .danger:hover { background: var(--danger); border-color: var(--danger); color: var(--paper-50); }
.lv-q-body { padding: 10px 14px; }
.lv-q-raw { font-size: 11px; color: var(--ink-500); margin: 0; white-space: pre-wrap; }
.lv-q-view { cursor: text; border-radius: var(--r-sm); }
/* 备选区：挂在原题卡片底部，用虚线区分「这不是阶段里的又一道题」 */
.lv-alts {
  margin: 0 14px 12px; padding: 8px 10px;
  border: 1px dashed var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-100, var(--brand-soft));
}
.lv-alts-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12px; }
.lv-alts-tag {
  flex: 0 0 auto; padding: 1px 7px; border-radius: var(--r-seal);
  background: var(--brand); color: var(--paper-50); font-size: 11px; letter-spacing: 0.04em;
}
.lv-alts-tip { color: var(--ink-400); min-width: 0; }
.lv-alts-toggle {
  margin-left: auto; border: 1px solid var(--paper-400); background: transparent;
  border-radius: var(--r-sm); padding: 2px 8px; font-size: 12px; color: var(--ink-500); cursor: pointer;
}
.lv-alts-toggle:hover { border-color: var(--brand); color: var(--brand-deep); background: var(--paper-50); }
.lv-alts-list { list-style: none; margin: 8px 0 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.lv-alt {
  display: flex; align-items: flex-start; gap: 8px;
  padding: 6px 8px; background: var(--paper-50); border-radius: var(--r-sm);
}
.lv-alt-no { flex: 0 0 auto; font-size: 11px; color: var(--brand-deep); font-weight: 600; padding-top: 1px; }
/* AI 备选徽标：自动生成 ≠ 老师审过，明示出处，老师随时可删 */
.lv-alt-ai {
  flex: 0 0 auto; font-size: 10px; font-weight: 700; padding: 0 5px;
  border-radius: var(--r-pill); border: 1px solid rgba(180, 83, 9, 0.4);
  color: #92400e; background: rgba(255, 247, 237, 0.9);
}
/* 后台生成进度徽标：琥珀色 = 进行中的事，别用红色吓老师 */
.lv-q-ai-pending {
  flex: 0 0 auto; font-size: 11px; padding: 1px 8px; border-radius: var(--r-pill);
  border: 1px solid rgba(180, 83, 9, 0.35); color: #92400e; background: var(--warn-soft);
  animation: lv-pulse 1.6s ease-in-out infinite;
}
.lv-q-ai-failed {
  flex: 0 0 auto; font-size: 11px; padding: 1px 8px; border-radius: var(--r-pill);
  border: 1px solid rgba(220, 38, 38, 0.4); color: #b91c1c; background: var(--danger-soft);
}
/* 进化徽章（题目适应度，只读）：灰 = 无区分度淡出中 / 琥珀 = 过难建议简化变式 / 绿 = 健康 */
.lv-q-fit {
  flex: 0 0 auto; font-size: 11px; line-height: 1.5; padding: 1px 8px;
  border-radius: var(--r-pill); border: 1px solid transparent; cursor: default;
}
.lv-fit-easy { color: var(--ink-500); background: var(--paper-300); border-color: var(--paper-400); }
.lv-fit-hard { color: #92400e; background: var(--warn-soft); border-color: rgba(180, 83, 9, 0.35); }
.lv-fit-ok { color: var(--ok); background: var(--ok-soft); border-color: rgba(var(--ok-rgb), 0.3); }

/* 需变异汇总条：面板顶部琥珀提示，只读不挡操作 */
.lv-fit-bar {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  margin-bottom: 12px; padding: 8px 12px;
  border: 1px dashed rgba(180, 83, 9, 0.4); border-radius: var(--r-md);
  background: var(--warn-soft);
}
.lv-fit-bar-n { flex: 0 0 auto; font-size: 12.5px; font-weight: 600; color: #92400e; }
.lv-fit-bar-tip { font-size: 12px; font-weight: 400; color: var(--ink-500); }
@keyframes lv-pulse { 50% { opacity: 0.55; } }

.lv-alt-stem { flex: 1; min-width: 0; margin: 0; font-size: 12px; color: var(--ink-700); line-height: 1.55; }
.lv-alt-del {
  flex: 0 0 auto; border: 1px solid var(--paper-400); background: transparent;
  border-radius: var(--r-sm); padding: 1px 7px; font-size: 11px; color: var(--ink-500); cursor: pointer;
}
.lv-alt-del:hover { border-color: var(--danger); color: var(--danger); background: var(--danger-soft); }
.lv-q-view:hover { outline: 1px dashed var(--paper-500); outline-offset: 4px; }
.lv-inline-text { font-size: 13.5px; line-height: 1.6; }
.lv-inline-tip { font-size: 11px; color: var(--ink-500); margin-top: 4px; }
.lv-inline-actions {
  display: flex; gap: 8px; margin-top: 12px;
  padding-top: 10px; border-top: 1px dashed var(--line);
}
.lv-q-empty {
  padding: 26px; text-align: center; color: var(--ink-400);
  border: 1px dashed var(--paper-400); border-radius: var(--r-md); background: var(--paper-50);
}

.lv-add-row {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin-top: 16px; padding: 12px; border: 1px dashed var(--paper-400);
  border-radius: var(--r-md); background: var(--paper-50);
}
.lv-add-label { font-size: 12px; color: var(--ink-500); }
.lv-type-btn {
  border: 1px solid var(--paper-400); background: transparent; border-radius: var(--r-sm);
  padding: 6px 12px; cursor: pointer; font-size: 12.5px; color: var(--ink-500);
}
.lv-type-btn:hover { border-color: var(--brand); color: var(--brand-deep); background: var(--brand-soft); }
.lv-type-ai { border-style: dashed; }

.lv-mask {
  position: fixed; inset: 0; background: rgba(var(--ink-rgb), 0.4);
  backdrop-filter: blur(3px);
  display: flex; align-items: center; justify-content: center; z-index: 3000; padding: 20px;
}
.lv-modal {
  width: min(760px, 96vw); max-height: 90vh; background: var(--paper-50);
  border: 1px solid var(--paper-400); border-radius: var(--r-lg); display: flex; flex-direction: column; overflow: hidden;
  box-shadow: var(--shadow-modal);
}
.lv-modal-sm { width: min(420px, 94vw); }
.lv-variant-modal { width: min(620px, 94vw); }
.lv-variant-body { padding: 14px 16px 16px; max-height: 70vh; overflow: auto; }
/* 变式预览：引用区形制（paper-300 底 + paper-500 左缘，视觉规范 §2.8.7） */
.lv-variant-src {
  font-size: 11.5px; color: var(--ink-500); margin: 0 0 12px;
  padding: 7px 10px; background: var(--paper-300); border-left: 3px solid var(--paper-500);
}
.lv-variant-loading { font-size: 12.5px; color: var(--ink-500); text-align: center; padding: 18px 0; }
.lv-variant-one {
  border: 1px solid var(--paper-400); border-radius: var(--r-seal); padding: 10px 12px; margin-bottom: 10px;
  background: var(--paper-50);
}
.lv-variant-no {
  font-size: 10.5px; font-weight: 700; color: var(--seal); letter-spacing: 0.6px; margin-bottom: 6px;
}
.lv-variant-stem { font-size: 12.5px; line-height: 1.65; color: var(--ink-900); margin: 0 0 8px; }
.lv-variant-opts { list-style: none; margin: 0 0 8px; padding: 0; }
.lv-variant-opts li { font-size: 12px; line-height: 1.8; color: var(--ink-700); display: flex; gap: 6px; }
.lv-variant-opt-key {
  flex: 0 0 16px; height: 16px; border-radius: var(--r-seal); background: var(--paper-100);
  font-size: 10px; display: grid; place-items: center; color: var(--ink-500);
}
.lv-variant-why {
  font-size: 11px; color: var(--ink-500); margin: 0; padding-top: 6px; border-top: 1px dotted var(--paper-300);
}
.lv-variant-ok { width: 100%; margin-top: 4px; }

.lv-modal-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 12px 16px; border-bottom: 1px solid var(--line);
}
.lv-modal-id { margin-left: 8px; font-size: 11px; color: var(--ink-400); }
.lv-modal-ops { display: flex; gap: 8px; }
.lv-modal-body { padding: 16px; overflow: auto; }

/* 表单规范：字段间距 sp-4、label 600（视觉规范 §2.8.7） */
.lv-field { display: block; margin-bottom: var(--sp-4); }
.lv-field > span { display: block; font-size: 12px; font-weight: 600; color: var(--ink-500); margin-bottom: 5px; }
.lv-opt { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.lv-opt-mark {
  width: 24px; height: 24px; flex: 0 0 24px; border-radius: var(--r-seal);
  border: 1px solid var(--paper-400); background: var(--paper-50); cursor: pointer;
  font-size: 11px; color: var(--ink-500);
}
.lv-opt-mark.on { background: var(--seal); border-color: var(--seal); color: var(--paper-50); }
.lv-opt-del { border: none; background: transparent; color: var(--danger); cursor: pointer; }
.lv-score { width: 90px; flex: 0 0 90px; }
.lv-json { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 12px; }
.lv-json-ops { display: flex; align-items: center; gap: 10px; margin-top: 8px; }
.lv-hint { font-size: 12px; color: var(--ink-400); margin: 6px 0; }

.lv-toast {
  position: fixed; left: 50%; bottom: 26px; transform: translateX(-50%);
  background: rgba(var(--ink-rgb), 0.92); color: var(--paper-50); padding: 9px 18px;
  border-radius: var(--r-sm); font-size: 13px; z-index: 4000;
}
.lv-fade-enter-active, .lv-fade-leave-active { transition: opacity 0.2s; }
.lv-fade-enter-from, .lv-fade-leave-to { opacity: 0; }
</style>
