<script setup lang="ts">
/**
 * 径向树（书页式知识图谱）· 原地展开版
 *
 * 设计语言：**印刷色彩系统**
 *   - 每章一个低饱和印刷色（蓝/绿/赭/紫/砖/青 六色轮转），柔色底 + 深色环；
 *   - 节点大小随篇幅呼吸：节多的章圆大、节少的圆小；
 *   - 连线按所属章的色（40% 透明），文字仍全部墨色；
 *   - 中心：墨蓝实心，页面唯一的高饱和点。
 *
 * 交互（关键改动）：
 *   **不做视图跳转**。点一个章，就在这个章周围把它的节「长出来」，
 *   同时把视图推过去让这个章落在屏幕正中——父节点即屏幕中心。
 *   其余章不消失，只是压暗成背景（0.16 透明），保留"我还在整本书里"的方位感。
 *
 * 子节点摆位：
 *   以父节点为圆心、朝"背离全书中心"的方向张成一个**椭圆**扇形（跨度随子节点数量变宽，
 *   最多约 260°，始终给朝向书本中心的一侧留出缺口）——
 *   画布是 1600×520 的横条，正圆一定被上下切掉，所以横着铺开、竖着收住；
 *   标签沿半径向外延伸，相邻两个按角度交替分两层防压字；
 *
 * 缩放：
 *   Ctrl/⌘ + 滚轮（含触控板捏合）以光标为中心缩放，**普通滚轮交给页面滚动**；
 *   拖空白平移，双击 / 「全书」复位。放大到视口里一个节点都不剩时，
 *   左下角会给一个「回到全书」的出口 —— 否则只剩放射状连线，看着像没渲染出来。
 */
import { computed, nextTick, ref } from 'vue'
import type { FGNode } from '@/components/graph/ForceGraph.vue'

const INK = '#1d3557'
const AMBER = '#9a6b22'
const GUIDE = '#e7e9ef'

/** 印刷色板：stroke 是能印在书上的深色，fill 是它的柔化底 */
const PRINT: Array<{ s: string; f: string }> = [
  { s: '#3b6ea5', f: '#e9f1f8' },   // 蓝
  { s: '#4f8a5b', f: '#ecf3ed' },   // 绿
  { s: '#a8763e', f: '#f6efe3' },   // 赭
  { s: '#6b5b95', f: '#efeaf6' },   // 紫
  { s: '#a5544b', f: '#f6ebe9' },   // 砖
  { s: '#3f7d7a', f: '#e8f1f1' },   // 青
]

interface Placed {
  id: string
  name: string
  x: number
  y: number
  r: number
  num: string
  anchor: 'start' | 'middle' | 'end'
  lx: number
  ly: number
  sub: string
  fill: string
  stroke: string
  /** 0 = 章，1 = 节 … */
  depth: number
  rootId: string
  /** 不属于当前关注分支 → 压暗成背景 */
  dim: boolean
  /** 已展开 */
  open: boolean
  hasKids: boolean
  /** 父节点 id（章为空串） */
  pid: string
  node: FGNode
}

interface TreeLink {
  id: string
  d: string
  color: string
  width: number
  dash: string
  opacity: number
}

const props = withDefaults(
  defineProps<{
    nodes: FGNode[]
    colors?: Record<string, string>
    center: string
    centerSub?: string
    width?: number
    height?: number
    pickedId?: string
    /** 闯关页带 ?task= 进来时高亮的章节节点（多个） */
    focusIds?: string[]
  }>(),
  { colors: () => ({}), centerSub: '', width: 1600, height: 700, pickedId: '', focusIds: () => [] },
)

const emit = defineEmits<{ (e: 'select', n: FGNode | null): void }>()

const focusSet = computed(() => new Set(props.focusIds ?? []))

const W = computed(() => props.width)
const H = computed(() => props.height)
const CX = computed(() => props.width / 2)
const CY = computed(() => props.height / 2)

