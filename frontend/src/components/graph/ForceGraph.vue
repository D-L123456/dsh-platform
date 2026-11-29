<script setup lang="ts">
/**
 * 力导向关系图。
 *
 * 为什么要自己写而不是引 d3-force：
 *   项目对依赖很克制（教材解析都是标准库手写的），而「斥力 + 弹簧 + 向心 + 冷却」
 *   这套核心逻辑不到 80 行，引一个 300KB 的库不划算。
 *
 * 渲染：SVG 一层画边、一层画节点。缩放/平移用 transform，
 * 不重算布局，所以滚轮和拖拽永远跟手。
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

export interface FGNode {
  id: string
  name: string
  /** 分组键：同组同色（一般用章节） */
  group?: string
  /** 半径（px）。不给就按 level 推 */
  r?: number
  level?: number
  /** 层级图的父节点（径向树用它决定"谁在谁旁边展开"） */
  parent?: string | null
  /** 展开用的业务数据，组件不读，只回传给父组件 */
  meta?: any
}

export interface FGEdge {
  source: string
  target: string
  label?: string
  /** 线的强弱：parent/包含 用实线，related 用虚线 */
  kind?: 'tree' | 'related'
}

const props = withDefaults(
  defineProps<{
    nodes: FGNode[]
    edges: FGEdge[]
    /** 分组 → 颜色 */
    colors?: Record<string, string>
    height?: number
  }>(),
  { colors: () => ({}), height: 620 },
)

const emit = defineEmits<{ (e: 'select', node: FGNode | null): void }>()

interface Sim extends FGNode {
  x: number
  y: number
  vx: number
  vy: number
  r: number
  fx: number | null
  fy: number | null
  /** 中心节点：钉死在画布中心，拖完自动回位 */
  pinned?: boolean
  /** 圆内文字：中文名 6~8 字很常见，折成两行比截断成"函数的基本性…"好读 */
  lines: string[]
}

const host = ref<HTMLElement | null>(null)
const simNodes = ref<Sim[]>([])
const W = ref(900)
const H = ref(props.height)

const zoom = ref(1)
const panX = ref(0)
const panY = ref(0)
const ZOOM_MIN = 0.25
const ZOOM_MAX = 3

const selectedId = ref('')
const hoverId = ref('')

const PALETTE = ['#3b6ea5', '#4f8a5b', '#a8763e', '#6b5b95', '#a5544b', '#3f7d7a', '#7d6a4f', '#5a6b8c']

function groupColor(g?: string): string {
  if (!g) return 'var(--ink-400)'
  if (props.colors[g]) return props.colors[g]
  let h = 0
  for (let i = 0; i < g.length; i++) h = (h * 31 + g.charCodeAt(i)) >>> 0
  return PALETTE[h % PALETTE.length]
}

/** 节点半径：根最大，一级居中，二级最小 */
function radiusOf(n: FGNode): number {
  if (typeof n.r === 'number') return n.r
  const lv = n.level ?? 1
  return lv === 0 ? 40 : lv === 1 ? 30 : 19
}

/** 圆内文字：能一行放下一行，放不下折两行，两行还放不下才截断。
 *
 *  按圆直径算每行容量（一个汉字≈1 个字号宽），别用固定的字符数 ——
 *  r=26 和 r=15 能放的字数差一倍，写死会把大节点的字挤出圆外。
 */
function splitName(name: string, r: number, fontSize: number): string[] {
  const s = (name || '').trim()
  if (!s) return ['']
  // 圆内可用宽度约为直径的 0.86
  const per = Math.max(2, Math.floor((r * 2 * 0.86) / fontSize))
  if (s.length <= per) return [s]
  if (s.length <= per * 2) {
    const mid = Math.ceil(s.length / 2)
    return [s.slice(0, mid), s.slice(mid)]
  }
  return [s.slice(0, per - 1) + '…']
}

// ---------------- 布局 ----------------
let raf = 0
let alpha = 1

