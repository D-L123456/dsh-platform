<template>
  <span class="fx-num" :aria-label="label">{{ text }}</span>
</template>

<script setup lang="ts">
/** 数字滚动：参考演示库 chart/component 样板的 rAF 计数语汇，只做展示、不改数据。
 *  - easeOutCubic，值变化时从当前显示值接着滚，不会跳回 0
 *  - prefers-reduced-motion 或 duration<=0 时直接显示终值
 *  - 卸载时取消 rAF；读屏用 aria-label 拿真实值，避免读到动画中间态
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'

const props = withDefaults(defineProps<{
  value: number
  duration?: number
  decimals?: number   // -1 = 自动保留 value 的原始小数位，避免把 88.5 显示成 89
  suffix?: string
}>(), { duration: 700, decimals: -1, suffix: '' })

const text = ref('')
let raf = 0
let shown = 0
let startTime = 0

/** 全站开关：`localStorage.dsh_motion = 'off'` 或系统「减弱动效」都直接显示终值。 */
const disabled = () => typeof window !== 'undefined' && (
  document.documentElement.dataset.fx === 'off'
  || !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
)
/** 非有限值统一归零，避免 aria-label 出现 NaN / undefined。 */
const safe = (v: number) => (Number.isFinite(v) ? v : 0)
const dec = () => props.decimals >= 0
  ? props.decimals
  : (String(props.value).split('.')[1]?.length ?? 0)
/** 滚动中按固定小数位格式化（防长尾浮点），落定时用精确值，保证显示 == 真实值。 */
const fmt = (n: number) => n.toFixed(dec()) + props.suffix
const exact = (v: number) => (props.decimals >= 0 ? v.toFixed(props.decimals) : String(v)) + props.suffix
const label = computed(() => String(safe(props.value)) + props.suffix)
const stop = () => { if (raf) cancelAnimationFrame(raf); raf = 0 }

function run(next: number) {
  stop()
  const target = safe(next)
  if (disabled() || props.duration <= 0) {
    shown = target
    text.value = exact(target)
    return
  }
  const from = shown
  startTime = performance.now()
  const step = (now: number) => {
    const t = Math.min(1, (now - startTime) / props.duration)
    const eased = 1 - Math.pow(1 - t, 3)
    const cur = from + (target - from) * eased
    shown = cur
    text.value = fmt(cur)
    if (t < 1) raf = requestAnimationFrame(step)
    else { shown = target; text.value = exact(target); raf = 0 }
  }
  raf = requestAnimationFrame(step)
}

watch(() => props.value, run, { immediate: true })
onBeforeUnmount(stop)
</script>