function colorFor(chapter: number | undefined): { s: string; f: string } {
  if (!chapter || chapter < 1) return { s: INK, f: '#eef0f3' }
  return PRINT[(chapter - 1) % PRINT.length]
}

/** 书心文字：课程名最多两行 + 一行统计 */
const centerLines = computed(() => {
  const s = (props.center || '').trim() || '教材'
  if (s.length <= 8) return [s]
  const mid = Math.ceil(s.length / 2)
  return [s.slice(0, mid), s.slice(mid)]
})

const centerTextLayout = computed(() => {
  const lines = centerLines.value.slice(0, 2)
  const sub = props.centerSub
  if (lines.length === 1) {
    return sub
      ? [{ t: lines[0], y: -4, sub: false }, { t: sub, y: 18, sub: true }]
      : [{ t: lines[0], y: 5, sub: false }]
  }
  return sub
    ? [{ t: lines[0], y: -12, sub: false }, { t: lines[1], y: 4, sub: false }, { t: sub, y: 24, sub: true }]
    : [{ t: lines[0], y: -4, sub: false }, { t: lines[1], y: 14, sub: false }]
})

// ---------------- 视口（缩放 / 平移 / 动画） ----------------
const ZOOM_MIN = 0.4
const ZOOM_MAX = 3
const vx = ref(0)
const vy = ref(0)
const vw = ref(props.width)
const vh = ref(props.height)
const scale = computed(() => props.width / vw.value)
const svgEl = ref<SVGSVGElement | null>(null)
let raf = 0

/** 可视区的真实宽高比：写死 props.height/width 会让"居中"偏几十像素 */
function aspect(): number {
  const r = svgEl.value?.getBoundingClientRect()
  if (r && r.width > 0 && r.height > 0) return r.height / r.width
  return props.height / props.width
}

function clampView() {
  vw.value = Math.min(Math.max(vw.value, props.width / ZOOM_MAX), props.width / ZOOM_MIN)
  vh.value = vw.value * aspect()
  const maxX = props.width * 1.2
  const maxY = props.height * 1.2
  vx.value = Math.min(Math.max(vx.value, -maxX), maxX)
  vy.value = Math.min(Math.max(vy.value, -maxY), maxY)
}

function stopAnim() {
  if (raf) {
    cancelAnimationFrame(raf)
    raf = 0
  }
}

/** 视图推到位：把 (px,py) 放到屏幕正中，缩放到能装下 span 半宽 */
function viewTo(tx: number, ty: number, tw: number, animate = true) {
  const twc = Math.min(Math.max(tw, props.width / ZOOM_MAX), props.width / ZOOM_MIN)
  const ar = aspect()
  const thc = twc * ar
  const fx = tx - twc / 2
  const fy = ty - thc / 2
  if (!animate) {
    vw.value = twc
    vh.value = thc
    vx.value = fx
    vy.value = fy
    clampView()
    return
  }
  stopAnim()
  const s = { x: vx.value, y: vy.value, w: vw.value }
  const t0 = performance.now()
  const dur = 460
  const step = (t: number) => {
    const k = Math.min(1, (t - t0) / dur)
    const e = 1 - Math.pow(1 - k, 3)
    vw.value = s.w + (twc - s.w) * e
    vh.value = vw.value * ar
    vx.value = s.x + (fx - s.x) * e
    vy.value = s.y + (fy - s.y) * e
    if (k < 1) {
      raf = requestAnimationFrame(step)
    } else {
      raf = 0
      clampView()
    }
  }
  raf = requestAnimationFrame(step)
}

function zoomAtPoint(px: number, py: number, factor: number) {
  // factor > 1 = 放大（scale = W/vw 变大 ⇔ vw 变小）
  const s = scale.value
  const k = Math.min(ZOOM_MAX / s, Math.max(ZOOM_MIN / s, factor))
  if (k === 1) return
  vx.value = px - (px - vx.value) / k
  vy.value = py - (py - vy.value) / k
  vw.value /= k
  clampView()
}

