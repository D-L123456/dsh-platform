<template>
  <div class="ch-root">
    <div class="ch-glow" />
    <header class="ch-topbar">
      <div class="ch-top-left">
        <button class="ch-ico" @click="router.push('/courses')">← 选课中心</button>
        <div class="ch-course" v-if="course">
          <span class="ch-course-name">{{ course.name }}</span>
          <span class="ch-course-dir">{{ course.direction || '' }}</span>
        </div>
      </div>
      <div class="ch-top-right">
        <template v-if="userStore.isLoggedIn">
          <span class="ch-user">{{ userStore.role === 'teacher' ? '教师' : '学生' }} · {{ userStore.name }}</span>
          <button class="ch-btn-ghost" @click="onLogout">退出</button>
        </template>
        <template v-else><button class="ch-btn-ghost" @click="userStore.isLoggedIn ? onLogout() : router.push('/')">登录 / 切换账号</button></template>
      </div>
    </header>

    <main class="ch-body">
      <section class="ch-panel ch-left">
        <div class="ch-panel-title">闯关进度</div>
        <div v-if="!manifest" class="ch-empty">加载中…</div>
        <template v-else>
          <div v-for="lv in levels" :key="lv.lv || lv.title" class="ch-level" :class="{ done: levelDone(lv) }">
            <div class="ch-level-head">
              <span class="ch-level-lv">第 {{ lv.lv }} 关</span>
              <span class="ch-level-name">{{ lv.title || (lv.lv + ' 关') }}</span>
              <span class="ch-level-state">{{ levelDone(lv) ? '✓ 通关' : (levelCur(lv) ? '进行中' : '未解锁') }}</span>
            </div>
            <div class="ch-tasks">
              <span v-for="t in lv.tasks || []" :key="t.id"
                class="ch-task" :class="{ done: isDone(t.id), cur: isCur(t.id) }"
                :title="t.name">
                <span class="ch-task-ic">{{ isDone(t.id) ? '✓' : isCur(t.id) ? '▶' : '·' }}</span>
                <span class="ch-task-name">{{ t.name || t.id }}</span>
                <span v-if="taskScores[t.id]" class="ch-task-score">{{ taskScores[t.id] }}分</span>
              </span>
            </div>
          </div>
        </template>
        <div class="ch-actions">
          <button class="btn-primary" @click="router.push('/play/' + courseId)">进入闯关 →</button>
        </div>
      </section>

      <section class="ch-panel ch-mid">
        <div class="ch-panel-title">能力图谱</div>
        <div v-if="manifest" class="ch-main-card" @click="router.push('/capability/' + courseId)">
          <RadarChart />
        </div>

        <div class="ch-hub">
          <button class="ch-hub-btn" @click="router.push('/capability/' + courseId)">🗺 能力图谱</button>
          <button class="ch-hub-btn" @click="router.push('/knowledge-graph')">🕸 知识图谱</button>
          <button class="ch-hub-btn" @click="router.push('/play/' + courseId)">🎯 闯关地图</button>
          <button class="ch-hub-btn" @click="router.push('/leaderboard')">🏆 排行榜</button>
        </div>
      </section>

      <section class="ch-panel ch-right">
        <div class="ch-panel-title">学科包概览</div>
        <template v-if="course">
          <p class="ch-desc">{{ course.description || '暂无描述' }}</p>
          <div class="ch-stat-grid">
            <div class="ch-stat"><b>{{ levels.length }}</b><span>关卡</span></div>
            <div class="ch-stat"><b>{{ taskCount }}</b><span>任务</span></div>
            <div class="ch-stat"><b>{{ itemCount }}</b><span>题目</span></div>
            <div class="ch-stat"><b>{{ textbookCount }}</b><span>教材节</span></div>
          </div>
          <div v-if="textbookCount" class="ch-tb-note">
            📚 教材已接入 {{ textbookCount }} 节 → <span class="ch-link" @click="router.push('/knowledge-graph')">知识图谱中查看</span>
          </div>
          <div class="ch-institution" v-if="course.institution">{{ course.institution }}</div>
        </template>
      </section>
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useSubjectPack, DEFAULT_COURSE_ID } from '@/composables/useSubjectPack'
import { useUserStore } from '@/stores/user'
import { getProgress } from '@/api/course'
import RadarChart from '@/components/RadarChart.vue'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()

const pack = useSubjectPack()
const { manifest, loading, course, levels, stats, currentCourseId, setCurrentCourse, load } = pack

