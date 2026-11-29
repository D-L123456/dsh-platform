<template>
  <div class="leaderboard-root">
    <div class="topbar">
      <button class="back-btn" @click="goBack">← 返回</button>
      <button class="home-btn" @click="router.push('/')" title="回到门户首页">
        <Home :size="15" :stroke-width="1.9" />
      </button>
      <select class="course-select" :value="currentCourseId" @change="onCourseChange">
        <option v-for="c in courses" :key="c.id" :value="c.id">{{ c.name }}</option>
      </select>
      <span class="topbar-title">排行榜</span>
      <span class="topbar-sub" v-if="manifest">共 {{ totalStudents }} 人上榜 · {{ totalTasks }} 个任务</span>
    </div>
    <div class="tabs">
      <button :class="{ active: tab === 'class' }" @click="switchTab('class')">班级排名</button>
      <button :class="{ active: tab === 'global' }" @click="switchTab('global')">全站排名</button>
    </div>

    <div class="table-wrap">
      <table class="leaderboard-table">
        <thead>
          <tr class="level-header-row">
            <th class="name-col" :rowspan="2">姓名</th>
            <th
              v-for="(lv, i) in levels"
              :key="lv.lv"
              :colspan="(lv.tasks || []).length"
              class="level-col"
              :style="{ background: levelColor(i + 1) }"
            >L{{ lv.lv }} {{ lv.title }}</th>
            <th class="total-col level-col" :rowspan="2" :style="{ background: levelColor(0) }">总分</th>
          </tr>
          <tr class="task-header-row">
            <th
              v-for="t in allTasks"
              :key="t.id"
              class="task-col"
              :style="{ background: taskColor(t.lv) }"
              :title="t.id + ' ' + t.name"
            >{{ t.id }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(item, ri) in paged" :key="item.user_id" class="user-row fx-fade" :class="{ me: item.is_me }" :style="{ '--fx-i': ri }">
            <td class="name-cell">
              <span class="rank-badge" :class="{ top: item.rank <= 3 }">{{ item.rank }}</span>
              <span class="avatar">{{ String(item.name).slice(0, 1) }}</span>
              <span class="name">{{ item.name }}</span>
            </td>
            <td
              v-for="t in allTasks"
              :key="t.id"
              class="score-cell"
              :class="[scoreClass(item.task_scores?.[t.id] || 0)]"
              :style="{ background: taskColor(t.lv) }"
            >{{ item.task_scores?.[t.id] ?? '-' }}</td>
            <td class="score-cell total-cell" :style="{ background: levelColor(0) }"><FxNumber :value="rowTotal(item.task_scores)" /></td>
          </tr>
          <tr v-if="!paged.length">
            <td :colspan="allTasks.length + 2" class="empty-cell">暂无数据</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="pagination" v-if="totalPages > 1">
      <button class="page-btn" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
      <div class="page-jumper">
        <input
          type="number"
          class="page-input"
          v-model.number="jumpPage"
          :min="1"
          :max="totalPages"
          @keydown.enter="onJumpEnter"
          @blur="onJumpBlur"
        />
        <span>/ {{ totalPages }} 页</span>
      </div>
      <button class="page-btn" :disabled="page >= totalPages" @click="goPage(page + 1)">下一页</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import FxNumber from '@/components/common/FxNumber.vue'
import { Home } from 'lucide-vue-next'
/**
 * 排行榜：按**当前学科包**出榜。
 *
 * 原来这张表把 5 个关卡 / 15 个任务 id 写死在代码里（opengauss 数据库课），
 * 换离散数学/小学数学还是那张表 —— 列头对不上、数据也来自老的 /leaderboard。
 * 现在列头由学科包的 levels/tasks 生成，数据走 /submit/{course}/leaderboard。
 */
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useSubjectPack } from '@/composables/useSubjectPack'
import { getCourseLeaderboard, getCourses } from '@/api/course'
import { goBackOrHome } from '@/utils/nav'

const router = useRouter()
const route = useRoute()
const { manifest, currentCourseId, load } = useSubjectPack()

/** 有上一页就退回去；从外部链接直接打开时回到这门课的能力页 */
function goBack() {
  goBackOrHome(
    router,
    currentCourseId.value ? '/capability/' + String(currentCourseId.value) : '/courses'
  )
}

const PAGE_SIZE = 12

const tab = ref<'class' | 'global'>((route.query.tab as 'class' | 'global') || 'class')
const page = ref(1)
const jumpPage = ref(1)
const courses = ref<any[]>([])
const rows = ref<any[]>([])
const totalStudents = ref(0)
const loading = ref(false)

const levels = computed<any[]>(() => manifest.value?.levels ?? [])
const allTasks = computed<{ id: string; name: string; lv: number }[]>(() =>
  levels.value.flatMap((lv: any) => (lv.tasks ?? []).map((t: any) => ({ id: t.id, name: t.name, lv: lv.lv })))
)
const totalTasks = computed(() => allTasks.value.length)

