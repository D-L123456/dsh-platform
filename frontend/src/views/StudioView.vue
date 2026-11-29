<script setup lang="ts">
/**
 * 能力图谱可视化编辑器（思维导图式）。
 *
 * 交互模型：
 * - 中心是课程名，一级节点（章节/能力）左右分列，二级节点（知识点）挂在一级外侧
 * - 点节点选中 → 右侧面板改名/改描述/挂资源
 * - 节点悬浮出现「+」，直接加子节点；删除会连带子树
 * - 结构改动只改本地，点「保存」一次提交（PUT /knowledge/graph），避免中间态脏数据
 * - 资源改动立即落到该节点（走 saveNodeResources），因为它不影响树形结构
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave } from 'vue-router'
import api from '@/api/http'
import FlowSteps from '@/components/studio/FlowSteps.vue'
import {
  agentAbilityLink,
  getAdminPack,
  saveNodeResources,
  uploadResourceFile,
  type AbilityLinkAssignment,
  type AbilityLinkResult,
} from '@/api/admin'
import { getManifest, getProgress } from '@/api/course'

const route = useRoute()
const router = useRouter()
const courseId = computed(() => String(route.params.courseId || ''))

// --------------------------------------------------------------------------
// 学生端只读模式（/graph/:cid）：和教师端共用这一张画布
//
// 过去学生端另有一套两列布局，只画「能力 → 直接子节点」，教材导入后
// 能力→章→知识点 三层树的第三层全被吞掉，且视觉与教师端不同。
// 现在路由直接指向本组件，数据改从学生可见的 manifest 读，布局/权重/连线
// 全部复用下面同一套代码，两端天然一致；只读模式额外带任务高亮与覆盖任务。
// --------------------------------------------------------------------------
const readonly = computed(() => route.meta.readonly === true)
const studentManifest = ref<any>(null)
const completedSet = ref<Set<string>>(new Set())
const focusTaskId = computed(() => (typeof route.query.task === 'string' ? route.query.task : ''))

const taskNodeMap = computed<Record<string, string[]>>(() => {
  const m = studentManifest.value
  if (!m) return {}
  const fromMap = m.knowledge?.task_node_map ?? {}
  if (Object.keys(fromMap).length) return fromMap
  const out: Record<string, string[]> = {}
  for (const lv of m.levels ?? []) {
    for (const t of lv.tasks ?? []) out[t.id] = t.knowledge_nodes ?? []
  }
  return out
})

const focusIds = computed<Set<string>>(() => new Set(taskNodeMap.value[focusTaskId.value] ?? []))

const tasksByNode = computed<Record<string, { id: string; name: string }[]>>(() => {
  const out: Record<string, { id: string; name: string }[]> = {}
  const names: Record<string, string> = {}
  for (const lv of studentManifest.value?.levels ?? []) {
    for (const t of lv.tasks ?? []) names[t.id] = t.name
  }
  for (const [tid, nids] of Object.entries(taskNodeMap.value)) {
    for (const nid of nids) (out[nid] ??= []).push({ id: tid, name: names[tid] ?? tid })
  }
  return out
})

const nodeTasks = (id: string) => tasksByNode.value[id] ?? []
const nodeMastered = (id: string) => {
  const ts = nodeTasks(id)
  return ts.length > 0 && ts.every((t) => completedSet.value.has(t.id))
}

async function loadStudentMeta() {
  try {
    const p = await getProgress(courseId.value)
    completedSet.value = new Set(p?.completed_tasks ?? [])
  } catch {
    /* 未登录或学情不可用：图谱结构照常展示，掌握态留空 */
  }
}

function goTask(tid: string) {
  router.push({ path: '/play/' + courseId.value, query: { task: tid } })
}

function goBack() {
  if (focusTaskId.value) {
    router.push({ path: '/play/' + courseId.value, query: { task: focusTaskId.value } })
  } else {
    router.push('/capability/' + courseId.value)
  }
}

type Node = {
  id: string
  name: string
  description?: string
  parent?: string | null
  chapter?: number | null
  resources?: any[]
  /** 占上级能力/知识点的权重（0~100），同一父节点下合计 100 */
  weight?: number | null
  /** 老师拖拽后的画布坐标（相对中心节点），空 = 自动布局 */
  pos?: { x: number; y: number } | null
}

const loading = ref(true)
const saving = ref(false)
const error = ref('')
const courseName = ref('')
const nodes = ref<Node[]>([])
const edges = ref<{ source: string; target: string; rel?: string }[]>([])
const selectedId = ref('')
const dirty = ref(false)
/** 学情模式：图谱按真实掌握度着色，让"这门课现在长什么样"看得见 */
const masteryMode = ref(false)
const mastery = ref<any>(null)
const masteryLoading = ref(false)
/** 整图缩放：内容比视口宽时自动缩小，避免"右边看不见要手动滚" */
const canvasRef = ref<HTMLElement | null>(null)
const innerRef = ref<HTMLElement | null>(null)
const zoom = ref(1)
/** 画布平移量（像素，屏幕坐标）：拖空白处移动整张图 */
const panX = ref(0)
const panY = ref(0)
const ZOOM_MIN = 0.35
const ZOOM_MAX = 2.4

/** 演示动画：进度 0→1，节点按层级延迟亮起，数值从 0 长到实际值 */
const playing = ref(false)
const demoProgress = ref(1)
const demoDone = ref(false)

function playEvolution() {
  if (playing.value || !mastery.value) return
  playing.value = true
  demoDone.value = false
  demoProgress.value = 0
  const dur = 4200
  const t0 = performance.now()
  const tick = (now: number) => {
    const p = Math.min(1, (now - t0) / dur)
    demoProgress.value = p
    if (p < 1) {
      requestAnimationFrame(tick)
    } else {
      playing.value = false
      demoDone.value = true
    }
  }
  requestAnimationFrame(tick)
}

/**
 * 缩放适配。
 *
 * 为什么带下限参数：知识点多的课程整张图有 1500px 高，硬塞进 690px 高的画布要缩到
 * 45%，12.5px 的节点字只剩 5.6px —— 老师看到的是"一坨糊住的方块"，会以为页面崩了。
 * 所以初始进入用可读下限（READABLE_ZOOM，宁可少看一点、让老师拖着看），
 * 「适应」按钮才允许缩到 45% 看全局。
 */
function fitToView(minZoom = 0.45) {
  const el = canvasRef.value
  const inner = innerRef.value
  if (!el || !inner) return
  const w = bounds.value.maxX - bounds.value.minX
  const h = bounds.value.maxY - bounds.value.minY
  if (!w || !h) return
  const zx = (el.clientWidth - 24) / w
  const zy = (el.clientHeight - 24) / h
  zoom.value = Math.min(1, Math.max(minZoom, Math.min(zx, zy)))
  panX.value = 0
  // 内容比画布高时按顶部对齐：居中会同时切断首尾两头的节点（上下各一半），
  // 看起来像图谱"断成两截"；顶部对齐至少第一屏是从第一层能力开始读的。
  const contentH = h * zoom.value
  panY.value = contentH > el.clientHeight ? (contentH - el.clientHeight) / 2 : 0
}

/** 以某个屏幕点为中心缩放：滚轮放大不会"跑偏"到画布角落 */
function zoomAt(next: number, cx?: number, cy?: number) {
  const el = canvasRef.value
  const z0 = zoom.value
  const z1 = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, next))
  if (!el || !cx || !cy || z1 === z0) {
    zoom.value = z1
    return
  }
  const r = el.getBoundingClientRect()
  const ox = cx - r.left - r.width / 2
  const oy = cy - r.top - r.height / 2
  const k = z1 / z0
  panX.value = ox - (ox - panX.value) * k
  panY.value = oy - (oy - panY.value) * k
  zoom.value = z1
}

function onWheel(e: WheelEvent) {
  e.preventDefault()
  const factor = e.deltaY > 0 ? 0.9 : 1.1
  zoomAt(zoom.value * factor, e.clientX, e.clientY)
}

// ---- 拖空白平移 ----
const panning = ref(false)
let panStart = { sx: 0, sy: 0, px: 0, py: 0 }
function onCanvasDown(e: PointerEvent) {
  if (e.button !== 0) return
  const t = e.target as HTMLElement
  // 点节点 / 按钮 / 标签时不平移，交给各自的处理
  if (t.closest('.st-node') || t.closest('.st-center') || t.closest('.st-wlabel')) return
  panning.value = true
  panStart = { sx: e.clientX, sy: e.clientY, px: panX.value, py: panY.value }
  ;(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId)
}
function onCanvasMove(e: PointerEvent) {
  if (!panning.value) return
  panX.value = panStart.px + (e.clientX - panStart.sx)
  panY.value = panStart.py + (e.clientY - panStart.sy)
}
function onCanvasUp() {
  panning.value = false
}

// ---- 拖节点 ----
const dragging = ref<{ id: string; sx: number; sy: number; ox: number; oy: number; moved: boolean } | null>(null)
function onNodeDown(e: PointerEvent, n: { id: string; x: number; y: number }) {
  if (e.button !== 0) return
  // 只读：仍拦住冒泡，否则点节点会顺带平移整张画布
  if (readonly.value) { e.stopPropagation(); return }
  e.stopPropagation()
  // 节点内部的 + / ✕ 是按钮：这里一旦抓了指针，浏览器会把后续的 click
  // 重定向到"抓指针的那个元素"（也就是 .st-node），按钮的 @click 永远收不到 —— 表现为点了没反应。
  if ((e.target as Element)?.closest?.('button')) return
  dragging.value = { id: n.id, sx: e.clientX, sy: e.clientY, ox: n.x, oy: n.y, moved: false }
  ;(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId)
}
function onNodeMove(e: PointerEvent) {
  const d = dragging.value
  if (!d) return
  const dx = (e.clientX - d.sx) / zoom.value
  const dy = (e.clientY - d.sy) / zoom.value
  if (!d.moved && Math.hypot(dx, dy) < 3) return
  d.moved = true
  const node = nodes.value.find((n) => n.id === d.id)
  if (node) {
    node.pos = { x: Math.round(d.ox + dx), y: Math.round(d.oy + dy) }
    dirty.value = true
  }
}
function onNodeUp() {
  dragging.value = null
}

/** 清掉所有手动坐标，回到自动布局 */
function resetLayout() {
  nodes.value.forEach((n) => { n.pos = null })
  dirty.value = true
  fitToView()
  flash('已恢复自动排版（记得保存）')
}