function toSvg(e: { clientX: number; clientY: number }): { x: number; y: number } {
  const svg = svgEl.value
  if (!svg) return { x: CX.value, y: CY.value }
  const m = svg.getScreenCTM()
  if (!m) return { x: CX.value, y: CY.value }
  const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse())
  return { x: p.x, y: p.y }
}

function onWheel(e: WheelEvent) {
  // 只有按住 Ctrl / ⌘ 才缩放（触控板双指捏合在浏览器里也是这个事件）。
  // 原来普通滚轮就被当成缩放：画布铺满整屏，用户想往下翻页面，结果一路放大，
  // 27 个章节全被推到视口外 —— 看起来就像"下半部分不显示"。
  if (!e.ctrlKey && !e.metaKey) return
  e.preventDefault()
  stopAnim()
  const p = toSvg(e)
  zoomAtPoint(p.x, p.y, e.deltaY > 0 ? 0.88 : 1.14)
}

const panning = ref(false)
let panStart = { sx: 0, sy: 0, vx: 0, vy: 0, moved: false }

function onDown(e: PointerEvent) {
  if (e.button !== 0) return
  const t = e.target as Element
  if (t.closest('.rt-node')) return
  stopAnim()
  panning.value = true
  panStart = { sx: e.clientX, sy: e.clientY, vx: vx.value, vy: vy.value, moved: false }
  svgEl.value?.setPointerCapture?.(e.pointerId)
}

function onMove(e: PointerEvent) {
  if (!panning.value || !svgEl.value) return
  const rect = svgEl.value.getBoundingClientRect()
  const kx = vw.value / rect.width
  const ky = vh.value / rect.height
  const dx = (e.clientX - panStart.sx) * kx
  const dy = (e.clientY - panStart.sy) * ky
  if (!panStart.moved && Math.hypot(dx, dy) < 4) return
  panStart.moved = true
  vx.value = panStart.vx - dx
  vy.value = panStart.vy - dy
  clampView()
}

function onUp() {
  panning.value = false
}

function zoomStep(factor: number) {
  stopAnim()
  zoomAtPoint(CX.value, CY.value, factor)
}

function fitView() {
  expanded.value = []
  viewTo(CX.value, CY.value, props.width)
}

// ---------------- 树结构 ----------------
const expanded = ref<string[]>([])
const expandedSet = computed(() => new Set(expanded.value))

const byId = computed(() => {
  const m = new Map<string, FGNode>()
  for (const n of props.nodes) m.set(n.id, n)
  return m
})

const parentOf = (n: FGNode): string =>
  String((n as any).parent || (n.meta && n.meta.parent) || '')

const kidsOf = computed(() => {
  const m = new Map<string, FGNode[]>()
  for (const n of props.nodes) {
    const p = parentOf(n)
    if (!p) continue
    if (!m.has(p)) m.set(p, [])
    m.get(p)!.push(n)
  }
  return m
})

const roots = computed(() => props.nodes.filter((n) => !parentOf(n)))

function rootIdOf(n: FGNode): string {
  let cur: FGNode | undefined = n
  const seen = new Set<string>()
  while (cur && parentOf(cur) && !seen.has(cur.id)) {
    seen.add(cur.id)
    cur = byId.value.get(parentOf(cur))
  }
  return cur?.id || n.id
}

/** 展开中的分支所属的章：只有一个时，其他章全部压暗 */
const openRoots = computed(() => {
  const s = new Set<string>()
  for (const id of expanded.value) {
    const n = byId.value.get(id)
    if (n) s.add(rootIdOf(n))
  }
  return s
})

function ancestorsOf(id: string): string[] {
  const out: string[] = []
  let cur = byId.value.get(id)
  const seen = new Set<string>()
  while (cur && parentOf(cur) && !seen.has(cur.id)) {
    seen.add(cur.id)
    const p = parentOf(cur)
    out.unshift(p)
    cur = byId.value.get(p)
  }
  return out
}

