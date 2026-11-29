<script setup lang="ts">
/**
 * 5C 专区（教师）——课程目标库的可视化编辑台。
 *
 * 为什么把「审核放行」这一步撤了：
 *   AI 出的题在关卡任务里本来就落成草稿、老师当场就能改，
 *   单独占一步"审核"等于让老师为了放行再走一遍重复劳动。
 *   放行动作挪进关卡任务（那里有「待审 N 道」的入口），这一步腾给 5C ——
 *   它是"这门课到底通向哪"的顶层设计，比逐题放行更值得占一个流程位。
 *
 * 5C = 课程 / 竞赛 / 证书 / 科研 / 岗位。每条目标挂几个"能力门槛"
 * （哪个能力维度要达到多少分），学生端的能力页与学情看板都按这套口径算达成度。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  Award,
  BookOpen,
  Briefcase,
  Check,
  FlaskConical,
  Globe,
  Link2,
  Loader2,
  Plus,
  Sparkles,
  Square,
  Trash2,
  Trophy,
  X,
  Zap,
} from 'lucide-vue-next'
import FlowSteps from '@/components/studio/FlowSteps.vue'
import {
  agentOutcomeSuggest,
  cancelFiveCDiscover,
  getAdminPack,
  getFiveCDiscover,
  getFiveCDiscoverLatest,
  saveOutcomes,
  startFiveCDiscover,
  type AbilityDim,
  type FiveCEntry,
  type FiveCJob,
  type OutcomeItem,
} from '@/api/admin'

const route = useRoute()
const courseId = computed(() => String(route.params.courseId || ''))

/** 5C 形制与能力页同源：学科包只存 label/desc，图标与色由前端固定 */
const C5_STYLE: Record<string, { icon: any; color: string; en: string }> = {
  course: { icon: BookOpen, color: '#2a4ecc', en: 'COURSE' },
  competition: { icon: Trophy, color: '#b45309', en: 'COMPETITION' },
  certificate: { icon: Award, color: '#15803d', en: 'CERTIFICATE' },
  research: { icon: FlaskConical, color: '#0e7490', en: 'RESEARCH' },
  position: { icon: Briefcase, color: '#475569', en: 'POSITION' },
}
const FALLBACK_ORDER = ['course', 'competition', 'certificate', 'research', 'position']
/** 5C 的固定含义：课程包没写 categories 也要能画全五栏（通用模版，不依赖某门课的配置） */
const STD_LABEL: Record<string, string> = {
  course: '课程', competition: '竞赛', certificate: '证书', research: '科研', position: '岗位',
}
const STD_DESC: Record<string, string> = {
  course: '进阶课程 / 先修后续 / 考研方向',
  competition: '学科竞赛 / 级别与主办单位',
  certificate: '职业资格 / 1+X 认证',
  research: '科研方向 / 大创与课题',
  position: '目标岗位 / 任职要求',
}

const loading = ref(true)
const error = ref('')
const toast = ref('')
const saving = ref(false)
const dirty = ref(false)
const aiBusy = ref(false)

const courseName = ref('')
const dims = ref<AbilityDim[]>([])
const catMeta = ref<Record<string, any>>({})
const items = ref<OutcomeItem[]>([])
const selId = ref('')

function flash(msg: string) {
  toast.value = msg
  setTimeout(() => {
    if (toast.value === msg) toast.value = ''
  }, 2600)
}

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v))
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const p = await getAdminPack(courseId.value)
    courseName.value = p.course?.name || ''
    dims.value = (p.ability_dims || []) as AbilityDim[]
    catMeta.value = (p.categories || {}) as any
    items.value = clone((p.outcomes || []) as OutcomeItem[])
    selId.value = items.value[0]?.id || ''
    dirty.value = false
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '加载失败'
  } finally {
    loading.value = false
  }
}

// ---------------- 看板 ----------------
const catIds = computed(() => {
  // 永远先摆齐 5C 五栏（课/赛/证/研/岗），再挂课程自定义的额外分类。
  // 以前是"课程包写了哪几类就画几栏"，缺 course 的课直接少一栏，看着像坏了。
  const extra = Object.keys(catMeta.value).filter((k) => !FALLBACK_ORDER.includes(k))
  return FALLBACK_ORDER.concat(extra)
})

const cols = computed(() =>
  catIds.value.map((id, i) => {
    const style = C5_STYLE[id] || { icon: BookOpen, color: '#5f6b80', en: id.toUpperCase() }
    const list = items.value.filter((o) => o.category === id)
    return {
      id,
      no: String(i + 1).padStart(2, '0'),
      label: catMeta.value[id]?.label || STD_LABEL[id] || id,
      desc: catMeta.value[id]?.desc || STD_DESC[id] || '',
      color: style.color,
      icon: style.icon,
      en: style.en,
      list,
    }
  }),
)

const sel = computed(() => items.value.find((o) => o.id === selId.value) || null)
const selCat = computed(() => {
  const id = sel.value?.category
  if (!id) return null
  const c = cols.value.find((x) => x.id === id)
  return c ? { label: c.label, color: c.color, en: c.en } : null
})
/** 已被别处用来卡门槛最多的维度（侧栏给个"常用维度"提示） */
const dimName = (id: string) => dims.value.find((d) => d.id === id)?.name || id
const reqRows = computed<Array<{ key: string; need: number; weight: number }>>(() => {
  const o = sel.value
  if (!o) return []
  return Object.keys(o.requirements || {}).map((k) => ({
    key: k,
    need: Number(o.requirements[k]) || 0,
    weight: Number((o.weights || {})[k] ?? 1) || 1,
  }))
})

