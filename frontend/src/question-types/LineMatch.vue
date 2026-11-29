<template>
  <div class="qt qt-line-match">
    <div class="qt-head">
      <span class="qt-title">{{ item.title || '连线题' }}</span>
      <span v-if="item.points" class="qt-points">{{ item.points }} 分</span>
    </div>

    <div v-if="payload.stem" class="qt-stem">{{ payload.stem }}</div>
    <div class="qt-hint">点击任意一侧卡片选中待配对端，再点另一侧完成连线；再点一次取消选中，点已连线的卡片可解除。</div>

    <div ref="boardRef" class="qt-lm-board">
      <!-- 真正的连线：SVG 覆盖整块板，贝塞尔曲线从左项右缘连到右项左缘。
           原先只在左项里写「→ 右项文本」，那只是文字提示，不是连线。 -->
      <svg class="qt-lm-wires" :viewBox="`0 0 ${size.w} ${size.h}`" aria-hidden="true">
        <path
          v-for="w in wires"
          :key="w.key"
          :d="w.d"
          :stroke="w.color"
          :stroke-dasharray="w.dashed ? '5 5' : undefined"
          fill="none"
          stroke-width="2"
          stroke-linecap="round"
        />
        <circle
          v-for="w in wires"
          :key="w.key + '-dot'"
          :cx="w.x2" :cy="w.y2" r="3.5"
          :fill="w.color"
        />
      </svg>

      <div class="qt-lm-col">
        <div class="qt-lm-col-title">左栏</div>
        <button
          v-for="(pr, i) in pairs"
          :key="`l${i}`"
          :ref="(el) => setLeftRef(el, i)"
          type="button"
          class="qt-lm-item"
          :class="leftClass(i)"
          :disabled="disabled"
          @click="clickLeft(i)"
        >
          <span class="qt-lm-text">{{ pr.left }}</span>
          <!-- 视觉上靠线表达配对；这里只留读屏文本，避免又变成"左侧附属文字" -->
          <span v-if="rightTextOf(i)" class="qt-lm-sr">已连到 {{ rightTextOf(i) }}</span>
        </button>
      </div>

      <div class="qt-lm-col">
        <div class="qt-lm-col-title">右栏</div>
        <button
          v-for="(r, j) in rightOrder"
          :key="`r${j}`"
          :ref="(el) => setRightRef(el, j)"
          type="button"
          class="qt-lm-item"
          :class="rightClass(j)"
          :disabled="disabled"
          @click="clickRight(j)"
        >
          <span class="qt-lm-text">{{ r }}</span>
        </button>
      </div>
    </div>

    <div class="qt-hint">已配对 {{ linkedCount }} / {{ pairs.length }}</div>

    <div v-if="verdict" class="qt-verdict" :class="verdictState(verdict)">
      <div class="qt-verdict-head">{{ verdictHead(verdict) }}</div>
      <div v-if="lines.length" class="qt-verdict-lines">
        <div v-for="(l, i) in lines" :key="i">{{ l }}</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { RendererProps } from './types'
import { verdictHead, verdictLines, verdictState } from './shared'

const props = defineProps<RendererProps>()
const emit = defineEmits<{ (e: 'update:modelValue', v: any): void }>()

interface PairSpec {
  left?: string
  right?: string
}

const payload = computed<Record<string, any>>(() => props.item?.payload ?? {})
const pairs = computed<PairSpec[]>(() => (Array.isArray(payload.value.pairs) ? payload.value.pairs : []))

function norm(v: any): string {
  return String(v ?? '').trim().toLowerCase()
}

function shuffle<T>(arr: T[]): T[] {
  const out = [...arr]
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[out[i], out[j]] = [out[j], out[i]]
  }
  return out
}

/** 右栏打乱展示（mapping 的值是右项文本，与顺序无关） */
const rightOrder = ref<string[]>(
  shuffle(pairs.value.map((p) => String(p?.right ?? '')))
)

/** 作答：{ mapping: { 左项下标: 右项文本 } } */
const mapping = ref<Record<string, string>>(
  props.modelValue?.mapping && typeof props.modelValue.mapping === 'object'
    ? { ...props.modelValue.mapping }
    : {}
)

/** 待配对端（R1 泛化）：任意一侧都可先选；同侧再点切换、点自身取消 */
const pending = ref<{ side: 'left' | 'right'; idx: number } | null>(null)

const linkedCount = computed(() => Object.keys(mapping.value).filter((k) => mapping.value[k]).length)

const lines = computed(() => verdictLines(props.verdict))

function rightTextOf(i: number): string {
  return mapping.value[String(i)] ?? ''
}

function emitModel() {
  emit('update:modelValue', { mapping: { ...mapping.value } })
}

