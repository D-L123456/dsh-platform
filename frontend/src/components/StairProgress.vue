<template>
  <div class="stair-card">
    <div class="card-header">
      <span class="card-title">闯关进度</span>
      <button class="enter-btn" @click="$emit('enter')">进入 ➤</button>
    </div>
    <div class="card-info">
      <span class="info-line">当前第 {{ currentLevel }} 关</span>
      <span class="info-line">总分 {{ totalScore }}</span>
    </div>
    <div class="stair-wrap">
      <div
        v-for="lv in levelCount"
        :key="lv"
        class="stair-col"
      >
          <span class="stair-badge-label">{{ badgeLabels[lv - 1] }}</span>
          <img :src="badgeSrc(lv - 1)" class="stair-badge" :class="{ lit: completedLevels.includes(lv), current: lv === currentLevel }" @mouseenter="onBadgeHover($event, lv - 1)" @mouseleave="onBadgeLeave" />
        <div
          class="stair"
          :class="{ done: completedLevels.includes(lv), current: lv === currentLevel, locked: !completedLevels.includes(lv) && lv !== currentLevel && lv > currentLevel }"
          :style="{ height: 50 + lv * 20 + 'px' }"
          @click="$emit('jump', lv)"
        >
          <span class="lv-label">{{ levelNames[lv - 1] }}</span>
        </div>

      </div>
    </div>
  </div>
  <Teleport to="body">
    <div v-if="hoveredBadge !== null" class="badge-hover-tooltip" :style="badgeTooltipStyle">
      <img :src="badgeSrc(hoveredBadge)" class="badge-hover-img" />
      <div class="badge-hover-label">{{ badgeLabels[hoveredBadge] }} · {{ levelNames[hoveredBadge] }}</div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useSubjectPack } from '@/composables/useSubjectPack'
import { getBadgeUrl } from '@/data/badgeLibrary'
import badge1 from '@/assets/badges/badge1.jpg'
import badge2 from '@/assets/badges/badge2.jpg'
import badge3 from '@/assets/badges/badge3.jpg'
import badge4 from '@/assets/badges/badge4.jpg'
import badge5 from '@/assets/badges/badge5.jpg'

const props = defineProps<{
  currentLevel: number
  completedLevels: number[]
  completedTasks?: Set<string> | string[]
  taskScores?: Record<string, number>
}>()

defineEmits<{ jump: [lv: number]; enter: [] }>()

const { manifest } = useSubjectPack()

const DEFAULT_LEVEL_NAMES = ['初窥门径', '登堂入室', '融会贯通', '固若金汤', '登峰造极']
const levelNames = computed(() => {
  const levels = manifest.value?.levels || []
  if (!levels.length) return DEFAULT_LEVEL_NAMES
  return levels.map((lv: any) => lv.title || lv.name || `第${lv.order || '?'}关`)
})
const levelCount = computed(() => manifest.value?.levels?.length || 5)
const badgeImages = [badge1, badge2, badge3, badge4, badge5]

/**
 * 关卡徽章：学科包里配了就用配的（图库 id 或自定义地址），没配就按序号轮用内置图。
 */
function badgeSrc(index: number): string {
  const lv = manifest.value?.levels?.[index] as any
  return getBadgeUrl(lv?.badge) || badgeImages[index % badgeImages.length]
}
const badgeLabels = ['筑基', '结丹', '元婴', '化神', '问鼎']

const totalScore = computed(() => {
  const scores = props.taskScores || {}
  const completed = props.completedTasks || new Set<string>()
  const levels = manifest.value?.levels || []
  let total = 0
  for (const lv of levels) {
    for (const t of (lv.tasks || [])) {
      if (completed.has(t.id)) {
        total += scores[t.id] ?? 100
      }
    }
  }
  return total
})

const hoveredBadge = ref<number | null>(null)
const badgeTooltipStyle = ref<Record<string, string>>({})
function onBadgeHover(e: MouseEvent, idx: number) {
  const target = e.target as HTMLElement
  const rect = target.getBoundingClientRect()
  hoveredBadge.value = idx
  const showAbove = rect.top > 170
  badgeTooltipStyle.value = showAbove
    ? { left: `${rect.left + rect.width / 2}px`, top: `${rect.top - 12}px`, transform: 'translate(-50%, -100%)' }
    : { left: `${rect.left + rect.width / 2}px`, top: `${rect.bottom + 12}px`, transform: 'translate(-50%, 0)' }
}
function onBadgeLeave() {
  hoveredBadge.value = null
}
</script>