const byId = computed(() => new Map(simNodes.value.map((n) => [n.id, n])))

const edgePaths = computed(() => {
  return props.edges
    .map((e, i) => {
      const a = byId.value.get(e.source)
      const b = byId.value.get(e.target)
      if (!a || !b) return null
      const mx = (a.x + b.x) / 2
      const my = (a.y + b.y) / 2
      const lit =
        selectedId.value === e.source ||
        selectedId.value === e.target ||
        hoverId.value === e.source ||
        hoverId.value === e.target
      return { key: `${e.source}-${e.target}-${i}`, a, b, mx, my, label: e.label, kind: e.kind, lit }
    })
    .filter(Boolean) as any[]
})

const STIFF = 0.028
const REPULSE = 26000
const CENTER_PULL = 0.0022
const DAMP = 0.82

function step() {
  const ns = simNodes.value
  const n = ns.length
  if (!n) return
  const cx = W.value / 2
  const cy = H.value / 2

  // 斥力（O(n²)，200 个节点以内够用）
  for (let i = 0; i < n; i++) {
    const a = ns[i]
    for (let j = i + 1; j < n; j++) {
      const b = ns[j]
      let dx = b.x - a.x
      let dy = b.y - a.y
      let d2 = dx * dx + dy * dy
      if (d2 < 1) {
        dx = Math.random() - 0.5
        dy = Math.random() - 0.5
        d2 = 1
      }
      const d = Math.sqrt(d2)
      // 大节点之间也要留出空间
      const minGap = a.r + b.r + 14
      const force = REPULSE / Math.max(d2, minGap * minGap * 0.35)
      const ux = dx / d
      const uy = dy / d
      a.vx -= ux * force
      a.vy -= uy * force
      b.vx += ux * force
      b.vy += uy * force
    }
  }

  // 弹簧（边越短越"紧"，tree 边更硬）
  for (const e of props.edges) {
    const a = byId.value.get(e.source)
    const b = byId.value.get(e.target)
    if (!a || !b) continue
    const dx = b.x - a.x
    const dy = b.y - a.y
    const d = Math.hypot(dx, dy) || 1
    const rest = (a.r + b.r) * 2.6 + 106 + (e.kind === 'related' ? 80 : 0)
    const k = e.kind === 'related' ? STIFF * 0.5 : STIFF
    const f = (d - rest) * k
    const ux = dx / d
    const uy = dy / d
    a.vx += ux * f
    a.vy += uy * f
    b.vx -= ux * f
    b.vy -= uy * f
  }

  // 向心 + 积分
  for (const nd of ns) {
    nd.vx += (cx - nd.x) * CENTER_PULL
    nd.vy += (cy - nd.y) * CENTER_PULL
    if (nd.fx !== null) {
      nd.x = nd.fx
      nd.y = nd.fy ?? nd.y
      nd.vx = 0
      nd.vy = 0
      continue
    }
    nd.vx *= DAMP
    nd.vy *= DAMP
    nd.x += nd.vx * alpha
    nd.y += nd.vy * alpha
    // 限制在画布内，避免早期飞出视野
    const pad = nd.r + 6
    nd.x = Math.min(W.value - pad, Math.max(pad, nd.x))
    nd.y = Math.min(H.value - pad, Math.max(pad, nd.y))
  }
  alpha = Math.max(0.06, alpha * 0.994)
}

function tick() {
  step()
  raf = requestAnimationFrame(tick)
}