function link(left: number, right: number) {
  const text = rightOrder.value[right]
  if (text === undefined) return
  // 双端冲突（R1）：右端文本被占 → 断开占用者；左端已配对 → 覆盖即断开旧线
  for (const k of Object.keys(mapping.value)) {
    if (k !== String(left) && mapping.value[k] === text) delete mapping.value[k]
  }
  mapping.value[String(left)] = text
  mapping.value = { ...mapping.value }
  emitModel()
}

function unlink(left: number) {
  delete mapping.value[String(left)]
  mapping.value = { ...mapping.value }
  emitModel()
}

function clickLeft(i: number) {
  if (props.disabled) return
  if (pending.value?.side === 'left' && pending.value.idx === i) {
    // 再次点击当前待配对端：取消选中
    pending.value = null
  } else if (pending.value?.side === 'right') {
    // 异侧配对：目标左项已连着这个右项时视为解除，否则连线（双端冲突由 link 处理）
    if (mapping.value[String(i)] === rightOrder.value[pending.value.idx]) unlink(i)
    else link(i, pending.value.idx)
    pending.value = null
  } else if (mapping.value[String(i)]) {
    // 已配对项点击解除连线（语义保留）
    unlink(i)
    pending.value = null
  } else {
    // 无待配对端或同侧切换
    pending.value = { side: 'left', idx: i }
  }
  void nextTick(measure)
}

function clickRight(j: number) {
  if (props.disabled) return
  if (pending.value?.side === 'right' && pending.value.idx === j) {
    // 再次点击当前待配对端：取消选中
    pending.value = null
  } else if (pending.value?.side === 'left') {
    // 异侧配对：待配对左项已连着这个右项时视为解除，否则连线（双端冲突由 link 处理）
    if (mapping.value[String(pending.value.idx)] === rightOrder.value[j]) unlink(pending.value.idx)
    else link(pending.value.idx, j)
    pending.value = null
  } else {
    const text = rightOrder.value[j]
    const owner = Object.keys(mapping.value).find((k) => mapping.value[k] === text)
    if (owner !== undefined) {
      // 已被占用的右项：点击解除占用者的连线（语义保留）
      unlink(Number(owner))
      pending.value = null
    } else {
      // 无待配对端或同侧切换：右项也可作为待配对端
      pending.value = { side: 'right', idx: j }
    }
  }
  void nextTick(measure)
}

function pairOk(i: number): boolean {
  return norm(mapping.value[String(i)]) === norm(pairs.value[i]?.right)
}

/** 判分后的配对状态：卡片颜色与连线颜色必须同源，否则会出现
 *  "线是绿的、卡片是红的"这种自相矛盾的画面。 */
function pairState(leftIdx: number | undefined): 'ok' | 'bad' | 'none' {
  if (!props.verdict || leftIdx === undefined) return 'none'
  return pairOk(leftIdx) ? 'ok' : 'bad'
}

function leftClass(i: number): Record<string, boolean> {
  const st = pairState(mapping.value[String(i)] ? i : undefined)
  return {
    linked: Boolean(mapping.value[String(i)]),
    pending: pending.value?.side === 'left' && pending.value.idx === i,
    ok: st === 'ok',
    bad: st === 'bad',
  }
}

function rightClass(j: number): Record<string, boolean> {
  const text = rightOrder.value[j]
  const owner = Object.keys(mapping.value).find((k) => mapping.value[k] === text)
  const st = pairState(owner !== undefined ? Number(owner) : undefined)
  return {
    linked: owner !== undefined,
    pending: pending.value?.side === 'right' && pending.value.idx === j,
    ok: st === 'ok',
    bad: st === 'bad',
    missed: Boolean(props.verdict) && owner === undefined,
  }
}

// ---------------------------------------------------------------------------
// 连线几何：按真实 DOM 位置算贝塞尔曲线
// ---------------------------------------------------------------------------
interface Wire {
  key: string
  d: string
  color: string
  dashed?: boolean
  x2: number
  y2: number
}

const boardRef = ref<HTMLElement | null>(null)
const leftEls = ref<(HTMLElement | null)[]>([])
const rightEls = ref<(HTMLElement | null)[]>([])
const size = ref({ w: 0, h: 0 })
const wires = ref<Wire[]>([])

function setLeftRef(el: any, i: number) {
  leftEls.value[i] = (el as HTMLElement) || null
}
function setRightRef(el: any, j: number) {
  rightEls.value[j] = (el as HTMLElement) || null
}

function wireColor(st: 'ok' | 'bad' | 'none'): string {
  if (st === 'ok') return '#34d399'
  if (st === 'bad') return '#f87171'
  return '#22d3ee'
}

