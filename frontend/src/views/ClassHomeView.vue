<script setup lang="ts">
/**
 * 我的班级 · 教学运营域首页
 *
 * 和「建课工作台」并列：那边编辑唯一的课程包，这边按课程建班、管成员、
 * 看按班聚合的学情。班级创建时必须选课程 —— Class.course_id 是整条
 * 「班级 → 选课记录 → 学情」链路的锚点。
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getMyClasses, createClass, type ClassInfo } from '@/api/classes'
import { getCourses } from '@/api/course'

const route = useRoute()
const router = useRouter()

const classes = ref<ClassInfo[]>([])
const courses = ref<{ id: string; name: string }[]>([])
const loading = ref(true)
const error = ref('')
const toast = ref('')
const filterCourse = ref(String(route.query.course || ''))
const showCreate = ref(false)
const newName = ref('')
const newCourse = ref('')
const busy = ref(false)

function flash(msg: string) {
  toast.value = msg
  setTimeout(() => { if (toast.value === msg) toast.value = '' }, 2400)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [list, mine] = await Promise.all([
      getMyClasses(),
      // 建班可选的是「我能管理的课程」，不能用 /me/courses：
      // 那只是"我选的课"，新老师自己刚建的课不在里面，会导致建不了班。
      getCourses().catch(() => ({ courses: [] })),
    ])
    classes.value = list
    courses.value = ((mine as any).courses || []).map((c: any) => ({ id: String(c.id), name: c.name || c.id }))
    // 老班级可能没绑课程：也把它们的课程补进下拉，免得筛不到
    for (const c of list) {
      if (c.course_id && !courses.value.some((x) => x.id === c.course_id)) {
        courses.value.push({ id: c.course_id, name: c.course_name || c.course_id })
      }
    }
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '加载失败'
  } finally {
    loading.value = false
  }
}

const shown = computed(() =>
  filterCourse.value ? classes.value.filter((c) => c.course_id === filterCourse.value) : classes.value
)

function openCreate() {
  showCreate.value = true
  newCourse.value = filterCourse.value || courses.value[0]?.id || ''
  newName.value = ''
}

async function doCreate() {
  const name = newName.value.trim()
  if (!name) return flash('请填班级名')
  if (!newCourse.value) return flash('请先选择这门班要上的课程')
  busy.value = true
  try {
    await createClass(name, newCourse.value)
    showCreate.value = false
    filterCourse.value = newCourse.value
    await load()
    flash('班级已创建，把班级码发给学生即可加入')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '创建失败')
  } finally {
    busy.value = false
  }
}

async function copyCode(code: string) {
  try {
    await navigator.clipboard.writeText(code)
    flash(`已复制班级码 ${code}`)
  } catch {
    flash(`班级码：${code}`)
  }
}

onMounted(load)
</script>

<template>
  <div class="cl-page theme-book">
    <header class="cl-head">
      <div class="cl-brand">
        <div>
          <h1>我的班级</h1>
          <p>按课程建班 · 成员、内容与学情都跟班级绑定</p>
        </div>
      </div>
      <div class="cl-ops">
        <router-link class="cl-btn" to="/teacher">建课工作台</router-link>
        <button class="cl-btn cl-primary" type="button" @click="openCreate">+ 新建班级</button>
      </div>
    </header>

    <main class="cl-body">
      <div v-if="showCreate" class="cl-create">
        <div class="cl-create-head"><b>新建班级</b><button type="button" @click="showCreate = false">×</button></div>
        <div class="cl-create-row">
          <label>班级名称<input v-model="newName" maxlength="30" placeholder="如「高一(1)班」" @keyup.enter="doCreate" /></label>
          <label>所属课程
            <select v-model="newCourse">
              <option value="" disabled>请选择课程</option>
              <option v-for="c in courses" :key="c.id" :value="c.id">{{ c.name }}</option>
            </select>
          </label>
          <button class="cl-btn cl-primary" type="button" :disabled="busy" @click="doCreate">
            {{ busy ? '创建中…' : '创建' }}
          </button>
        </div>
        <p class="cl-create-hint">一个班绑定一门课；学生凭班级码加入时会自动选上这门课并记录班级归属。</p>
      </div>

      <div class="cl-filter">
        <label>课程
          <select v-model="filterCourse">
            <option value="">全部课程</option>
            <option v-for="c in courses" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </label>
        <span class="cl-count">{{ shown.length }} 个班级</span>
      </div>

      <div v-if="loading" class="cl-state">正在加载班级…</div>
      <div v-else-if="error" class="cl-state cl-err">{{ error }}</div>
      <div v-else-if="!shown.length" class="cl-empty">
        <div class="cl-empty-mark">◇</div>
        <h2>{{ filterCourse ? '这门课还没有班级' : '还没有班级' }}</h2>
        <p>点右上角「+ 新建班级」，选好课程后会生成 6 位班级码，发给学生即可加入。</p>
        <button class="cl-btn cl-primary" type="button" @click="openCreate">新建第一个班级</button>
      </div>
      <div v-else class="cl-grid">
        <article v-for="c in shown" :key="c.id" class="cl-card" @click="router.push(`/classes/${c.id}`)">
          <div class="cl-card-top">
            <span class="cl-course" :class="{ warn: !c.course_id }">{{ c.course_name || '未绑定课程' }}</span>
            <span class="cl-members">{{ c.member_count }} 人</span>
          </div>
          <h2>{{ c.name }}</h2>
          <div class="cl-code">
            班级码 <b>{{ c.code }}</b>
            <button type="button" @click.stop="copyCode(c.code)">复制</button>
          </div>
          <div class="cl-card-foot">
            <span v-if="!c.course_id" class="cl-warn">需补绑课程后才能看学情</span>
            <span class="cl-go">成员 · 内容 · 学情 →</span>
          </div>
        </article>
      </div>
    </main>

    <div v-if="toast" class="cl-toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.cl-page { min-height: 100vh; background: var(--paper-200); color: var(--ink-900); font-family: var(--font-sans); }
.cl-head {
  display: flex; align-items: center; justify-content: space-between; gap: 16px;
  padding: 14px 28px; background: var(--paper-50); border-bottom: 1px solid var(--paper-400);
}
.cl-brand { display: flex; align-items: center; gap: 12px; }
.cl-btn {
  border: 1px solid var(--paper-400); background: var(--paper-50); color: var(--ink-700);
  border-radius: var(--r-sm); cursor: pointer; font: inherit; font-size: 13px;
}
.cl-brand h1 { margin: 0; font-size: 20px; }
.cl-brand p { margin: 3px 0 0; font-size: 12px; color: var(--ink-400); }
.cl-ops { display: flex; gap: 8px; }
.cl-btn { padding: 8px 15px; text-decoration: none; white-space: nowrap; }
.cl-btn:hover { border-color: var(--brand); color: var(--brand-deep); }
.cl-primary { background: var(--brand); border-color: var(--brand); color: #fff; font-weight: 600; }
.cl-primary:hover { background: var(--brand-deep); color: #fff; }
.cl-primary:disabled { opacity: 0.55; cursor: default; }

.cl-body { padding: 22px 28px 48px; max-width: 1280px; margin: 0 auto; }
.cl-create {
  background: var(--paper-50); border: 1px solid var(--paper-400); border-radius: var(--r-md);
  padding: 14px 18px 16px; margin-bottom: 18px; box-shadow: var(--shadow-1);
}
.cl-create-head { display: flex; justify-content: space-between; align-items: center; font-size: 14px; }
.cl-create-head button { border: 0; background: transparent; font-size: 18px; cursor: pointer; color: var(--ink-400); }
.cl-create-row { display: flex; gap: 12px; align-items: flex-end; flex-wrap: wrap; margin-top: 12px; }
.cl-create-row label { display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--ink-500); }
.cl-create-row input, .cl-create-row select, .cl-filter select {
  border: 1px solid var(--paper-400); border-radius: var(--r-sm); padding: 8px 10px;
  font: inherit; font-size: 13px; background: var(--paper-50); color: var(--ink-900); min-width: 200px;
}
.cl-create-hint { margin: 10px 0 0; font-size: 11.5px; color: var(--ink-500); }
.cl-filter { display: flex; align-items: center; gap: 14px; margin-bottom: 16px; font-size: 12.5px; color: var(--ink-500); }
.cl-filter label { display: flex; align-items: center; gap: 8px; }
.cl-filter select { min-width: 190px; }
.cl-count { color: var(--ink-400); }
.cl-state { padding: 48px; text-align: center; color: var(--ink-400); }
.cl-err { color: var(--danger); }
.cl-empty {
  text-align: center; padding: 54px 20px; background: var(--paper-50);
  border: 1px dashed var(--paper-400); border-radius: var(--r-md);
}
.cl-empty-mark { font-size: 34px; color: var(--brand); }
.cl-empty h2 { margin: 8px 0 6px; font-size: 17px; }
.cl-empty p { margin: 0 0 18px; font-size: 12.5px; color: var(--ink-400); }
.cl-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px; }
.cl-card {
  background: var(--paper-50); border: 1px solid var(--paper-400); border-radius: var(--r-md);
  padding: 15px 17px; cursor: pointer; box-shadow: var(--shadow-1);
  transition: border-color 0.2s, box-shadow 0.2s, transform 0.2s;
}
.cl-card:hover { border-color: var(--brand); box-shadow: var(--shadow-2); transform: translateY(-2px); }
.cl-card-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
/* 长课程名 pill 单行省略：不截断会把卡片顶行撑成两行高 */
.cl-course {
  font-size: 11px; padding: 2px 9px; border-radius: 999px;
  background: var(--brand-soft); color: var(--brand-deep);
  min-width: 0; max-width: 100%;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.cl-course.warn { background: var(--warn-soft); color: var(--warn); }
.cl-members { font-size: 11.5px; color: var(--ink-500); flex: 0 0 auto; }
.cl-card h2 { margin: 12px 0 10px; font-size: 17px; }
.cl-code { font-size: 11.5px; color: var(--ink-500); display: flex; align-items: center; gap: 7px; }
.cl-code b { font-family: var(--font-mono); font-size: 14px; letter-spacing: 1.5px; color: var(--ink-900); }
.cl-code button {
  border: 1px solid var(--paper-400); background: transparent; border-radius: 5px;
  padding: 2px 7px; font: inherit; font-size: 11px; cursor: pointer; color: var(--ink-500);
}
.cl-card-foot {
  display: flex; justify-content: space-between; gap: 8px; margin-top: 14px;
  padding-top: 10px; border-top: 1px dashed var(--paper-400); font-size: 11.5px;
}
.cl-go { color: var(--brand-deep); margin-left: auto; }
.cl-warn { color: var(--warn); }
.cl-toast {
  position: fixed; left: 50%; bottom: 32px; transform: translateX(-50%); z-index: 9995;
  background: var(--ink-900); color: #fff; padding: 9px 18px; border-radius: 999px; font-size: 12.5px;
}
@media (max-width: 720px) {
  .cl-head { padding: 12px 16px; flex-wrap: wrap; }
  .cl-body { padding: 16px; }
}
</style>
