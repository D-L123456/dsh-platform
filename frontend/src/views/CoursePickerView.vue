<template>
  <div class="cp">
    <header class="cp-head">
      <div class="cp-brand">
        <span class="cp-logo">🧭</span>
        <div>
          <div class="cp-title">选课中心</div>
          <div class="cp-sub">一门课 = 一个学科包，换课不改一行代码</div>
        </div>
      </div>
      <nav class="cp-nav">
        <router-link class="cp-btn-ghost" to="/">门户首页</router-link>
        <router-link class="cp-btn-ghost" to="/admin">老师后台</router-link>
      </nav>
    </header>

    <p v-if="!loggedIn" class="cp-hint">
      当前未登录：可以直接「进入学习」试玩（不影响体验）；登录后才会记录选课与学习进度。
    </p>

    <div v-if="loading" class="cp-state">正在加载课程…</div>
    <p v-else-if="error" class="cp-error">
      {{ error }}
      <button class="cp-btn-ghost" @click="reload">重试</button>
    </p>

    <section v-else class="cp-grid">
      <article v-for="c in cards" :key="c.id" class="cp-card" :class="{ enrolled: c.enrolled }">
        <header class="cp-card-head">
          <h3>
            {{ c.name }}
            <span v-if="c.enrolled" class="cp-tag">已选</span>
          </h3>
          <span class="cp-dir">{{ c.direction || '—' }}</span>
        </header>
        <p class="cp-desc">{{ c.description || '（暂无课程简介）' }}</p>

        <div class="cp-stats">
          <span v-if="c.stats?.levels">关卡 {{ c.stats.levels }}</span>
          <span v-if="c.stats?.tasks">任务 {{ c.stats.tasks }}</span>
          <span v-if="c.stats?.items">题目 {{ c.stats.items }}</span>
          <span v-if="c.stats?.ability_dims">能力维度 {{ c.stats.ability_dims }}</span>
          <span v-if="c.stats?.outcomes">5C {{ c.stats.outcomes }}</span>
          <span v-if="c.stats?.max_score">满分 {{ c.stats.max_score }}</span>
        </div>

        <div v-if="c.enrolled" class="cp-prog">
          <div class="cp-prog-bar">
            <div class="cp-prog-fill" :style="{ width: (c.progress_percent ?? 0) + '%' }" />
          </div>
          <span class="cp-prog-text">
            已完成 {{ c.tasks_completed ?? 0 }} 个任务 · {{ c.progress_percent ?? 0 }}%
          </span>
        </div>

        <footer class="cp-actions">
          <button class="cp-btn" @click="enter(c.id)">进入学习 →</button>
          <button
            v-if="loggedIn && !c.enrolled"
            class="cp-btn-ghost"
            :disabled="busy === c.id"
            @click="doEnroll(c.id)"
          >
            {{ busy === c.id ? '处理中…' : '选课' }}
          </button>
          <button
            v-if="loggedIn && c.enrolled"
            class="cp-btn-ghost"
            :disabled="busy === c.id"
            @click="doUnenroll(c.id)"
          >
            {{ busy === c.id ? '处理中…' : '退课' }}
          </button>
        </footer>
      </article>
    </section>

    <p v-if="!loading && !error && !cards.length" class="cp-state">
      还没有学科包。可以用 <code>tools/generate_pack.py</code> 生成一门课。
    </p>

    <!-- 我的班级：老师建班发码 · 学生输码加入（排行榜「班级排名」按这里的关系算） -->
    <section v-if="!error" class="cp-class">
      <div class="cp-class-head">
        <h3>🏫 我的班级</h3>
        <span class="cp-hint-inline">
          {{ isTeacher ? '创建班级后把班级码发给学生，学生输码即可进班' : '问老师要班级码，输入就能进班，排行榜可看班级排名' }}
        </span>
      </div>

      <p v-if="!loggedIn" class="cp-hint">
        登录后才能加入班级（未登录只能试玩课程，不记录班级排名）。
      </p>

      <template v-else>
        <!-- 老师视角：建班 -->
        <div v-if="isTeacher" class="cp-class-form">
          <input v-model="newClassName" class="cp-input" placeholder="班级名，如「四年一班」" maxlength="30" />
          <button class="cp-btn" :disabled="classBusy || !newClassName.trim()" @click="doCreateClass">
            {{ classBusy ? '创建中…' : '+ 创建班级' }}
          </button>
        </div>

        <!-- 学生视角：输码入班 -->
        <div v-else class="cp-class-form">
          <input
            v-model="joinCode"
            class="cp-input cp-input-code"
            placeholder="班级码（6 位，如 AB3D7F）"
            maxlength="6"
            @keyup.enter="doJoinClass"
          />
          <button class="cp-btn" :disabled="classBusy || joinCode.trim().length < 4" @click="doJoinClass">
            {{ classBusy ? '加入中…' : '加入班级' }}
          </button>
        </div>

        <p v-if="classMsg" :class="['cp-class-msg', classOk ? 'ok' : 'bad']">{{ classMsg }}</p>

        <div v-if="myClasses.length" class="cp-class-grid">
          <div v-for="c in myClasses" :key="c.id" class="cp-class-card">
            <div class="cp-class-name">
              {{ c.name }}
              <span class="cp-class-role">{{ c.role === 'teacher' ? '我教的班' : '我加入的班' }}</span>
            </div>
            <div class="cp-class-meta">{{ c.member_count }} 名成员</div>
            <div v-if="c.role === 'teacher'" class="cp-class-code">
              <span class="cp-class-code-label">班级码</span>
              <b>{{ c.code }}</b>
              <button class="cp-btn-ghost cp-copy-btn" @click="copyCode(c.code)">复制</button>
            </div>
          </div>
        </div>
      </template>
    </section>
  </div>
