<template>
  <div class="radar-wrap">
    <svg :viewBox="`0 0 ${size} ${size}`" class="radar-svg">
      <polygon v-for="r in rings" :key="r" :points="ringPoints(r)" fill="none" stroke="rgba(var(--meta-cyan-rgb),0.2)" stroke-width="1" />
      <line v-for="(p, i) in axisPoints" :key="'a'+i" :x1="cx" :y1="cy" :x2="p.x" :y2="p.y" stroke="rgba(var(--meta-cyan-rgb),0.25)" stroke-width="1" />
      <polygon :points="dataPoints" fill="rgba(var(--meta-cyan-rgb),0.15)" stroke="#0891b2" stroke-width="2" style="filter: drop-shadow(0 0 6px rgba(var(--meta-cyan-rgb),0.4))" />
      <circle v-for="(p, i) in dataCoords" :key="'d'+i" :cx="p.x" :cy="p.y" r="3" fill="#0891b2" />
      <text v-for="(p, i) in axisPoints" :key="'t'+i" :x="p.tx" :y="p.ty" class="axis-label" text-anchor="middle">{{ dims[i] }}</text>
    </svg>
    <div class="radar-legend">
      <div v-for="(d, i) in dims" :key="d" class="legend-item">
        <span class="dot" :style="{ background: i === 0 ? '#0891b2' : 'rgba(var(--meta-cyan-rgb),0.4)' }" />
        <span class="lname">{{ d }}</span>
        <div class="lbar">
          <div class="lbar-fill" :style="{ width: data[i] + '%' }"></div>
          <span class="lbar-val">{{ data[i] }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useUserStore } from '@/stores/user'
import { getProgress } from '@/api/course'
import { useSubjectPack } from '@/composables/useSubjectPack'

const userStore = useUserStore()
const { manifest, currentCourseId } = useSubjectPack()

// 能力分直接取「本科目」的场景化进度接口（按任务权重算好的），
// 不再用老的 /tasks/user/{id}/completed + /reports/user/{id}（那两套只认数据库课）
const abilityScores = ref<Record<string, number>>({})

async function loadData() {
  abilityScores.value = {}
  if (!userStore.isLoggedIn) return
  try {
    const p = await getProgress(currentCourseId.value)
    const m: Record<string, number> = {}
    for (const a of p?.abilities ?? []) m[String(a.id)] = Number(a.score) || 0
    abilityScores.value = m
  } catch {
    abilityScores.value = {}
  }
}

watch(
  [() => userStore.isLoggedIn, () => currentCourseId.value],
  () => loadData(),
  { immediate: true }
)

const size = 360
const cx = size / 2
const cy = size / 2
const R = 130
const dims = computed(() => (manifest.value?.ability_dims || []).map((d: any) => d.name || String(d.id)))
const data = computed(() =>
  (manifest.value?.ability_dims || []).map((dim: any) => {
    const v = abilityScores.value[String(dim.id)]
    return Math.max(0, Math.min(100, Math.round(Number(v) || 0)))
  })
)
const rings = [0.25, 0.5, 0.75, 1]
function pointAt(i: number, r: number) {
  const n = dims.value.length || 1
  const a = (-90 + i * (360 / n)) * Math.PI / 180
  return { x: cx + r * Math.cos(a), y: cy + r * Math.sin(a) }
}
const axisPoints = computed(() => dims.value.map((_, i) => {
  const p = pointAt(i, R + 24)
  return { ...p, tx: p.x, ty: p.y + 4 }
}))
function ringPoints(scale: number) {
  return dims.value.map((_, i) => { const p = pointAt(i, R * scale); return `${p.x},${p.y}` }).join(' ')
}
const dataCoords = computed(() => data.value.map((v, i) => pointAt(i, R * (v / 100))))
const dataPoints = computed(() => dataCoords.value.map(p => `${p.x},${p.y}`).join(' '))
</script>

<style scoped>
.radar-wrap { display: flex; flex-direction: column; align-items: center; gap: 12px; height: 100%; justify-content: center; }
.radar-svg { width: 100%; max-width: 360px; height: auto; margin-top: -10px; }
.axis-label { font-size: 11px; fill: #475569; font-family: 'Inter', 'Noto Sans SC', sans-serif; }
.radar-legend { display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px 32px; width: 100%; max-width: 360px; margin-top: 0px; }
.legend-item { display: flex; align-items: center; gap: 6px; font-size: 11px; }
.legend-item .dot { width: 6px; height: 6px; border-radius: 50%; }
.legend-item .lname { color: #0f172a; width: 56px; flex-shrink: 0; }
.lbar { flex: 1; height: 16px; background: rgba(148, 163, 184, 0.15); border-radius: 8px; position: relative; overflow: hidden; min-width: 0; }
.lbar-fill { height: 100%; background: linear-gradient(90deg, var(--meta-cyan), var(--meta-cyan-soft)); border-radius: 8px; transition: width 0.5s ease; }
.lbar-val { position: absolute; left: 5px; top: 50%; transform: translateY(-50%); font-size: 11px; color: #fff; font-weight: 600; z-index: 1; }
</style>