const courseId = computed(() => (route.params.courseId as string) || currentCourseId.value || DEFAULT_COURSE_ID)
const completedTasks = ref<Set<string>>(new Set())
const taskScores = ref<Record<string, number>>({})

async function loadUserData() {
  completedTasks.value = new Set()
  taskScores.value = {}
  if (!userStore.isLoggedIn) return
  // 全部按**当前学科包**取（老的 /tasks/user/{id}/completed 读的是旧表 user_tasks，
  // 新流程写的是 task_completions —— 两套对不上，课程主页的"已完成"会一直是空的）
  try {
    const p = await getProgress(courseId.value)
    completedTasks.value = new Set(p?.completed_tasks ?? [])
    taskScores.value = p?.task_scores ?? {}
  } catch {
    /* 未登录 / 后端不可达 */
  }
}

const abilityDims = computed<any[]>(() => manifest.value?.ability_dims || [])
const taskCount = computed(() => (levels.value || []).reduce((n, lv) => n + (lv.tasks?.length || 0), 0))
const itemCount = computed(() => {
  const stages = manifest.value?.stages ?? {}
  return Object.values(stages).reduce((n, sts) => n + ((sts as any[]) || []).reduce((m, st) => m + (st.items?.length || 0), 0), 0)
})
const textbookCount = computed(() => {
  const nodes = manifest.value?.knowledge?.nodes || []
  return nodes.reduce((n, nd) => n + (nd.resources?.length || 0), 0)
})

function isDone(id: string) { return completedTasks.value.has(id) }
function isCur(id: string) {
  if (isDone(id)) return false
  let anyDone = false
  for (const lv of levels.value || []) for (const t of (lv.tasks || [])) if (isDone(t.id)) anyDone = true
  return anyDone && !isDone(id) && levels.value?.some((lv) => (lv.tasks || []).some((t) => t.id === id))
}
function levelDone(lv: any) { return (lv.tasks || []).every((t: any) => isDone(t.id)) }
function levelCur(lv: any) { return !levelDone(lv) && (lv.tasks || []).some((t: any) => isDone(t.id)) }

function onLogout() { userStore.logout(); completedTasks.value = new Set(); taskScores.value = {} }

onMounted(async () => {
  if (route.params.courseId && route.params.courseId !== currentCourseId.value) {
    setCurrentCourse(route.params.courseId as string)
  }
  await load(courseId.value)
  await loadUserData()
})
</script>

