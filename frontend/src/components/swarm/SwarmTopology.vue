<script setup lang="ts">
/**
 * 右栏协作拓扑：只负责「谁给谁发消息」的空间关系。
 * 入场等待是时间维度（席位签到 + 阶段时间轴），另见 SwarmBoot.vue，不复用这张图。
 * 动效原语在 motion.css：fx-grow（连线画出）/ fx-march（通道行进）/
 * fx-packet（单条消息飞过）/ fx-halo（节点脉冲）。
 * 只读事件，不发请求、不改数据。
 */
import { computed, ref, watch } from 'vue'
import { SEAT_META, EVENT_COLOR } from './seatMeta'
import type { SwarmEvent, SwarmSeat } from '@/api/swarm'

const props = defineProps<{
  events: SwarmEvent[]
  seats: SwarmSeat[]
  showLegend?: boolean
}>()
const showLegend = computed(() => props.showLegend !== false)

interface FlowNode { key: string; x: number; y: number; r: number; label: string; glyph: string; color: string; soft: string }
/* viewBox 300×246：Lead 居中，四子智能体四角，外网在上、学生在下 */
const POS: Record<string, [number, number, number]> = {
  web: [150, 18, 12], scout: [48, 62, 19], analyst: [252, 62, 19],
  host: [150, 118, 26], examiner: [48, 178, 19], judge: [252, 178, 19], user: [150, 224, 15],
}
const NODE_ORDER = ['web', 'scout', 'analyst', 'host', 'examiner', 'judge', 'user']
const nodes = computed<FlowNode[]>(() =>
  NODE_ORDER.map((key) => {
    const [x, y, r] = POS[key]
    const m = SEAT_META[key]
    return { key, x, y, r, label: m.label, glyph: m.glyph, color: m.color, soft: m.soft }
  }),
)
const nodeMap = computed(() => new Map(nodes.value.map((n) => [n.key, n])))
const pairKey = (a: string, b: string) => [a, b].sort().join('~')

/** 轻微弯曲的贝塞尔，避免所有线笔直穿过中心节点 */
function curved(a: FlowNode, b: FlowNode): string {
  const dx = b.x - a.x, dy = b.y - a.y
  const len = Math.hypot(dx, dy) || 1
  const bend = ((a.key.length + b.key.length) % 2 ? 1 : -1) * Math.min(16, len * 0.12)
  const cx = (a.x + b.x) / 2 - (dy / len) * bend
  const cy = (a.y + b.y) / 2 + (dx / len) * bend
  return `M${a.x},${a.y} Q${cx.toFixed(1)},${cy.toFixed(1)} ${b.x},${b.y}`
}
const BASE_PAIRS: [string, string][] = [
  ['web', 'scout'],
  ['host', 'scout'], ['host', 'analyst'], ['host', 'examiner'], ['host', 'judge'],
  ['host', 'user'],
]
const baseLinks = computed(() =>
  BASE_PAIRS.map(([a, b]) => ({ key: pairKey(a, b), d: curved(nodeMap.value.get(a)!, nodeMap.value.get(b)!) })),
)

const chain = computed(() => props.events.filter((e) => e.type !== 'message_delta'))
/** 历史别名与编排器事件映射到真实节点 */
function norm(k?: string): string {
  if (!k) return ''
  if (k === 'system' || k === 'lead') return 'host'
  if (k === 'grader' || k === 'coach') return 'examiner'
  return k
}
/** 事件 → 消息方向；没有收件人的内心活动返回 null，只做节点脉冲 */
function dirOf(e: SwarmEvent): [string, string] | null {
  const a = norm(e.agent), t = norm(e.to)
  switch (e.type) {
    case 'delegate':
    case 'handoff': return [a || 'host', t || 'scout']
    case 'opinion':
    case 'merge': return [a || 'scout', t || 'host']
    case 'debate': return [a || 'judge', t || 'host']
    case 'message': return ['host', 'user']
    case 'report': return ['judge', 'user']
    case 'interview_question': return ['examiner', 'user']
    case 'interview_score':
    case 'interview_done': return ['examiner', 'host']
    case 'tool': return ['web', 'scout']
    case 'stage': return ['host', t || 'user']
    default: return t ? [a || 'host', t] : null
  }
}

const activeNodes = computed(() => {
  const s = new Set<string>()
  const e = chain.value[chain.value.length - 1]
  if (e) {
    const a = norm(e.agent), t = norm(e.to)
    if (a) s.add(a)
    if (t) s.add(t)
    if (e.type === 'tool') { s.add('web'); s.add('scout') }
  }
  return s
})
const haloSet = computed(() => activeNodes.value)

/** 最近若干条事件涉及的通道：常亮 + 虚线行进 */
const hotLinks = computed(() => {
  const s = new Set<string>()
  for (const e of chain.value.slice(-14)) {
    const d = dirOf(e)
    if (d) s.add(pairKey(d[0], d[1]))
  }
  return s
})
const hotPaths = computed(() => baseLinks.value.filter((l) => hotLinks.value.has(l.key)))