// ---- 权重 ----
/** 一个父节点下有几个子节点 */
const siblingCount = (parentId: string) => childrenOf(parentId).length
/** 某节点的实际权重：没填就按兄弟均分 */
function weightOf(n: Node): number {
  if (typeof n.weight === 'number') return Math.round(n.weight * 10) / 10
  if (!n.parent) return 100
  const n2 = siblingCount(n.parent)
  return n2 ? Math.round((100 / n2) * 10) / 10 : 100
}
const parentName = (id: string) => nodes.value.find((n) => n.id === id)?.name || id
/** 当前权重面板操作的那一组：选中知识点 → 它所属的能力；选中能力 → 它自己 */
const scopeId = computed(() => (selected.value?.parent ? selected.value.parent : selected.value?.id || ''))
/** 同一父节点下实际权重合计（应为 100）。
 *  显示取整数：三个知识点均分时每份 33.3，加起来 99.9 会让人以为没配平。 */
function weightSum(parentId: string): number {
  const kids = childrenOf(parentId)
  return Math.round(kids.reduce((a, k) => a + weightOf(k), 0))
}
/** 把某个能力下的知识点均分（100 / n） */
function shareEvenly(parentId: string) {
  const kids = childrenOf(parentId)
  if (!kids.length) return
  // 均分时把除不尽的零头给最后一个，保证合计正好 100
  const base = Math.floor((100 / kids.length) * 10) / 10
  let acc = 0
  kids.forEach((k, i) => {
    const v = i === kids.length - 1 ? Math.round((100 - acc) * 10) / 10 : base
    k.weight = v
    acc += v
  })
  dirty.value = true
}
/** 把一组兄弟节点里「没设过」的，按当前显示值落成实际数值。
 *
 *  之前这里没有这一步，用户填 20 之后另外两个还是"未设置"，
 *  显示上却仍是均分值，看起来像"我的输入没生效"。
 */
function materializeWeights(parentId: string) {
  const kids = childrenOf(parentId)
  if (!kids.length) return
  const unset = kids.filter((k) => typeof k.weight !== 'number')
  if (!unset.length) return
  const setSum = kids.reduce((a, k) => a + (typeof k.weight === 'number' ? (k.weight as number) : 0), 0)
  const rest = Math.max(0, 100 - setSum)
  const share = Math.round((rest / unset.length) * 10) / 10
  for (const k of unset) k.weight = share
}

/** 改一个知识点的权重。
 *
 *  **只改这一个**，不碰兄弟节点 —— 老师要的是 20 / 30 / 50 这种分配，
 *  如果每改一次就把剩下的平均掉，就永远填不出这种比例。
 *  合计不等于 100 只提示、不拦截（保存时后端按比例归一化）。
 */
function setWeight(node: Node, raw: number | string | null) {
  const v = raw === '' || raw === null ? null : Math.max(0, Math.min(100, Number(raw)))
  materializeWeights(node.parent || '')
  node.weight = v === null || Number.isNaN(v) ? null : v
  dirty.value = true
}

/** 把差额补给最后一个知识点，一键把合计凑成 100 */
function fillRest(parentId: string) {
  const kids = childrenOf(parentId)
  if (!kids.length) return
  const shown = kids.map((k) => weightOf(k))
  kids.forEach((k, i) => { k.weight = shown[i] })
  const sum = shown.reduce((a, b) => a + b, 0)
  const rest = Math.round((100 - sum) * 10) / 10
  if (rest !== 0) {
    const last = kids[kids.length - 1]
    // 夹取到 0~100：兄弟合计已超 100 时 rest 为负，旧实现会存出负权重。
    last.weight = Math.max(0, Math.min(100, Math.round(((last.weight || 0) + rest) * 10) / 10))
  }
  dirty.value = true
}
const toast = ref('')
const uploading = ref(false)

/** 初始可读缩放：低于此值节点文字就糊了，宁可让老师拖动画布 */
const READABLE_ZOOM = 0.62

const CENTER_W = 190
/* 间距收紧过一轮：原 300/104/356/68 让 22 个知识点摊成 1500px 高，
   整图必须缩到 45% 才放得下，节点字只剩 5.6px。
   现在宽度按 0.66 缩放刚好放进 1088px 画布；纵向留 70px 是因为
   知识点名称会换行（实测节点高 36~53px），58px 间距会让相邻节点贴在一起。 */
const L1_GAP_X = 252
const L1_GAP_Y = 108
const L2_GAP_X = 312
const L2_GAP_Y = 70

function flash(msg: string) {
  toast.value = msg
  setTimeout(() => {
    if (toast.value === msg) toast.value = ''
  }, 2200)
}

/** 拉取知识点掌握度（只在开启学情模式时请求） */
async function toggleMastery() {
  masteryMode.value = !masteryMode.value
  if (!masteryMode.value || mastery.value) return
  masteryLoading.value = true
  try {
    const { data } = await api.get(`/admin/${courseId.value}/knowledge/mastery`)
    mastery.value = data
  } catch (e: any) {
    flash(e?.response?.data?.detail || '学情数据加载失败')
    masteryMode.value = false
  } finally {
    masteryLoading.value = false
  }
}

/** 掌握度 → 三档：good / watch / weak / none */
function masteryOf(id: string): number | null {
  const v = mastery.value?.nodes?.[id]
  if (!v || typeof v.mastery !== 'number') return null
  // 播放中：按层级 + 顺序给错峰延迟，越靠前的节点越早亮
  if (playing.value) {
    const node = nodes.value.find((n) => n.id === id)
    const depth = node?.parent ? 1 : 0
    const idx = layout.value.findIndex((n) => n.id === id)
    const delay = depth * 0.22 + Math.max(0, idx) * 0.018
    const local = Math.max(0, Math.min(1, (demoProgress.value - delay) / 0.55))
    return Math.round(v.mastery * local)
  }
  return v.mastery
}

function masteryLevel(id: string): string {
  const m = masteryOf(id)
  if (m === null) return 'none'
  if (m >= 75) return 'good'
  if (m >= 45) return 'watch'
  return 'weak'
}

async function load() {
  const cid = courseId.value
  loading.value = true
  error.value = ''
  try {
    // 教师端读后台整包（含草稿/资源编辑态）；学生端读选课后可见的 manifest。
    // 两者 knowledge.nodes 是同一份数据，所以画布结构完全一致。
    const p = readonly.value ? await getManifest(cid) : await getAdminPack(cid)
    // 切课竞态：响应回来时若 courseId 已变，丢弃旧课数据，避免覆盖新课画布
    if (cid !== courseId.value) return
    if (readonly.value) {
      studentManifest.value = p
      await loadStudentMeta()
    }
    courseName.value = p.course?.name || ''
    nodes.value = (p.knowledge?.nodes || []).map((n: any) => ({
      id: n.id,
      name: n.name,
      description: n.description || '',
      parent: n.parent || null,
      chapter: n.chapter ?? null,
      resources: n.resources || [],
      weight: n.weight ?? null,
      pos: n.pos && typeof n.pos.x === 'number' ? { x: n.pos.x, y: n.pos.y } : null,
    }))
    edges.value = (p.knowledge?.edges || []).map((e: any) => ({
      source: e.source,
      target: e.target,
      rel: e.rel || 'related',
    }))
    // 带任务上下文进来的学生，直接选中第一个高亮知识点，详情卡立刻能看到覆盖任务
    const firstFocus = readonly.value
      ? [...focusIds.value].find((id) => nodes.value.some((n) => n.id === id))
      : undefined
    if (!selectedId.value && nodes.value.length) selectedId.value = firstFocus || nodes.value[0].id
    setTimeout(() => fitToView(READABLE_ZOOM), 60)
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '加载失败'
  } finally {
    loading.value = false
  }
}

// ---------------- 树形布局 ----------------
const childrenOf = (id: string) => nodes.value.filter((n) => (n.parent || '') === id)

const roots = computed(() => nodes.value.filter((n) => !(n.parent || '')))

type Placed = Node & { x: number; y: number; depth: number }

const layout = computed(() => {
  const out: Placed[] = []
  const rootList = roots.value
  if (!rootList.length) return out

  // 一级节点左右分列，左多右少（视觉更稳）
  const leftCount = Math.ceil(rootList.length / 2)
  const left = rootList.slice(0, leftCount)
  const right = rootList.slice(leftCount)

  /** 子树占几行：叶子 = 1 行，有孩子 = 各子树行数之和。
   *  教材导入后再挂到能力下会出现 能力→章→知识点 三层树，
   *  行数必须按整棵子树算，否则章和它的孩子会叠在一起。 */
  const leafRows = (id: string): number => {
    const kids = childrenOf(id)
    if (!kids.length) return 1
    return kids.reduce((a, k) => a + leafRows(k.id), 0)
  }

  /** 从根递归下探摆放：每深一层 x 往外侧推一档，y 在子树所占行带里居中 */
  const placeSubtree = (n: Node, dir: -1 | 1, x: number, centerY: number, depth: number) => {
    // 老师拖过的节点用手动坐标，没拖过走自动布局
    out.push({ ...n, x: n.pos?.x ?? x, y: n.pos?.y ?? centerY, depth })
    const kids = childrenOf(n.id)
    if (!kids.length) return
    const kTotal = kids.reduce((a, k) => a + leafRows(k.id), 0) * L2_GAP_Y
    let ky = centerY - kTotal / 2 + L2_GAP_Y / 2
    for (const k of kids) {
      placeSubtree(k, dir, x + dir * L2_GAP_X, ky, depth + 1)
      ky += leafRows(k.id) * L2_GAP_Y
    }
  }

  const placeSide = (list: Node[], dir: -1 | 1, originX: number) => {
    // 先算这一侧总高度，让整组垂直居中
    const sizes = list.map((r) => leafRows(r.id) * L2_GAP_Y)
    const total = sizes.reduce((a, b) => a + Math.max(b, L1_GAP_Y), 0)
    let cursor = -total / 2

    list.forEach((r, i) => {
      const h = Math.max(sizes[i], L1_GAP_Y)
      const y = cursor + h / 2
      const x = originX + dir * L1_GAP_X
      placeSubtree(r, dir, x, y, 1)
      cursor += h
    })
  }

  placeSide(left, -1, 0)
  placeSide(right, 1, 0)
  return out
})

const bounds = computed(() => {
  const xs = layout.value.map((n) => n.x)
  const ys = layout.value.map((n) => n.y)
  const pad = 110
  return {
    minX: Math.min(...xs, 0) - pad,
    maxX: Math.max(...xs, 0) + pad,
    minY: Math.min(...ys, 0) - pad + 50,
    maxY: Math.max(...ys, 0) + pad,
  }
})

/** 思维导图式贝塞尔连线 */
function linkPath(from: { x: number; y: number }, to: { x: number; y: number }) {
  const dir = to.x >= from.x ? 1 : -1
  const midX = from.x + dir * Math.abs(to.x - from.x) * 0.45
  return `M ${from.x} ${from.y} C ${midX} ${from.y}, ${midX} ${to.y}, ${to.x} ${to.y}`
}