function reseed() {
  const ns = props.nodes
  const total = ns.length || 1
  // 初始沿圆周撒点：比纯随机收敛快，也不会一开始就重叠
  simNodes.value = ns.map((n, i) => {
    const ang = (i / total) * Math.PI * 2
    const rad = Math.min(W.value, H.value) * 0.32
    const rr = radiusOf(n)
    return {
      ...n,
      x: W.value / 2 + Math.cos(ang) * rad * (0.6 + Math.random() * 0.5),
      y: H.value / 2 + Math.sin(ang) * rad * (0.6 + Math.random() * 0.5),
      vx: 0,
      vy: 0,
      r: rr,
      fx: null,
      fy: null,
      lines: splitName(n.name, rr, rr >= 24 ? 11 : 10),
    }
  })
  // 中心节点钉死在画布正中：力导向里它连得最多，但一旦飘走整张图就散了
  const root = simNodes.value.find((n) => n.level === 0)
  if (root) {
    root.pinned = true
    root.x = W.value / 2
    root.y = H.value / 2
    root.fx = root.x
    root.fy = root.y
  }
  alpha = 1
  cancelAnimationFrame(raf)
  tick()
  // 收敛后停下（省电，也避免拖动时整图仍在抖）
  window.setTimeout(() => cancelAnimationFrame(raf), 6200)
}

// ---------------- 交互 ----------------
function zoomAt(next: number, cx?: number, cy?: number) {
  const el = host.value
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
  zoomAt(zoom.value * (e.deltaY > 0 ? 0.9 : 1.1), e.clientX, e.clientY)
}

const panning = ref(false)
let panStart = { sx: 0, sy: 0, px: 0, py: 0 }

function onDown(e: PointerEvent) {
  if (e.button !== 0) return
  panning.value = true
  panStart = { sx: e.clientX, sy: e.clientY, px: panX.value, py: panY.value }
  ;(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId)
}
function onMove(e: PointerEvent) {
  if (!panning.value) return
  panX.value = panStart.px + (e.clientX - panStart.sx)
  panY.value = panStart.py + (e.clientY - panStart.sy)
}
function onUp() {
  panning.value = false
}

let dragNode: Sim | null = null
function nodeDown(e: PointerEvent, n: Sim) {
  e.stopPropagation()
  if (e.button !== 0) return
  dragNode = n
  n.fx = n.x
  n.fy = n.y
  alpha = Math.max(alpha, 0.55)
  cancelAnimationFrame(raf)
  tick()
  window.setTimeout(() => cancelAnimationFrame(raf), 2400)
  ;(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId)
}

function nodeMove(e: PointerEvent) {
  if (!dragNode) return
  const el = host.value
  if (!el) return
  const r = el.getBoundingClientRect()
  const cx = r.left + r.width / 2 + panX.value
  const cy = r.top + r.height / 2 + panY.value
  dragNode.fx = (e.clientX - cx) / zoom.value + W.value / 2
  dragNode.fy = (e.clientY - cy) / zoom.value + H.value / 2
}

function nodeUp() {
  if (!dragNode) return
  if (dragNode.pinned) {
    dragNode.fx = W.value / 2
    dragNode.fy = H.value / 2
  } else {
    dragNode.fx = null
    dragNode.fy = null
  }
  dragNode = null
}

function pick(n: Sim) {
  selectedId.value = selectedId.value === n.id ? '' : n.id
  emit('select', selectedId.value ? n : null)
}

function fit() {
  zoom.value = 1
  panX.value = 0
  panY.value = 0
  reseed()
}

defineExpose({ fit, zoomIn: () => zoomAt(zoom.value * 1.18), zoomOut: () => zoomAt(zoom.value * 0.85), zoom })

function onResize() {
  const el = host.value
  if (!el) return
  W.value = el.clientWidth
  H.value = props.height
  reseed()
}

let ro: ResizeObserver | null = null
onMounted(() => {
  onResize()
  ro = new ResizeObserver(() => onResize())
  if (host.value) ro.observe(host.value)
})
onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  ro?.disconnect()
})

watch(
  () => [props.nodes, props.edges],
  () => reseed(),
  { deep: false },
)
</script>