const totalItems = computed(() => items.value.length)
const usedDims = computed(() => {
  const s = new Set<string>()
  for (const o of items.value) Object.keys(o.requirements || {}).forEach((k) => s.add(k))
  return s.size
})

// ---------------- 编辑 ----------------
function pick(id: string) {
  selId.value = id
}

function touch() {
  dirty.value = true
}

function addItem(cat: string) {
  const n = items.value.length + 1
  const it: OutcomeItem = {
    id: `o${Date.now().toString(36)}${n}`,
    category: cat,
    title: '',
    desc: '',
    meta: '',
    requirements: {},
    weights: {},
  }
  items.value.push(it)
  selId.value = it.id
  touch()
}

function removeItem(id: string) {
  const i = items.value.findIndex((o) => o.id === id)
  if (i < 0) return
  const title = items.value[i].title || id
  if (!confirm(`删除 5C 目标「${title}」？\n\n删除后还要点「保存」才会写入课程包；在此之前可以刷新页面放弃本次修改。`)) return
  items.value.splice(i, 1)
  if (selId.value === id) selId.value = items.value[Math.max(0, i - 1)]?.id || ''
  touch()
}

function addReq() {
  const o = sel.value
  if (!o) return
  const free = dims.value.find((d) => !(d.id in (o.requirements || {})))
  if (!free) {
    flash('所有能力维度都已经挂上了')
    return
  }
  o.requirements[free.id] = 80
  o.weights = o.weights || {}
  o.weights[free.id] = 1
  touch()
}

function removeReq(key: string) {
  const o = sel.value
  if (!o) return
  delete o.requirements[key]
  if (o.weights) delete o.weights[key]
  touch()
}

/** 换维度 = 把门槛值挪到新 key 上（直接改 select 的 key 做不到） */
function changeDim(oldKey: string, newKey: string) {
  const o = sel.value
  if (!o || !newKey || newKey === oldKey) return
  const need = o.requirements[oldKey]
  const w = (o.weights || {})[oldKey]
  delete o.requirements[oldKey]
  if (o.weights) delete o.weights[oldKey]
  o.requirements[newKey] = need ?? 80
  o.weights = o.weights || {}
  o.weights[newKey] = w ?? 1
  touch()
}

// ---------------- 保存 ----------------
function validate(): string {
  for (const o of items.value) {
    if (!o.title.trim()) return '有一条目标还没写标题'
    if (!o.category) return `「${o.title}」没有分类`
    const keys = Object.keys(o.requirements || {})
    if (!keys.length) return `「${o.title}」至少要挂一个能力门槛`
    for (const k of keys) {
      const v = Number(o.requirements[k])
      if (!Number.isFinite(v) || v < 0 || v > 100) return `「${o.title}」的门槛要在 0~100 之间`
      if (!dims.value.some((d) => d.id === k)) return `「${o.title}」引用了不存在的能力维度 ${k}`
    }
    for (const [k, w] of Object.entries(o.weights || {})) {
      const v = Number(w)
      if (!Number.isFinite(v) || v < 0.05 || v > 3) return `「${o.title}」的权重 ${k} 要在 0.05~3 之间`
    }
  }
  return ''
}

async function save() {
  if (saving.value) return
  const bad = validate()
  if (bad) {
    flash(bad)
    return
  }
  saving.value = true
  try {
    const payload: OutcomeItem[] = items.value.map((o) => ({
      id: o.id,
      category: o.category,
      title: o.title.trim(),
      desc: (o.desc || '').trim(),
      meta: (o.meta || '').trim(),
      requirements: o.requirements || {},
      weights: o.weights || {},
      provenance: o.provenance ?? null,
    }))
    await saveOutcomes(courseId.value, payload)
    dirty.value = false
    flash(`已保存 ${payload.length} 条 5C 目标`)
  } catch (e: any) {
    flash(e?.response?.data?.detail || e?.message || '保存失败')
  } finally {
    saving.value = false
  }
}

// ---------------- AI 建议 ----------------
async function suggest() {
  if (aiBusy.value) return
  aiBusy.value = true
  try {
    const r: any = await agentOutcomeSuggest(courseId.value, 3, false)
    const list: any[] = r?.proposal || []
    if (!list.length) {
      flash('模型这次没有给出可用条目，稍后再试')
      return
    }
    const have = new Set(items.value.map((o) => o.title.trim()))
    let n = 0
    for (const raw of list) {
      const title = String(raw?.title || '').trim()
      if (!title || have.has(title)) continue
      have.add(title)
      items.value.push({
        id: String(raw?.id || `ai-${Date.now().toString(36)}-${n}`),
        category: String(raw?.category || 'course'),
        title,
        desc: String(raw?.desc || ''),
        meta: String(raw?.meta || ''),
        requirements: clone(raw?.requirements || {}),
        weights: clone(raw?.weights || {}),
        provenance: raw?.provenance ?? { agent: 'outcome-agent', confidence: 'low' },
      })
      n += 1
    }
    touch()
    flash(n ? `已并入 ${n} 条 AI 建议（还没保存，逐条改完再存）` : '建议和现有条目都重复，没有并入')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '生成建议失败（模型网关可能没配置）')
  } finally {
    aiBusy.value = false
  }
}