const lines = computed(() => {
  const map = new Map(layout.value.map((n) => [n.id, n]))
  const out: { d: string; depth: number; root: string }[] = []
  for (const n of layout.value) {
    if (n.parent) {
      const p = map.get(n.parent)
      if (p) out.push({ d: linkPath(p, n), depth: n.depth, root: rootMap.value.get(n.id) || '' })
    } else {
      // 一级节点没有 parent，它的"父"是中心节点（坐标系原点）
      out.push({ d: linkPath({ x: 0, y: 0 }, n), depth: 1, root: n.id })
    }
  }
  return out
})

/** 连线上的权重标签：每条「能力 → 知识点」的线一个，点它选中该知识点 */
const weightLabels = computed(() => {
  const map = new Map(layout.value.map((n) => [n.id, n]))
  const out: { id: string; name: string; parentName: string; value: number; x: number; y: number; root: string }[] = []
  for (const n of layout.value) {
    if (n.depth < 2) continue
    const p = n.parent ? map.get(n.parent) : null
    if (!p) continue
    // 贝塞尔曲线在中点附近近似直线中点，够用
    out.push({
      id: n.id,
      name: n.name,
      parentName: p.name,
      value: weightOf(n),
      // 放在连线中点：节点之间留了 356px，标签正好落在空档里，不会压到文字
      x: (p.x + n.x) / 2,
      y: (p.y + n.y) / 2,
      root: rootMap.value.get(n.id) || '',
    })
  }
  return out
})

/* ---- 悬停能力（仅只读视图）：聚焦该能力的子树，虚化其余，并展示权重关系 ----
   用户路径：/capability 点「完整图谱」进只读画布，鼠标移到能力上就能
   看清「这个能力由哪些知识点撑起来、各占多少权重」。 */
const hoverRootId = ref('')

/** 每个节点所属的一级能力 id（沿 parent 链向上） */
const rootMap = computed<Map<string, string>>(() => {
  const parentOf = new Map(nodes.value.map((n) => [n.id, n.parent || '']))
  const m = new Map<string, string>()
  for (const n of nodes.value) {
    let cur = n.id
    while (parentOf.get(cur)) cur = parentOf.get(cur) as string
    m.set(n.id, cur)
  }
  return m
})

/* 悬停聚焦只属于「看」的场景：学生端 /graph/:cid 只读视图靠虚化其余子树 +
   高亮当前子树 + 权重关系卡来看清「这个能力由哪些知识点撑起来」。
   教师端 /studio/:cid 是编辑态，鼠标划过节点完全不触发这套机制
   （不虚化、不高亮、不弹浮卡），否则会挡住节点上的 + / 删除 / 拖拽。 */
const hoverActive = computed(() => readonly.value && !!hoverRootId.value)

const hoverIds = computed<Set<string>>(() => {
  if (!hoverActive.value) return new Set<string>()
  return new Set(
    nodes.value.filter((n) => rootMap.value.get(n.id) === hoverRootId.value).map((n) => n.id),
  )
})

const hoverRootNode = computed(() =>
  readonly.value ? nodes.value.find((n) => n.id === hoverRootId.value) || null : null,
)

const hoverKidCount = computed(() =>
  hoverActive.value ? Math.max(0, hoverIds.value.size - 1) : 0,
)

/** 悬停能力的权重关系：下属知识点按直接父节点分组（能力→章→知识点 自动成组） */
const hoverGroups = computed(() => {
  if (!hoverRootId.value) return []
  const rows = weightLabels.value.filter((w) => w.root === hoverRootId.value)
  const out: { parent: string; items: { id: string; name: string; value: number }[]; sum: number }[] = []
  const byParent = new Map<string, number>()
  for (const w of rows) {
    let idx = byParent.get(w.parentName)
    if (idx === undefined) {
      idx = out.length
      byParent.set(w.parentName, idx)
      out.push({ parent: w.parentName, items: [], sum: 0 })
    }
    const g = out[idx]
    g.items.push({ id: w.id, name: w.name, value: w.value })
    g.sum = Math.round((g.sum + w.value) * 10) / 10
  }
  return out
})

function onNodeEnter(n: Node) {
  if (!readonly.value) return
  hoverRootId.value = rootMap.value.get(n.id) || ''
}
function onCanvasLeave(e?: PointerEvent) {
  onCanvasUp(e as PointerEvent)
  hoverRootId.value = ''
}

// ---------------- 选中与编辑 ----------------
/** 能力依赖边（prerequisite）：和父子线分开画，用虚线区别于层级关系 */
const prereqLines = computed(() => {
  const map = new Map(layout.value.map((n) => [n.id, n]))
  const out: { d: string; id: string }[] = []
  for (const e of edges.value || []) {
    if ((e.rel || 'related') !== 'prerequisite') continue
    const a = map.get((e as any).source)
    const b = map.get((e as any).target)
    if (!a || !b) continue
    out.push({ d: linkPath(a, b), id: `${(e as any).source}->${(e as any).target}` })
  }
  return out
})

const selected = computed(() => nodes.value.find((n) => n.id === selectedId.value) || null)
const selectedKids = computed(() => (selected.value ? childrenOf(selected.value.id) : []))

function touch() {
  dirty.value = true
}

function nextChildId(parentId: string) {
  const base = parentId || 'n'
  let i = 1
  while (nodes.value.some((n) => n.id === `${base}.${i}`)) i += 1
  return `${base}.${i}`
}

function addChild(parentId = '') {
  const id = parentId ? nextChildId(parentId) : nextChildId(String(nodes.value.length + 1))
  const node: Node = {
    id,
    name: parentId ? '新知识点' : '新能力（能做什么）',
    description: '',
    parent: parentId || null,
    chapter: null,
    resources: [],
  }
  nodes.value.push(node)
  selectedId.value = id
  touch()
  flash(parentId ? '已添加知识点，记得保存' : '已添加一级节点，记得保存')
}

function addRoot() {
  addChild('')
}

function collectDescendants(id: string, acc: string[] = []) {
  for (const k of childrenOf(id)) {
    acc.push(k.id)
    collectDescendants(k.id, acc)
  }
  return acc
}

function removeNode(id: string) {
  const kids = collectDescendants(id)
  const all = [id, ...kids]
  const label = nodes.value.find((n) => n.id === id)?.name || id
  if (!confirm(`删除「${label}」${kids.length ? `及其下 ${kids.length} 个子节点` : ''}？保存后生效。`)) return
  nodes.value = nodes.value.filter((n) => !all.includes(n.id))
  edges.value = edges.value.filter((e) => !all.includes(e.source) && !all.includes(e.target))
  if (all.includes(selectedId.value)) selectedId.value = nodes.value[0]?.id || ''
  touch()
}

// ---------------- 保存 ----------------
/** 找出所有权重合计不等于 100 的能力分组（父节点 id → 合计） */
function unbalancedGroups(): { id: string; name: string; sum: number }[] {
  const out: { id: string; name: string; sum: number }[] = []
  const parents = new Set(nodes.value.filter((n) => n.parent).map((n) => n.parent as string))
  for (const pid of parents) {
    const kids = childrenOf(pid)
    if (!kids.length) continue
    // 全都没设过 = 均分，本来就是 100，不算不配平
    if (kids.every((k) => typeof k.weight !== 'number')) continue
    const sum = Math.round(kids.reduce((a, k) => a + weightOf(k), 0) * 10) / 10
    if (Math.abs(sum - 100) > 0.6) {
      out.push({ id: pid, name: parentName(pid), sum })
    }
  }
  return out
}

