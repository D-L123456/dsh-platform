<script setup lang="ts">
/**
 * 静态分簇知识图谱。
 *
 * 与 ForceGraph 的区别：**不做物理模拟，位置是算出来的**。
 *   力导向在演示时好看，但每次进页面节点位置都不一样、还会轻微抖动，
 *   老师截图放课件、学生对照记忆都不方便。这里按"章 → 节"一次性算好坐标：
 *   每章在椭圆轨道上占一个位，节围着本章排成环，位置永远一致。
 *
 * 视觉参照：中心-辐射式概念图（大圆主节点 + 小圆外圈 + 虚线箭头）。
 */
import { computed, ref } from 'vue'

export interface CGNode {
  id: string
  name: string
  level: number
  parent?: string | null
  group?: string
  meta?: any
}

const props = withDefaults(
  defineProps<{
    nodes: CGNode[]
    colors?: Record<string, string>
    /** 逻辑画布尺寸；容器按宽度等比缩放，坐标不重算 */
    width?: number
    height?: number
  }>(),
  { colors: () => ({}), width: 1240, height: 780 },
)

const emit = defineEmits<{ (e: 'select', node: CGNode | null): void }>()

const W = computed(() => props.width)
const H = computed(() => props.height)
const CX = computed(() => props.width / 2)
const CY = computed(() => props.height / 2)

const pickedId = ref('')
const hoverId = ref('')

/** 圆内文字：按直径折算每行字数，最多两行 */
function splitName(name: string, r: number, fs: number): string[] {
  const s = (name || '').trim()
  if (!s) return ['']
  const per = Math.max(2, Math.floor((r * 2 * 0.9) / fs))
  if (s.length <= per) return [s]
  // 最多三行："集合间的基本关系" 这种 8 字名，两行会截成"集合…"
  const rows = Math.min(3, Math.ceil(s.length / per))
  const size = Math.ceil(s.length / rows)
  const out: string[] = []
  for (let i = 0; i < s.length; i += size) out.push(s.slice(i, i + size))
  if (out.join('').length < s.length) out[out.length - 1] = out[out.length - 1].slice(0, size - 1) + '…'
  return out.slice(0, 3)
}

interface Placed extends CGNode {
  x: number
  y: number
  r: number
  fs: number
  lines: string[]
  color: string
}

const PALETTE = ['#7a9a6e', '#8f9b6a', '#9b7fae', '#e0a526', '#c08f7f', '#6d9bb0', '#a8834f', '#8a8f99']

function colorOf(group?: string): string {
  if (!group) return PALETTE[3]
  if (props.colors[group]) return props.colors[group]
  let h = 0
  for (let i = 0; i < group.length; i++) h = (h * 31 + group.charCodeAt(i)) >>> 0
  return PALETTE[h % PALETTE.length]
}

/** 计算布局：网格分格 —— 每个章占一格，节在格内环绕。
 *
 *  之前用"椭圆轨道 + 簇环"的思路，簇一多就互相压：椭圆半径写死，
 *  子节点环半径又只按兄弟数算，两个簇的环直接重叠（截图里三四个圆叠在一起）。
 *  改成先给每章分一块矩形领地，簇内再用领地短边算环绕半径，
 *  几何上就不可能出现跨簇重叠。
 */
