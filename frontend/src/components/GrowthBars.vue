<script setup lang="ts">
/**
 * 能力成长条：学生打开就能看到"我在变强"。
 *
 * 动画节奏刻意做成三段：
 *   1. 条子从 0 匀速长到当前值（1.1s，ease-out）
 *   2. 数字跟着条子一起滚动（同一个 rAF 驱动，不会脱节）
 *   3. 增量标签在条子长完之后弹出来（scale 0.4 → 1）
 * 每条错开 90ms 启动，形成"一列一列亮起来"的观感。
 */
import { computed, onMounted, ref, watch } from 'vue'

interface Ability {
  id: string
  name: string
  short?: string
  value: number
  delta?: number
}

const props = defineProps<{
  abilities: Ability[]
  totalTasks?: number
  totalAnswered?: number
  /** 动画总时长（毫秒） */
  duration?: number
  /** 播完是否自动折叠（放进抽屉时关掉，因为用户本来就是拉下来看的） */
  autoCollapse?: boolean
}>()

const shown = ref<Record<string, number>>({})
const finished = ref(false)
/** 播放完成后自动折叠：这块占一屏顶部，看够就该让位给正文 */
const collapsed = ref(false)
let foldTimer: ReturnType<typeof setTimeout> | undefined

function scheduleFold() {
  if (props.autoCollapse === false) return
  clearTimeout(foldTimer)
  // 动画约 1.1s + 增量弹出 0.9s，留足看清时间，5s 后收起
  foldTimer = setTimeout(() => { collapsed.value = true }, 5000)
}
const reduced = typeof window !== 'undefined'
  && window.matchMedia('(prefers-reduced-motion: reduce)').matches

function play() {
  if (!props.abilities.length) return
  const dur = props.duration ?? 1100
  const start = performance.now()
  finished.value = false
  const targets = Object.fromEntries(props.abilities.map((a) => [a.id, a.value]))
  if (reduced) {
    shown.value = { ...targets }
    finished.value = true
    scheduleFold()
    return
  }
  shown.value = Object.fromEntries(props.abilities.map((a) => [a.id, 0]))

  const tick = (now: number) => {
    const t = Math.min(1, (now - start) / dur)
    // ease-out cubic：起步快、收尾稳，比线性更像"长出来"
    const e = 1 - Math.pow(1 - t, 3)
    const next: Record<string, number> = {}
    for (const a of props.abilities) next[a.id] = Math.round((targets[a.id] ?? 0) * e)
    shown.value = next
    if (t < 1) requestAnimationFrame(tick)
    else {
      finished.value = true
      scheduleFold()
    }
  }
  requestAnimationFrame(tick)
}

onMounted(() => setTimeout(play, 120))
watch(() => props.abilities.map((a) => a.value).join(','), play)

const rows = computed(() => props.abilities)
/** 总增长：拿各能力增量相加，作为顶部的大数字 */
const totalGain = computed(() =>
  props.abilities.reduce((n, a) => n + Math.max(0, a.delta || 0), 0)
)
</script>

<template>
  <!-- 收起后只留一行摘要，点一下能再展开 -->
  <section v-if="collapsed" class="gd-folded" @click="collapsed = false">
    <span class="gd-folded-title">你的能力</span>
    <b v-if="totalGain > 0" class="gd-folded-gain">+{{ totalGain }}</b>
    <span class="gd-folded-hint">展开</span>
  </section>

  <section v-else class="gd">
    <header class="gd-head">
      <h3 class="gd-title">你的能力</h3>
      <span class="gd-meta">
        <template v-if="totalTasks">{{ totalTasks }} 个任务</template>
        <template v-if="totalAnswered"> · {{ totalAnswered }} 次作答</template>
      </span>
    </header>

    <div v-if="totalGain > 0 && finished" class="gd-banner">
      <span class="gd-banner-num">+{{ totalGain }}</span>
      <span class="gd-banner-txt">这一路你涨了这么多分</span>
    </div>

    <div class="gd-list">
      <div
        v-for="(a, i) in rows"
        :key="a.id"
        class="gd-row"
        :style="{ '--d': i * 90 + 'ms' }"
      >
        <span class="gd-name" :title="a.name">{{ a.short || a.name }}</span>
        <span class="gd-track">
          <i class="gd-fill" :style="{ width: (shown[a.id] ?? 0) + '%' }">
            <b class="gd-glow" />
          </i>
        </span>
        <span class="gd-val">{{ shown[a.id] ?? 0 }}</span>
        <span
          v-if="a.delta && a.delta > 0"
          class="gd-delta"
          :class="{ on: finished }"
        >+{{ a.delta }}</span>
      </div>
    </div>
  </section>
</template>

