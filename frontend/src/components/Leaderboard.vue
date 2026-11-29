<template>
  <div class="lb-card" @click="onCardClick">
    <div class="lb-header">
      <div class="lb-tabs">
        <button :class="{ active: tab === 'class' }" @click.stop="switchTab('class')">班级排名</button>
        <button :class="{ active: tab === 'global' }" @click.stop="switchTab('global')">全站排名</button>
      </div>
    </div>
    <div class="lb-list-mask">
      <div class="lb-list" :key="tab + refreshKey" :style="{ '--scroll-h': `${(dataLen + 3) * 38}px` }">
        <template v-for="(r, i) in leaderboard" :key="r.user_id">
          <div class="lb-row" :class="{ me: r.is_me }">
            <span class="rank" :class="{ top: i < 3 }">{{ i + 1 }}</span>
            <span class="avatar">{{ r.name[0] }}</span>
            <span class="name">{{ r.name }}</span>
            <span class="score">{{ r.score }}</span>
            <span class="badge-slot">
              <img v-if="badgeCount(r) > 0" :src="badgeImages[badgeCount(r) - 1]" class="badge-icon" />
              <span v-else class="no-badge">—</span>
            </span>
          </div>
        </template>
        <div class="lb-gap"><span class="lb-end">— 已经到底啦 —</span></div>
        <template v-for="(r, i) in leaderboard" :key="'b' + r.user_id">
          <div class="lb-row" :class="{ me: r.is_me }">
            <span class="rank" :class="{ top: i < 3 }">{{ i + 1 }}</span>
            <span class="avatar">{{ r.name[0] }}</span>
            <span class="name">{{ r.name }}</span>
            <span class="score">{{ r.score }}</span>
            <span class="badge-slot">
              <img v-if="badgeCount(r) > 0" :src="badgeImages[badgeCount(r) - 1]" class="badge-icon" />
              <span v-else class="no-badge">—</span>
            </span>
          </div>
        </template>
      </div>
    </div>

    <transition name="fade">
      <div v-if="confirmVisible" class="confirm-mask" @click.self="closeConfirm" @click.stop>
        <div class="confirm-box">
          <div class="confirm-title">查看排行榜详情</div>
          <div class="confirm-desc">即将跳转到排行榜详情页，是否继续？</div>
          <div class="confirm-actions">
            <button class="confirm-btn cancel" @click="closeConfirm">取消</button>
            <button class="confirm-btn ok" @click="confirmGoDetail">确定</button>
          </div>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { getCourseLeaderboard } from '@/api/course'
import { useSubjectPack } from '@/composables/useSubjectPack'
import { useUserStore } from '@/stores/user'
import badge1 from '@/assets/badges/badge1.jpg'
import badge2 from '@/assets/badges/badge2.jpg'
import badge3 from '@/assets/badges/badge3.jpg'
import badge4 from '@/assets/badges/badge4.jpg'
import badge5 from '@/assets/badges/badge5.jpg'

const router = useRouter()

const badgeImages = [badge1, badge2, badge3, badge4, badge5]

const userStore = useUserStore()
// 排名按**当前学科包**取（老的 /leaderboard 只认数据库那 15 个任务）
const { currentCourseId } = useSubjectPack()
const tab = ref<'class' | 'global'>('class')
const refreshKey = ref(0)
const leaderboard = ref<any[]>([])

/** 徽章：按完成度折算 0~5（老接口的 latest_badge 只对数据库课成立） */
function badgeCount(r: any): number {
  const total = Number(r?.total) || 0
  const done = Number(r?.completed) || 0
  if (!total || !done) return 0
  return Math.min(5, Math.ceil((done / total) * 5))
}
const confirmVisible = ref(false)

function switchTab(t: 'class' | 'global') {
  tab.value = t
  refreshKey.value++
  fetchData()
}

function onCardClick() {
  confirmVisible.value = true
}

function closeConfirm() {
  confirmVisible.value = false
}

function confirmGoDetail() {
  confirmVisible.value = false
  router.push(`/leaderboard?tab=${tab.value}`)
}

async function fetchData() {
  try {
    const data = await getCourseLeaderboard(currentCourseId.value, { scope: tab.value, limit: 100 })
    leaderboard.value = data?.leaderboard || []
  } catch {
    leaderboard.value = []
  }
}

const dataLen = computed(() => leaderboard.value.length || 1)