// ---------------- 联网调研（作业制，边跑边出结果） ----------------
/**
 * 一次调研要两三分钟：十几组联网检索 + 4 次模型归类 + 1 次门槛映射。
 * 后端把它跑成作业、前端轮询，所以这里是"看着它长出来"而不是转圈等：
 *   ① 检索到的链接实时进「命中链接」
 *   ② 每归完一类，卡片直接并进对应那一栏（带「新」角标，未保存）
 *   ③ 门槛是最后一步映射的，并进来的条目会在那时补上 requirements
 */
const subjectInput = ref('')
const perCat = ref(3)
const job = ref<FiveCJob | null>(null)
const jobMin = ref(false)
const starting = ref(false)
/** 本次调研新并入的条目 id（卡片上标「新」，保存后自然消失） */
const newIds = ref<Set<string>>(new Set())
const logsRef = ref<HTMLElement | null>(null)
let timer: number | undefined

/** 日志是追加式的：不跟到底的话，最新一行永远在可视区外 */
watch(
  () => job.value?.logs.length || 0,
  async () => {
    await nextTick()
    const el = logsRef.value
    if (el) el.scrollTop = el.scrollHeight
  },
)

/** 空栏也说话：让老师看到这一类是在排队、检索、还是归类 */
function colEmptyText(cat: string): string {
  const j = job.value
  if (!j || j.status !== 'running') return '还没有这一类目标'
  const st = j.cats?.[cat]?.status || 'pending'
  if (st === 'searching') return '正在检索…'
  if (st === 'searched') return '材料已就绪，等待归类'
  if (st === 'structuring') return '模型归类中…'
  if (st === 'failed') return '这一类没搜到结果'
  return '排队中…'
}

const STEP_ORDER = ['search', 'analyze', 'map', 'done']
const jobRunning = computed(() => job.value?.status === 'running')
const jobStatusText = computed(() => {
  const j = job.value
  if (!j) return ''
  if (j.status === 'running') return `已检索 ${j.stats.links} 条链接，归出 ${j.stats.items} 条`
  if (j.status === 'done') return `完成 · ${j.stats.items} 条已加入看板（未保存）`
  if (j.status === 'cancelled') return '已停止，已归出的条目仍留在看板里'
  return j.error || '调研失败'
})

function stepState(id: string): 'pending' | 'active' | 'done' {
  const j = job.value
  if (!j) return 'pending'
  const cur = STEP_ORDER.indexOf(j.step)
  const i = STEP_ORDER.indexOf(id)
  if (j.status === 'done') return 'done'
  if (j.status !== 'running') return i < cur ? 'done' : 'pending'
  return i < cur ? 'done' : i === cur ? 'active' : 'pending'
}

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

/** 跑的过程中把新条目并进草稿区；门槛后到就补齐，不覆盖老师已经改过的值 */
function mergeEntries(list: FiveCEntry[]) {
  if (!list?.length) return
  const byTitle = new Map(items.value.map((o) => [o.title.trim(), o]))
  let added = 0
  for (const e of list) {
    const title = String(e.title || '').trim()
    if (!title) continue
    const srcUrls = (e.source_urls || []).filter((u) => /^https?:/i.test(u))
    const hit = byTitle.get(title)
    if (hit) {
      // 同一个条目第二次到达 = 门槛映射完的那一轮
      if (Object.keys(e.requirements || {}).length) {
        hit.requirements = { ...(e.requirements || {}) }
        hit.weights = { ...(e.weights || {}) }
      }
      if (srcUrls.length) {
        hit.provenance = {
          ...(hit.provenance || {}),
          source_urls: srcUrls,
          evidence: e.evidence || hit.provenance?.evidence || '',
        }
      }
      continue
    }
    const it: OutcomeItem = {
      id: e.id || `rs-${Date.now().toString(36)}-${items.value.length}`,
      category: e.category,
      title,
      desc: e.desc || '',
      meta: e.meta || '',
      requirements: { ...(e.requirements || {}) },
      weights: { ...(e.weights || {}) },
      provenance: {
        agent: 'outcome-agent/research',
        researched_at: new Date().toISOString().slice(0, 10),
        source_urls: srcUrls,
        evidence: e.evidence || '',
        confidence: (e.confidence as any) || 'medium',
      },
    }
    items.value.push(it)
    byTitle.set(title, it)
    newIds.value.add(it.id)
    added += 1
  }
  if (added) {
    dirty.value = true
    if (!selId.value) selId.value = items.value[items.value.length - 1].id
  }
}

function stopPolling() {
  if (timer) {
    window.clearInterval(timer)
    timer = undefined
  }
}

function applyState(st: FiveCJob) {
  job.value = st
  mergeEntries(st.items)
  if (st.status !== 'running') {
    stopPolling()
    if (st.status === 'done') flash(`调研完成，${st.stats.items} 条已加入看板，确认后保存`)
    else if (st.status === 'error') flash(st.error || '调研失败')
  }
}

async function pollOnce() {
  const j = job.value
  if (!j) return stopPolling()
  try {
    const r = await getFiveCDiscover(courseId.value, j.id)
    applyState(r.state)
  } catch {
    stopPolling()
    flash('调研作业断了（后端可能重启过），重新发起即可')
  }
}

function startPolling() {
  stopPolling()
  timer = window.setInterval(pollOnce, 1500)
}