function measure() {
  const board = boardRef.value
  if (!board) return
  const br = board.getBoundingClientRect()
  if (!br.width || !br.height) return
  size.value = { w: Math.round(br.width), h: Math.round(br.height) }

  const out: Wire[] = []
  for (const [k, text] of Object.entries(mapping.value)) {
    if (!text) continue
    const li = Number(k)
    const ri = rightOrder.value.indexOf(text)
    if (ri < 0) continue
    const le = leftEls.value[li]
    const re = rightEls.value[ri]
    if (!le || !re) continue
    const lr = le.getBoundingClientRect()
    const rr = re.getBoundingClientRect()
    const x1 = lr.right - br.left
    const y1 = lr.top - br.top + lr.height / 2
    const x2 = rr.left - br.left
    const y2 = rr.top - br.top + rr.height / 2
    // 控制点放在中缝里，线才会"绷"出来而不是贴着卡片
    const dx = Math.max(28, Math.abs(x2 - x1) * 0.48)
    const st = pairState(li)
    out.push({
      key: `${li}-${ri}`,
      d: `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`,
      color: wireColor(st),
      x2,
      y2,
    })
  }
  // 待配对端的渐隐短虚线：左端从右缘向右伸、右端从左缘向左伸，提示"从这里出发"
  if (pending.value) {
    if (pending.value.side === 'left') {
      const le = leftEls.value[pending.value.idx]
      if (le) {
        const lr = le.getBoundingClientRect()
        const y = lr.top - br.top + lr.height / 2
        const x1 = lr.right - br.left
        const x2 = x1 + Math.max(24, Math.min(56, (br.width - lr.width * 2) / 6))
        out.push({
          key: `pending-l-${pending.value.idx}`,
          d: `M ${x1} ${y} L ${x2} ${y}`,
          color: '#fbbf24',
          dashed: true,
          x2,
          y2: y,
        })
      }
    } else {
      const re = rightEls.value[pending.value.idx]
      if (re) {
        const rr = re.getBoundingClientRect()
        const y = rr.top - br.top + rr.height / 2
        const x1 = rr.left - br.left
        const x2 = x1 - Math.max(24, Math.min(56, (br.width - rr.width * 2) / 6))
        out.push({
          key: `pending-r-${pending.value.idx}`,
          d: `M ${x1} ${y} L ${x2} ${y}`,
          color: '#fbbf24',
          dashed: true,
          x2,
          y2: y,
        })
      }
    }
  }
  wires.value = out
}

let ro: ResizeObserver | null = null
function schedule() {
  void nextTick(measure)
}

watch(mapping, schedule, { deep: true })
watch(rightOrder, schedule)
watch(() => props.verdict, schedule)
watch(pending, schedule)

onMounted(() => {
  schedule()
  if (typeof ResizeObserver !== 'undefined' && boardRef.value) {
    ro = new ResizeObserver(() => schedule())
    ro.observe(boardRef.value)
  }
  window.addEventListener('resize', schedule)
})

onBeforeUnmount(() => {
  ro?.disconnect()
  window.removeEventListener('resize', schedule)
})
</script>

<style scoped>
.qt-lm-board {
  position: relative;
  display: flex;
  /* 中间留出通道：线必须看得见，贴在一起就画不出"连接"的感觉 */
  gap: clamp(56px, 12%, 120px);
}

.qt-lm-wires {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  overflow: visible;
  pointer-events: none;
  z-index: 0;
}

.qt-lm-col {
  position: relative;
  z-index: 1;
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.qt-lm-col-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--meta-cyan, #111827);
  text-align: center;
}

.qt-lm-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-height: 40px;
  padding: 8px 12px;
  border: 1px solid rgba(16, 185, 129, 0.22);
  border-radius: 8px;
  background: rgba(16, 185, 129, 0.04);
  color: var(--meta-text, #111827);
  font-size: 13px;
  line-height: 1.5;
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s, box-shadow 0.15s;
}

.qt-lm-item:hover:not(:disabled) {
  border-color: var(--meta-cyan, #111827);
  box-shadow: 0 0 10px rgba(16, 185, 129, 0.18);
}

.qt-lm-item:disabled {
  cursor: not-allowed;
  opacity: 0.85;
}

.qt-lm-item.linked {
  border-color: #0284c7;
  background: rgba(2, 132, 199, 0.1);
}

.qt-lm-item.pending {
  border-color: var(--meta-gold, #6B7280);
  background: rgba(245, 158, 11, 0.12);
  box-shadow: 0 0 10px rgba(245, 158, 11, 0.28);
}

.qt-lm-item.ok {
  border-color: #10b981;
  background: rgba(16, 185, 129, 0.12);
}

.qt-lm-item.bad {
  border-color: #ef4444;
  background: rgba(239, 68, 68, 0.1);
}

.qt-lm-item.missed {
  border-style: dashed;
}

.qt-lm-text {
  word-break: break-word;
}

/* 只给读屏用：视觉上配对关系由连线表达 */
.qt-lm-sr {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
  border: 0;
}
</style>
