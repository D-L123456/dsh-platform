<script setup lang="ts">
/**
 * 入场等待页：解决的是「这段时间怎么过去」，不是「谁给谁发消息」。
 *
 * 与右栏 SwarmTopology 的分工：
 *   - 右栏＝空间（席位之间怎么传消息），交流全程都在
 *   - 这里＝时间（进行到哪一步、人齐了没、后台在扫什么），入场结束即消失
 * 所以这里不画拓扑、不画连线，用「席位逐个签到 + 阶段时间轴 + 检索扫描」表达进度。
 *
 * 动效语言来自演示库：gf-ai-ripple（等待一圈圈扩散）、cs-scanner（扫描光束），
 * 落到项目已有的 fx-rise / fx-pop / fx-halo / fx-sweep 原语上。
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { SEAT_KEYS, SEAT_META } from './seatMeta'
import type { SwarmEvent, SwarmSeat } from '@/api/swarm'

const props = defineProps<{
  events: SwarmEvent[]
  seats: SwarmSeat[]
  pct: number
  hint: string
  stalled: boolean
  eventLabel: (t: string) => string
  agentName: (a?: string) => string
  fmtClock: (ts?: string) => string
}>()
const emit = defineEmits<{ retry: [] }>()

const chain = computed(() => props.events.filter((e) => e.type !== 'message_delta'))

/** 席位签到：run_boot 每就位一位 emit 一条 phase=entrance 的 thought */
const entered = computed(() => {
  const s = new Set<string>()
  for (const e of chain.value) if (e.payload?.phase === 'entrance' && e.agent) s.add(e.agent)
  return s
})
const currentSeat = computed(() => {
  for (let i = chain.value.length - 1; i >= 0; i--) {
    const e = chain.value[i]
    if (e.payload?.phase === 'entrance' && e.agent) return e.agent
  }
  return ''
})

const STAGES = [
  { key: 'session', label: '建立会话' },
  { key: 'seats', label: '席位就位' },
  { key: 'search', label: '联网探查' },
  { key: 'brief', label: '归纳简报' },
  { key: 'ready', label: '准备就绪' },
]
/** 阶段由事件推导，比按百分比猜更准 */
const stageIndex = computed(() => {
  const evs = chain.value
  if (evs.some((e) => e.type === 'merge' && e.payload?.phase === 'ready')) return 4
  const steps = evs.filter((e) => e.type === 'stage' && e.payload?.step)
  const lastStep = String(steps[steps.length - 1]?.payload?.step || '')
  if (lastStep === 'briefing') return 3
  if (evs.some((e) => e.type === 'tool')) return 2
  if (evs.some((e) => e.payload?.phase === 'entrance')) return 1
  return 0
})
const stageLabel = computed(() => STAGES[stageIndex.value]?.label || '')

/** 检索命中链接是过程值，不叫「公开来源」，避免与简报的 sources.length 口径打架 */
const hitCount = computed(() => {
  const urls = new Set<string>()
  for (const e of chain.value) {
    if (e.type !== 'tool') continue
    for (const l of (e.payload?.links || [])) if (l?.url) urls.add(l.url)
  }
  return urls.size
})

/** 等待页不能只靠 SSE 驱动：后端并发检索时可能几十秒没有新事件，
 *  页面必须自己让「时间在流动」可见。计时器只影响显示，不碰任何数据。 */
const elapsed = ref(0)
let ticker: number | undefined
onMounted(() => { ticker = window.setInterval(() => { elapsed.value += 1 }, 1000) })
onBeforeUnmount(() => { if (ticker) window.clearInterval(ticker) })
const fmtElapsed = (s: number) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
/** 人齐之后就进入「后台检索」视觉，不等 tool 事件到达 */
const seatsReady = computed(() => entered.value.size >= SEAT_KEYS.length)
const slowHint = computed(() => elapsed.value > 15 && stageIndex.value < 3)

const current = computed(() => chain.value[chain.value.length - 1] || null)
const currentKey = computed(() => `${chain.value.length}-${current.value?.type || ''}`)
const bootLog = computed(() => chain.value.slice(-14))
const clip = (s?: string) => {
  const t = (s || '').replace(/\s+/g, ' ').trim()
  return t.length > 88 ? t.slice(0, 88) + '…' : t
}
const seatTitle = (key: string) => {
  const s = props.seats.find((x) => x.key === key)
  return s ? `${s.name} · ${s.role_label}` : SEAT_META[key]?.label || key
}
</script>