// ---------------- 布局 ----------------
function trunc(s: string, n: number): string {
  const t = (s || '').trim()
  return t.length > n ? t.slice(0, n - 1) + '…' : t
}

/** 标签方向：沿"圆心 → 节点"的射线再往外一截 */
function labelPlace(
  cx: number, cy: number, x: number, y: number, r: number, tier = 0,
): { anchor: 'start' | 'middle' | 'end'; lx: number; ly: number } {
  const dx = x - cx
  const dy = y - cy
  const len = Math.hypot(dx, dy) || 1
  const ux = dx / len
  const uy = dy / len
  const anchor: 'start' | 'middle' | 'end' = ux > 0.35 ? 'start' : ux < -0.35 ? 'end' : 'middle'
  const off = anchor === 'middle' ? r + 16 + (tier % 2) * 34 : r + 14
  return { anchor, lx: x + ux * off, ly: y + uy * off }
}

/** 同一圈上的标签交替分两层，避免顶部/底部两两压字 */
function midTiers(
  cx: number, cy: number, items: Array<{ id: string; x: number; y: number }>,
): Map<string, number> {
  const mids = items
    .map((it) => ({ id: it.id, ang: Math.atan2(it.y - cy, it.x - cx) }))
    .sort((a, b) => a.ang - b.ang)
  const out = new Map<string, number>()
  mids.forEach((it, i) => out.set(it.id, i % 2))
  return out
}

/** 椭圆环半径：宽屏往左右铺，高屏往上下铺 */
const RX = computed(() => Math.min(Math.max(W.value * 0.5 - 190, 280), 620))
const RY = computed(() => Math.min(Math.max(H.value * 0.5 - 130, 190), 360))

/** 子节点那一圈的半径：**椭圆**，跟着画布的宽高比走。
 *  这个画布是 1600×520 的横条，正圆一定会被上下切掉，
 *  所以横着铺开（最多 430）、竖着收住（最多 210）。 */
function ringR(m: number): { rx: number; ry: number } {
  if (m <= 1) return { rx: 210, ry: 150 }
  return { rx: Math.min(430, 285 + m * 10), ry: Math.min(210, 148 + m * 5) }
}

/** 扇面跨度：2 个不张成 1 条线，多了最多 260°，朝书心那边留一个明显的开口 */
function fanSpan(m: number): number {
  if (m <= 1) return 0
  return Math.min(Math.PI * 2 * 0.72, Math.max(Math.PI * 0.6, (m - 1) * 0.42))
}