async function startDiscover() {
  if (starting.value) return
  starting.value = true
  try {
    const r = await startFiveCDiscover(courseId.value, subjectInput.value.trim(), perCat.value)
    jobMin.value = false
    applyState(r.state)
    startPolling()
    if (r.reused) flash('这门课已经有一个调研在跑，接着看同一个进度')
  } catch (e: any) {
    flash(e?.response?.data?.detail || e?.message || '启动调研失败')
  } finally {
    starting.value = false
  }
}

async function stopDiscover() {
  const j = job.value
  if (!j) return
  try {
    await cancelFiveCDiscover(courseId.value, j.id)
  } catch {
    /* 停不掉也无所谓，前端不再轮询即可 */
  }
  stopPolling()
  job.value = { ...j, status: 'cancelled' }
  flash('已停止（已归出的条目留着，可以继续改）')
}

onMounted(async () => {
  await load()
  subjectInput.value = courseName.value
  // 刷新页面时把还在跑的作业接回来（后端重启过就没有了，忽略即可）
  try {
    const r = await getFiveCDiscoverLatest(courseId.value)
    const st = r?.state
    if (!st) return
    job.value = st
    // 接着上次的"调研对象"，别让输入框显示成课程名（和上面那行对不上）
    if (st.subject) subjectInput.value = st.subject
    if (st.status === 'running') {
      jobMin.value = false
      mergeEntries(st.items)
      startPolling()
    } else {
      jobMin.value = true
    }
  } catch {
    /* 没有历史作业 */
  }
})

onBeforeUnmount(stopPolling)
</script>