<template>
  <div class="sw-boot sb-wrap">
    <div class="sb-head">
      <span class="sb-kicker">STEP {{ stageIndex + 1 }} / {{ STAGES.length }} · {{ stageLabel }}</span>
      <h2>专家团正在入场</h2>
      <p>{{ hint }}</p>
      <!-- 入场进度是 SSE 实时累加值，按约定不套数字滚动 -->
      <div class="sb-progress fx-sweep"><i :style="{ width: pct + '%' }" /></div>
      <div class="sb-pctline">
        <b>{{ pct }}%</b>
        <small>专家在各自准备 · 已等待 {{ fmtElapsed(elapsed) }}</small>
      </div>
    </div>

    <!-- 人员签到：不是拓扑，是「人到齐了没」 -->
    <div class="sb-seats">
      <div
        v-for="(k, i) in SEAT_KEYS"
        :key="k"
        class="sb-seat"
        :class="{ on: entered.has(k), now: currentSeat === k }"
        :style="{ '--fx-i': i }"
        :title="seatTitle(k)"
      >
        <div class="sb-avatar" :style="{ background: SEAT_META[k].soft, borderColor: SEAT_META[k].color }">
          <i v-if="entered.has(k)" class="sb-halo fx-halo" :style="{ borderColor: SEAT_META[k].color }" />
          <b :style="{ color: SEAT_META[k].color }">{{ SEAT_META[k].glyph }}</b>
        </div>
        <span class="sb-name">{{ SEAT_META[k].label }}</span>
        <small>{{ entered.has(k) ? '已就位' : '等待中' }}</small>
      </div>
    </div>

    <!-- 阶段时间轴：等待是时间问题，用时间表达，不再复制右栏的空间图 -->
    <div class="sb-timeline">
      <div class="sb-track"><i :style="{ width: pct + '%' }" /></div>
      <div
        v-for="(s, i) in STAGES"
        :key="s.key"
        class="sb-step"
        :class="{ done: i <= stageIndex, now: i === stageIndex }"
        :style="{ left: (i / (STAGES.length - 1)) * 100 + '%' }"
      >
        <i class="sb-dot" />
        <span>{{ s.label }}</span>
      </div>
    </div>

    <!-- 检索阶段：扫描骨架表达「后台在读网页」，不堆一屏文字 -->
    <div v-if="seatsReady" class="sb-scan">
      <div class="sb-scan-head">
        <b>{{ stageIndex >= 3 ? '正在归纳两张意见卡' : '正在核对公开资料' }}</b>
        <span>{{ hitCount ? '已带回 ' + hitCount + ' 条链接' : '连接公开资料源中' }}</span>
      </div>
      <div v-for="n in 3" :key="n" class="sb-skeleton fx-sweep" :style="{ '--fx-i': n }"><i /></div>
      <p v-if="slowHint" class="sb-wait-note">联网检索通常需要 20–40 秒，页面仍在运行，请稍候。</p>
    </div>

    <!-- 最新动作只留一句话 -->
    <div v-if="current" :key="currentKey" class="sb-now fx-rise">
      <span class="sb-tag">{{ eventLabel(current.type) }}</span>
      <b>{{ agentName(current.agent) }}</b>
      <p>{{ clip(current.text) }}</p>
    </div>

    <details class="sb-log">
      <summary>实时过程 <span>{{ bootLog.length }} 条</span></summary>
      <div class="sb-log-lines">
        <div v-for="(e, i) in bootLog" :key="i" class="sb-line">
          <span class="sb-tag">{{ eventLabel(e.type) }}</span>
          <b>{{ agentName(e.agent) }}</b>
          <span>{{ e.text }}</span>
          <time>{{ fmtClock(e.ts) }}</time>
        </div>
        <div v-if="!bootLog.length" class="sw-note">正在建立会话……</div>
      </div>
    </details>

    <p class="sb-tip">
      等待不是空转：情报官检索公开资料，学情分析师拆平台数据，主理人汇总两张意见卡。
      <button v-if="stalled" type="button" class="sw-link" @click="emit('retry')">重新入场</button>
    </p>
  </div>