<template>
  <div
    ref="host"
    class="fg"
    :class="{ panning }"
    :style="{ height: height + 'px' }"
    @wheel="onWheel"
    @pointerdown="onDown"
    @pointermove="onMove"
    @pointerup="onUp"
    @pointercancel="onUp"
    @pointerleave="onUp"
  >
    <svg class="fg-svg" :viewBox="`0 0 ${W} ${H}`" :width="W" :height="H">
      <g :transform="`translate(${panX} ${panY}) translate(${W / 2} ${H / 2}) scale(${zoom}) translate(${-W / 2} ${-H / 2})`">
        <!-- 边 -->
        <g class="fg-edges">
          <g v-for="e in edgePaths" :key="e.key">
            <line
              :x1="e.a.x" :y1="e.a.y" :x2="e.b.x" :y2="e.b.y"
              class="fg-line"
              :class="{ lit: e.lit, dash: e.kind === 'related' }"
            />
            <!-- 边标签：白底小字压在线上，像关系图里的"持股 30%" -->
            <g v-if="e.label" :transform="`translate(${e.mx} ${e.my})`">
              <rect
                :x="-(e.label.length * 5.4 + 8) / 2" y="-8"
                :width="e.label.length * 5.4 + 8" height="16" rx="2"
                class="fg-elabel-bg"
              />
              <text class="fg-elabel" text-anchor="middle" dy="3.5">{{ e.label }}</text>
            </g>
          </g>
        </g>

        <!-- 节点 -->
        <g class="fg-nodes">
          <g
            v-for="n in simNodes"
            :key="n.id"
            :transform="`translate(${n.x} ${n.y})`"
            class="fg-node"
            :class="{ on: selectedId === n.id, dim: selectedId && selectedId !== n.id && !edgePaths.some((e) => e.lit && (e.a.id === n.id || e.b.id === n.id)) }"
            @pointerdown="nodeDown($event, n)"
            @pointermove="nodeMove"
            @pointerup="nodeUp"
            @pointercancel="nodeUp"
            @pointerenter="hoverId = n.id"
            @pointerleave="hoverId = ''"
            @click.stop="pick(n)"
          >
            <circle :r="n.r + 3" class="fg-halo" :style="{ fill: groupColor(n.group) }" />
            <circle :r="n.r" :style="{ fill: groupColor(n.group) }" class="fg-dot" />
            <text class="fg-label" text-anchor="middle" :style="{ fontSize: (n.r >= 24 ? 11 : 10) + 'px' }">
              <tspan
                v-for="(ln, li) in n.lines" :key="li" :x="0"
                :dy="n.lines.length > 1 ? (li === 0 ? -1 : 12) : 4"
              >{{ ln }}</tspan>
            </text>
            <title>{{ n.name }}</title>
          </g>
        </g>
      </g>
    </svg>
  </div>
</template>

<style scoped>
.fg {
  position: relative;
  width: 100%;
  overflow: hidden;
  cursor: grab;
  touch-action: none;
  background: var(--paper-50);
  border: 1px solid var(--paper-300);
  border-radius: var(--r-md);
}
.fg.panning { cursor: grabbing; }
.fg-svg { display: block; }

.fg-line {
  stroke: var(--paper-500);
  stroke-width: 1.3;
  transition: stroke 0.15s, stroke-width 0.15s;
}
.fg-line.dash { stroke-dasharray: 4 4; stroke: var(--paper-400); }
.fg-line.lit { stroke: var(--brand); stroke-width: 1.8; }

.fg-elabel-bg { fill: var(--paper-50); opacity: 0.92; }
.fg-elabel { fill: var(--ink-400); font-size: 9px; }

.fg-node { cursor: pointer; }
.fg-halo { opacity: 0; transition: opacity 0.2s; }
.fg-node:hover .fg-halo { opacity: 0.16; }
.fg-node.on .fg-halo { opacity: 0.25; }
.fg-dot { transition: opacity 0.2s; }
.fg-node.dim { opacity: 0.28; }
.fg-label {
  fill: #fff;
  font-weight: 600;
  pointer-events: none;
  paint-order: stroke;
}
</style>