<template>
  <div class="fc">
    <FlowSteps current="fivec" />

    <header class="fc-head">
      <div class="fc-title">
        <div class="fc-eyebrow">5C OUTCOMES</div>
        <h1>5C 目标库</h1>
        <p class="fc-sub">
          {{ courseName || '课程' }} ·
          <b>{{ totalItems }}</b> 条目标 ·
          覆盖 <b>{{ usedDims }}</b>/{{ dims.length }} 个能力维度
        </p>
      </div>
      <div class="fc-ops">
        <button class="fc-btn" type="button" :disabled="aiBusy || loading" @click="suggest">
          <Sparkles :size="14" /> {{ aiBusy ? '生成中…' : 'AI 补建议' }}
        </button>
        <!-- 调研跑到"映射门槛"之前，条目还没有 requirements，这时存也存不进去 -->
        <button
          class="fc-btn fc-primary" type="button"
          :disabled="saving || !dirty || jobRunning"
          :title="jobRunning ? '等调研把能力门槛映射完再保存' : ''"
          @click="save"
        >
          {{ saving ? '保存中…' : jobRunning ? '调研中…' : dirty ? '保存修改' : '已保存' }}
        </button>
      </div>
    </header>

    <!-- 联网调研：检索 → 归类 → 映射门槛 → 并进看板，全程可见 -->
    <section class="fc-flow" :class="{ 'is-run': jobRunning }">
      <header class="fc-flow-head">
        <span class="fc-flow-badge"><Zap :size="13" /></span>
        <div class="fc-flow-t">
          <b>联网调研 · 课赛证研岗</b>
          <span v-if="!job">搜真实岗位 / 竞赛 / 证书 / 科研方向，边跑边归进下面四栏</span>
          <span v-else>{{ job.subject }} · {{ jobStatusText }}</span>
        </div>

        <div v-if="!jobRunning" class="fc-flow-ops">
          <label class="fc-flow-field">
            调研对象
            <input v-model="subjectInput" class="fc-flow-input" placeholder="默认课程名，可填学科/教材名" />
          </label>
          <label class="fc-flow-field">
            每类
            <select v-model.number="perCat" class="fc-flow-input is-sel">
              <option :value="2">2 条</option>
              <option :value="3">3 条</option>
              <option :value="4">4 条</option>
              <option :value="5">5 条</option>
            </select>
          </label>
          <button class="fc-btn fc-primary" type="button" :disabled="starting" @click="startDiscover">
            <Loader2 v-if="starting" class="fc-spin" :size="14" />
            <Globe v-else :size="14" />
            {{ job ? '重新调研' : '开始联网检索分析' }}
          </button>
        </div>
        <div v-else class="fc-flow-ops">
          <span class="fc-flow-pct">{{ job?.pct }}%</span>
          <button class="fc-btn" type="button" @click="stopDiscover">
            <Square :size="11" /> 停止
          </button>
          <button class="fc-btn" type="button" @click="jobMin = !jobMin">
            {{ jobMin ? '展开' : '收起' }}
          </button>
        </div>
      </header>

      <div class="fc-flow-bar"><i :style="{ width: (job?.pct || 0) + '%' }" /></div>

      <div v-if="job && !jobMin" class="fc-flow-body">
        <ol class="fc-steps">
          <li v-for="st in job.steps" :key="st.id" class="fc-step" :class="stepState(st.id)">
            <i class="fc-step-dot"><Check v-if="stepState(st.id) === 'done'" :size="9" /></i>
            <b>{{ st.label }}</b>
            <span>{{ st.hint }}</span>
            <em v-if="st.id === 'search' && job.stats.links">{{ job.stats.links }} 链接</em>
            <em v-if="st.id === 'analyze' && job.stats.items">{{ job.stats.items }} 条</em>
          </li>
        </ol>

        <div class="fc-flow-grid">
          <div class="fc-pane">
            <div class="fc-pane-head">
              实时日志 <span>{{ job.stats.queries }} 次检索</span>
            </div>
            <ul ref="logsRef" class="fc-logs">
              <li v-for="(l, i) in job.logs.slice(-40)" :key="i" :class="'is-' + l.kind">{{ l.text }}</li>
              <li v-if="!job.logs.length" class="is-idle">准备中…</li>
            </ul>
          </div>
          <div class="fc-pane">
            <div class="fc-pane-head">
              命中链接 <span>{{ job.links.length }} 条</span>
            </div>
            <ul class="fc-links">
              <li v-for="(l, i) in job.links.slice().reverse()" :key="i">
                <a :href="l.url" target="_blank" rel="noopener" :title="l.title">{{ l.title || l.url }}</a>
                <i>{{ l.host }}</i>
              </li>
              <li v-if="!job.links.length" class="is-idle">还没有命中链接</li>
            </ul>
          </div>
        </div>
      </div>
    </section>

    <div v-if="loading" class="fc-state">正在加载 5C 目标库…</div>
    <div v-else-if="error" class="fc-state fc-err">{{ error }}</div>

    <div v-else class="fc-body">
      <section class="fc-board" :class="{ 'has-side': !!sel }" :style="{ '--n': cols.length }">
        <article v-for="c in cols" :key="c.id" class="fc-col">
          <div class="fc-col-top" :style="{ background: c.color }" />
          <header class="fc-col-head">
            <span class="fc-col-no" :style="{ color: c.color }">{{ c.no }}</span>
            <component :is="c.icon" :size="15" :style="{ color: c.color }" />
            <span class="fc-col-label">{{ c.label }}</span>
            <span class="fc-col-count">{{ c.list.length }}</span>
          </header>
          <p class="fc-col-desc">{{ c.desc || c.en }}</p>

          <div class="fc-cards">
            <button
              v-for="o in c.list"
              :key="o.id"
              type="button"
              class="fc-card"
              :class="{ on: o.id === selId, 'is-new': newIds.has(o.id) }"
              :style="{ '--c': c.color }"
              @click="pick(o.id)"
            >
              <i v-if="newIds.has(o.id)" class="fc-new">新</i>
              <span class="fc-card-title">{{ o.title || '（未命名）' }}</span>
              <span v-if="o.desc" class="fc-card-desc">{{ o.desc }}</span>
              <span class="fc-card-foot">
                <i
                  v-for="(v, k) in o.requirements"
                  :key="k"
                  class="fc-chip"
                  :title="`${dimName(String(k))} 需达到 ${v}`"
                >{{ dimName(String(k)) }} ≥ {{ v }}</i>
                <i v-if="!Object.keys(o.requirements || {}).length" class="fc-chip is-empty">未挂门槛</i>
              </span>
            </button>
            <p v-if="!c.list.length" class="fc-col-empty">{{ colEmptyText(c.id) }}</p>
            <button class="fc-add" type="button" @click="addItem(c.id)">
              <Plus :size="13" /> 添加一条
            </button>
          </div>
        </article>
      </section>

      <!-- 右侧编辑抽屉：没选中就不占地方，看板可以铺满 -->
      <aside v-if="sel" class="fc-side">
        <template v-if="sel">
          <header class="fc-side-head">
            <span class="fc-tag" :style="{ color: selCat?.color, borderColor: selCat?.color }">
              {{ selCat?.label }}
            </span>
            <button class="fc-x" type="button" title="收起" @click="selId = ''">
              <X :size="14" />
            </button>
          </header>

          <div class="fc-field">
            <label>目标名称</label>
            <input v-model="sel.title" class="fc-input" placeholder="如 2026 OceanBase 数据库大赛" @input="touch" />
          </div>

          <div class="fc-field">
            <label>一句话说明</label>
            <textarea v-model="sel.desc" class="fc-input fc-area" rows="2" placeholder="这条目标考什么" @input="touch" />
          </div>

          <div class="fc-field">
            <label>备注（级别 / 颁发机构 / 学分）</label>
            <input v-model="sel.meta" class="fc-input" placeholder="国家级 · 教育部" @input="touch" />
          </div>

          <div v-if="(sel.provenance?.source_urls || []).length" class="fc-field">
            <label>来源 <span class="fc-hint">调研时抓到的页面</span></label>
            <div class="fc-srcs">
              <a
                v-for="(u, i) in (sel.provenance?.source_urls || [])"
                :key="i" :href="u" target="_blank" rel="noopener"
              >
                <Link2 :size="11" /> {{ hostOf(u) }}
              </a>
            </div>
            <p v-if="sel.provenance?.evidence" class="fc-evidence">{{ sel.provenance.evidence }}</p>
          </div>

          <div class="fc-field">
            <label>
              能力门槛
              <span class="fc-hint">达到这个分数即视为命中这条目标</span>
            </label>
            <div class="fc-reqs">
              <div v-for="r in reqRows" :key="r.key" class="fc-req">
                <select
                  class="fc-input fc-sel"
                  :value="r.key"
                  @change="changeDim(r.key, ($event.target as HTMLSelectElement).value)"
                >
                  <option v-for="d in dims" :key="d.id" :value="d.id">{{ d.name }}</option>
                </select>
                <input
                  class="fc-input fc-num"
                  type="number" min="0" max="100"
                  :value="sel.requirements[r.key]"
                  @input="sel.requirements[r.key] = Number(($event.target as HTMLInputElement).value); touch()"
                />
                <input
                  class="fc-input fc-num is-w"
                  type="number" step="0.1" min="0.05" max="3"
                  :value="(sel.weights || {})[r.key]"
                  :title="'权重（0.05~3）'"
                  @input="sel.weights[r.key] = Number(($event.target as HTMLInputElement).value); touch()"
                />
                <button class="fc-x" type="button" title="移除这个维度" @click="removeReq(r.key)">
                  <X :size="13" />
                </button>
              </div>
              <button class="fc-add is-flat" type="button" @click="addReq">
                <Plus :size="13" /> 加一个维度
              </button>
            </div>
            <p class="fc-legend">门槛 0~100 · 右侧小框是权重（默认 1.0）</p>
          </div>

          <footer class="fc-side-foot">
            <button class="fc-btn is-danger" type="button" @click="removeItem(sel.id)">
              <Trash2 :size="13" /> 删除
            </button>
            <button
              class="fc-btn fc-primary" type="button" :disabled="saving || !dirty || jobRunning"
              :title="jobRunning ? '等调研把能力门槛映射完再保存' : ''" @click="save"
            >
              {{ saving ? '保存中…' : jobRunning ? '调研中…' : dirty ? '保存修改' : '已保存' }}
            </button>
          </footer>
        </template>
      </aside>
    </div>

    <transition name="fc-fade">
      <div v-if="toast" class="fc-toast">{{ toast }}</div>
    </transition>
  </div>