</template>

<style>
/* 类名前缀 sb-，与右栏 sf- 完全独立；颜色沿用 --sw-* 主题变量 */
.sw-boot.sb-wrap { max-width: 620px; width: 100%; margin: auto; padding: 26px 24px; display: flex; flex-direction: column; gap: 20px; }

.sb-head { text-align: center; }
.sb-kicker { display: inline-block; font-size: 10px; letter-spacing: .8px; color: var(--sw-brand, #0c8599); background: rgba(12, 133, 153, .09); border-radius: 999px; padding: 3px 10px; }
.sb-head h2 { font-size: 19px; font-weight: 600; margin: 10px 0 5px; color: var(--sw-ink, #1a1f29); }
.sb-head p { color: var(--sw-mid, #6b7280); margin: 0 0 15px; font-size: 12px; min-height: 18px; }
.sb-progress { height: 6px; border-radius: 6px; background: var(--sw-soft, #eae9e1); overflow: hidden; max-width: 340px; margin: 0 auto; }
.sb-progress i { display: block; height: 100%; background: var(--sw-brand, #0c8599); transition: width .45s var(--fx-ease, ease); }
.sb-pctline { display: flex; align-items: baseline; justify-content: center; gap: 10px; margin-top: 7px; }
.sb-pctline b { font-size: 17px; font-weight: 600; color: var(--sw-brand, #0c8599); font-variant-numeric: tabular-nums; }
.sb-pctline small { font-size: 10.5px; color: var(--sw-mid, #6b7280); }

/* 席位签到：逐个浮起、就位时点亮，未就位保持灰态虚线 */
.sb-seats { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px; }
.sb-seat {
  display: flex; flex-direction: column; align-items: center; gap: 5px;
  padding: 12px 4px 10px; border: 1px solid var(--sw-line, #dcdbd1); border-radius: 12px;
  background: var(--sw-sub, #fafaf6); opacity: .48;
  transition: opacity .5s var(--fx-ease, ease), border-color .5s var(--fx-ease, ease),
              background .5s var(--fx-ease, ease), transform .5s var(--fx-ease, ease);
}
.sb-seat.on { opacity: 1; background: var(--sw-card, #fff); border-color: rgba(12, 133, 153, .3); animation: sb-in .55s var(--fx-ease, ease) both; animation-delay: calc(var(--fx-i, 0) * 80ms); }
.sb-seat.now { box-shadow: 0 0 0 2px rgba(12, 133, 153, .12); }
@keyframes sb-in { from { opacity: 0; transform: translateY(12px) scale(.96); } }
.sb-avatar { position: relative; width: 38px; height: 38px; border-radius: 50%; border: 1.6px dashed var(--sw-line, #dcdbd1); display: grid; place-items: center; }
.sb-seat.on .sb-avatar { border-style: solid; }
.sb-avatar b { font-size: 15px; font-weight: 700; }
.sb-halo { position: absolute; inset: -4px; border: 2px solid; border-radius: 50%; opacity: .5; }
.sb-name { font-size: 11px; font-weight: 600; color: var(--sw-ink, #1a1f29); }
.sb-seat small { font-size: 9.5px; color: var(--sw-mid, #6b7280); }

/* 阶段时间轴 */
.sb-timeline { position: relative; height: 42px; margin: 0 8px; }
.sb-track { position: absolute; left: 0; right: 0; top: 7px; height: 2px; background: var(--sw-soft, #eae9e1); border-radius: 2px; }
.sb-track i { display: block; height: 100%; background: var(--sw-brand, #0c8599); border-radius: 2px; transition: width .6s var(--fx-ease, ease); }
.sb-step { position: absolute; top: 0; transform: translateX(-50%); display: flex; flex-direction: column; align-items: center; gap: 6px; white-space: nowrap; }
.sb-dot { width: 10px; height: 10px; border-radius: 50%; background: var(--sw-card, #fff); border: 2px solid var(--sw-soft, #eae9e1); transition: all .4s var(--fx-ease, ease); }
.sb-step.done .sb-dot { border-color: var(--sw-brand, #0c8599); background: var(--sw-brand, #0c8599); }
.sb-step.now .sb-dot { box-shadow: 0 0 0 4px rgba(12, 133, 153, .16); animation: sb-pulse 1.9s var(--fx-ease, ease) infinite; }
@keyframes sb-pulse { 0% { box-shadow: 0 0 0 2px rgba(12, 133, 153, .35); } 70%, 100% { box-shadow: 0 0 0 9px rgba(12, 133, 153, 0); } }
.sb-step span { font-size: 9.5px; color: var(--sw-mid, #6b7280); }
.sb-step.done span { color: var(--sw-brand, #0c8599); font-weight: 600; }

/* 检索扫描骨架 */
.sb-scan { border: 1px solid var(--sw-line, #dcdbd1); border-radius: 12px; background: var(--sw-card, #fff); padding: 12px 14px; }
.sb-scan-head { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 10px; }
.sb-scan-head b { font-size: 11.5px; color: var(--sw-ink, #1a1f29); }
.sb-scan-head span { font-size: 10.5px; color: var(--sw-mid, #6b7280); }
.sb-skeleton { height: 9px; border-radius: 5px; background: var(--sw-sub, #fafaf6); margin-top: 7px; overflow: hidden; position: relative; }
.sb-skeleton i { display: block; width: 62%; height: 100%; border-radius: 5px; background: var(--sw-soft, #eae9e1); }
.sb-skeleton:nth-child(3) i { width: 84%; }
.sb-skeleton:nth-child(4) i { width: 45%; }
.sb-wait-note { margin: 10px 0 0; font-size: 10.5px; line-height: 1.5; color: var(--sw-mid, #6b7280); text-align: center; }

.sb-now { border: 1px solid var(--sw-line, #dcdbd1); border-left: 3px solid var(--sw-brand, #0c8599); border-radius: 10px; background: var(--sw-card, #fff); padding: 9px 11px; }
.sb-tag { font-size: 10px; padding: 1px 6px; border-radius: 4px; background: var(--sw-sub, #fafaf6); color: var(--sw-mid, #6b7280); white-space: nowrap; }
.sb-now b { font-size: 11px; color: var(--sw-ink, #1a1f29); font-weight: 600; margin-left: 6px; }
.sb-now p { margin: 6px 0 0; font-size: 11px; line-height: 1.55; color: var(--sw-mid, #6b7280); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }

.sb-log { border: 1px solid var(--sw-line, #dcdbd1); border-radius: 10px; background: var(--sw-card, #fff); padding: 8px 11px; }
.sb-log summary { cursor: pointer; list-style: none; font-size: 10.5px; color: var(--sw-mid, #6b7280); display: flex; align-items: center; gap: 6px; user-select: none; }
.sb-log summary::-webkit-details-marker { display: none; }
.sb-log summary::before { content: '▸'; transition: transform .2s ease; }
.sb-log[open] summary::before { transform: rotate(90deg); }
.sb-log summary span { background: var(--sw-sub, #fafaf6); border-radius: 999px; padding: 1px 6px; font-size: 9.5px; }
.sb-log summary:hover { color: var(--sw-brand, #0c8599); }
.sb-log-lines { max-height: 180px; overflow-y: auto; margin-top: 8px; }
.sb-line { display: flex; gap: 7px; align-items: baseline; padding: 6px 0; border-bottom: 1px dashed var(--sw-soft, #eae9e1); font-size: 11.5px; line-height: 1.5; }
.sb-line:last-child { border-bottom: 0; }
.sb-line b { white-space: nowrap; font-weight: 600; }
.sb-line > span:nth-child(3) { color: var(--sw-mid, #6b7280); word-break: break-word; flex: 1; }
.sb-line time { color: var(--sw-mid, #6b7280); font-size: 10px; white-space: nowrap; }
.sb-tip { font-size: 11px; color: var(--sw-mid, #6b7280); margin: 0; text-align: center; line-height: 1.6; }

@media (max-width: 700px) {
  .sb-seats { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .sb-step span { display: none; }
}
@media (prefers-reduced-motion: reduce) {
  .sb-seat.on { animation: none; }
  .sb-step.now .sb-dot { animation: none; }
}
</style>