async function saveGraph() {
  // 权重合计不是 100 时保存后台会按比例换算，先把话说清楚
  const bad = unbalancedGroups()
  if (bad.length) {
    const lines = bad.slice(0, 4).map((g) => `· ${g.name}：${g.sum}%`).join('\n')
    const more = bad.length > 4 ? `\n…另外 ${bad.length - 4} 项` : ''
    const ok = confirm(
      `以下能力的知识点权重合计不是 100%：\n\n${lines}${more}\n\n` +
      '保存时会按现有比例换算成 100%（比如 20/30 → 40/60）。\n' +
      '如果这不是你要的，点「取消」回去补足。'
    )
    if (!ok) return
  }
  saving.value = true
  try {
    await api.put(`/admin/${courseId.value}/knowledge/graph`, {
      nodes: nodes.value.map((n) => ({
        id: n.id,
        name: n.name.trim() || n.id,
        description: n.description || '',
        parent: n.parent || null,
        chapter: n.chapter ?? null,
        weight: n.weight ?? null,
        pos: n.pos ?? null,
      })),
      edges: edges.value.map((e) => ({ source: e.source, target: e.target, rel: e.rel || 'related' })),
    })
    dirty.value = false
    flash('已保存，学生端下次进入即为最新')
    await load()
  } catch (e: any) {
    flash(e?.response?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

// ---------------- 资源 ----------------
const resUrl = ref('')
const resTitle = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

async function onPickFile(ev: Event) {
  const f = (ev.target as HTMLInputElement).files?.[0]
  if (!f || !selected.value) return
  uploading.value = true
  try {
    const r = await uploadResourceFile(courseId.value, f)
    selected.value.resources = [...(selected.value.resources || []), {
      type: r.type, title: r.title || f.name, url: r.url, description: '',
    }]
    await persistResources()
  } catch (e: any) {
    flash(e?.response?.data?.detail || '上传失败')
  } finally {
    uploading.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}

/** 按扩展名推断资源类型，省掉一个下拉框 */
function guessType(url: string): string {
  const ext = (url.split('?')[0].split('.').pop() || '').toLowerCase()
  if (['mp4', 'webm', 'mov', 'mkv', 'avi'].includes(ext)) return 'video'
  if (['ppt', 'pptx'].includes(ext)) return 'ppt'
  if (ext === 'pdf') return 'pdf'
  if (['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg'].includes(ext)) return 'image'
  return 'doc'
}

async function addLink() {
  const url = resUrl.value.trim()
  if (!url || !selected.value) return
  selected.value.resources = [...(selected.value.resources || []), {
    type: guessType(url), title: resTitle.value.trim() || url, url, description: '',
  }]
  resUrl.value = ''
  resTitle.value = ''
  await persistResources()
}

async function removeRes(i: number) {
  if (!selected.value) return
  const list = [...(selected.value.resources || [])]
  list.splice(i, 1)
  selected.value.resources = list
  await persistResources()
}

async function persistResources() {
  if (!selected.value) return
  try {
    await saveNodeResources(courseId.value, selected.value.id, selected.value.resources || [])
    flash('资源已保存')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '资源保存失败')
  }
}

// ---------------- 手动关联：换挂上级 ----------------

/** 可选的新上级：排除自己与自己的后代，防止把树挂成环 */
const reparentOptions = computed(() => {
  if (!selected.value) return []
  const banned = new Set([selected.value.id, ...collectDescendants(selected.value.id)])
  return nodes.value.filter((n) => !banned.has(n.id))
})

function reparentLabel(n: Node) {
  if (!n.parent) return `能力：${n.name}`
  return childrenOf(n.id).length ? `章节：${n.name}` : `知识点：${n.name}`
}

function onReparent(ev: Event) {
  if (!selected.value) return
  const pid = (ev.target as HTMLSelectElement).value || null
  if ((selected.value.parent || null) === pid) return
  selected.value.parent = pid
  touch()
  flash(pid ? `已挂到「${parentName(pid)}」，记得保存` : '已改为一级节点，记得保存')
}

/** 面板头部的标签：一级=能力，带孩子的下级=章节，其余=知识点 */
const selectedKind = computed(() => {
  const s = selected.value
  if (!s) return ''
  if (!s.parent) return '能力'
  return childrenOf(s.id).length ? '章节' : '知识点'
})

// ---------------- AI 自动挂接 ----------------
const aiOpen = ref(false)
const aiLoading = ref(false)
const aiError = ref('')
const aiResult = ref<AbilityLinkResult | null>(null)
/** 弹窗里可逐行改的归属（应用前老师还能调） */
const aiRows = ref<(AbilityLinkAssignment & { ability: string })[]>([])

const aiAbilityOptions = computed(() => {
  const opts: { id: string; name: string }[] = []
  for (const a of aiResult.value?.abilities || []) {
    opts.push({ id: a.id, name: a.existing ? a.name : `${a.name}（新建）` })
  }
  for (const r of roots.value) {
    if (!opts.some((o) => o.id === r.id)) opts.push({ id: r.id, name: r.name })
  }
  return opts
})

async function runAiLink() {
  if (dirty.value && !confirm('AI 挂接按「已保存」的图谱计算，当前有未保存的修改。仍要继续吗？')) return
  aiLoading.value = true
  aiError.value = ''
  try {
    const res = await agentAbilityLink(courseId.value)
    aiResult.value = res
    aiRows.value = res.assignments.map((a) => ({ ...a, ability: a.ability_id }))
    aiOpen.value = true
  } catch (e: any) {
    aiError.value = e?.response?.data?.detail || 'AI 挂接失败，请稍后再试'
    flash(aiError.value)
  } finally {
    aiLoading.value = false
  }
}

/** 提案落到本地画布：缺的能力节点先补建，再改 parent/weight；保存仍走既有「保存图谱」 */
function applyAiProposal() {
  const res = aiResult.value
  if (!res) return
  let created = 0
  for (const a of res.abilities) {
    if (a.existing || nodes.value.some((n) => n.id === a.id)) continue
    nodes.value.push({ id: a.id, name: a.name, description: a.desc, parent: null, chapter: null, resources: [] })
    created += 1
  }
  let moved = 0
  for (const row of aiRows.value) {
    const n = nodes.value.find((x) => x.id === row.node_id)
    if (!n) continue
    const aid = row.ability || row.ability_id
    if (!nodes.value.some((x) => x.id === aid)) continue
    if ((n.parent || null) !== aid) moved += 1
    n.parent = aid
    if (row.weight > 0) n.weight = row.weight
  }
  aiOpen.value = false
  touch()
  flash(`已应用 ${moved} 处挂接${created ? `，新建 ${created} 个能力` : ''}，检查后点「保存图谱」生效`)
}

// --------------------------------------------------------------------------
// 知识点资源打开
//
// 教材资源的 url 是 /api/v1/courses/<cid>/textbook/<sid>，走 current_user 鉴权，
// 用 <a target="_blank"> 打开必然 401（新标签不带 Bearer token）。这里改成
// axios 带 token 拉 section JSON，弹窗直接读正文，再提供跳教材原文的入口。
// --------------------------------------------------------------------------
const resPreview = ref<{ id: string; title: string; chapter: string; content: string; page: number } | null>(null)
const resLoading = ref(false)
const resError = ref('')
const resHint = ref('')

function closeResPreview() {
  resPreview.value = null
  resError.value = ''
  resLoading.value = false
}

async function openResource(r: any) {
  const url = String(r?.url || '')
  if (!url) return
  if (!/\/textbook\//.test(url)) {
    // 上传的静态文件 / 外链：免鉴权，直接新标签打开
    window.open(url, '_blank', 'noopener')
    return
  }
  resPreview.value = null
  resError.value = ''
  resHint.value = String(r?.title || '教材资源')
  resLoading.value = true
  try {
    // axios 实例 baseURL 已是 /api/v1，url 里的前缀要去掉，否则会拼两遍
    const { data } = await api.get(url.replace(/^\/api\/v1/, ''))
    resPreview.value = {
      id: String(data.id || ''),
      title: String(data.title || r.title || '教材小节'),
      chapter: String(data.chapter || ''),
      content: String(data.content || ''),
      page: Number(data.page || 0),
    }
  } catch (e: any) {
    resError.value = e?.response?.data?.detail || e?.message || '资源读取失败'
  } finally {
    resLoading.value = false
  }
}

function gotoTextbookSection() {
  const p = resPreview.value
  if (!p) return
  closeResPreview()
  router.push({
    path: `/graph/${courseId.value}/book`,
    query: { section: p.id || undefined, page: p.page > 0 ? String(p.page) : undefined },
  })
}

function onResize() { fitToView(READABLE_ZOOM) }

// 改了图谱没保存就点流程条去别的步骤，改动会静默消失——离开前必须拦一下。
onBeforeRouteLeave(() => {
  if (!dirty.value || readonly.value) return true
  return window.confirm('能力图谱还有未保存的修改，离开后会丢失。\n\n确定离开吗？')
})
function onBeforeUnload(e: BeforeUnloadEvent) {
  if (!dirty.value) return
  e.preventDefault()
  e.returnValue = ''
}

onMounted(() => {
  load()
  window.addEventListener('resize', onResize)
  window.addEventListener('beforeunload', onBeforeUnload)
})
onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  window.removeEventListener('beforeunload', onBeforeUnload)
})

// 切课/切只读模式：/studio/:cid 与 /graph/:cid 共用本组件，路由参数变化时实例被复用、
// onMounted 不再触发。必须重载，否则 nodes 仍是旧课而 saveGraph 会 PUT 到新课 → 跨课覆盖。
watch([courseId, readonly], () => {
  dirty.value = false
  selectedId.value = ''
  void load()
})
</script>

<template>
  <div class="st-page theme-book">
    <header class="st-head">
      <div class="st-title">
        <button class="st-back" type="button" @click="readonly ? goBack() : router.push('/teacher')">←</button>
        <div>
          <div class="st-course">{{ courseName || '未命名课程' }}</div>
          <div class="st-sub">
            {{ readonly ? '能力图谱 · 完整视图' : '能力图谱' }} · {{ nodes.length }} 个节点<span v-if="!readonly && dirty" class="st-dirty">未保存</span>
            <span v-if="readonly" class="st-readonly-tag">只读 · 与教师端同一张图</span>
          </div>
        </div>
      </div>
      <div v-if="!readonly" class="st-ops">
        <button class="st-btn" type="button" :class="{ 'st-btn-on': masteryMode }" @click="toggleMastery">
          {{ masteryLoading ? '读学情…' : masteryMode ? '学情模式 · 开' : '学情模式' }}
        </button>
        <button
          class="st-btn"
          type="button"
          :disabled="aiLoading || !nodes.length"
          :title="!nodes.length ? '先导入教材或添加节点，AI 才有内容可挂接' : (aiError || '让 AI 按知识点内容，把章节自动归入能力（可逐行改再应用）')"
          @click="runAiLink"
        >
          {{ aiLoading ? 'AI 匹配中…' : 'AI 自动挂接' }}
        </button>
        <router-link class="st-btn st-link-btn" :to="`/play/${courseId}`">预览学生视图</router-link>
        <router-link class="st-btn st-link-btn" :to="`/studio/${courseId}/levels`">关卡任务 →</router-link>
        <button class="st-btn st-primary" type="button" :disabled="saving || !dirty" @click="saveGraph">
          {{ saving ? '保存中…' : dirty ? '保存图谱' : '已保存' }}
        </button>
      </div>
      <div v-else class="st-ops">
        <span v-if="focusTaskId" class="st-ro-hint">本任务涉及的知识点已高亮</span>
        <router-link class="st-btn st-link-btn" :to="`/play/${courseId}`">去闯关 →</router-link>
      </div>
    </header>

    <FlowSteps v-if="!readonly" current="graph" />

    <div v-if="masteryMode && mastery" class="st-mastery-bar">
      <span class="smb-item smb-good">掌握良好 {{ mastery.summary.good }}</span>
      <span class="smb-item smb-watch">需要巩固 {{ mastery.summary.watch }}</span>
      <span class="smb-item smb-weak">明显薄弱 {{ mastery.summary.weak }}</span>
      <span class="smb-item smb-none">暂无数据 {{ mastery.summary.unmeasured }}</span>
      <span class="smb-hint">
        <template v-if="playing">正在演进 {{ Math.round(demoProgress * 100) }}%</template>
        <template v-else-if="demoDone">演进完成 · 基于 {{ mastery.total_answers }} 次作答</template>
        <template v-else>基于 {{ mastery.total_answers }} 次作答 · 颜色越深掌握越好</template>
      </span>
      <button class="smb-play" type="button" :disabled="playing" @click="playEvolution">
        {{ playing ? '演进中…' : '▶ 播放学习历程' }}
      </button>
    </div>

    <div v-if="loading" class="st-state">正在加载图谱…</div>
    <div v-else-if="error" class="st-state st-err">{{ error }}</div>

    <div v-else class="st-main">
      <div
        ref="canvasRef"
        class="st-canvas"
        :class="{ panning, dragging: !!dragging }"
        @wheel="onWheel"
        @pointerdown="onCanvasDown"
        @pointermove="onCanvasMove"
        @pointerup="onCanvasUp"
        @pointercancel="onCanvasUp"
        @pointerleave="onCanvasLeave"
      >
        <div
          ref="innerRef"
          class="st-inner"
          :style="{
            transform: `translate(${panX}px, ${panY}px) translate(-50%, -50%) scale(${zoom})`,
            transformOrigin: 'center center',
            left: '50%',
            top: '50%',
            position: 'absolute',
            width: (bounds.maxX - bounds.minX) + 'px',
            height: (bounds.maxY - bounds.minY) + 'px',
          }"
        >
          <svg class="st-links" :width="bounds.maxX - bounds.minX" :height="bounds.maxY - bounds.minY">
            <defs>
              <marker id="st-arrow" viewBox="0 0 10 10" refX="9" refY="5"
                markerWidth="5" markerHeight="5" orient="auto-start-reverse">
                <path d="M1 1L8 5L1 9" fill="none" stroke="#c08a4a" stroke-width="1.4"
                  stroke-linecap="round" stroke-linejoin="round" />
              </marker>
            </defs>
            <g :transform="`translate(${-bounds.minX}, ${-bounds.minY})`">
              <path
                v-for="(l, i) in lines"
                :key="'l' + i"
                :d="l.d"
                class="st-link"
                :class="['d' + l.depth, { dim: hoverActive && l.root !== hoverRootId, hot: hoverActive && l.root === hoverRootId }]"
                fill="none"
              />

            </g>
          </svg>

          <!-- 连线上的权重：一条「能力 → 知识点」的线代表这个知识点占能力多少 -->
          <button
            v-for="w in weightLabels"
            :key="'w' + w.id"
            type="button"
            class="st-wlabel"
            :class="{ on: selectedId === w.id, dim: hoverActive && w.root !== hoverRootId, hot: hoverActive && w.root === hoverRootId }"
            :style="{ left: -bounds.minX + w.x + 'px', top: -bounds.minY + w.y + 'px' }"
            :title="`「${w.name}」占「${w.parentName}」的 ${w.value}%，点一下可改`"
            @pointerdown.stop
            @click.stop="selectedId = w.id"
          >{{ w.value }}%</button>

          <!-- 中心：课程名 -->
          <div
            class="st-center"
            :class="{ 'st-dim': hoverActive }"
            :style="{ left: -bounds.minX + 'px', top: -bounds.minY + 'px' }"
            @pointerenter="hoverRootId = ''"
          >
            <span class="st-center-name">{{ courseName || '课程名称' }}</span>
            <button v-if="!readonly" class="st-center-add" type="button" title="添加一级能力" @click.stop="addRoot">+</button>
          </div>

          <div
            v-for="n in layout"
            :key="n.id"
            class="st-node"
            :class="[
              'd' + n.depth,
              {
                on: n.id === selectedId,
                'is-cap': n.depth === 1,
                'st-focus': readonly && focusIds.has(n.id),
                'st-done': readonly && nodeMastered(n.id),
                'st-dim': hoverActive && !hoverIds.has(n.id),
                'st-hot': hoverActive && n.id === hoverRootId,
              },
              masteryMode ? 'm-' + masteryLevel(n.id) : '',
            ]"
            :style="{ left: -bounds.minX + n.x + 'px', top: -bounds.minY + n.y + 'px' }"
            @pointerenter="onNodeEnter(n)"
            @pointerdown="onNodeDown($event, n)"
            @pointermove="onNodeMove"
            @pointerup="onNodeUp"
            @pointercancel="onNodeUp"
            @click="selectedId = n.id"
          >
            <span v-if="n.depth === 1" class="st-node-tag">能力</span>
            <span v-else-if="childrenOf(n.id).length" class="st-node-tag">章节</span>
            <span class="st-node-name" :title="n.name">{{ n.name }}</span>
            <span v-if="masteryMode && masteryOf(n.id) !== null" class="st-node-pct">
              {{ masteryOf(n.id) }}%
            </span>
            <span v-if="readonly && nodeMastered(n.id)" class="st-node-tick">✓</span>
            <span v-if="(n.resources || []).length" class="st-node-badge">{{ (n.resources || []).length }}</span>
            <button v-if="!readonly" class="st-plus" type="button" title="添加子节点" @click.stop="addChild(n.id)">+</button>
            <button v-if="!readonly" class="st-del" type="button" title="删除" @click.stop="removeNode(n.id)">✕</button>
          </div>

          <!-- 悬停能力的权重关系卡：下属知识点按父级分组、显示权重与合计 -->
          <div v-if="hoverRootNode" class="st-wcard" @pointerdown.stop>
            <div class="st-wcard-head">
              <span class="st-wcard-tag">能力</span>
              <b>{{ hoverRootNode.name }}</b>
            </div>
            <p class="st-wcard-sub">
              下属 {{ hoverKidCount }} 个节点 · 直接子项权重和 {{ weightSum(hoverRootId) }}%
              <small>移到其它能力可切换 · 移出图谱恢复</small>
            </p>
            <div v-for="g in hoverGroups" :key="g.parent" class="st-wcard-group">
              <div class="st-wcard-row">
                <span class="st-wcard-name">{{ g.parent }}</span>
                <b>{{ g.sum }}%</b>
              </div>
              <div v-for="it in g.items" :key="it.id" class="st-wcard-row sub">
                <span class="st-wcard-name">{{ it.name }}</span>
                <b>{{ it.value }}%</b>
              </div>
            </div>
            <p v-if="!hoverGroups.length" class="st-wcard-sub">这个能力还没有挂接知识点权重。</p>
          </div>

          <div v-if="!nodes.length" class="st-empty">
            {{ readonly
              ? '这门课还没有知识点，老师配置好图谱后这里会自动出现。'
              : '还没有节点。先去流程条第 1 步「知识图谱」导入教材自动生成知识点，或点中间课程名右侧的「+」添加一级能力。' }}
          </div>
        </div>

        <!-- 画布工具条：缩放 / 适应窗口 / 恢复自动排版 -->
        <div class="st-zoom">
          <button type="button" title="缩小" @click="zoomAt(zoom * 0.85)">−</button>
          <span class="st-zoom-val">{{ Math.round(zoom * 100) }}%</span>
          <button type="button" title="放大" @click="zoomAt(zoom * 1.18)">+</button>
          <i />
          <button type="button" class="st-zoom-txt" title="缩放到刚好放下整张图" @click="fitToView()">适应</button>
          <button v-if="!readonly" type="button" class="st-zoom-txt" title="清掉手动拖拽的位置" @click="resetLayout">自动排版</button>
          <!-- 知识点多的课程一屏放不下，得让老师知道能拖 -->
          <span class="st-pan-hint">滚轮缩放 · 按住空白拖动{{ readonly ? ' · 悬停能力节点可聚焦它的权重关系' : '' }}</span>
        </div>
      </div>

      <!-- 右侧：节点编辑 -->
      <aside class="st-side">
        <!-- 学生端只读：同一张画布的数据，只展示不改；
             覆盖任务与掌握态是学生端特有的补充信息 -->
        <template v-if="readonly && selected">
          <div class="st-side-head">
            <span class="st-side-tag">{{ selectedKind }}</span>
            <span class="st-side-id">{{ selected.id }}</span>
          </div>
          <h2 class="st-ro-name">{{ selected.name }}</h2>
          <p class="st-ro-desc">{{ selected.description || '这个节点还没有说明' }}</p>
          <div class="st-ro-meta">
            <span v-if="selected.parent">所属：{{ parentName(selected.parent) }}</span>
            <span v-if="selected.parent">占上级权重：{{ weightOf(selected) }}%</span>
            <span v-if="nodeMastered(selected.id)" class="st-ro-done">✓ 已掌握</span>
          </div>
          <div v-if="(selected.resources || []).length" class="st-ro-block">
            <div class="st-ro-sub">教材与资源（{{ selected.resources.length }}）</div>
            <button
              v-for="(r, i) in selected.resources"
              :key="i"
              type="button"
              class="st-ro-res"
              :title="r.url"
              @click="openResource(r)"
            >
              <span class="st-ro-res-name">{{ r.title || r.url }}</span> <span class="st-ro-open">打开 →</span>
            </button>
          </div>
          <div class="st-ro-block">
            <div class="st-ro-sub">覆盖任务（{{ nodeTasks(selected.id).length }}）</div>
            <p v-if="!nodeTasks(selected.id).length" class="st-ro-none">暂无任务覆盖该知识点</p>
            <button
              v-for="t in nodeTasks(selected.id)"
              :key="t.id"
              type="button"
              class="st-ro-task"
              @click="goTask(t.id)"
            >
              <span>{{ t.id }}</span> {{ t.name }}
              <b v-if="completedSet.has(t.id)">✓</b>
              <b v-else-if="focusTaskId === t.id">当前</b>
            </button>
          </div>
          <div v-if="selectedKids.length" class="st-kids">
            <div class="st-kids-head">下属知识点（{{ selectedKids.length }}）</div>
            <div v-for="k in selectedKids" :key="k.id" class="st-kid" @click="selectedId = k.id">
              {{ k.name }}
            </div>
          </div>
        </template>
        <template v-else-if="!readonly && selected">
          <div class="st-side-head">
            <span class="st-side-tag">{{ selectedKind }}</span>
            <span class="st-side-id">{{ selected.id }}</span>
          </div>
          <label class="st-field">
            <span>名称</span>
            <input
              v-model="selected.name"
              class="st-input"
              maxlength="24"
              @input="touch"
            />
          </label>
          <label class="st-field">
            <span>说明</span>
            <textarea
              v-model="selected.description"
              class="st-input st-textarea"
              rows="3"
              placeholder="一句话说明这个节点要掌握什么"
              @input="touch"
            />
          </label>

          <!-- 换挂上级：教材导入出来的章默认悬在顶层，在这里挂到某个能力下 -->
          <label class="st-field">
            <span>所属上级</span>
            <select class="st-input" :value="selected.parent || ''" @change="onReparent">
              <option value="">（无 · 作为一级节点）</option>
              <option v-for="o in reparentOptions" :key="o.id" :value="o.id">
                {{ reparentLabel(o) }}
              </option>
            </select>
          </label>

          <!-- 权重：这个知识点做完，所属能力能涨多少 -->
          <div class="st-weight">
            <div class="st-weight-head">
              <span v-if="selected.parent">占「{{ parentName(selected.parent) }}」</span>
              <span v-else>下辖 {{ siblingCount(selected.id) }} 个知识点</span>
              <b :class="{ warn: weightSum(scopeId) !== 100 }">{{ weightSum(scopeId) }}%</b>
            </div>

            <!-- 选中的是知识点：只改这一个 -->
            <div v-if="selected.parent" class="st-weight-row">
              <input
                class="st-input st-weight-input"
                type="number" min="0" max="100" step="1"
                :value="weightOf(selected)"
                @change="setWeight(selected, ($event.target as HTMLInputElement).value)"
              />
              <span class="st-weight-unit">%</span>
            </div>

            <!-- 选中的是能力：把下面每个知识点一次列出来，逐行填 -->
            <ul v-else-if="childrenOf(selected.id).length" class="st-wdist">
              <li v-for="k in childrenOf(selected.id)" :key="k.id">
                <span class="st-wdist-name" :title="k.name">{{ k.name }}</span>
                <input
                  class="st-input st-weight-input"
                  type="number" min="0" max="100" step="1"
                  :value="weightOf(k)"
                  @change="setWeight(k, ($event.target as HTMLInputElement).value)"
                />
                <span class="st-weight-unit">%</span>
              </li>
            </ul>
            <p v-else class="st-weight-hint">这项能力下还没有知识点，先添加一个再分配权重。</p>

            <div class="st-weight-acts">
              <button class="st-btn" type="button" :disabled="!siblingCount(scopeId)" @click="shareEvenly(scopeId)">均分</button>
              <button class="st-btn" type="button" :disabled="!siblingCount(scopeId)" @click="fillRest(scopeId)">补足到 100</button>
            </div>

            <p class="st-weight-hint">
              直接填每个知识点的占比（如 20 / 30 / 50），改哪个就是哪个，不会动其他项。
            </p>
          </div>

          <div class="st-res">
            <div class="st-res-head">
              <span>学习资源</span>
              <span class="st-res-count">{{ (selected.resources || []).length }} 个</span>
            </div>
            <ul v-if="(selected.resources || []).length" class="st-res-list">
              <li v-for="(r, i) in selected.resources || []" :key="i">
                <span class="st-res-type">{{ r.type }}</span>
                <button
                  class="st-res-name"
                  type="button"
                  :title="`打开：${r.title || r.url}`"
                  @click="openResource(r)"
                >{{ r.title || r.url }}</button>
                <button class="st-res-del" type="button" @click="removeRes(i)">✕</button>
              </li>
            </ul>
            <p v-else class="st-res-empty">还没有资源。可以上传文档 / PPT / 视频，或贴链接。</p>

            <div class="st-res-add">
              <input ref="fileInput" type="file" class="st-file" @change="onPickFile" />
              <button class="st-btn st-btn-sm" type="button" :disabled="uploading" @click="fileInput?.click()">
                {{ uploading ? '上传中…' : '上传文件' }}
              </button>
            </div>
            <div class="st-res-add">
              <input v-model="resUrl" class="st-input" placeholder="或粘贴资源链接" @keyup.enter="addLink" />
              <button class="st-btn st-btn-sm" type="button" @click="addLink">添加</button>
            </div>
          </div>

          <!-- 学情模式：选中节点时给出掌握度与根因 -->
          <div v-if="masteryMode && selected && masteryOf(selected.id) !== null" class="st-mastery-panel">
            <div class="smp-row">
              <span>掌握度</span>
              <b :class="'smp-' + masteryLevel(selected.id)">{{ masteryOf(selected.id) }}%</b>
            </div>
            <div v-if="mastery?.nodes?.[selected.id]?.root_cause" class="smp-root">
              根因在「{{ mastery.nodes[selected.id].root_cause.name }}」（{{ mastery.nodes[selected.id].root_cause.mastery }}%），先补上游再回头练这里。
            </div>
            <div v-if="mastery?.nodes?.[selected.id]?.prereqs?.length" class="smp-prereq">
              <span>前置能力</span>
              <em
                v-for="pq in mastery.nodes[selected.id].prereqs"
                :key="pq.id"
                :class="{ weak: pq.mastery !== null && pq.mastery < 78 }"
              >{{ pq.name }}{{ pq.mastery !== null ? ' ' + pq.mastery + '%' : '' }}</em>
            </div>
          </div>

          <div v-if="selectedKids.length" class="st-kids">
            <div class="st-kids-head">下属知识点（{{ selectedKids.length }}）</div>
            <div v-for="k in selectedKids" :key="k.id" class="st-kid" @click="selectedId = k.id">
              {{ k.name }}
            </div>
          </div>
        </template>
        <div v-else class="st-side-empty">{{ readonly ? '点一个节点查看详情' : '选中一个节点开始编辑' }}</div>
      </aside>
    </div>

    <transition name="st-fade">
      <div v-if="toast" class="st-toast">{{ toast }}</div>
    </transition>

    <!-- AI 挂接提案：逐行确认归属与权重，应用后仍未保存，可继续手动微调 -->
    <div v-if="aiOpen" class="st-modal-mask" @click.self="aiOpen = false">
      <div class="st-modal">
        <div class="st-modal-head">
          <b>AI 挂接提案</b>
          <button class="st-modal-x" type="button" @click="aiOpen = false">✕</button>
        </div>
        <p class="st-modal-sub">
          {{ aiRows.length }} 个内容节点给出归属建议<template v-if="aiResult?.unassigned.length">，{{ aiResult.unassigned.length }} 个不适合归入任何能力（见底部）</template><template v-if="aiResult?.dropped.length">，{{ aiResult.dropped.length }} 条无效建议已剔除</template>。逐行可改，应用后还要点「保存图谱」才生效。
        </p>
        <ul class="st-modal-list">
          <li v-for="row in aiRows" :key="row.node_id" class="st-modal-row">
            <span class="st-modal-node" :title="row.node_name">{{ row.node_name }}</span>
            <span class="st-modal-arrow">→</span>
            <select v-model="row.ability" class="st-input st-modal-select">
              <option v-for="o in aiAbilityOptions" :key="o.id" :value="o.id">{{ o.name }}</option>
            </select>
            <input class="st-input st-modal-w" type="number" min="0" max="100" v-model.number="row.weight" />
            <span class="st-modal-unit">%</span>
            <span class="st-modal-reason" :title="row.reason">{{ row.reason }}</span>
          </li>
          <li v-if="!aiRows.length" class="st-modal-row st-modal-none">模型没有给出可用的挂接建议，可以手动用「所属上级」调整。</li>
        </ul>
        <p v-if="aiResult?.unassigned.length" class="st-modal-un">
          未归入：{{ aiResult.unassigned.map((u) => u.node_name + (u.reason ? `（${u.reason}）` : '')).join('、') }}
        </p>
        <div class="st-modal-foot">
          <button class="st-btn" type="button" @click="aiOpen = false">取消</button>
          <button class="st-btn st-primary" type="button" @click="applyAiProposal">应用到画布</button>
        </div>
      </div>
    </div>

    <!-- 教材资源预览：带 token 取回的小节正文；不弹新标签是因为 401 -->
    <div
      v-if="resPreview || resLoading || resError"
      class="st-modal-mask"
      @click.self="closeResPreview"
    >
      <div class="st-modal st-res-modal">
        <div class="st-modal-head">
          <b>{{ resPreview?.title || resHint || '教材资源' }}</b>
          <button class="st-modal-x" type="button" @click="closeResPreview">✕</button>
        </div>
        <p v-if="resPreview?.chapter" class="st-res-chapter">{{ resPreview.chapter }}</p>
        <div v-if="resLoading" class="st-res-loading">正在读取教材…</div>
        <div v-else-if="resError" class="st-res-error">{{ resError }}</div>
        <div v-else class="st-res-content">{{ resPreview?.content || '这一节还没有正文' }}</div>
        <div class="st-modal-foot">
          <button class="st-btn" type="button" @click="closeResPreview">关闭</button>
          <button v-if="resPreview" class="st-btn st-primary" type="button" @click="gotoTextbookSection">
            在教材中查看 →
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* P0-7：scoped 蓝青变量 → 全局 token 别名（视觉规范 §2.7.1） */
.st-page {
  --ink: var(--ink-900);
  --line: var(--paper-400);
  --brand: var(--paper-accent, #0c8599);
  --brand-2: var(--paper-500);
  height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--paper-200);
  color: var(--ink);
  font-size: 13px;
  font-family: var(--font-sans);
}
.st-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 56px;
  padding: 0 var(--sp-6);
  background: var(--paper-50);
  border-bottom: 1px solid var(--line);
}
.st-title { display: flex; align-items: center; gap: 10px; }
.st-back {
  border: 1px solid var(--line);
  background: var(--paper-50);
  width: 30px; height: 30px;
  border-radius: var(--r-sm);
  cursor: pointer;
  font-size: 15px;
  color: var(--ink-500);
}
.st-course { font-size: 17px; font-weight: 700; }
.st-sub { font-size: 12px; color: var(--ink-400); margin-top: 2px; }
.st-page .st-dirty {
  margin-left: 8px;
  color: var(--warn);
  background: var(--warn-soft);
  border: 1px solid var(--warn);
  padding: 1px 6px;
  border-radius: var(--r-seal);
}
.st-ops { display: flex; gap: 8px; }
.st-btn {
  border: 1px solid var(--line);
  background: var(--paper-100);
  color: var(--ink);
  padding: 7px 14px;
  border-radius: var(--r-sm);
  cursor: pointer;
  font-size: 13px;
}
.st-btn:hover { border-color: var(--brand); }
.st-btn:disabled { opacity: 0.5; cursor: default; }
.st-primary { background: var(--brand); border-color: var(--brand); color: var(--paper-50); font-weight: 600; }
.st-link-btn { text-decoration: none; display: inline-flex; align-items: center; }
.st-btn-sm { padding: 6px 10px; font-size: 12px; white-space: nowrap; flex: 0 0 auto; }