const placed = computed<Placed[]>(() => {
  const out: Placed[] = []
  const rs = roots.value
  const n = rs.length
  if (!n) return out

  const placeKids = (
    parent: FGNode, px: number, py: number, outAng: number,
    col: { s: string; f: string }, depth: number, rootId: string,
  ) => {
    const ch = kidsOf.value.get(parent.id) || []
    const m = ch.length
    if (!m) return
    const { rx, ry } = ringR(m)
    const span = fanSpan(m)
    const pts = ch.map((s, i) => {
      const ang = m === 1 ? outAng : outAng - span / 2 + (i * span) / (m - 1)
      return { s, ang, x: px + Math.cos(ang) * rx, y: py + Math.sin(ang) * ry }
    })
    const tiers = midTiers(px, py, pts.map((p) => ({ id: p.s.id, x: p.x, y: p.y })))
    pts.forEach(({ s, ang, x, y }, i) => {
      const r = 20
      const open = expandedSet.value.has(s.id)
      const hasKids = (kidsOf.value.get(s.id) || []).length > 0
      // 展开的节点：名字放进"内圈空位"（正下方），不然会被自己的子节点盖住
      const { anchor, lx, ly } = open
        ? { anchor: 'middle' as const, lx: x, ly: y + r + 17 }
        : labelPlace(px, py, x, y, r, tiers.get(s.id) || 0)
      out.push({
        id: s.id,
        // 节的名字常带"第十二节"前缀：圆圈里已经有 01/02 的序号，这里去掉，
        // 否则会出现"圆圈 01 + 文字第六节"的错位感，也更省横向空间
        name: s.name.replace(/^第\s*[一二三四五六七八九十百零\d]+\s*[节章]\s*/, '').trim() || s.name,
        node: s,
        x, y, r,
        num: String(i + 1).padStart(2, '0'),
        anchor, lx, ly,
        sub: s.meta?.page ? `p${s.meta.page}` : '',
        fill: col.f,
        stroke: col.s,
        depth,
        rootId,
        dim: openRoots.value.size > 0 && !openRoots.value.has(rootId),
        open,
        hasKids,
        pid: parent.id,
      })
      if (open) placeKids(s, x, y, ang, col, depth + 1, rootId)
    })
  }

  rs.forEach((c, i) => {
    const ang = -Math.PI / 2 + (i / n) * Math.PI * 2
    const x = CX.value + Math.cos(ang) * RX.value
    const y = CY.value + Math.sin(ang) * RY.value
    const kids = kidsOf.value.get(c.id) || []
    const secs = Number((c.meta as any)?.secs ?? kids.length ?? 0)
    const r = Math.min(34, 22 + Math.sqrt(Math.max(0, secs)) * 1.7)
    const col = colorFor(i + 1)
    const open = expandedSet.value.has(c.id)
    const { anchor, lx, ly } = open
      ? { anchor: 'middle' as const, lx: x, ly: y + r + 19 }
      : labelPlace(CX.value, CY.value, x, y, r, 0)
    out.push({
      id: c.id,
      name: c.name,
      node: c,
      x, y, r,
      num: String(i + 1).padStart(2, '0'),
      anchor, lx, ly,
      sub: secs ? `${secs} 节` : (c.meta?.page ? `p${c.meta.page}` : ''),
      fill: col.f,
      stroke: col.s,
      depth: 0,
      rootId: c.id,
      dim: openRoots.value.size > 0 && !openRoots.value.has(c.id),
      open,
      hasKids: kids.length > 0,
      pid: '',
    })
    if (open) placeKids(c, x, y, ang, col, 1, c.id)
  })

  // 章太多时标签会两两打架：先按角度分两层再统一挑，避免"某几个字被吃掉"
  const tiers = midTiers(CX.value, CY.value, out.filter((p) => p.depth === 0 && !p.open))
  for (const p of out) {
    if (p.depth !== 0 || p.open) continue
    const t = tiers.get(p.id) || 0
    if (t === 1) {
      const lp = labelPlace(CX.value, CY.value, p.x, p.y, p.r, 1)
      p.lx = lp.lx
      p.ly = lp.ly
    }
  }
  return out
})
const placedById = computed(() => {
  const m = new Map<string, Placed>()
  for (const p of placed.value) m.set(p.id, p)
  return m
})

/**
 * 视口里是不是一个节点都不剩（放大过头了）。
 *
 * 放大到 200% 以上时，27 个章会全部跑出屏幕，画布上只剩从书心射出去的连线 ——
 * 看起来像"下半部分没渲染出来"。这种情况下给一句明确的出口，而不是让人自己猜。
 */
const lostView = computed(() => {
  if (!placed.value.length) return false
  const x0 = vx.value
  const y0 = vy.value
  const x1 = x0 + vw.value
  const y1 = y0 + vh.value
  return !placed.value.some(
    (p) => p.x + p.r > x0 && p.x - p.r < x1 && p.y + p.r > y0 && p.y - p.r < y1,
  )
})