const totalPages = computed(() => Math.max(1, Math.ceil(rows.value.length / PAGE_SIZE)))
const paged = computed(() => rows.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))

async function fetchData() {
  loading.value = true
  try {
    const res = await getCourseLeaderboard(currentCourseId.value, { scope: tab.value, limit: 100 })
    rows.value = res?.leaderboard ?? []
    totalStudents.value = res?.total_students ?? rows.value.length
    page.value = 1
    jumpPage.value = 1
  } catch {
    rows.value = []
    totalStudents.value = 0
  } finally {
    loading.value = false
  }
}

function switchTab(t: 'class' | 'global') {
  tab.value = t
  void fetchData()
}

function goPage(p: number) {
  page.value = Math.max(1, Math.min(totalPages.value, p))
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function clampJumpPage() {
  if (!Number.isFinite(jumpPage.value)) jumpPage.value = page.value
  else jumpPage.value = Math.max(1, Math.min(totalPages.value, Math.trunc(jumpPage.value)))
}
function onJumpEnter() {
  clampJumpPage()
  goPage(jumpPage.value)
}
function onJumpBlur() {
  clampJumpPage()
  goPage(jumpPage.value)
}

async function onCourseChange(e: Event) {
  const id = (e.target as HTMLSelectElement).value
  await load(id)
  await fetchData()
}

const colorPool = ['#111827', '#6B7280', '#A78BFA', '#6B7280', '#F87171', '#22D3EE', '#6B7280', '#60A5FA', '#C084FC', '#4ADE80']
function avatarColor(name: string) {
  let hash = 0
  const s = String(name || '?')
  for (let i = 0; i < s.length; i++) hash = s.charCodeAt(i) + ((hash << 5) - hash)
  return colorPool[Math.abs(hash) % colorPool.length]
}

function scoreClass(score: number): string {
  if (score >= 80) return 'score-high'
  if (score >= 60) return 'score-mid'
  return 'score-low'
}
function levelColor(lv: number): string {
  // 关卡色带：统一走靛蓝的深浅阶梯（第 1 关最浅 → 第 5 关最深），
  // 不再用「薄荷/草绿/鹅黄/藕紫/珊瑚」五种色相 —— 一张表五色会压过数字本身。
  const map: Record<number, string> = {
    0: 'rgba(42, 78, 204, 0.08)',
    1: 'rgba(42, 78, 204, 0.055)',
    2: 'rgba(42, 78, 204, 0.085)',
    3: 'rgba(42, 78, 204, 0.115)',
    4: 'rgba(42, 78, 204, 0.145)',
    5: 'rgba(42, 78, 204, 0.175)',
  }
  return map[lv] || map[0]
}
function taskColor(lv: number): string {
  // 任务列的头用同色系的更淡一档，保持「列属于哪一关」的归属感
  const map: Record<number, string> = {
    1: 'rgba(42, 78, 204, 0.035)',
    2: 'rgba(42, 78, 204, 0.055)',
    3: 'rgba(42, 78, 204, 0.075)',
    4: 'rgba(42, 78, 204, 0.095)',
    5: 'rgba(42, 78, 204, 0.115)',
  }
  return map[lv] || 'rgba(42, 78, 204, 0.04)'
}
function rowTotal(taskScores: Record<string, number> = {}): number {
  let sum = 0
  for (const t of allTasks.value) {
    const s = taskScores?.[t.id]
    if (typeof s === 'number') sum += s
  }
  return sum
}

watch(totalPages, () => {
  if (page.value > totalPages.value) page.value = totalPages.value
})

onMounted(async () => {
  try {
    const res = await getCourses()
    courses.value = res.courses ?? []
  } catch {
    courses.value = []
  }
  await load(currentCourseId.value)
  await fetchData()
})
</script>

<style scoped>
/* 主题纸色 + 墨阶（scoped 变量别名，topbar-title 的 --meta-cyan 也指向品牌色） */
.leaderboard-root {
  --meta-cyan: var(--brand);
  min-height: 100vh; background: var(--paper-200); padding: 24px; font-family: var(--font-sans);
}
.topbar { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; flex-wrap: wrap; }
.course-select { padding: 6px 10px; background: var(--paper-50); border: 1px solid var(--paper-400); border-radius: var(--r-sm); color: var(--ink-900); font-size: 13px; }
.topbar-sub { margin-left: auto; font-size: 12px; color: var(--ink-400); }
.back-btn { padding: 6px 16px; background: var(--paper-50); border: 1px solid var(--paper-400); border-radius: var(--r-sm); color: var(--ink-700); font-size: 13px; cursor: pointer; transition: all 0.2s; }
.back-btn:hover { border-color: var(--brand); color: var(--brand-deep); background: var(--brand-soft); }
.home-btn {
  width: 32px; height: 32px; padding: 0; display: grid; place-items: center;
  background: var(--paper-50); border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  color: var(--ink-700); font-size: 13px; line-height: 1; cursor: pointer; transition: all 0.2s;
}
.home-btn:hover { border-color: var(--brand); color: var(--brand-deep); background: var(--brand-soft); }
/* 「金榜」页主标题：允许衬线 */
.topbar-title { font-size: 17px; font-weight: 700; color: var(--ink-900); letter-spacing: 1px; font-family: var(--font-serif); }
/* 书签式页签：当前项 2px 品牌下划线，不做胶囊分段 */
.tabs { display: flex; gap: 8px; margin-bottom: 18px; border-bottom: 1px solid var(--paper-400); }
.tabs button { flex: 0 0 auto; padding: 9px 28px; background: transparent; border: none; border-radius: 0; color: var(--ink-500); font-size: 13px; cursor: pointer; transition: all 0.2s; letter-spacing: 1px; font-weight: 500; }
.tabs button.active { color: var(--ink-900); font-weight: 700; box-shadow: inset 0 -2px 0 var(--brand); }

.table-wrap { overflow-x: auto; background: var(--paper-50); border: 1px solid var(--paper-400); border-radius: var(--r-md); box-shadow: var(--shadow-1); }
.leaderboard-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.leaderboard-table th, .leaderboard-table td { padding: 6px 8px; border-bottom: 1px dotted var(--paper-400); text-align: center; white-space: nowrap; }
.leaderboard-table .name-col { text-align: left; min-width: 150px; position: sticky; left: 0; z-index: 2; background: var(--paper-100); vertical-align: middle; }
.leaderboard-table .task-col { min-width: 52px; }
.leaderboard-table .total-col { width: 76px; }
.leaderboard-table th { background: var(--paper-300); color: var(--ink-500); font-weight: 600; }
.leaderboard-table .level-col { letter-spacing: 1px; }
.leaderboard-table .level-header-row .level-col { color: var(--ink-900); font-weight: 700; border-bottom: 1px solid var(--paper-400); }
.leaderboard-table .level-header-row .total-col { color: var(--ink-700); font-weight: 700; border-bottom: 1px solid var(--paper-400); }
.leaderboard-table .task-col { font-weight: 500; color: var(--ink-500); font-family: var(--font-serif); font-variant-numeric: tabular-nums; font-size: 12px; }
.leaderboard-table .total-col { font-weight: 700; color: var(--ink-700); background: var(--paper-300); }
.leaderboard-table .total-cell { font-weight: 700; color: var(--seal); background: var(--paper-100); font-family: var(--font-serif); font-variant-numeric: tabular-nums; }
.leaderboard-table .level-header-row th { border-bottom: 1px solid var(--paper-400); }
.leaderboard-table .task-header-row th { border-bottom: 1px solid var(--paper-400); }
.user-row:hover { background: rgba(var(--brand-rgb), 0.04); }
/* 「我」的行：brand-soft 底 + 左缘 3px 品牌线 */
.user-row.me { background: var(--brand-soft); box-shadow: inset 3px 0 0 var(--brand); }
.name-cell { text-align: left; display: flex; align-items: center; gap: 10px; }
/* 名次徽章：limit 100 时第 100 名是 3 位数，24px 贴边，放宽到 26px */
.rank-badge { width: 26px; text-align: center; font-size: 13px; font-weight: 700; color: var(--ink-500); font-variant-numeric: tabular-nums; }
/* 前三名印章制：--seal 实底 + 衬线数字 */
.rank-badge.top { color: var(--paper-50); background: var(--seal); border-radius: var(--r-seal); font-family: var(--font-serif); padding: 1px 0; }
.avatar { width: 26px; height: 26px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 12px; color: var(--brand-deep); background: var(--brand-soft); font-weight: 600; flex-shrink: 0; }
.name { font-weight: 600; color: var(--ink-900); }
.score-cell { font-weight: 600; font-family: var(--font-serif); font-variant-numeric: tabular-nums; background: transparent; }
.empty-cell { text-align: center; color: var(--ink-400); padding: 48px 24px; }

/* 表格数字不需要三色语义，用墨阶区分即可 */
.score-high { color: var(--ink-900); }
.score-mid { color: var(--ink-700); }
.score-low { color: var(--ink-400); }

.pagination { display: flex; align-items: center; justify-content: center; gap: 16px; margin-top: 20px; }
.page-btn { padding: 6px 18px; background: var(--paper-50); border: 1px solid var(--paper-400); border-radius: var(--r-sm); color: var(--ink-700); font-size: 13px; cursor: pointer; transition: all 0.2s; }
.page-btn:hover:not(:disabled) { border-color: var(--brand); color: var(--brand-deep); background: var(--brand-soft); }
.page-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.page-jumper { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; color: var(--ink-500); }
.page-input { width: 56px; padding: 6px 8px; border: 1px solid var(--paper-400); border-radius: var(--r-sm); color: var(--ink-900); font-size: 13px; text-align: center; outline: none; transition: all 0.2s; -moz-appearance: textfield; }
.page-input::-webkit-outer-spin-button, .page-input::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
.page-input:focus { border-color: var(--brand); box-shadow: var(--ring-focus); }
</style>