.st-main { flex: 1; display: flex; min-height: 0; }
.st-state { padding: 40px; text-align: center; color: var(--ink-500); }
.st-err { color: var(--danger); }

.st-canvas { flex: 1; overflow: auto; position: relative; background:
  radial-gradient(circle at 1px 1px, var(--paper-400) 1px, transparent 0) 0 0 / 22px 22px; }
.st-inner { position: absolute; }

/* ---------- 连线权重标签 ---------- */
.st-wlabel {
  position: absolute; transform: translate(-50%, -50%); z-index: 3;
  padding: 1px 7px; border-radius: var(--r-pill);
  border: 1px solid var(--paper-400); background: var(--paper-50);
  color: var(--ink-500); font-size: 10.5px; font-weight: 600;
  font-family: inherit; line-height: 1.5; cursor: pointer;
  transition: border-color var(--dur-1) var(--ease-std), color var(--dur-1) var(--ease-std),
    background var(--dur-1) var(--ease-std);
}
.st-wlabel:hover { border-color: var(--brand); color: var(--brand); }
.st-wlabel.on { background: var(--brand); border-color: var(--brand); color: #fff; }

/* ---------- 悬停能力：子树聚焦 / 权重关系卡（仅学生端只读视图） ---------- */
.st-link { transition: opacity 0.3s var(--ease-out), stroke 0.2s, stroke-width 0.2s; }
.st-wlabel { transition: opacity 0.3s var(--ease-out), filter 0.3s var(--ease-out),
  border-color var(--dur-1) var(--ease-std), color var(--dur-1) var(--ease-std),
  background var(--dur-1) var(--ease-std), transform 0.2s var(--ease-out); }

.st-node.st-dim, .st-center.st-dim { opacity: 0.13; filter: blur(1.5px) saturate(0.35); }
.st-wlabel.dim { opacity: 0.1; filter: blur(1px); }
.st-link.dim { opacity: 0.08; filter: blur(1px); }

.st-link.hot { stroke: var(--brand); stroke-width: 2.4; }
.st-link.hot.d2 { stroke: rgba(var(--brand-rgb), 0.75); stroke-width: 1.8; }
.st-link.hot.d3 { stroke: rgba(var(--brand-rgb), 0.55); stroke-width: 1.4; opacity: 1; }
.st-wlabel.hot {
  background: var(--brand); border-color: var(--brand); color: #fff;
  transform: translate(-50%, -50%) scale(1.15);
  box-shadow: var(--shadow-2); z-index: 6; opacity: 1; filter: none;
}
.st-node.st-hot {
  border-color: var(--brand);
  box-shadow: 0 0 0 2px rgba(var(--brand-rgb), 0.22), var(--shadow-2);
}

.st-wcard {
  position: fixed; top: 78px; right: 16px; z-index: 60;
  width: 272px; max-height: calc(100vh - 130px); overflow-y: auto;
  padding: 13px 14px;
  border: 1px solid var(--paper-400); border-radius: var(--r-lg);
  background: var(--paper-50); box-shadow: var(--shadow-3);
  animation: stWcardIn 0.3s var(--ease-out);
}
@keyframes stWcardIn { from { opacity: 0; transform: translateX(10px); } }
.st-wcard-head { display: flex; align-items: center; gap: 7px; min-width: 0; }
.st-wcard-tag { flex: none; font-size: 9.5px; padding: 1px 7px; border-radius: var(--r-pill); background: var(--brand); color: #fff; }
.st-wcard-head b { font-size: 13px; color: var(--ink-900); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.st-wcard-sub { margin: 7px 0 4px; font-size: 10.5px; line-height: 1.6; color: var(--ink-500); }
.st-wcard-sub small { display: block; color: var(--ink-400); }
.st-wcard-group { border-top: 1px dashed var(--paper-300); margin-top: 5px; padding: 6px 0 2px; }
.st-wcard-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 2px 0; font-size: 11.5px; }
.st-wcard-row b { flex: none; color: var(--brand); font-variant-numeric: tabular-nums; font-weight: 700; }
.st-wcard-name { color: var(--ink-900); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.st-wcard-row.sub { padding-left: 11px; font-size: 11px; color: var(--ink-500); }
.st-wcard-row.sub .st-wcard-name { color: var(--ink-700); }
.st-wcard-row.sub b { font-weight: 600; }

/* ---------- 画布工具条（缩放 / 适应 / 自动排版） ---------- */
.st-pan-hint {
  margin: 0 8px 0 4px;
  font-size: 11px; color: var(--ink-500);
  pointer-events: none; letter-spacing: 0.02em; white-space: nowrap;
}
.st-zoom {
  position: absolute; left: 14px; bottom: 14px; z-index: 6;
  display: flex; align-items: center; gap: 2px;
  padding: 4px; border-radius: var(--r-md);
  background: var(--paper-50); border: 1px solid var(--paper-400);
  box-shadow: var(--shadow-2);
}
.st-zoom button {
  min-width: 26px; height: 24px; padding: 0 4px;
  border: none; border-radius: var(--r-sm); background: transparent;
  color: var(--ink-700); font-family: inherit; font-size: 13px; cursor: pointer;
}
.st-zoom button:hover { background: var(--brand-soft); color: var(--brand); }
.st-zoom i { width: 1px; height: 16px; background: var(--paper-400); margin: 0 3px; }
.st-zoom-val {
  min-width: 42px; text-align: center;
  font-size: 11.5px; color: var(--ink-500); font-variant-numeric: tabular-nums;
}
.st-zoom-txt { padding: 0 8px; font-size: 11.5px; }

/* ---------- 拖拽光标 ---------- */
.st-node { cursor: grab; }
.st-canvas.panning { cursor: grabbing; }
.st-canvas.dragging .st-node { cursor: grabbing; }

/* ---------- 侧栏：权重 ---------- */
.st-weight {
  margin: 10px 0 4px; padding: 10px;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-100);
}
.st-weight-head {
  display: flex; align-items: baseline; justify-content: space-between;
  font-size: 12px; color: var(--ink-500); margin-bottom: 8px;
}
.st-weight-head b { color: var(--brand); font-variant-numeric: tabular-nums; }
.st-weight-head b.warn { color: var(--warn); }
.st-weight-row { display: flex; align-items: center; gap: 6px; }
.st-weight-row .st-btn { white-space: nowrap; }
/* 能力下逐行分配：名称 + 输入 + % （三列，输入框右对齐好对齐小数点） */
.st-wdist { list-style: none; margin: 4px 0 0; padding: 0; display: flex; flex-direction: column; gap: 5px; }
.st-wdist li {
  display: grid; grid-template-columns: minmax(0, 1fr) 62px 11px;
  align-items: center; gap: 6px;
}
.st-wdist-name {
  font-size: 12px; color: var(--ink-700);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.st-weight-acts { display: flex; gap: 6px; margin-top: 9px; }
.st-weight-acts .st-btn { flex: 1 1 0; padding: 5px 0; }

.st-weight-input { width: 74px; text-align: right; font-variant-numeric: tabular-nums; }
.st-weight-unit { font-size: 12px; color: var(--ink-400); }
.st-weight-all { width: 100%; }
.st-weight-hint { margin: 8px 0 0; font-size: 11px; line-height: 1.6; color: var(--ink-500); }
.st-links { position: absolute; inset: 0; pointer-events: none; }
/* 连线墨阶：一级 paper-500、二级 paper-400（视觉规范 §2.7.5） */
.st-link { stroke: var(--paper-500); stroke-width: 1.6; }
.st-link.d2 { stroke: var(--paper-400); stroke-width: 1.2; }
.st-link.d3 { stroke: var(--paper-400); stroke-width: 1; opacity: 0.85; }

/* 能力依赖：虚线 + 箭头，归入语义警示通道（视觉规范 §2.7.5） */
.st-prereq-link {
  stroke: var(--warn);
  stroke-width: 1.4;
  stroke-dasharray: 5 4;
  opacity: 0.75;
}

.st-center-name { display: block; }
.st-center-add {
  position: absolute;
  right: -14px;
  top: 50%;
  transform: translateY(-50%);
  width: 26px; height: 26px;
  border-radius: var(--r-pill);
  border: 1px solid var(--brand);
  background: var(--paper-50);
  color: var(--brand);
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
  display: grid; place-items: center;
  box-shadow: var(--shadow-1);
  transition: background var(--dur-1) var(--ease-std), border-color var(--dur-1) var(--ease-std),
    color var(--dur-1) var(--ease-std);
  z-index: 5;
}
.st-center-add:hover {
  background: var(--brand-soft);
  border-color: var(--brand-deep);
  color: var(--brand-deep);
  transform: translateY(-50%); /* 纸面纪律：不 scale 不弹跳 */
}
.st-center {
  position: absolute;
  transform: translate(-50%, -50%);
  min-width: 150px;
  max-width: 240px;
  padding: 13px 18px;
  border-radius: var(--r-sm);
  /* 中心节点用墨蓝：绿在本系统里专指「达成 / 正确」，
     把它当"结构节点"的底色，会让画布看起来像"全部已完成"。 */
  background: var(--brand);
  color: var(--paper-50);
  font-size: 15px;
  font-weight: 700;
  text-align: center;
  box-shadow: none;
  z-index: 3;
}

/* 节点纸卡化：paper-50 底 + 1px 界线 + r-seal + shadow-1（视觉规范 §2.7.4） */
.st-node {
  position: absolute;
  transform: translate(-50%, -50%);
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border-radius: var(--r-seal);
  background: var(--paper-50);
  border: 1px solid var(--line);
  cursor: pointer;
  /* 210px 时"一键式迁移工具""执行计划与 WDR"都会折成 2~3 行，
     折行后节点变高、在固定行距里顶到邻居，看起来像叠在一起。 */
  max-width: 236px;
  transition: border-color 0.5s, background-color 0.5s, box-shadow 0.5s, transform 0.12s, opacity 0.3s var(--ease-out), filter 0.3s var(--ease-out);
  z-index: 2;
}
.st-node.d1 {
  font-weight: 600;
  font-size: 13.5px;
  padding: 10px 14px;
  border-color: var(--paper-500);
}
.st-node.d2 { font-size: 13px; color: var(--ink-700); }
.st-node.d3 { font-size: 12px; color: var(--ink-700); opacity: 0.92; }

/* 学生端只读：任务高亮 / 已掌握 / 只读标签 */
.st-node.st-focus { border-color: var(--seal); box-shadow: 0 0 0 2px rgba(5, 150, 105, 0.18); }
.st-node.st-done { border-color: var(--ok, var(--seal)); }
.st-node-tick { color: var(--seal); font-weight: 700; font-size: 11px; }
.st-readonly-tag {
  margin-left: 8px;
  font-size: 11px;
  color: var(--ink-500);
  border: 1px solid var(--paper-400);
  border-radius: 999px;
  padding: 1px 7px;
}
.st-ro-hint { font-size: 12px; color: var(--ink-500); margin-right: 4px; }

/* 只读详情卡 */
.st-ro-name { margin: 12px 0 6px; font-size: 15px; font-weight: 600; color: var(--ink-900); }
.st-ro-desc { margin: 0 0 12px; font-size: 12.5px; line-height: 1.6; color: var(--ink-700); }
.st-ro-meta { display: flex; flex-wrap: wrap; gap: 6px 12px; font-size: 11.5px; color: var(--ink-500); }
.st-ro-done { color: var(--seal); font-weight: 600; }
.st-ro-block { margin-top: 16px; border-top: 1px solid var(--paper-300); padding-top: 12px; }
.st-ro-sub { font-size: 12px; font-weight: 600; color: var(--ink-500); margin-bottom: 8px; }
.st-ro-res {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  width: 100%; text-align: left; font: inherit; font-size: 12px; color: var(--ink-700);
  padding: 7px 9px; margin-bottom: 6px; cursor: pointer;
  background: var(--paper-50); border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  transition: border-color var(--dur-1), background var(--dur-1);
}
.st-ro-res:hover { border-color: var(--brand); background: var(--paper-100); }
.st-ro-res > span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.st-ro-open { flex: none; font-size: 11px; color: var(--brand); }
.st-ro-none { font-size: 12px; color: var(--ink-400); margin: 0; }
.st-ro-task {
  display: block; width: 100%; text-align: left; margin-bottom: 6px;
  font: inherit; font-size: 12px; color: var(--ink-700); cursor: pointer;
  background: var(--paper-50); border: 1px solid var(--paper-400);
  border-radius: var(--r-sm); padding: 7px 9px;
  transition: border-color var(--dur-1), background var(--dur-1);
}
.st-ro-task:hover { border-color: var(--brand); background: var(--paper-100); }
.st-ro-task span { color: var(--ink-400); margin-right: 4px; font-variant-numeric: tabular-nums; }
.st-ro-task b { float: right; color: var(--seal); }
.st-node:hover { border-color: var(--brand); }
/* 学情三档色由主题层组件规则接管（.st-node.m-good/.m-watch/.m-weak），
   scoped 旧硬编码字面量已删除，主题层不再需要 !important 对抗 */
.st-node.m-none { opacity: 0.62; }
.st-node-pct {
  font-size: 10.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--ink-500);
  background: var(--paper-100);
  border-radius: var(--r-seal);
  padding: 0 4px;
  flex: 0 0 auto;
}
.st-node.m-good .st-node-pct { color: var(--ok); }
.st-node.m-watch .st-node-pct { color: var(--warn); }
.st-node.m-weak .st-node-pct { color: var(--danger); }

/* 学情汇总条 */
.st-mastery-bar {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  padding: 8px 18px; background: var(--paper-100);
  border-bottom: 1px solid var(--paper-400); font-size: 12px;
}
.smb-item { padding: 2px 9px; border-radius: var(--r-seal); font-weight: 600; }
.smb-good { background: var(--ok-soft); color: var(--ok); }
.smb-watch { background: var(--warn-soft); color: var(--warn); }
.smb-weak { background: var(--danger-soft); color: var(--danger); }
.smb-none { background: var(--paper-100); color: var(--ink-500); }
.smb-hint { margin-left: auto; color: var(--ink-400); font-size: 11.5px; }
.smb-play {
  border: 1px solid var(--paper-500); background: var(--paper-50); color: var(--brand);
  border-radius: var(--r-sm); padding: 3px 12px; font-size: 11.5px;
  cursor: pointer; font-family: inherit; white-space: nowrap;
}
.smb-play:hover:not(:disabled) { background: var(--brand-soft); border-color: var(--brand); }
.smb-play:disabled { opacity: 0.6; cursor: default; }

/* 学情模式开关：选中 = brand-soft 底 + brand 边（视觉规范 §2.7.2） */
.st-page .st-btn-on {
  background: var(--brand-soft) !important;
  border-color: var(--brand) !important;
  color: var(--brand-deep) !important;
}

.st-node.on {
  border-color: var(--brand);
  box-shadow: var(--ring-focus);
}
.st-node-name {
  overflow: hidden;
  /* 必须显式给 max-content：节点是 absolute + flex 的 shrink-to-fit 盒子，
     名字用 -webkit-box 时宽度会被压成 min-content，6 个字挤成 3 行，
     节点被撑高后顶到上下邻居，看起来像"图谱糊成一团"。 */
  /* 长章名（如「第十八章 新发和再现原虫…」）两行内收住，避免节点被撑高顶到邻居；
     全名放在 title 里，hover 可看完整内容（右面板里也能改）。 */
  width: max-content;
  max-width: 172px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  line-height: 1.35;
}

/* 一级节点＝能力：左缘 2px 黄铜印。
   黄铜在这里做「层级标记」，和绿色（达成）分开，一眼能看出哪些是一级能力。
   类名必须是 is-cap 而不是 cap —— cosmos 主题把 .cap 当作"全息屏容器"，
   会给它 position/width/height/padding/border，能力节点一沾上就变成
   1088×770 的大方框，整张图谱看起来像被几十块玻璃板压住。 */
.st-node.is-cap {
  padding: 11px 14px 11px 12px;
  border-left: 2px solid var(--accent);
  font-weight: 700;
  max-width: 264px;
}
.st-node-tag {
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--accent);
  background: var(--seal-soft);
  border-radius: var(--r-seal);
  padding: 1px 4px;
  flex: 0 0 auto;
}
.st-node-badge {
  font-size: 10px;
  color: var(--brand);
  background: rgba(var(--brand-rgb), 0.12);
  border-radius: var(--r-seal);
  padding: 0 4px;
}
.st-plus, .st-del {
  opacity: 0;
  border: none;
  background: transparent;
  cursor: pointer;
  font-size: 13px;
  line-height: 1;
  padding: 2px;
  transition: opacity 0.12s;
}
.st-node:hover .st-plus, .st-node:hover .st-del { opacity: 1; }
.st-plus { color: var(--brand); }
.st-del { color: var(--danger); }

.st-empty {
  position: absolute;
  /* 空态提示原来正压在中心课程名上（两者都是 50%/50%），
     往下让开一块，别让标题块盖住第一行字 */
  left: 50%; top: 50%;
  transform: translate(-50%, 0);
  margin-top: 46px;
  max-width: 300px;
  text-align: center;
  line-height: 1.75;
  color: var(--ink-400);
}

.st-side {
  width: 330px;
  flex: 0 0 330px;
  background: var(--paper-50);
  border-left: 1px solid var(--line);
  /* 底部多留 72px：右下角有固定的主题浮球和帮助按钮，原来的 24px
     会让「粘贴资源链接」输入框最后一行被压住（截图里就断在那儿）。 */
  padding: 14px 16px 96px;
  overflow: auto;
}
.st-side-head { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
.st-side-tag {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: var(--r-seal);
  background: rgba(var(--brand-rgb), 0.1);
  color: var(--brand);
}
.st-side-id { font-size: 11px; color: var(--ink-500); }
.st-field { display: block; margin-bottom: 12px; }
.st-field > span { display: block; font-size: 12px; font-weight: 600; color: var(--ink-500); margin-bottom: 5px; }
.st-input {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  padding: 7px 10px;
  font-size: 13px;
  color: var(--ink);
  background: var(--paper-50);
  outline: none;
}
.st-input:focus { border-color: var(--brand); background: var(--paper-50); box-shadow: var(--ring-focus); }
.st-textarea { resize: vertical; }
.st-select { width: 96px; flex: 0 0 96px; }

.st-res { margin-top: 18px; border-top: 1px dashed var(--line); padding-top: 14px; }
.st-res-head { display: flex; justify-content: space-between; font-size: 12px; color: var(--ink-500); margin-bottom: 8px; }
.st-res-count { color: var(--ink-400); }
.st-res-list { list-style: none; margin: 0 0 10px; padding: 0; }
.st-res-list li {
  display: flex; align-items: center; gap: 6px;
  padding: 6px 8px;
  border: none;
  border-bottom: 1px dotted var(--paper-400); /* 分隔虚线（视觉规范 §2.7.6） */
  margin-bottom: 2px;
  font-size: 12px;
}
.st-res-type {
  font-size: 10px;
  padding: 1px 5px;
  border-radius: var(--r-seal);
  background: var(--paper-100);
  color: var(--ink-500);
}
.st-res-name {
  flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  font: inherit; font-size: 12px; text-align: left; color: var(--ink-700);
  background: none; border: none; padding: 0; cursor: pointer;
}
.st-res-name:hover { color: var(--brand); text-decoration: underline; }
.st-res-del { border: none; background: transparent; color: var(--danger); cursor: pointer; }
.st-res-empty { font-size: 12px; color: var(--ink-400); margin: 0 0 10px; }
.st-res-add { display: flex; gap: 6px; margin-bottom: 8px; align-items: center; }
.st-res-add .st-input { min-width: 0; }
.st-file { display: none; }

/* 学情面板：掌握度 + 根因 */
.st-mastery-panel {
  margin-top: 16px; padding: 12px;
  background: var(--paper-100); border: 1px solid var(--paper-400); border-radius: var(--r-md);
}
.smp-row { display: flex; align-items: center; justify-content: space-between; font-size: 12px; color: var(--ink-500); }
.smp-row b { font-size: 18px; font-variant-numeric: tabular-nums; font-family: var(--font-serif); }
.smp-good { color: var(--ok); }
.smp-watch { color: var(--warn); }
.smp-weak { color: var(--danger); }
.smp-root {
  margin-top: 8px; padding: 8px 10px;
  background: var(--danger-soft); border-left: 3px solid var(--danger);
  font-size: 11.5px; line-height: 1.6; color: var(--danger);
}
.smp-prereq { margin-top: 8px; font-size: 11.5px; color: var(--ink-500); }
.smp-prereq > span { display: block; margin-bottom: 4px; }
.smp-prereq em {
  display: inline-block; font-style: normal; margin: 0 4px 4px 0;
  padding: 2px 7px; border-radius: var(--r-seal); background: var(--paper-100); color: var(--ink-500);
}
.smp-prereq em.weak { background: var(--danger-soft); color: var(--danger); font-weight: 600; }

.st-kids { margin-top: 18px; border-top: 1px dashed var(--line); padding-top: 12px; }
.st-kids-head { font-size: 12px; color: var(--ink-500); margin-bottom: 8px; }
.st-kid {
  padding: 7px 10px;
  border-radius: var(--r-sm);
  cursor: pointer;
  font-size: 12.5px;
  color: var(--ink-700);
  background: var(--paper-100);
}
.st-kid:hover { background: var(--brand-soft); }
.st-side-empty { color: var(--ink-400); text-align: center; padding: 40px 0; font-size: 12.5px; }

.st-toast {
  position: fixed;
  left: 50%; bottom: 26px;
  transform: translateX(-50%);
  background: rgba(var(--ink-rgb), 0.92);
  color: var(--paper-50);
  padding: 9px 18px;
  border-radius: var(--r-sm);
  font-size: 13px;
  z-index: 4000;
}
.st-fade-enter-active, .st-fade-leave-active { transition: opacity 0.2s; }
.st-fade-enter-from, .st-fade-leave-to { opacity: 0; }

/* ---------------- AI 挂接提案弹窗 ----------------
   纸白卡片居中，风格沿用本页（paper 变量），不引入新色系。 */
.st-modal-mask {
  position: fixed;
  inset: 0;
  background: rgba(var(--ink-rgb), 0.38);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 4200;
}
.st-modal {
  width: min(720px, 92vw);
  max-height: 78vh;
  display: flex;
  flex-direction: column;
  background: var(--paper-50);
  border: 1px solid var(--paper-400);
  border-radius: var(--r-md, 10px);
  padding: 18px 20px 16px;
  box-shadow: 0 18px 48px rgba(var(--ink-rgb), 0.22);
}
.st-modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 15px;
}
.st-modal-x {
  border: none;
  background: none;
  cursor: pointer;
  font-size: 14px;
  color: var(--ink-500);
}
.st-modal-sub { font-size: 12.5px; color: var(--ink-500); margin: 8px 0 12px; }
.st-modal-list {
  list-style: none;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  border-top: 1px solid var(--paper-300, var(--paper-400));
}
.st-modal-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px solid var(--paper-300, var(--paper-400));
  min-width: 0;
}
.st-modal-none { color: var(--ink-500); font-size: 13px; }
.st-modal-node {
  flex: 0 0 190px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  color: var(--ink-900);
}
.st-modal-arrow { color: var(--ink-500); flex: none; }
.st-modal-select { flex: 1 1 auto; min-width: 0; }
.st-modal-w { flex: 0 0 64px; text-align: right; }
.st-modal-unit { flex: none; font-size: 12px; color: var(--ink-500); }
.st-modal-reason {
  flex: 0 0 200px;
  font-size: 11.5px;
  color: var(--ink-500);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.st-modal-un { font-size: 12px; color: var(--ink-500); margin: 10px 0 0; }
.st-modal-foot {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 14px;
}

/* ---------------- 教材资源弹窗 ---------------- */
.st-res-modal { width: min(640px, 92vw); }
.st-res-chapter { font-size: 12px; color: var(--ink-500); margin: 8px 0 10px; }
.st-res-content {
  max-height: 52vh; overflow: auto; white-space: pre-wrap; word-break: break-word;
  font-size: 13px; line-height: 1.75; color: var(--ink-700);
  background: var(--paper-100); border: 1px solid var(--paper-400);
  border-radius: var(--r-sm); padding: 12px 14px;
}
.st-res-loading, .st-res-error {
  padding: 24px; text-align: center; font-size: 13px; color: var(--ink-500);
}
.st-res-error { color: var(--danger); }
</style>