const placed = computed<Placed[]>(() => {
  const chapters = props.nodes.filter((n) => n.level <= 1)
  const points = props.nodes.filter((n) => n.level > 1)
  const out: Placed[] = []
  if (!chapters.length && !points.length) return out

  const put = (node: CGNode, x: number, y: number, r: number, fs: number) => {
    out.push({ ...node, x, y, r, fs, lines: splitName(node.name, r, fs), color: colorOf(node.group) })
    return out[out.length - 1]
  }

  // 每章的子节点先分好组，算半径时才知道格子里要塞多少人
  const kidsOf: Record<string, CGNode[]> = {}
  for (const pt of points) {
    const key = pt.parent || chapters[0]?.id || '_'
    ;(kidsOf[key] ||= []).push(pt)
  }

  // 节点少就画大一点：整本书只有 27 个章时，每个圆可以 44px；
  // 单章有 18 个节时空间更富裕，节可以 30px。混在一屏（全部展开）时才缩小。
  const few = props.nodes.length <= 28

  const n = chapters.length
  const cols = Math.max(1, Math.ceil(Math.sqrt(n * 1.45)))
  const rows = Math.max(1, Math.ceil(n / cols))
  // 留边距：最外圈节点离画布边至少 44，否则会被裁掉半个圆
  const PAD = 44
  const cellW = (W.value - PAD * 2) / cols
  const cellH = (H.value - PAD) / rows

  const chapterPos: Record<string, { x: number; y: number }> = {}

  // 按行切片：最后一行不满时整行居中，别让右边空出一大块
  for (let ri = 0; ri * cols < chapters.length; ri++) {
    const rowItems = chapters.slice(ri * cols, ri * cols + cols)
    const offset = ((cols - rowItems.length) * cellW) / 2
    rowItems.forEach((ch, ci) => {
      const x = PAD + cellW * (ci + 0.5) + offset
      const y = PAD / 2 + cellH * (ri + 0.5)
      chapterPos[ch.id] = { x, y }
      put(ch, x, y, few ? 44 : 36, few ? 14 : 12.5)
    })
  }

  for (const chId of Object.keys(kidsOf)) {
    const kids = kidsOf[chId]
    const base = chapterPos[chId]
    if (!base) continue
    const m = kids.length
    const kidR = few ? (m > 14 ? 28 : 31) : m > 8 ? 20 : 22

    // 单环放不下时用**同心双环**：18 个节点挤一圈，环半径必须 ≥212 才不会互相贴住，
    // 而双环能把 9 个放内圈、9 个放外圈，节点就能放大到 31px 且文字清晰。
    const twoRings = few && m > 10
    const perRing = twoRings ? Math.ceil(m / 2) : m

    // 外环半径：受格子短边与"环上放得下 perRing 个直径"双重约束
    const maxByCell = Math.min(cellW * 0.46, (cellH * 0.46) / 0.9)
    const needByCount = (perRing * (kidR * 2 + 12)) / (Math.PI * 2)
    const ring = Math.max(Math.min(maxByCell, 9999), needByCount)
    const inner = ring * 0.58

    kids.forEach((k, j) => {
      // 从正上方开始均分，位置确定（同一份数据每次算出来都一样）
      if (twoRings) {
        const onInner = j % 2 === 1
        const idx = Math.floor(j / 2)
        const cnt = onInner ? Math.max(1, perRing - (perRing * 2 - m)) : perRing
        // 内圈的节点错开半个角度，避免和外圈连成一条直线
        const ang = -Math.PI / 2 + (idx / cnt) * Math.PI * 2 + (onInner ? Math.PI / cnt : 0)
        const rr = onInner ? inner : ring
        const x = base.x + Math.cos(ang) * rr
        const y = base.y + Math.sin(ang) * rr * 0.9
        put(k, x, y, kidR, kidR >= 28 ? 11 : kidR >= 20 ? 10 : 9.5)
        return
      }
      const ang = -Math.PI / 2 + (j / m) * Math.PI * 2
      const x = base.x + Math.cos(ang) * ring
      const y = base.y + Math.sin(ang) * ring * 0.9
      put(k, x, y, kidR, kidR >= 28 ? 11 : kidR >= 20 ? 10 : 9.5)
    })
  }

  return out
})

const byId = computed(() => new Map(placed.value.map((p) => [p.id, p])))

/** 连线：子 → 章，箭头指向章（"这项技术支撑这个主题"的读法） */
const links = computed(() => {
  const out: any[] = []
  for (const p of placed.value) {
    if (p.level <= 1) continue
    const parent = p.parent ? byId.value.get(p.parent) : null
    if (!parent) continue
    // 线段在圆周处收口，别穿进圆里
    const dx = parent.x - p.x
    const dy = parent.y - p.y
    const d = Math.hypot(dx, dy) || 1
    const ux = dx / d
    const uy = dy / d
    out.push({
      key: p.id,
      x1: p.x + ux * (p.r + 3),
      y1: p.y + uy * (p.r + 3),
      x2: parent.x - ux * (parent.r + 7),
      y2: parent.y - uy * (parent.r + 7),
      lit: pickedId.value === p.id || pickedId.value === parent.id || hoverId.value === p.id || hoverId.value === parent.id,
      faded: !!pickedId.value && pickedId.value !== p.id && pickedId.value !== parent.id,
    })
  }
  return out
})