/** 连线：章 → 书心是实线，父 → 子是虚线。都按所属章的颜色 */
const links = computed<TreeLink[]>(() => {
  const out: TreeLink[] = []
  for (const p of placed.value) {
    if (p.depth === 0) {
      out.push({
        id: p.id,
        d: `M ${CX.value} ${CY.value} Q ${(CX.value + p.x) / 2 + (p.y - CY.value) * 0.1} ${(CY.value + p.y) / 2 - (p.x - CX.value) * 0.1} ${p.x} ${p.y}`,
        color: p.stroke,
        width: 1.6,
        dash: 'none',
        opacity: p.dim ? 0.03 : 0.38,
      })
      continue
    }
    const pa = placedById.value.get(p.pid)
    if (!pa) continue
    const mx = (pa.x + p.x) / 2
    const my = (pa.y + p.y) / 2
    const dx = p.x - pa.x
    const dy = p.y - pa.y
    out.push({
      id: p.id,
      d: `M ${pa.x} ${pa.y} Q ${mx - dy * 0.12} ${my + dx * 0.12} ${p.x} ${p.y}`,
      color: p.stroke,
      width: 1.2,
      dash: '4 4',
      opacity: p.dim ? 0.03 : 0.45,
    })
  }
  return out
})

// ---------------- 交互 ----------------
/**
 * 取景：把节点 x/y 摆到屏幕正中。
 * 缩放要同时受**宽和高**约束——画布是 1600×520 的横条，
 * 只按宽度算会让竖直方向的子节点被切掉（这一版踩过）。
 */
function centerOn(id: string) {
  const p = placedById.value.get(id)
  if (!p) return
  const m = (kidsOf.value.get(id) || []).length
  let halfW = 210
  let halfH = 150
  if (m) {
    const { rx, ry } = ringR(m)
    halfW = rx + p.r + 100
    halfH = ry + p.r + 62
  }
  const needW = 2 * halfW
  const needH = (2 * halfH) / aspect()
  viewTo(p.x, p.y, Math.max(needW, needH))
}

function toggle(id: string) {
  const p = placedById.value.get(id)
  if (!p) return
  if (expandedSet.value.has(id)) {
    // 收起来：保留祖先的展开状态，视图退回上一层的中心（或全书）
    expanded.value = ancestorsOf(id)
    const anc = expanded.value[expanded.value.length - 1]
    if (anc) {
      nextTick(() => centerOn(anc))
    } else {
      viewTo(CX.value, CY.value, props.width)
    }
    return
  }
  expanded.value = [...ancestorsOf(id), id]
  // 布局是同帧算出来的，等一拍再量位置
  nextTick(() => centerOn(id))
}

/** 搜索直达：把目标的祖先都展开，再把父节点摆到屏幕正中 */
async function focus(id: string) {
  const n = byId.value.get(id)
  if (!n) return
  const chain = ancestorsOf(id)
  expanded.value = [...chain, ...(kidsOf.value.get(id)?.length ? [id] : [])]
  await nextTick()
  const anchorId = chain[chain.length - 1] || id
  centerOn(anchorId)
}

defineExpose({ focus, reset: fitView })

function onPick(p: Placed) {
  emit('select', p.node)
  if (p.hasKids) toggle(p.id)
}

function nameMax(p: Placed): number {
  if (p.open) return 24
  return p.depth === 0 ? 18 : 15
}

function nodeTitle(p: Placed): string {
  const meta = (p.node.meta || {}) as any
  const page = meta.page
  const base = p.depth > 0 && page ? `第 ${page} 页 · ` : ''
  return base + (meta.description || p.name)
}
</script>