<style scoped>
.ch-root {
  min-height: 100vh; position: relative;
  background: var(--meta-bg);
  color: #111827; font-family: system-ui, -apple-system, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
}
.ch-glow { position: absolute; inset: 0; pointer-events: none; background: radial-gradient(circle at 78% 30%, rgba(var(--meta-cyan-rgb), 0.10), transparent 45%), radial-gradient(circle at 22% 70%, rgba(var(--meta-cyan-rgb), 0.08), transparent 45%); }
.ch-topbar { position: relative; z-index: 2; display: flex; align-items: center; justify-content: space-between; padding: 22px clamp(20px, 4vw, 48px); gap: 12px; flex-wrap: wrap; }
.ch-top-left { display: flex; align-items: center; gap: 18px; }
.ch-ico { background: #FFFFFF; border: 1px solid rgba(var(--meta-cyan-rgb), 0.35); color: #111827; padding: 7px 14px; border-radius: 8px; font-size: 13px; cursor: pointer; }
.ch-ico:hover { background: rgba(var(--meta-cyan-rgb), 0.08); }
.ch-course { display: flex; align-items: baseline; gap: 12px; }
.ch-course-name { font-size: 22px; font-weight: 800; letter-spacing: 2px; color: #111827; }
.ch-course-dir { font-size: 12px; color: #6B8A82; }
.ch-top-right { display: flex; align-items: center; gap: 12px; }
.ch-user { font-size: 12px; padding: 6px 14px; border-radius: 999px; border: 1px solid rgba(var(--meta-cyan-rgb), 0.4); color: #111827; background: #FFFFFF; }
.ch-btn-ghost { background: #FFFFFF; border: 1px solid rgba(107, 138, 130, 0.4); color: #4B6A62; padding: 6px 14px; border-radius: 8px; font-size: 12px; cursor: pointer; }
.ch-btn-ghost:hover { border-color: #111827; color: #111827; }

.ch-body { position: relative; z-index: 1; display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 20px; padding: 8px clamp(20px, 4vw, 48px) 40px; }
.ch-panel { border-radius: 16px; border: 1px solid rgba(var(--meta-cyan-rgb), 0.16); background: linear-gradient(160deg, #FFFFFF, rgba(var(--meta-cyan-rgb), 0.06)); padding: 20px 20px 24px; box-shadow: 0 10px 30px rgba(16, 60, 45, 0.06); }
.ch-panel-title { font-size: 14px; font-weight: 700; letter-spacing: 2px; color: var(--meta-cyan); margin-bottom: 16px; padding-bottom: 10px; border-bottom: 1px solid rgba(var(--meta-cyan-rgb), 0.14); }
.ch-empty { color: #6B8A82; font-size: 13px; }

.ch-level { margin-bottom: 14px; }
.ch-level.done { opacity: 0.85; }
.ch-level-head { display: flex; align-items: center; gap: 10px; margin-bottom: 6px; }
.ch-level-lv { font-size: 12px; font-weight: 700; color: #FFFFFF; background: var(--meta-cyan); padding: 2px 9px; border-radius: 999px; }
.ch-level-name { font-size: 14px; font-weight: 600; }
.ch-level-state { margin-left: auto; font-size: 11px; color: #6B8A82; }
.ch-tasks { display: flex; flex-wrap: wrap; gap: 6px; }
.ch-task { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; padding: 4px 9px; border-radius: 8px; border: 1px solid rgba(107, 138, 130, 0.25); color: #4B6A62; background: #FFFFFF; }
.ch-task.done { border-color: rgba(var(--meta-cyan-rgb), 0.5); color: #111827; }
.ch-task.cur { border-color: rgba(14, 159, 110, 0.5); color: #111827; }
.ch-task-ic { font-size: 10px; }
.ch-task-name { }
.ch-task-score { font-size: 10px; color: #6B8A82; }
.ch-actions { margin-top: 18px; }
.btn-primary { width: 100%; padding: 12px 18px; border-radius: 10px; border: none; cursor: pointer; background: linear-gradient(135deg, var(--meta-cyan), var(--meta-cyan-soft)); color: #fff; font-size: 15px; font-weight: 600; letter-spacing: 2px; }
.btn-primary:hover { box-shadow: 0 8px 24px rgba(var(--meta-cyan-rgb), 0.35); }

.ch-main-card { border: 1px solid rgba(var(--meta-cyan-rgb), 0.3); border-radius: 12px; padding: 18px; cursor: pointer; background: rgba(var(--meta-cyan-rgb), 0.05); }
.ch-main-card:hover { background: rgba(var(--meta-cyan-rgb), 0.1); }
.ch-5c-sum { display: grid; gap: 10px; }
.ch-dim { display: flex; justify-content: space-between; align-items: center; font-size: 13px; }
.ch-dim-name { color: #111827; }
.ch-dim-w { color: #6B8A82; font-size: 11px; }
.ch-hint { margin-top: 14px; font-size: 12px; color: #6B8A82; }
.ch-hub { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 18px; }
.ch-hub-btn { padding: 16px 8px; border-radius: 12px; border: 1px solid rgba(var(--meta-cyan-rgb), 0.25); background: rgba(var(--meta-cyan-rgb), 0.06); color: #111827; font-size: 15px; cursor: pointer; letter-spacing: 1px; }
.ch-hub-btn:hover { background: rgba(var(--meta-cyan-rgb), 0.14); border-color: rgba(var(--meta-cyan-rgb), 0.5); }

.ch-desc { font-size: 13px; color: #4B6A62; line-height: 1.8; margin: 0 0 16px; }
.ch-stat-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.ch-stat { text-align: center; padding: 14px 6px; border-radius: 12px; border: 1px solid rgba(107, 138, 130, 0.2); background: #FFFFFF; }
.ch-stat b { display: block; font-size: 24px; color: #111827; }
.ch-stat span { font-size: 12px; color: #6B8A82; }
.ch-tb-note { margin-top: 16px; font-size: 12px; color: #4B6A62; padding: 10px 12px; border-radius: 10px; border: 1px solid rgba(var(--meta-cyan-rgb), 0.3); background: rgba(var(--meta-cyan-rgb), 0.06); }
.ch-link { color: #111827; cursor: pointer; text-decoration: underline; }
.ch-institution { margin-top: 12px; font-size: 12px; color: #6B8A82; }
</style>