<style scoped>
/* 能力成长条：跟全站 token 走。原来这套是「宣纸 + 泥金 + 朱砂」的皮肤，
   放在靛蓝主色的页面里像另一套产品的插件，这里统一成白卡 + 靛蓝渐变 + 墨绿增量。 */
.gd-folded {
  display: flex; align-items: center; gap: 10px;
  padding: 8px 14px; cursor: pointer;
  background: var(--paper-50); border: 1px solid var(--paper-400); border-radius: var(--r-md);
  font-size: 12px; color: var(--ink-500);
  transition: border-color var(--dur-1) var(--ease-std), background var(--dur-1) var(--ease-std);
}
.gd-folded:hover { border-color: var(--brand); background: var(--brand-soft); }
.gd-folded-title { font-weight: 600; color: var(--ink-900); }
.gd-folded-gain { color: var(--seal); font-weight: 700; font-size: 13.5px; font-variant-numeric: tabular-nums; }
.gd-folded-hint { margin-left: auto; font-size: 11.5px; color: var(--ink-400); }

.gd {
  background: var(--paper-50);
  border: 1px solid var(--paper-400);
  border-radius: var(--r-md);
  padding: 14px 16px 16px;
}
.gd-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 14px; }
.gd-title {
  font-size: 13.5px; font-weight: 700; color: var(--ink-900); margin: 0;
  border-left: 3px solid var(--brand); padding-left: 10px;
}
.gd-meta { font-size: 11.5px; color: var(--ink-400); margin-left: auto; }

.gd-banner {
  display: flex; align-items: baseline; gap: 10px;
  margin: 0 0 14px; padding: 8px 12px;
  background: var(--brand-soft);
  border-left: 3px solid var(--brand);
  border-radius: 0 var(--r-sm) var(--r-sm) 0;
  animation: gd-banner-in 0.5s ease;
}
@keyframes gd-banner-in {
  from { opacity: 0; transform: translateY(-4px); }
  to { opacity: 1; transform: none; }
}
.gd-banner-num {
  font-size: 24px; font-weight: 700; color: var(--brand);
  font-variant-numeric: tabular-nums; letter-spacing: -0.5px;
  line-height: 1;
}
.gd-banner-txt { font-size: 12px; color: var(--ink-500); }

.gd-list { display: flex; flex-direction: column; gap: 11px; }

.gd-row {
  display: grid;
  grid-template-columns: 88px 1fr 34px 40px;
  align-items: center;
  gap: 10px;
  opacity: 0;
  animation: gd-in 0.4s ease forwards;
  animation-delay: var(--d);
}
@keyframes gd-in {
  from { opacity: 0; transform: translateX(-6px); }
  to { opacity: 1; transform: none; }
}

.gd-name {
  font-size: 12px; color: var(--ink-500);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.gd-track {
  position: relative;
  height: 12px;
  background: var(--paper-300);
  border-radius: var(--r-pill);
  overflow: hidden;
}
.gd-fill {
  position: relative;
  display: block;
  height: 100%;
  border-radius: var(--r-pill);
  background: linear-gradient(90deg, rgba(var(--brand-rgb), 0.55), var(--brand));
}
/* 流光：长完后来回扫，之后每 4 秒循环一次，让"在动"的感觉持续 */
.gd-glow {
  position: absolute; inset: 0;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.75), transparent);
  transform: translateX(-100%);
  animation: gd-sweep 1.4s ease-in-out 1.15s 1, gd-sweep 1.4s ease-in-out 6s infinite;
}
@keyframes gd-sweep {
  from { transform: translateX(-100%); }
  to { transform: translateX(100%); }
}

.gd-val {
  font-size: 14px; font-weight: 700; color: var(--ink-900);
  text-align: right; font-variant-numeric: tabular-nums;
}
/* 增量做成小气球，弹出来时带一点过冲 */
.gd-delta {
  position: relative;
  font-size: 11px; font-weight: 700; color: #fff;
  text-align: center;
  background: var(--seal);
  border-radius: var(--r-pill);
  padding: 2px 0;
  opacity: 0; transform: scale(0.3) translateY(4px);
  transition: opacity 0.3s ease, transform 0.42s cubic-bezier(0.34, 1.56, 0.64, 1);
  transition-delay: 0.9s;
}
.gd-delta::after {
  content: '';
  position: absolute; left: -4px; top: 50%;
  transform: translateY(-50%);
  border: 4px solid transparent;
  border-right-color: var(--seal);
}
.gd-delta.on { opacity: 1; transform: scale(1); }

@media (prefers-reduced-motion: reduce) {
  .gd-row { animation: none; opacity: 1; }
  .gd-glow { display: none; }
}
</style>