</template>

<style scoped>
.fc {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--paper-200);
  color: var(--ink-900);
  font-family: var(--font-sans);
  padding: 0 clamp(14px, 3vw, 34px) 22px;
}
.fc-head {
  display: flex; align-items: flex-end; gap: 16px; flex-wrap: wrap;
  padding: 16px 0 14px;
}
.fc-eyebrow {
  font-size: 10.5px; letter-spacing: 0.16em; color: var(--ink-400);
  font-variant-numeric: tabular-nums;
}
.fc-title h1 { margin: 3px 0 0; font-size: 21px; font-weight: 600; letter-spacing: 0.2px; }
.fc-sub { margin: 5px 0 0; font-size: 12px; color: var(--ink-500); }
.fc-sub b { color: var(--ink-900); font-weight: 600; font-variant-numeric: tabular-nums; }
.fc-ops { margin-left: auto; display: flex; gap: 6px; }

.fc-btn {
  display: inline-flex; align-items: center; gap: 5px;
  height: 30px; padding: 0 12px;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); color: var(--ink-700);
  font-family: inherit; font-size: var(--fs-sm); cursor: pointer;
}
.fc-btn:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); }
.fc-btn:disabled { opacity: 0.45; cursor: default; }
.fc-btn.fc-primary {
  background: var(--brand); border-color: var(--brand); color: #fff; font-weight: 600;
}
.fc-btn.fc-primary:hover:not(:disabled) { background: var(--brand-deep); border-color: var(--brand-deep); color: #fff; }
.fc-btn.is-danger { color: var(--danger); }
.fc-btn.is-danger:hover { border-color: var(--danger); color: var(--danger); }

.fc-state { padding: 50px 0; text-align: center; color: var(--ink-500); font-size: 13px; }
.fc-err { color: var(--danger); }

/* 看板 + 右侧抽屉：抽屉出现时看板整体收窄，不做覆盖式浮层 */
.fc-body { flex: 1 1 auto; display: flex; gap: 12px; min-height: 0; }
.fc-board {
  flex: 1 1 auto; min-width: 0;
  /* 列数 = 分类数：只有 4 类时还按 5 列排，右边会空出一整列还逼出横向滚动 */
  display: grid; grid-template-columns: repeat(var(--n, 5), minmax(180px, 1fr));
  gap: 10px; align-items: start;
  overflow-x: auto; padding-bottom: 4px;
}
.fc-board.has-side { grid-template-columns: repeat(var(--n, 5), minmax(146px, 1fr)); }

.fc-col {
  position: relative;
  background: var(--paper-50);
  border: 1px solid var(--paper-400);
  border-radius: var(--r-md);
  padding: 0 10px 10px;
  min-height: 240px;
}
.fc-col-top { height: 2px; margin: 0 -10px 10px; border-radius: var(--r-md) var(--r-md) 0 0; }
.fc-col-head { display: flex; align-items: center; gap: 6px; }
.fc-col-no {
  font-size: 11px; font-weight: 600; font-variant-numeric: tabular-nums;
  opacity: 0.55; letter-spacing: 0.06em;
}
.fc-col-label {
  font-size: var(--fs-h3); font-weight: 600;
  /* 自定义分类名可能超过列宽，省略兜底而不是撑高列头 */
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0;
}
.fc-col-count {
  margin-left: auto; font-size: 11px; color: var(--ink-400);
  font-variant-numeric: tabular-nums;
}
.fc-col-desc {
  margin: 4px 0 9px; font-size: 11px; line-height: 1.55; color: var(--ink-400);
  min-height: 17px;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}

.fc-cards { display: flex; flex-direction: column; gap: 7px; }
.fc-card {
  display: flex; flex-direction: column; gap: 4px;
  width: 100%; padding: 8px 9px;
  border: 1px solid var(--paper-400); border-left: 2px solid var(--c, var(--paper-500));
  border-radius: var(--r-sm);
  background: #fff; text-align: left; font-family: inherit; cursor: pointer;
  transition: border-color var(--dur-1) var(--ease-std), box-shadow var(--dur-1) var(--ease-std);
}
.fc-card:hover { border-color: var(--ink-300); }
.fc-card.on { border-color: var(--c); box-shadow: var(--ring-focus); }
.fc-card-title {
  font-size: 12.5px; font-weight: 600; line-height: 1.45; color: var(--ink-900);
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}
.fc-card-desc {
  font-size: 11px; line-height: 1.55; color: var(--ink-400);
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}
.fc-card-foot { display: flex; flex-wrap: wrap; gap: 3px; margin-top: 2px; }
.fc-chip {
  font-style: normal; font-size: 10px; line-height: 1.5;
  padding: 0 5px; border-radius: 2px;
  border: 1px solid rgba(154, 107, 34, 0.32);
  color: var(--accent); background: rgba(154, 107, 34, 0.06);
  font-variant-numeric: tabular-nums;
}
.fc-chip.is-empty { border-color: var(--paper-400); color: var(--ink-300); background: transparent; }

.fc-col-empty {
  margin: 2px 0 6px; padding: 14px 0;
  text-align: center; font-size: 11px; color: var(--ink-300);
  border: 1px dashed var(--paper-300); border-radius: var(--r-sm);
}
.fc-add {
  display: flex; align-items: center; justify-content: center; gap: 4px;
  width: 100%; padding: 6px 0; margin-top: 2px;
  border: 1px dashed var(--paper-400); border-radius: var(--r-sm);
  background: transparent; color: var(--ink-400);
  font-family: inherit; font-size: 11.5px; cursor: pointer;
}
.fc-add:hover { border-color: var(--brand); color: var(--brand); }
.fc-add.is-flat { margin-top: 4px; }

/* 编辑抽屉 */
.fc-side {
  flex: 0 0 344px; width: 344px;
  display: flex; flex-direction: column;
  background: var(--paper-50);
  border: 1px solid var(--paper-400); border-radius: var(--r-md);
  padding: 11px 14px 12px;
  max-height: calc(100vh - 176px);
  overflow-y: auto;
}
.fc-side-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.fc-tag {
  font-size: 10.5px; letter-spacing: 0.08em;
  padding: 1px 7px; border: 1px solid; border-radius: var(--r-sm);
}
.fc-x {
  display: grid; place-items: center;
  width: 22px; height: 22px; padding: 0;
  border: 0; border-radius: var(--r-sm); background: transparent;
  color: var(--ink-400); cursor: pointer;
}
.fc-x:hover { background: var(--paper-100); color: var(--danger); }

.fc-field { margin-bottom: 12px; }
.fc-field > label {
  display: block; margin-bottom: 5px;
  font-size: 11px; color: var(--ink-400);
}
.fc-hint { margin-left: 6px; color: var(--ink-500); }
.fc-input {
  width: 100%; box-sizing: border-box;
  padding: 5px 8px; min-height: 29px;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: #fff; color: var(--ink-900);
  font-family: inherit; font-size: 12.5px; line-height: 1.5;
}
.fc-input:focus { outline: none; border-color: var(--brand); }
.fc-area { resize: vertical; }
.fc-reqs { display: flex; flex-direction: column; gap: 5px; }
.fc-req { display: flex; align-items: center; gap: 5px; }
.fc-sel { flex: 1 1 auto; min-width: 0; }
.fc-num { flex: 0 0 58px; width: 58px; text-align: right; font-variant-numeric: tabular-nums; }
.fc-num.is-w {
  flex: 0 0 50px; width: 50px; color: var(--ink-500);
  background: var(--paper-100); border-color: var(--paper-300);
}
.fc-input[type='number']::-webkit-outer-spin-button,
.fc-input[type='number']::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
.fc-legend { margin: 6px 0 0; font-size: 10.5px; color: var(--ink-500); }

.fc-side-foot {
  margin-top: auto; padding-top: 10px;
  display: flex; gap: 6px; justify-content: space-between;
}
.fc-toast {
  position: fixed; left: 50%; bottom: 26px; transform: translateX(-50%);
  padding: 9px 16px; border-radius: var(--r-sm);
  background: rgba(26, 31, 41, 0.92); color: var(--paper-50);
  font-size: 12.5px; z-index: 4000;
}
.fc-fade-enter-active, .fc-fade-leave-active { transition: opacity 0.18s; }
.fc-fade-enter-from, .fc-fade-leave-to { opacity: 0; }

@media (max-width: 1280px) {
  .fc-body { flex-direction: column; }
  .fc-side { flex: 1 1 auto; width: 100%; max-height: none; }
}

/* ---------------- 联网调研（作业流水线） ---------------- */
.fc-flow {
  margin: 0 0 12px;
  border: 1px solid var(--paper-400);
  border-radius: var(--r-md);
  background: var(--paper-50);
  overflow: hidden;
}
.fc-flow { --fc-gold: #9a6b22; }
.fc-flow.is-run { border-color: rgba(154, 107, 34, 0.45); }

.fc-flow-head { display: flex; align-items: center; gap: 10px; padding: 9px 14px; }
.fc-flow-badge {
  flex: 0 0 auto; width: 26px; height: 26px;
  display: grid; place-items: center; border-radius: 50%;
  background: rgba(154, 107, 34, 0.1); color: var(--fc-gold);
}
.fc-flow-t b { font-size: 13px; font-weight: 600; color: var(--ink-900); }
.fc-flow-t span { display: block; margin-top: 2px; font-size: 11.5px; color: var(--ink-400); }
.fc-flow-ops { margin-left: auto; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.fc-flow-field { display: flex; align-items: center; gap: 5px; font-size: 11px; color: var(--ink-400); }
.fc-flow-input {
  height: 27px; padding: 0 8px; width: 196px;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: #fff; color: var(--ink-900);
  font-family: inherit; font-size: 12px;
}
.fc-flow-input.is-sel { width: 72px; padding: 0 4px; }
.fc-flow-input:focus { outline: none; border-color: var(--brand); }
.fc-flow-pct {
  font-size: 15px; font-weight: 600; color: var(--fc-gold);
  font-variant-numeric: tabular-nums;
}

.fc-flow-bar { height: 2px; background: var(--paper-300); }
.fc-flow-bar i { display: block; height: 100%; background: var(--fc-gold); transition: width 0.6s var(--ease-std); }

.fc-flow-body { padding: 10px 14px 12px; display: flex; flex-direction: column; gap: 10px; }

.fc-steps {
  list-style: none; margin: 0; padding: 0;
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 7px;
}
.fc-step {
  position: relative; padding: 6px 9px 6px 25px;
  border: 1px solid var(--paper-300); border-radius: var(--r-sm);
  background: var(--paper-100);
  transition: border-color var(--dur-1) var(--ease-std), background var(--dur-1) var(--ease-std);
}
.fc-step b { font-size: 12px; font-weight: 600; color: var(--ink-400); }
.fc-step span { display: block; margin-top: 1px; font-size: 10.5px; line-height: 1.45; color: var(--ink-400); }
.fc-step em {
  position: absolute; right: 8px; top: 6px;
  font-style: normal; font-size: 10px; color: var(--fc-gold);
  font-variant-numeric: tabular-nums;
}
.fc-step-dot {
  position: absolute; left: 8px; top: 9px;
  width: 11px; height: 11px; border-radius: 50%;
  border: 1px solid var(--paper-500); color: #fff;
  display: grid; place-items: center; background: transparent;
}
.fc-step.active { border-color: rgba(154, 107, 34, 0.5); background: rgba(154, 107, 34, 0.05); }
.fc-step.active b { color: var(--ink-900); }
.fc-step.active span { color: var(--ink-500); }
.fc-step.active .fc-step-dot { border-color: var(--fc-gold); background: var(--fc-gold); animation: fc-pulse 1.5s infinite; }
.fc-step.done .fc-step-dot { border-color: #15803d; background: #15803d; }
.fc-step.done b { color: var(--ink-700); }
@keyframes fc-pulse {
  0%, 100% { box-shadow: 0 0 0 0 rgba(154, 107, 34, 0.35); }
  50% { box-shadow: 0 0 0 4px rgba(154, 107, 34, 0); }
}

.fc-flow-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 10px; }
.fc-pane { border: 1px solid var(--paper-300); border-radius: var(--r-sm); background: #fff; overflow: hidden; }
.fc-pane-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 5px 9px; border-bottom: 1px solid var(--paper-200);
  font-size: 10.5px; letter-spacing: 0.06em; color: var(--ink-400);
}
.fc-pane-head span { font-variant-numeric: tabular-nums; }
.fc-logs, .fc-links {
  list-style: none; margin: 0; padding: 6px 9px;
  max-height: 106px; overflow-y: auto;
  display: flex; flex-direction: column; gap: 3px;
}
.fc-logs li { font-size: 11px; line-height: 1.5; color: var(--ink-500); }
.fc-logs li.is-ok { color: #15803d; }
.fc-logs li.is-warn { color: var(--danger); }
.fc-logs li.is-idle, .fc-links li.is-idle { color: var(--ink-300); }
.fc-links li { display: flex; align-items: baseline; gap: 6px; font-size: 11px; }
.fc-links a {
  flex: 1 1 auto; min-width: 0;
  color: var(--brand); text-decoration: none;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.fc-links a:hover { text-decoration: underline; }
.fc-links i {
  flex: 0 0 auto; font-style: normal; font-size: 10px; color: var(--ink-300);
  max-width: 96px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

.fc-spin { animation: fc-rot 0.9s linear infinite; }
@keyframes fc-rot { to { transform: rotate(360deg); } }

/* 调研新并入的条目：保存后角标自然消失 */
.fc { --fc-gold: #9a6b22; }
.fc-card { position: relative; }
.fc-card.is-new .fc-card-title { padding-right: 20px; }
.fc-new {
  position: absolute; right: 7px; top: 7px;
  padding: 0 4px; border-radius: 2px;
  background: var(--fc-gold, #9a6b22); color: #fff;
  font-style: normal; font-size: 9.5px; line-height: 14px;
}

/* 编辑抽屉里的来源 */
.fc-srcs { display: flex; flex-wrap: wrap; gap: 5px; }
.fc-srcs a {
  display: inline-flex; align-items: center; gap: 3px;
  padding: 2px 6px; border-radius: 2px;
  border: 1px solid var(--paper-400);
  font-size: 11px; color: var(--brand); text-decoration: none;
}
.fc-srcs a:hover { border-color: var(--brand); }
.fc-evidence {
  margin: 6px 0 0; padding-left: 8px;
  border-left: 2px solid var(--paper-400);
  font-size: 11px; line-height: 1.6; color: var(--ink-400);
}

@media (max-width: 1020px) {
  .fc-steps { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .fc-flow-grid { grid-template-columns: minmax(0, 1fr); }
  .fc-flow-input { width: 150px; }
}
</style>