<template>
  <div class="rt">
    <svg
      ref="svgEl"
      class="rt-svg"
      :class="{ panning }"
      :viewBox="`${vx} ${vy} ${vw} ${vh}`"
      preserveAspectRatio="xMidYMid meet"
      @wheel="onWheel"
      @pointerdown="onDown"
      @pointermove="onMove"
      @pointerup="onUp"
      @pointercancel="onUp"
      @pointerleave="onUp"
      @dblclick="fitView"
    >
      <g class="rt-guides" :class="{ dim: openRoots.size > 0 }" fill="none">
        <ellipse :cx="CX" :cy="CY" :rx="RX" :ry="RY" :stroke="GUIDE" stroke-width="1" stroke-dasharray="2 6" />
        <ellipse :cx="CX" :cy="CY" :rx="RX * 0.55" :ry="RY * 0.55" :stroke="GUIDE" stroke-width="1" stroke-dasharray="2 6" />
      </g>

      <!-- 连线：章 → 书心（实线）；父 → 子（虚线，按章色） -->
      <g class="rt-links" fill="none">
        <path
          v-for="l in links"
          :key="'l' + l.id"
          :d="l.d"
          :stroke="l.color"
          :stroke-width="l.width"
          :stroke-dasharray="l.dash"
          :opacity="l.opacity"
        />
      </g>

      <g
        v-for="p in placed"
        :key="p.id"
        class="rt-node"
        :class="{ on: pickedId === p.id, open: p.open, dim: p.dim, focus: focusSet.has(p.id) }"
        @click.stop="onPick(p)"
      >
        <title>{{ nodeTitle(p) }}</title>
        <circle v-if="focusSet.has(p.id)" class="rt-focus-ring" :cx="p.x" :cy="p.y" :r="p.r + 11" />
        <!-- 展开中：一圈同色虚线，示意"这个分支已经打开了" -->
        <circle
          v-if="p.open"
          :cx="p.x" :cy="p.y" :r="p.r + 9"
          fill="none" :stroke="p.stroke" stroke-width="1.2"
          stroke-dasharray="2 4" opacity="0.45"
        />
        <circle
          v-if="pickedId === p.id"
          :cx="p.x" :cy="p.y" :r="p.r + 6"
          fill="none" :stroke="AMBER" stroke-width="1.6" opacity="0.7"
        />
        <circle
          class="rt-bg"
          :cx="p.x" :cy="p.y" :r="p.r"
          :fill="p.fill"
          :stroke="p.stroke"
          :stroke-width="pickedId === p.id ? 2.6 : 1.8"
        />
        <text
          :x="p.x" :y="p.y + (p.r >= 26 ? 5.5 : 4.5)"
          text-anchor="middle"
          :font-size="p.r >= 26 ? 14 : 12"
          font-weight="500"
          :fill="pickedId === p.id ? AMBER : p.stroke"
        >{{ p.num }}</text>
        <text
          :x="p.lx" :y="p.ly + 3"
          :text-anchor="p.anchor"
          :font-size="p.depth === 0 ? 13 : 12.5"
          font-weight="500"
          fill="var(--rt-name, #1a1f29)"
        >{{ trunc(p.name, nameMax(p)) }}</text>
        <text
          v-if="p.sub"
          :x="p.lx" :y="p.ly + 19"
          :text-anchor="p.anchor"
          font-size="10.5"
          :fill="AMBER"
          opacity="0.9"
        >{{ p.sub }}</text>
      </g>

      <g class="rt-center" :class="{ dim: openRoots.size > 0 }">
        <circle :cx="CX" :cy="CY" :r="64" fill="none" :stroke="INK" stroke-width="1" opacity="0.25" />
        <circle :cx="CX" :cy="CY" :r="54" :fill="INK" />
        <text
          v-for="(ln, i) in centerTextLayout"
          :key="i"
          :x="CX"
          :y="CY + ln.y + 4"
          text-anchor="middle"
          :font-size="ln.sub ? 10.5 : 13.5"
          :font-weight="ln.sub ? 400 : 500"
          :fill="ln.sub ? 'rgba(255,255,255,0.72)' : '#ffffff'"
        >{{ ln.t }}</text>
      </g>
    </svg>

    <div class="rt-zoom">
      <button type="button" title="缩小" @click="zoomStep(0.85)">−</button>
      <span class="rt-zoom-val">{{ Math.round(scale * 100) }}%</span>
      <button type="button" title="放大" @click="zoomStep(1.18)">+</button>
      <i />
      <button type="button" class="rt-zoom-txt" title="回到全书（双击画布同样生效）" @click="fitView">全书</button>
    </div>

    <button v-if="lostView" class="rt-lost" type="button" @click="fitView">
      放大到看不见节点了 · 点这里回到全书
    </button>
  </div>