/** 最新一条有方向的事件 → 按事件类型上色的消息飞点；key 变化触发重播 */
const packetSeq = ref(0)
const packet = computed(() => {
  const list = chain.value
  for (let i = list.length - 1; i >= 0 && i >= list.length - 4; i--) {
    const d = dirOf(list[i])
    if (!d) continue
    const na = nodeMap.value.get(d[0]), nb = nodeMap.value.get(d[1])
    if (!na || !nb || na.key === nb.key) continue
    return { d: curved(na, nb), color: EVENT_COLOR[list[i].type] || na.color }
  }
  return null
})
watch(() => chain.value.length, (n, o) => { if (n > o) packetSeq.value++ })

const seatTitle = (key: string) => {
  const s = props.seats.find((x) => x.key === key)
  return s ? `${s.name} · ${s.role_label}` : SEAT_META[key]?.label || key
}
const legend = [
  { label: '分派', color: EVENT_COLOR.delegate },
  { label: '意见', color: EVENT_COLOR.opinion },
  { label: '检索', color: EVENT_COLOR.tool },
  { label: '汇总', color: EVENT_COLOR.merge },
]
</script>

<template>
  <div class="sf-canvas">
    <svg class="sf-svg" viewBox="0 0 300 246" role="img" aria-label="专家团协作拓扑图">
      <path
        v-for="(l, i) in baseLinks"
        :key="'w' + l.key"
        :d="l.d"
        class="sf-wire fx-grow"
        :class="{ hot: hotLinks.has(l.key) }"
        pathLength="1"
        fill="none"
        :style="{ '--fx-i': i }"
      />
      <path
        v-for="l in hotPaths"
        :key="'m' + l.key"
        :d="l.d"
        class="sf-march fx-march"
        pathLength="1"
        fill="none"
      />
      <path
        v-if="packet"
        :key="packetSeq"
        :d="packet.d"
        class="sf-packet fx-packet"
        :style="{ stroke: packet.color }"
        pathLength="1"
        fill="none"
      />
      <g
        v-for="n in nodes"
        :key="n.key"
        class="sf-node"
        :class="{ active: haloSet.has(n.key) }"
        :transform="`translate(${n.x},${n.y})`"
      >
        <title>{{ seatTitle(n.key) }}</title>
        <circle
          v-if="haloSet.has(n.key)"
          :r="n.r + 7"
          class="sf-halo fx-halo"
          :style="{ stroke: n.color }"
        />
        <circle
          :r="n.r"
          class="sf-disc"
          :style="{ fill: n.key === 'host' ? n.color : n.soft, stroke: n.color }"
        />
        <text
          class="sf-glyph"
          :style="{ fill: n.key === 'host' ? '#fff' : n.color, fontSize: n.key === 'host' ? '16px' : '13px' }"
          text-anchor="middle"
          dy="0.36em"
        >{{ n.glyph }}</text>
        <text class="sf-name" :y="n.r + 13" text-anchor="middle">{{ n.label }}</text>
      </g>
    </svg>
    <div v-if="showLegend" class="sf-axis">
      <span v-for="l in legend" :key="l.label"><i :style="{ background: l.color }" />{{ l.label }}</span>
    </div>
  </div>
</template>

<style>
/* 非 scoped：同一张图要能在入场页（中栏）与右栏（aside）里都拿到样式 */
.sf-canvas {
  position: relative; border: 1px solid var(--sw-line, #dcdbd1); border-radius: 12px;
  background:
    radial-gradient(circle at 50% 48%, rgba(12, 133, 153, .055), transparent 62%),
    var(--sw-sub, #fafaf6);
  padding: 4px 6px 2px; overflow: hidden;
}
.sf-svg { display: block; width: 100%; height: auto; }
.sf-wire { stroke: var(--sw-soft, #eae9e1); stroke-width: 1.5; stroke-linecap: round; }
.sf-wire.hot { stroke: rgba(12, 133, 153, .42); stroke-width: 2; }
.sf-march { stroke: var(--sw-brand, #0c8599); stroke-width: 2.4; stroke-linecap: round; opacity: .8; }
.sf-packet { stroke-width: 4.2; stroke-linecap: round; filter: drop-shadow(0 0 4px rgba(12, 133, 153, .45)); }
.sf-disc { stroke-width: 1.6; transition: stroke-width .25s ease; }
.sf-node { transition: opacity .45s var(--fx-ease, ease), filter .45s var(--fx-ease, ease); }
.sf-node.active .sf-disc { stroke-width: 2.6; }
.sf-halo { fill: none; stroke-width: 2; opacity: .55; }
.sf-glyph { font-size: 13px; font-weight: 700; pointer-events: none; }
/* 节点标签常落在连线上：先用画布色描边再填字，避免线穿过文字 */
.sf-name {
  font-size: 10px; fill: var(--sw-mid, #6b7280); pointer-events: none;
  paint-order: stroke fill; stroke: var(--sw-sub, #fafaf6);
  stroke-width: 3px; stroke-linejoin: round;
}
.sf-axis { display: flex; justify-content: center; gap: 12px; padding: 0 0 7px; font-size: 9.5px; color: var(--sw-mid, #6b7280); }
.sf-axis span { display: inline-flex; align-items: center; gap: 4px; }
.sf-axis i { width: 7px; height: 7px; border-radius: 50%; display: inline-block; }
</style>