const colorPool = ['#111827', '#6B7280', '#A78BFA', '#6B7280', '#F87171', '#22D3EE', '#6B7280', '#60A5FA', '#C084FC', '#4ADE80']
function avatarColor(name: string) {
  let hash = 0
  for (let i = 0; i < name.length; i++) hash = name.charCodeAt(i) + ((hash << 5) - hash)
  return colorPool[Math.abs(hash) % colorPool.length]
}

onMounted(fetchData)
</script>

<style scoped>
.lb-card {
  flex: 1; background: rgba(255, 255, 255, 0.7); border: 1px solid rgba(var(--meta-cyan-rgb), 0.15);
  border-radius: 12px; padding: 14px; display: flex; flex-direction: column; gap: 10px; min-height: 0;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.06); cursor: pointer; transition: all 0.2s;
}
.lb-card:hover { box-shadow: 0 6px 18px rgba(var(--meta-cyan-rgb), 0.18); border-color: rgba(var(--meta-cyan-rgb), 0.35); }
.lb-header { display: flex; align-items: center; gap: 8px; }
.lb-tabs { display: flex; gap: 6px; flex: 1; }
.lb-tabs button {
  flex: 1; padding: 6px 0; background: rgba(var(--meta-cyan-rgb), 0.05); border: 1px solid rgba(var(--meta-cyan-rgb), 0.2);
  border-radius: 8px; color: #475569; font-size: 12px; cursor: pointer; transition: all 0.2s; letter-spacing: 1px; font-weight: 500;
}
.lb-tabs button.active { background: rgba(var(--meta-cyan-rgb), 0.15); border-color: rgba(var(--meta-cyan-rgb), 0.5); color: #0e7490; }
.lb-list-mask { flex: 1; overflow: hidden; position: relative; }
.lb-list { animation: scroll 80s linear infinite; will-change: transform; }
.lb-row {
  display: flex; align-items: center; gap: 8px; height: 34px; padding: 0 8px; margin-bottom: 4px;
  border-radius: 8px; background: rgba(var(--meta-cyan-rgb), 0.03); border: 1px solid transparent;
}
.lb-row.me { background: rgba(var(--meta-cyan-rgb), 0.1); border-color: rgba(var(--meta-cyan-rgb), 0.4); }
.lb-gap { height: 114px; display: flex; align-items: center; justify-content: center; }
.lb-end { font-size: 12px; color: #94a3b8; letter-spacing: 2px; }
.rank { width: 22px; text-align: center; font-size: 13px; font-weight: 700; color: #475569; }
.rank.top { color: #d97706; }
.avatar { width: 22px; height: 22px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 11px; color: var(--brand-deep); background: var(--brand-soft); font-weight: 600; flex-shrink: 0; }
.name { flex: 1; font-size: 12px; color: #1e293b; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.score { font-size: 12px; color: #0e7490; font-weight: 600; min-width: 36px; text-align: right; }
.badge-slot { width: 24px; height: 24px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.badge-icon { width: 22px; height: 22px; object-fit: contain; }
.no-badge { font-size: 11px; color: #cbd5e1; }
@keyframes scroll {
  0% { transform: translateY(0); }
  100% { transform: translateY(calc(var(--scroll-h) * -1)); }
}

.confirm-mask { position: fixed; inset: 0; z-index: 100; background: rgba(5, 9, 18, 0.6); backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; }
.confirm-box { width: 360px; background: linear-gradient(135deg, rgba(255, 255, 255, 0.98), rgba(241, 248, 251, 0.98)); border: 1px solid rgba(var(--meta-cyan-rgb), 0.3); border-radius: 16px; padding: 24px; box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3); display: flex; flex-direction: column; gap: 12px; }
.confirm-title { font-size: 16px; font-weight: 700; color: #0f172a; letter-spacing: 1px; text-align: center; }
.confirm-desc { font-size: 13px; color: #475569; text-align: center; line-height: 1.6; }
.confirm-actions { display: flex; gap: 12px; margin-top: 4px; }
.confirm-btn { flex: 1; padding: 8px 0; border-radius: 8px; font-size: 13px; cursor: pointer; letter-spacing: 1px; transition: all 0.2s; border: 1px solid; font-weight: 500; }
.confirm-btn.cancel { background: transparent; border-color: rgba(148, 163, 184, 0.4); color: #64748b; }
.confirm-btn.cancel:hover { background: rgba(148, 163, 184, 0.1); }
.confirm-btn.ok { background: linear-gradient(135deg, #0891b2, #06b6d4); border-color: #0891b2; color: #fff; }
.confirm-btn.ok:hover { transform: translateY(-1px); box-shadow: 0 4px 12px rgba(var(--meta-cyan-rgb), 0.4); }
</style>