</template>

<style scoped>
.rt { position: relative; width: 100%; height: 100%; }
/* 绝对定位铺满：百分比高度在某些父级（高度由 flex 撑出）上解析不出确定值，
   SVG 会退回"按 viewBox 宽高比算高度"，于是画布比容器矮一截。 */
.rt-svg { position: absolute; inset: 0; width: 100%; height: 100%; display: block; cursor: grab; }
.rt-svg.panning { cursor: grabbing; }
.rt-node { cursor: pointer; animation: rt-in 0.34s var(--ease-out, ease-out); transition: opacity 0.28s var(--ease-out, ease-out), filter 0.28s var(--ease-out, ease-out); }
.rt-node text { font-family: inherit; }
.rt-node:hover .rt-bg { filter: brightness(0.97); }
/* 不在这条分支上的章：压到几乎看不见 + 轻微失焦，
   展开后的那一簇才不会被底盘的圆点和名字搅乱；鼠标移上去再还原，仍然可以切换分支 */
.rt-node.dim { opacity: 0.09; filter: blur(1.2px); }
.rt-focus-ring { fill: none; stroke: var(--seal, #059669); stroke-width: 2; opacity: 0.85; }
.rt-node.focus .rt-bg { stroke-width: 2.6; }
.rt-node.dim:hover { opacity: 0.62; filter: none; }
.rt-node.dim text { pointer-events: none; }
.rt-center { transition: opacity 0.3s var(--ease-out, ease-out), filter 0.3s var(--ease-out, ease-out); }
.rt-center.dim { opacity: 0.14; filter: blur(1.4px); }
.rt-guides { transition: opacity 0.3s var(--ease-out, ease-out); }
.rt-guides.dim { opacity: 0.3; }

@keyframes rt-in {
  from { opacity: 0; }
  to { opacity: 1; }
}

.rt-zoom {
  position: absolute; left: 14px; bottom: 14px; z-index: 6;
  display: flex; align-items: center; gap: 2px;
  padding: 4px; border-radius: var(--r-sm, 3px);
  background: var(--paper-50, #fff); border: 1px solid var(--paper-400, #d8dfea);
  box-shadow: var(--shadow-2, 0 6px 18px rgba(26, 31, 41, 0.09));
}
.rt-zoom button {
  min-width: 26px; height: 24px; padding: 0 4px;
  border: none; border-radius: var(--r-sm, 3px); background: transparent;
  color: var(--ink-700, #3d4450); font-family: inherit; font-size: 13px; cursor: pointer;
}
.rt-zoom button:hover { background: var(--brand-soft, #eef0f3); color: var(--brand, #1d3557); }
.rt-zoom i { width: 1px; height: 16px; background: var(--paper-400, #d8dfea); margin: 0 3px; }
.rt-zoom-val {
  min-width: 42px; text-align: center;
  font-size: 11.5px; color: var(--ink-500, #6b7280); font-variant-numeric: tabular-nums;
}
.rt-zoom-txt { padding: 0 8px; font-size: 11.5px; }
/* 放大到看不见任何节点时的出口：贴在缩放条右侧，点一下就回全书 */
.rt-lost {
  position: absolute; left: 14px; bottom: 56px; z-index: 6;
  padding: 5px 11px;
  border: 1px solid var(--accent, #9a6b22); border-radius: var(--r-sm, 3px);
  background: var(--paper-50, #fff); color: var(--accent, #9a6b22);
  font-family: inherit; font-size: 11.5px; cursor: pointer;
  box-shadow: var(--shadow-2, 0 6px 18px rgba(26, 31, 41, 0.09));
}
.rt-lost:hover { background: var(--paper-100, #f6f6f1); }
</style>