/** 选中节点时，把它的说明（教材页码/描述）显示成一块注释 */
const note = computed(() => {
  const id = pickedId.value
  if (!id) return null
  const p = byId.value.get(id)
  if (!p?.meta) return null
  const text = p.meta.description || ''
  if (!text) return null
  const w = Math.min(240, Math.max(120, text.length * 12 + 24))
  return { x: p.x, y: p.y + p.r + 18, w, text }
})

const vb = computed(() => `0 0 ${W.value} ${H.value}`)

function pick(p: Placed) {
  pickedId.value = pickedId.value === p.id ? '' : p.id
  emit('select', pickedId.value ? p : null)
}

defineExpose({
  clear: () => { pickedId.value = '' },
})
</script>

<template>
  <div class="cg">
    <svg :viewBox="vb" class="cg-svg" preserveAspectRatio="xMidYMid meet" role="img">
      <defs>
        <marker
          id="cg-arrow" viewBox="0 0 8 8" refX="7" refY="4"
          markerWidth="7" markerHeight="7" orient="auto-start-reverse"
        >
          <path d="M0,0 L8,4 L0,8 Z" fill="#9aa3ad" />
        </marker>
        <marker
          id="cg-arrow-lit" viewBox="0 0 8 8" refX="7" refY="4"
          markerWidth="7" markerHeight="7" orient="auto-start-reverse"
        >
          <path d="M0,0 L8,4 L0,8 Z" fill="var(--brand)" />
        </marker>
      </defs>

      <!-- 连线：虚线 + 箭头 -->
      <g class="cg-links">
        <line
          v-for="l in links" :key="'l' + l.key"
          :x1="l.x1" :y1="l.y1" :x2="l.x2" :y2="l.y2"
          class="cg-link"
          :class="{ lit: l.lit, faded: l.faded }"
          :marker-end="l.lit ? 'url(#cg-arrow-lit)' : 'url(#cg-arrow)'"
        />
      </g>

      <!-- 节点 -->
      <g class="cg-nodes">
        <g
          v-for="p in placed" :key="p.id"
          class="cg-node"
          :class="{ on: pickedId === p.id, faded: !!pickedId && pickedId !== p.id && !links.some((l) => l.lit && l.key === p.id) }"
          @click="pick(p)"
          @pointerenter="hoverId = p.id"
          @pointerleave="hoverId = ''"
        >
          <circle :cx="p.x" :cy="p.y" :r="p.r" :fill="p.color" />
          <text
            :x="p.x" :y="p.y" text-anchor="middle"
            :style="{ fontSize: p.fs + 'px' }"
            class="cg-label"
          >
            <tspan
              v-for="(ln, i) in p.lines" :key="i" :x="p.x"
              :dy="p.lines.length > 1 ? (i === 0 ? -1 : p.fs + 2) : p.fs * 0.35"
            >{{ ln }}</tspan>
          </text>
          <title>{{ p.name }}</title>
        </g>
      </g>

      <!-- 选中注释：浅底小方块，贴着节点下方 -->
      <g v-if="note" class="cg-note">
        <rect :x="note.x - note.w / 2" :y="note.y" :width="note.w" height="30" rx="3" />
        <text :x="note.x" :y="note.y + 19" text-anchor="middle">{{ note.text.slice(0, 26) }}</text>
      </g>
    </svg>
  </div>
</template>

<style scoped>
.cg {
  width: 100%;
  background: var(--paper-50);
  border: 1px solid var(--paper-300);
  border-radius: var(--r-md);
  overflow: hidden;
}
.cg-svg { display: block; width: 100%; height: auto; }

.cg-link {
  stroke: #9aa3ad;
  stroke-width: 1.2;
  stroke-dasharray: 5 4;
  transition: stroke 0.15s, opacity 0.15s;
}
.cg-link.lit { stroke: var(--brand); stroke-width: 1.8; }
.cg-link.faded { opacity: 0.18; }

.cg-node { cursor: pointer; }
.cg-node circle { transition: opacity 0.15s, stroke-width 0.15s; }
.cg-node:hover circle { stroke: rgba(255, 255, 255, 0.85); stroke-width: 3; }
.cg-node.on circle { stroke: var(--brand); stroke-width: 3; }
.cg-node.faded { opacity: 0.25; }

.cg-label {
  fill: #fff;
  font-weight: 600;
  pointer-events: none;
  paint-order: stroke;
}
.cg-note rect { fill: var(--paper-100); stroke: var(--paper-400); stroke-width: 1; }
.cg-note text { fill: var(--ink-500); font-size: 11px; }
</style>