<style scoped>
.stair-card {
  background: rgba(255, 255, 255, 0.7); border: 1px solid rgba(17, 24, 39, 0.15);
  border-radius: 12px; padding: 14px; display: flex; flex-direction: column; gap: 10px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.06);
}
.card-header { display: flex; align-items: center; gap: 10px; padding: 1.8px 16px; border-bottom: 1px solid rgba(17, 24, 39, 0.12); }
.card-title { font-size: 13px; color: #0e7490; letter-spacing: 2px; font-weight: 700; flex-shrink: 0; margin-top: -10px; margin-left: -12px;}
.card-info { display: flex; flex-direction: row; align-items: center; gap: 12px; }
.info-line { font-size: 11px; color: #64748b; line-height: 1.3; }
.enter-btn { margin-left: 90px; transform: translateY(-5px);padding: 4px 14px; background: linear-gradient(135deg, #0891b2, #06b6d4); border: none; border-radius: 6px; color: #fff; font-size: 11px; font-weight: 600; cursor: pointer; letter-spacing: 1px; transition: all 0.2s; box-shadow: 0 2px 8px rgba(17, 24, 39,0.2); flex-shrink: 0; }
.enter-btn:hover { transform: translateY(-1px); box-shadow: 0 4px 12px rgba(17, 24, 39,0.35); }
.stair-wrap { display: flex; align-items: flex-end; gap: 6px; height: 250px; position: relative; padding-top: 4px; }
.stair-col { flex: 1; display: flex; flex-direction: column; align-items: center; min-width: 0; gap: 4px; }
.stair {
  width: 100%; border-radius: 4px 4px 0 0; position: relative; display: flex; flex-direction: column; align-items: center;
  justify-content: flex-start; padding-top: 6px; transition: all 0.3s; cursor: pointer;
}
.stair:hover { filter: brightness(1.15); }
.stair.done { background: linear-gradient(180deg, #374151, #6B7280); border: 1px solid #374151; }
.stair.current { background: linear-gradient(180deg, rgba(245, 158, 11, 0.35), rgba(245, 158, 11, 0.08)); border: 1px solid #6B7280; box-shadow: 0 0 14px rgba(245, 158, 11, 0.25); animation: pulse 3.5s ease-in-out infinite; }
.stair.locked { background: rgba(148, 163, 184, 0.15); border: 1px solid rgba(148, 163, 184, 0.3); }
.stair-badge-label { font-size: 12px; font-weight: 600; color: #64748b; line-height: 1; margin-bottom: 10px; transition: color 0.3s; }
.stair-col:has(.stair-badge.lit) .stair-badge-label { color: #374151; }
.stair-col:has(.stair-badge.current) .stair-badge-label { color: #0e7490; }
.stair-badge { width: 24px; height: 24px; border-radius: 50%; object-fit: contain; filter: grayscale(1) opacity(0.35); transition: all 0.3s; }
.stair-badge.lit { filter: none; drop-shadow: 0 0 6px rgba(16, 185, 129, 0.5); }
.stair-badge.current { filter: grayscale(1) opacity(0.5); }
.lv-label { font-size: 11px; color: #475569; writing-mode: vertical-rl; letter-spacing: 0px; white-space: nowrap; }
.stair.done .lv-label { color: #ffffff; font-weight: 600; }
.stair.locked .lv-label { color: #94a3b8; }
@keyframes pulse { 0%, 100% { box-shadow: 0 0 14px rgba(245, 158, 11, 0.25); } 50% { box-shadow: 0 0 24px rgba(245, 158, 11, 0.45); } }
.badge-hover-tooltip { position: fixed; z-index: 3000; display: flex; flex-direction: column; align-items: center; gap: 8px; pointer-events: none; animation: badgeHoverIn 200ms ease-out; }
.badge-hover-img { width: 120px; height: 120px; border-radius: 50%; object-fit: cover; border: 3px solid #fff; box-shadow: 0 4px 20px rgba(0, 0, 0, 0.2), 0 0 0 2px #6B7280; }
.badge-hover-label { font-size: 13px; font-weight: 700; color: #0f172a; background: rgba(255,255,255,0.96); padding: 3px 14px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.15); white-space: nowrap; }
@keyframes badgeHoverIn { from { opacity: 0; } to { opacity: 1; } }
</style>