</template>

<script setup lang="ts">
/**
 * 选课中心 —— 「多学科」在界面上的入口。
 *
 * 课程列表来自学科包（/courses/），选课关系来自 /enrollments/。
 * 页面本身没有任何学科判断：多一门课 = 多一个 packs/*.yaml。
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { getCourses } from '@/api/course'
import { enrollCourse, listMyCourses, unenrollCourse } from '@/api/enrollments'
import { createClass, getMyClasses, joinClass, type ClassInfo } from '@/api/classes'

const router = useRouter()

const allCourses = ref<any[]>([])
const mine = ref<any[]>([])
const loading = ref(true)
const error = ref('')
const busy = ref('')

const loggedIn = computed(() => !!localStorage.getItem('token'))

const cards = computed(() =>
  allCourses.value.map((c: any) => {
    const hit = mine.value.find((m: any) => m.id === c.id)
    return {
      ...c,
      enrolled: !!hit,
      progress_percent: hit?.progress_percent,
      tasks_completed: hit?.tasks_completed,
      avg_score: hit?.avg_score,
    }
  })
)

async function loadAll() {
  const res = await getCourses()
  allCourses.value = res.courses ?? []
}

async function loadMine() {
  if (!loggedIn.value) {
    mine.value = []
    return
  }
  try {
    const res = await listMyCourses()
    mine.value = res.courses ?? []
  } catch {
    mine.value = []
  }
}

async function reload() {
  loading.value = true
  error.value = ''
  try {
    await Promise.all([loadAll(), loadMine()])
  } catch (e: any) {
    error.value = '课程列表加载失败：' + (e?.message || '未知错误')
  } finally {
    loading.value = false
  }
}

async function doEnroll(id: string) {
  busy.value = id
  try {
    await enrollCourse(id)
    await loadMine()
  } catch (e: any) {
    error.value = '选课失败：' + (e?.response?.data?.detail || e?.message || '未知错误')
  } finally {
    busy.value = ''
  }
}

async function doUnenroll(id: string) {
  busy.value = id
  try {
    await unenrollCourse(id)
    await loadMine()
  } catch (e: any) {
    error.value = '退课失败：' + (e?.response?.data?.detail || e?.message || '未知错误')
  } finally {
    busy.value = ''
  }
}

function enter(id: string) {
  router.push('/course/' + id)
}

// ---- 我的班级：老师建班发码 / 学生输码加入 ----
const myClasses = ref<ClassInfo[]>([])
const newClassName = ref('')
const joinCode = ref('')
const classBusy = ref(false)
const classMsg = ref('')
const classOk = ref(false)

const isTeacher = computed(() => localStorage.getItem('user_role') === 'teacher')

async function loadMyClasses() {
  const uid = Number(localStorage.getItem('user_id') || 0)
  if (!loggedIn.value || !uid) {
    myClasses.value = []
    return
  }
  try {
    myClasses.value = await getMyClasses(uid)
  } catch {
    myClasses.value = []
  }
}

async function doCreateClass() {
  const name = newClassName.value.trim()
  if (!name) return
  classBusy.value = true
  classMsg.value = ''
  try {
    const uid = Number(localStorage.getItem('user_id') || 0)
    const c = await createClass(name, uid)
    newClassName.value = ''
    classOk.value = true
    classMsg.value = `班级「${c.name}」已创建，班级码 ${c.code}——发给学生即可进班`
    await loadMyClasses()
  } catch (e: any) {
    classOk.value = false
    classMsg.value = '创建失败：' + (e?.response?.data?.detail || e?.message || '未知错误')
  } finally {
    classBusy.value = false
  }
}

async function doJoinClass() {
  const code = joinCode.value.trim()
  if (code.length < 4) return
  classBusy.value = true
  classMsg.value = ''
  try {
    const uid = Number(localStorage.getItem('user_id') || 0)
    const c = await joinClass(code, uid)
    joinCode.value = ''
    classOk.value = true
    classMsg.value = `已加入班级「${c.name}」`
    await loadMyClasses()
  } catch (e: any) {
    classOk.value = false
    const detail = e?.response?.data?.detail || e?.message || '未知错误'
    classMsg.value = detail === '已加入该班级' ? '你已经在这个班里啦' : '加入失败：' + detail
  } finally {
    classBusy.value = false
  }
}

async function copyCode(code: string) {
  try {
    await navigator.clipboard.writeText(code)
    classOk.value = true
    classMsg.value = `班级码 ${code} 已复制，发给学生们吧`
  } catch {
    classOk.value = false
    classMsg.value = `复制失败，请手动抄下班级码：${code}`
  }
}

onMounted(reload)
onMounted(loadMyClasses)
</script>

<style scoped>
.cp {
  /* duo 主题层把 --meta-text-dim 指到 --ink-400(#afafaf)，本页 11px 级辅助字
     （cp-stats/cp-prog-text/cp-dir/cp-class-code-label 等）全用它，白底读不清；
     组件内就近加深一档到 ink-500，无主题环境仍兜底 #6B7280 */
  --meta-text-dim: var(--ink-500, #6B7280);
  min-height: 100vh;
  padding: 26px clamp(16px, 4vw, 54px) 60px;
  background: radial-gradient(circle at 20% 0%, rgba(16, 185, 129, 0.18), transparent 55%),
    var(--meta-bg, #FFFFFF);
  color: var(--meta-text, #111827);
}
.cp-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 22px;
}
.cp-brand { display: flex; align-items: center; gap: 12px; }
.cp-logo { font-size: 30px; }
.cp-title { font-size: 21px; color: var(--meta-cyan, #111827); }
.cp-sub { font-size: 12px; color: var(--meta-text-dim, #6B7280); margin-top: 4px; }
.cp-nav { display: flex; gap: 10px; }
.cp-btn,
.cp-btn-ghost {
  font-size: 12.5px;
  padding: 7px 14px;
  border-radius: 999px;
  cursor: pointer;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.32));
}
.cp-btn { background: rgba(16, 185, 129, 0.16); color: var(--meta-cyan, #111827); }
.cp-btn:hover { background: rgba(16, 185, 129, 0.26); }
.cp-btn-ghost { background: transparent; color: var(--meta-text, #111827); text-decoration: none; }
.cp-btn-ghost:hover { border-color: var(--meta-cyan, #111827); }
.cp-btn-ghost:disabled { opacity: 0.5; cursor: default; }

.cp-hint {
  font-size: 12.5px;
  /* --meta-gold 在 duo 下是亮黄 #ffc800，12.5px 正文压白底不可读；
     警示语义交给边框/底色，文字用墨色 */
  color: var(--ink-700, #374151);
  border: 1px solid rgba(245, 158, 11, 0.35);
  background: rgba(245, 158, 11, 0.08);
  border-radius: 8px;
  padding: 9px 13px;
  margin: 0 0 18px;
}
.cp-state { text-align: center; padding: 46px 0; color: var(--meta-text-dim, #6B7280); }
.cp-state code { color: var(--meta-cyan, #111827); }
.cp-error {
  color: #f87171;
  border: 1px solid rgba(248, 113, 113, 0.4);
  border-radius: 8px;
  padding: 10px 14px;
}
.cp-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(330px, 1fr));
  gap: 16px;
}
.cp-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 18px;
  border-radius: 12px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.22));
  background: rgba(255, 255, 255, 0.72);
}
.cp-card.enrolled { border-color: rgba(52, 211, 153, 0.5); }
.cp-card-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
.cp-card-head h3 { margin: 0; font-size: 16.5px; color: var(--meta-cyan, #111827); }
.cp-tag {
  font-size: 10.5px;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid currentColor;
  color: #6B7280;
  vertical-align: middle;
}
.cp-dir { font-size: 11.5px; color: var(--meta-text-dim, #6B7280); }
.cp-desc { font-size: 12.5px; line-height: 1.65; color: var(--meta-text-dim, #6B7280); margin: 0; min-height: 2.6em; }
.cp-stats { display: flex; gap: 8px; flex-wrap: wrap; }
.cp-stats span {
  font-size: 11px;
  padding: 2px 9px;
  border-radius: 999px;
  border: 1px solid rgba(16, 185, 129, 0.22);
  color: var(--meta-text-dim, #6B7280);
}

.cp-prog-bar { height: 6px; border-radius: 999px; background: rgba(16, 185, 129, 0.12); overflow: hidden; }
.cp-prog-fill { height: 100%; background: linear-gradient(90deg, #111827, #6B7280); }
.cp-prog-text { font-size: 11px; color: var(--meta-text-dim, #6B7280); }
.cp-actions { display: flex; gap: 10px; margin-top: auto; padding-top: 6px; }

/* ---- 我的班级 ---- */
.cp-class { margin-top: 30px; }
.cp-class-head { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.cp-class-head h3 { margin: 0; font-size: 17px; color: var(--meta-cyan, #111827); }
.cp-hint-inline { font-size: 12px; color: var(--meta-text-dim, #6B7280); }
.cp-class-form { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
.cp-input {
  font-size: 13px;
  padding: 8px 12px;
  border-radius: 8px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.32));
  background: rgba(255, 255, 255, 0.85);
  color: var(--meta-text, #111827);
  outline: none;
}
.cp-input:focus { border-color: var(--meta-cyan, #111827); }
.cp-input-code { text-transform: uppercase; letter-spacing: 2px; font-weight: 600; width: 200px; }
.cp-class-msg { font-size: 12.5px; border-radius: 8px; padding: 8px 12px; margin: 10px 0 0; }
.cp-class-msg.ok { color: #059669; background: rgba(16, 185, 129, 0.1); border: 1px solid rgba(16, 185, 129, 0.3); }
.cp-class-msg.bad { color: #dc2626; background: rgba(248, 113, 113, 0.08); border: 1px solid rgba(248, 113, 113, 0.35); }
.cp-class-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 12px;
  margin-top: 14px;
}
.cp-class-card {
  padding: 14px 16px;
  border-radius: 12px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.22));
  background: rgba(255, 255, 255, 0.72);
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.cp-class-name { font-size: 14.5px; font-weight: 600; color: var(--meta-text, #111827); }
.cp-class-role {
  font-size: 10.5px;
  font-weight: 400;
  padding: 2px 8px;
  margin-left: 6px;
  border-radius: 999px;
  border: 1px solid currentColor;
  color: #6B7280;
  vertical-align: middle;
}
.cp-class-meta { font-size: 12px; color: var(--meta-text-dim, #6B7280); }
.cp-class-code {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 8px;
  background: rgba(16, 185, 129, 0.08);
  border: 1px dashed rgba(16, 185, 129, 0.4);
}
.cp-class-code-label { font-size: 11px; color: var(--meta-text-dim, #6B7280); }
.cp-class-code b { font-size: 17px; letter-spacing: 3px; color: var(--meta-cyan, #111827); }
.cp-copy-btn { font-size: 11px; padding: 3px 10px; margin-left: auto; }
</style>
